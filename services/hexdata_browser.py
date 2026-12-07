"""Generate Hexdata cards through its normal, authenticated website UI.

支持单账号与账号池两种模式：

* 单账号：沿用旧行为，一个专用浏览器 profile，一次只查一个；
* 账号池：目录里存在 ``hexdata-mailbox-2.json`` … 时自动启用，每个账号有独立
  profile 与登录态，按 ``concurrency`` 并发查询。账号池只用于并行查询自己的
  数据，不用于绕过站点额度或风控。
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import re
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .hexdata_mail import HexdataMailbox, MailboxError, discover_mailbox_files

logger = logging.getLogger("lol_presence.hexdata")
HEXDATA_URL = "https://hexdata.com.cn/matchmaking-position"


class HexdataError(Exception):
    """A safe, user-facing failure without browser or credential details."""


class _QuotaExhausted(HexdataError):
    """Internal signal: this account used its daily quota (not a site error)."""


def _next_quota_reset() -> float:
    """Return the epoch time of the next Beijing midnight (site quota reset)."""
    from datetime import datetime, timedelta

    now = datetime.now()
    tomorrow = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return tomorrow.timestamp()


@dataclass
class HexdataCard:
    game_id: str
    path: Path
    created_at: float
    cached: bool = False


@dataclass
class _Account:
    """One mailbox plus its isolated browser profile and session handles."""

    label: str
    credentials: Path | None
    profile_dir: Path
    runtime: object | None = None
    context: object | None = None
    next_query: float = 0.0
    blocked_until: float = 0.0

    @property
    def mailbox(self) -> HexdataMailbox | None:
        if self.credentials is None:
            return None
        return HexdataMailbox(self.credentials)


class HexdataBrowser:
    """Use isolated persistent profiles without reading session credentials."""

    MAX_CONCURRENCY = 10

    def __init__(self, data_dir: Path, config: dict):
        self.enabled = bool(config.get("enabled", False))
        self.channel = str(config.get("browser_channel", "chromium"))
        self.headless = bool(config.get("headless", False))
        self.cache_seconds = max(60, min(1800, int(config.get("cache_seconds", 300))))
        self.cooldown = max(15, int(config.get("cooldown_seconds", 30)))
        self.auto_login = bool(config.get("auto_login", False))
        self.data_dir = Path(data_dir)
        self.mail_credentials = Path(
            config.get("mail_credentials_file")
            or self.data_dir / "hexdata-mailbox.json"
        )
        self._single_explicit = bool(config.get("mail_credentials_file"))
        self.accounts_dir = Path(config.get("accounts_dir") or self.data_dir)
        self.concurrency = max(
            1, min(self.MAX_CONCURRENCY, int(config.get("concurrency", 1) or 1))
        )
        self._accounts: list[_Account] = []
        self._discover_accounts()
        self._lock = asyncio.Lock()
        self._queue: asyncio.Queue[str] | None = None
        self._sem: asyncio.Semaphore | None = None
        self._active_task: asyncio.Task | None = None
        self._active_account: _Account | None = None
        self._closed = False
        self._next_query = 0.0
        self._cache: dict[str, HexdataCard] = {}
        self._warned_no_account = False

    # ---------- 账号发现 ----------

    def _discover_accounts(self) -> None:
        """Discover configured mailboxes and assign isolated profiles."""
        paths: list[Path] = []
        if self._single_explicit:
            # 显式配置的单账号优先，保持旧部署行为。
            if self.mail_credentials.is_file():
                paths = [self.mail_credentials]
            elif self.data_dir.is_dir():
                default = self.data_dir / "hexdata-mailbox.json"
                if default.is_file():
                    paths = [default]
        else:
            paths = discover_mailbox_files(self.accounts_dir)
        for index, path in enumerate(paths):
            profile = (
                self.data_dir / "hexdata-browser"
                if index == 0
                else self.data_dir / f"hexdata-browser-{index + 1}"
            )
            self._accounts.append(
                _Account(
                    label=str(index + 1),
                    credentials=path,
                    profile_dir=profile,
                )
            )
        if not self._accounts:
            self._warned_no_account = True
            logger.warning(
                "Hexdata 未发现邮箱凭据；自动续登不可用，可先执行 /lol 查分 登录 手动登录"
            )

    @property
    def account_count(self) -> int:
        """Number of isolated accounts currently configured."""
        return len(self._accounts)

    @property
    def _multiplexed(self) -> bool:
        """Whether pooled concurrency is possible for this configuration."""
        return not self._single_explicit and len(self._accounts) > 1

    @property
    def effective_concurrency(self) -> int:
        """Actual parallel query limit, bounded by available accounts."""
        if not self._multiplexed:
            return 1
        return max(1, min(self.concurrency, len(self._accounts)))

    def _first_account(self) -> _Account:
        """Return the primary account, creating an inert placeholder if needed."""
        if not self._accounts:
            self._accounts.append(
                _Account(
                    label="1",
                    credentials=None,
                    profile_dir=self.data_dir / "hexdata-browser",
                )
            )
        return self._accounts[0]

    def _account_by_label(self, label: str) -> _Account:
        for account in self._accounts:
            if account.label == label:
                return account
        return self._first_account()

    def _ensure_pool(self) -> None:
        """Create queue and semaphore lazily inside the running event loop."""
        if self._queue is None:
            queue: asyncio.Queue[str] = asyncio.Queue()
            labels = [account.label for account in self._accounts]
            if not labels:
                labels = [self._first_account().label]
            for label in labels:
                queue.put_nowait(label)
            self._queue = queue
        if self._sem is None:
            self._sem = asyncio.Semaphore(self.effective_concurrency)

    # ---------- 兼容旧属性的单账号视图 ----------

    @property
    def _context(self):
        accounts = self._accounts
        return accounts[0].context if accounts else None

    @_context.setter
    def _context(self, value) -> None:
        account = self._first_account()
        account.context = value

    @property
    def _runtime(self):
        accounts = self._accounts
        return accounts[0].runtime if accounts else None

    @_runtime.setter
    def _runtime(self, value) -> None:
        account = self._first_account()
        account.runtime = value

    # ---------- 浏览器生命周期 ----------

    async def _release_browser(self, account: _Account | None = None) -> None:
        """Release one stale browser handle without deleting its login profile."""
        target = account or self._active_account or self._first_account()
        context, target.context = target.context, None
        runtime, target.runtime = target.runtime, None
        try:
            if context is not None:
                try:
                    await context.close()
                except Exception as exc:
                    logger.debug(
                        "Hexdata context cleanup failed (%s)", type(exc).__name__
                    )
        finally:
            if runtime is not None:
                try:
                    await runtime.stop()
                except Exception as exc:
                    logger.debug(
                        "Hexdata runtime cleanup failed (%s)", type(exc).__name__
                    )

    async def _start_browser(self, account: _Account | None = None) -> None:
        """Start only on demand, without changing browser security defaults.

        Args:
            account: Pooled account to start; defaults to the active account.

        Raises:
            HexdataError: The feature is disabled or its browser is unavailable.
        """
        if not self.enabled:
            raise HexdataError(
                "海斗查分尚未启用，请管理员在插件配置中开启 Hexdata 网页查分。"
            )
        if self._closed:
            raise HexdataError("查分服务正在重载，请稍后再试。")
        target = account or self._active_account or self._first_account()
        if target.context is not None:
            browser = target.context.browser
            if browser is not None and browser.is_connected():
                return
            # A user may close the dedicated window between two commands.
            # Reopen its own profile, never attach to the daily browser.
            await self._release_browser(target)
        if self.channel not in {"chromium", "msedge", "chrome"}:
            raise HexdataError(
                "查分浏览器配置无效，请选择 chromium、msedge 或 chrome。"
            )
        try:
            await self._launch_context(target)
        except Exception as exc:
            logger.warning("Hexdata browser startup failed (%s)", type(exc).__name__)
            # 专用 profile 可能被上次崩溃的浏览器锁住（文件句柄打不开）。
            # 退回到同目录下的恢复 profile，登录状态会丢失、由自动续登重建。
            recovery = target.profile_dir.with_name(target.profile_dir.name + "-recovery")
            if recovery == target.profile_dir:
                await self._release_browser(target)
                raise HexdataError(self._startup_error_text()) from None
            logger.warning(
                "Hexdata profile 可能被占用，切换到恢复目录 %s", recovery.name
            )
            previous = target.profile_dir
            target.profile_dir = recovery
            try:
                await self._launch_context(target)
                logger.warning(
                    "Hexdata 已使用恢复 profile（原目录 %s 未删除）；首次查询需要重新登录",
                    previous.name,
                )
            except Exception as exc2:
                await self._release_browser(target)
                logger.warning(
                    "Hexdata recovery browser startup failed (%s)",
                    type(exc2).__name__,
                )
                raise HexdataError(self._startup_error_text()) from None
            return

    @staticmethod
    def _startup_error_text() -> str:
        """User-facing browser startup error that never leaks internals."""
        return (
            "无法启动查分浏览器。请安装 Playwright 及对应浏览器，"
            "Windows 可配置使用已安装的 msedge；不要同时打开同一个专用配置目录。"
        )

    async def _launch_context(self, target: _Account) -> None:
        """Launch one persistent context for an account's own profile."""
        from playwright.async_api import async_playwright

        target.profile_dir.mkdir(parents=True, exist_ok=True)
        target.runtime = await async_playwright().start()
        target.context = await target.runtime.chromium.launch_persistent_context(
            user_data_dir=str(target.profile_dir),
            channel=None if self.channel == "chromium" else self.channel,
            headless=self.headless,
            locale="zh-CN",
            viewport={"width": 1360, "height": 1000},
            accept_downloads=False,
            timeout=30000,
        )
        target.context.set_default_timeout(10000)

    def _account_label(self, account: _Account | None) -> str:
        if account is None or len(self._accounts) <= 1:
            return ""
        return f"账号 {account.label}"

    async def open_login(self, account_index: int = 1) -> str:
        """Open one dedicated window for a human to sign in.

        Args:
            account_index: 1-based account to open; the first account by default.

        Returns:
            The opened account label, for the caller's confirmation message.

        Raises:
            HexdataError: Another query is active or the browser cannot open.
        """
        if self.headless:
            raise HexdataError("请先在插件配置中关闭 headless，再使用 /lol 查分 登录。")
        if self._lock.locked():
            raise HexdataError("正在生成其他战绩卡，请完成后再打开登录窗口。")
        if account_index < 1 or account_index > max(1, len(self._accounts)):
            raise HexdataError(
                f"没有第 {account_index} 个查分账号，当前共 {len(self._accounts)} 个。"
            )
        target = self._accounts[account_index - 1]
        async with self._lock:
            self._active_account = target
            try:
                await self._start_browser(target)
                pages = [p for p in target.context.pages if not p.is_closed()]
                page = pages[0] if pages else await target.context.new_page()
                await page.goto(
                    HEXDATA_URL, wait_until="domcontentloaded", timeout=30000
                )
                await page.bring_to_front()
            except HexdataError:
                raise
            except Exception as exc:
                logger.warning("Hexdata login window failed (%s)", type(exc).__name__)
                await self._release_browser(target)
                raise HexdataError(
                    "登录窗口打开失败，请稍后重试，将自动重新打开专用浏览器。"
                ) from None
            finally:
                self._active_account = None
        return target.label

    # ---------- 查询 ----------

    def _remember(self, card: HexdataCard) -> None:
        key = card.game_id.casefold()
        self._cache[key] = card
        if len(self._cache) > 64:
            self._cache.pop(next(iter(self._cache)))

    def _cached(self, key: str) -> HexdataCard | None:
        card = self._cache.get(key)
        if (
            card
            and time.time() - card.created_at < self.cache_seconds
            and card.path.is_file()
        ):
            return HexdataCard(card.game_id, card.path, card.created_at, True)
        return None

    async def get_card(self, game_id: str) -> HexdataCard:
        """Return a fresh or clearly marked cached card with bounded concurrency.

        Args:
            game_id: Full Riot ID, including the tag after '#'.

        Returns:
            An original-size PNG exported from the generated card image.

        Raises:
            HexdataError: Invalid input, login, quota, UI, or browser failure.
        """
        game_id = unicodedata.normalize("NFKC", game_id).strip()
        if (
            len(game_id) > 160
            or not re.fullmatch(r"[^#\x00-\x1f]+#[^#\s\x00-\x1f]+", game_id)
            or not game_id.rsplit("#", 1)[0].strip()
        ):
            raise HexdataError(
                "请输入完整游戏 ID：/lol 查分 游戏名#标签（游戏名可含空格）。"
            )
        if self._closed:
            raise HexdataError("查分服务正在重载，请稍后再试。")
        if not self.enabled:
            raise HexdataError(
                "海斗查分尚未启用，请管理员在插件配置中开启 Hexdata 网页查分。"
            )
        cached = self._cached(game_id.casefold())
        if cached is not None:
            return cached
        if self._multiplexed:
            return await self._get_card_pooled(game_id)
        return await self._get_card_single(game_id)

    async def _get_card_single(self, game_id: str) -> HexdataCard:
        """Old single-account path: serialize and reject concurrent lookups."""
        if self._lock.locked():
            raise HexdataError("正在生成其他战绩卡，请稍后再试，不必重复发送指令。")
        remaining = self._next_query - time.monotonic()
        if remaining > 0:
            raise HexdataError(f"查分冷却中，请 {int(remaining) + 1} 秒后再试。")
        async with self._lock:
            account = self._active_account or self._first_account()
            self._active_task = asyncio.current_task()
            self._next_query = time.monotonic() + self.cooldown
            account.next_query = self._next_query
            try:
                await self._start_browser(account)
                card = await asyncio.wait_for(
                    self._generate_card(game_id),
                    timeout=240 if self.auto_login else 120,
                )
                self._remember(card)
                return card
            except _QuotaExhausted as exc:
                raise HexdataError(str(exc)) from None
            except HexdataError:
                raise
            except asyncio.TimeoutError:
                raise HexdataError(
                    "网页查询或战绩卡生成超时，本次未发送图片，请稍后再试。"
                ) from None
            except Exception as exc:
                logger.warning("Hexdata UI query failed (%s)", type(exc).__name__)
                await self._release_browser(account)
                raise HexdataError(
                    "查分网页操作失败或浏览器已关闭，请稍后重试；下次会自动重新打开专用浏览器，无需重载插件。"
                ) from None
            finally:
                self._active_task = None
                self._active_account = None

    async def _take_available_account_label(self) -> str | None:
        """Take an unblocked account label from the rotation queue.

        Returns:
            A label whose account still has daily quota, or None when all are
            blocked until the next reset.
        """
        assert self._queue is not None
        now = time.time()
        attempts = max(1, self._queue.qsize())
        for _ in range(attempts):
            label = await self._queue.get()
            account = self._account_by_label(label)
            if account.blocked_until > now:
                self._queue.put_nowait(label)
                continue
            return label
        return None

    async def _get_card_pooled(self, game_id: str) -> HexdataCard:
        """Pick an idle account with quota and run one isolated lookup.

        某个账号当天次数用完时自动换下一个账号（每个账号各自的免费额度仍被
        尊重，不做无限重试）；全部用完则提示重置时间。
        """
        self._ensure_pool()
        assert self._queue is not None and self._sem is not None
        async with self._sem:
            for _ in range(max(1, len(self._accounts))):
                label = await self._take_available_account_label()
                if label is None:
                    reset = time.strftime(
                        "%m-%d 00:00", time.localtime(_next_quota_reset())
                    )
                    raise HexdataError(
                        f"今日所有查分账号的次数都已用完，北京时间 {reset} 重置。"
                    )
                account = self._account_by_label(label)
                self._active_account = account
                self._active_task = asyncio.current_task()
                try:
                    remaining = account.next_query - time.monotonic()
                    if remaining > 0:
                        await asyncio.sleep(min(remaining, self.cooldown))
                    account.next_query = time.monotonic() + self.cooldown
                    await self._start_browser(account)
                    card = await asyncio.wait_for(
                        self._generate_card(game_id),
                        timeout=240 if self.auto_login else 120,
                    )
                    self._remember(card)
                    return card
                except _QuotaExhausted:
                    logger.info(
                        "Hexdata account %s 今日额度用尽，尝试下一个账号",
                        account.label,
                    )
                    continue
                except asyncio.TimeoutError:
                    raise HexdataError(
                        "网页查询或战绩卡生成超时，本次未发送图片，请稍后再试。"
                    ) from None
                except asyncio.CancelledError:
                    raise
                except HexdataError:
                    raise
                except Exception as exc:
                    logger.warning(
                        "Hexdata pooled query failed on account %s (%s)",
                        account.label,
                        type(exc).__name__,
                    )
                    await self._release_browser(account)
                    raise HexdataError(
                        "查分网页操作失败或浏览器已关闭，请稍后重试；下次会自动重新打开专用浏览器，无需重载插件。"
                    ) from None
                finally:
                    self._active_task = None
                    self._active_account = None
                    self._queue.put_nowait(label)
            raise HexdataError("查分失败：没有可用的账号，请稍后再试。")

    # ---------- 页面操作 ----------

    def _page_account(self) -> _Account:
        return self._active_account or self._first_account()

    async def _restore_login(self, page) -> None:
        """Restore one session using a fresh code from that account's mailbox.

        适配 2026-12 版官网界面：入口按钮为「登录免费查分」，弹窗内邮箱输入框
        placeholder 为「你的邮箱地址」，验证码输入框 placeholder 为「6 位数字」。

        Args:
            page: The plugin-owned page displaying the login controls.

        Raises:
            HexdataError: Verification, consent, mailbox, or login fails.
        """
        account = self._page_account()
        try:
            mailbox = account.mailbox
            if mailbox is None:
                raise MailboxError(
                    "查分专用邮箱配置缺失或无效，请机器人管理员检查本机邮箱凭据文件。"
                )
            await mailbox.validate()
            login_entry = page.locator(
                'button:has-text("登录免费查分"), button:has-text("登录后查询")'
            ).first
            dialog = page.get_by_role("dialog")
            if not await dialog.count():
                await login_entry.click()
            await dialog.wait_for(state="visible", timeout=15000)
            await self._ensure_human_free(dialog, page)
            tab = dialog.get_by_role("button", name="验证码登录 / 注册", exact=True)
            if await tab.count() and await tab.is_visible():
                await tab.click()
            email_box = dialog.get_by_placeholder("你的邮箱地址")
            if not await email_box.count():
                email_box = dialog.get_by_role("textbox").first
            await email_box.fill(mailbox.address)
            seen = {str(row.get("id", "")) for row in await mailbox.messages()}
            mailbox.mark_attempt()
            requested_at = time.time()
            code_box = dialog.locator(
                'input[inputmode="numeric"], input[placeholder="6 位数字"]'
            ).first
            await self._request_code(dialog, page)
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if await code_box.count() and await code_box.is_visible():
                    break
                text = await self._dialog_text(dialog)
                if re.search(r"请求过于频繁|操作频繁|请稍后再试", text):
                    raise HexdataError(
                        "官网验证码请求过于频繁，本次自动登录已停止，请稍后用 /lol 查分 登录 手动处理。"
                    )
                await asyncio.sleep(0.5)
            else:
                raise HexdataError(
                    "官网没有出现验证码输入框，本次自动登录已停止，请用 /lol 查分 登录 手动处理。"
                )
            code = await mailbox.wait_for_code(requested_at, seen)
            await code_box.fill(code)
            submit = dialog.get_by_role("button", name="登录/注册", exact=True)
            await submit.wait_for(state="visible", timeout=10000)
            await submit.click()
            try:
                await dialog.wait_for(state="hidden", timeout=15000)
            except Exception:
                proceed = dialog.get_by_role("button", name="继续", exact=True)
                if await proceed.count() and await proceed.is_visible():
                    await proceed.click()
                await dialog.wait_for(state="hidden", timeout=10000)
            logger.info(
                "Hexdata session restored using configured mailbox %s",
                self._account_label(account),
            )
        except MailboxError as exc:
            raise HexdataError(str(exc)) from None

    @staticmethod
    async def _dialog_text(dialog) -> str:
        """Read visible dialog text, tolerating a dialog that just closed."""
        try:
            return await dialog.inner_text()
        except Exception:
            return ""

    async def _ensure_human_free(self, dialog, page) -> None:
        """Stop before any human-verification or consent control is needed."""
        dialog_text = await self._dialog_text(dialog)
        if (
            re.search(
                r"安全验证|人机验证|不支持机器人或脚本|同意.{0,30}(?:协议|条款)",
                dialog_text,
            )
            or await dialog.get_by_role("checkbox").count()
            or await page.locator('iframe[src*="challenges.cloudflare.com"]').count()
        ):
            raise HexdataError(
                "官网要求人工验证或协议确认，本次自动登录已停止，请管理员使用 /lol 查分 登录 手动处理。"
            )

    async def _request_code(self, dialog, page) -> None:
        """Click「获取验证码」, waiting once if the site asks for a short pause."""
        for attempt in range(2):
            button = dialog.get_by_role("button", name="获取验证码", exact=True)
            if not await button.count():
                raise HexdataError(
                    "官网登录弹窗界面已变化，未找到「获取验证码」，请用 /lol 查分 登录 手动处理。"
                )
            await button.click()
            await page.wait_for_timeout(1200)
            text = await self._dialog_text(dialog)
            match = re.search(r"(?:请|在)\s*(\d+)\s*秒后再试", text)
            if match and attempt == 0:
                # 站点明确要求等待：按它给的秒数等待后再点一次，不循环重试。
                await asyncio.sleep(min(60, int(match.group(1)) + 3))
                continue
            if re.search(r"请求过于频繁|操作频繁", text):
                raise HexdataError(
                    "官网验证码请求过于频繁，本次自动登录已停止，请稍后手动处理。"
                )
            return
        raise HexdataError(
            "官网验证码请求持续被限流，本次自动登录已停止，请稍后手动处理。"
        )

    async def _generate_card(self, game_id: str) -> HexdataCard:
        """Operate visible controls and export only the verified card image.

        Args:
            game_id: Validated Riot ID for this one query.

        Returns:
            The card rendered by Hexdata, never a locally fabricated score.

        Raises:
            HexdataError: Login, quota, verification, or image validation failed.
        """
        from playwright.async_api import TimeoutError as BrowserTimeoutError

        account = self._page_account()
        page = await account.context.new_page()
        try:
            await page.goto(HEXDATA_URL, wait_until="domcontentloaded", timeout=30000)
            login_attempted = False
            for _ in range(2):
                await page.get_by_role("textbox", name="游戏 ID", exact=True).fill(
                    game_id
                )
                query = page.get_by_role("button", name="查分", exact=True)
                login = page.get_by_role(
                    "button", name=re.compile("登录免费查分|登录后查询")
                ).first
                await query.or_(login).wait_for(state="visible", timeout=15000)
                if await login.is_visible():
                    # Wait for hydration before deciding that a session expired.
                    try:
                        await query.wait_for(state="visible", timeout=3000)
                    except BrowserTimeoutError:
                        if not self.auto_login or login_attempted:
                            raise HexdataError(
                                "Hexdata 未登录或登录已过期，请机器人管理员发送 /lol 查分 登录，在本机专用浏览器中手动登录。"
                            ) from None
                        login_attempted = True
                        await self._restore_login(page)
                await query.click()
                # Use visible controls only, never private Hexdata APIs or tokens.
                await page.wait_for_function(
                    """() => {
                  const article = document.querySelector('[data-matchmaking-state]');
                  const state = article?.getAttribute('data-matchmaking-state');
                  const text = document.body.innerText;
                  return ['ready','collecting','rate_limited','not_found','failed'].includes(state)
                    || document.querySelector('[role="dialog"]') !== null
                    || /验证码|安全验证|不支持机器人或脚本|仅支持在官网查询/.test(text);
                }""",
                    timeout=45000,
                )
                text = await page.locator("body").inner_text()
                if await page.get_by_role("dialog").count():
                    dialog_text = await page.get_by_role("dialog").inner_text()
                    if re.search(r"登录|注册", dialog_text):
                        if self.auto_login and not login_attempted:
                            login_attempted = True
                            await self._restore_login(page)
                            continue
                        raise HexdataError(
                            "Hexdata 未登录或登录已过期，请机器人管理员发送 /lol 查分 登录，在本机专用浏览器中手动完成登录。"
                        )
                    raise HexdataError(
                        "官网出现需要人工处理的弹窗，本次已停止。请在专用浏览器中检查后重试。"
                    )
                break
            if re.search(r"验证码|安全验证|不支持机器人或脚本|仅支持在官网查询", text):
                raise HexdataError(
                    "站点要求登录/人工验证或限制自动化，本次已停止。请在专用浏览器中检查，不会自动绕过。"
                )
            state = await page.locator("[data-matchmaking-state]").get_attribute(
                "data-matchmaking-state"
            )
            if state == "rate_limited":
                account.next_query = max(
                    account.next_query, time.monotonic() + 60
                )
                self._next_query = max(self._next_query, time.monotonic() + 60)
                # 站点免费账号每天有次数上限，重置时间为北京时间 00:00。
                account.blocked_until = _next_quota_reset()
                raise _QuotaExhausted(
                    "Hexdata 查询额度用尽（该账号今日次数已用完）；"
                    "账号池会自动换下一个账号，单账号可等北京时间 00:00 重置，"
                    "或用 HexBox 登录后查自己（不限次）。"
                )
            if state == "not_found":
                raise HexdataError(
                    "Hexdata 未找到该账号，请核对游戏名和 # 后的标签。未找到不代表 0 分。"
                )
            if state not in {"ready", "collecting"}:
                raise HexdataError("Hexdata 暂时无法完成查询，请稍后再试或在官网查看。")

            card_region = page.get_by_role("region", name="战绩卡", exact=True)
            generate = card_region.get_by_role("button", name="生成战绩卡", exact=True)
            if await generate.count():
                await generate.click()
            await page.wait_for_function(
                """() => {
                  const card = document.querySelector('[data-card-state]');
                  return card && ['ready','failed','expired'].includes(card.getAttribute('data-card-state'));
                }""",
                timeout=65000,
            )
            card_state = await card_region.get_attribute("data-card-state")
            if card_state != "ready":
                raise HexdataError(
                    "官网战绩卡生成失败或已过期，本次未发送图片；请稍后手动重试。"
                )
            image = card_region.get_by_role("img")
            alt = await image.get_attribute("alt") or ""
            expected = f"{game_id} 的 Hexdata 战绩卡"
            if unicodedata.normalize("NFKC", alt).casefold() != expected.casefold():
                raise HexdataError(
                    "战绩卡账号与本次查询不一致，已阻止发送旧卡。请核对 ID 后重试。"
                )
            await image.wait_for(state="visible", timeout=10000)
            await page.wait_for_function(
                """() => {
                  const img = document.querySelector('[data-card-state="ready"] img');
                  return img && img.complete && img.naturalWidth > 0;
                }""",
                timeout=10000,
            )
            # Export pixels from the displayed original-size image, not from an
            # authenticated API URL. No cookies or session storage are exported.
            encoded = await image.evaluate(
                """img => {
                  if (!img.complete || !img.naturalWidth || !img.naturalHeight
                      || img.naturalWidth > 8192 || img.naturalHeight > 8192) return null;
                  const canvas = document.createElement('canvas');
                  canvas.width = img.naturalWidth; canvas.height = img.naturalHeight;
                  canvas.getContext('2d').drawImage(img, 0, 0);
                  return canvas.toDataURL('image/png').split(',')[1];
                }"""
            )
            if not encoded or len(encoded) > 20_000_000:
                raise HexdataError(
                    "官网图片未加载完成或过大，本次未发送图片，请稍后再试。"
                )
            content = base64.b64decode(encoded, validate=True)
            if not content.startswith(b"\x89PNG\r\n\x1a\n"):
                raise HexdataError("官网未返回有效战绩卡图片，本次未发送。")
            self.card_dir.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256(game_id.casefold().encode()).hexdigest()[:24]
            path = self.card_dir / f"hexdata-{digest}.png"
            await asyncio.to_thread(path.write_bytes, content)
            return HexdataCard(game_id, path.resolve(), time.time())
        except BrowserTimeoutError:
            raise HexdataError(
                "官网页面加载、查询或战绩卡生成超时，本次未发送图片。请稍后重试；若持续失败，可用 /lol 查分 登录 在专用浏览器检查。"
            ) from None
        finally:
            try:
                await page.close()
            except Exception:
                logger.debug("Hexdata query tab was already closed")

    # ---------- 状态与关闭 ----------

    @property
    def card_dir(self) -> Path:
        """Directory that stores exported card images."""
        return self.data_dir / "hexdata-cards"

    def account_status(self) -> list[dict]:
        """Return credential-free account descriptors for status output."""
        return [
            {
                "account": account.label,
                "mailbox": "configured" if account.credentials else "missing",
                "profile": account.profile_dir.name,
            }
            for account in self._accounts
        ]

    async def close(self) -> None:
        """Cancel an active lookup and release every plugin-owned browser."""
        self._closed = True
        active = self._active_task
        if active is not None and active is not asyncio.current_task():
            active.cancel()
            await asyncio.gather(active, return_exceptions=True)
        for account in list(self._accounts):
            await self._release_browser(account)

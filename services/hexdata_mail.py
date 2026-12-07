"""Read login codes from explicitly provisioned, plugin-owned mailboxes.

支持两种部署：

* 单账号（默认）：一个 ``hexdata-mailbox.json``，行为与旧版完全一致；
* 账号池：``hexdata-mailbox-2.json``、``hexdata-mailbox-3.json`` … 各自独立，
  由 ``HexdataBrowser`` 按并发度轮流使用，用于并行查询而不是绕过站点额度。
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import re
import time
from datetime import datetime, timezone
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp

#: 只匹配插件自己创建的邮箱凭据文件；`-request` / `-attempt` 等状态文件不算账号。
MAILBOX_FILE_RE = re.compile(r"^hexdata-mailbox(?:-(\d+))?\.json$")


def mailbox_index(path: str | Path) -> int | None:
    """Return the account number encoded in a mailbox file name.

    Args:
        path: Candidate credentials file.

    Returns:
        1 for ``hexdata-mailbox.json``, N for ``hexdata-mailbox-N.json``,
        or None when the file is not an account credential.
    """
    match = MAILBOX_FILE_RE.match(Path(path).name)
    if not match:
        return None
    return int(match.group(1) or 1)


def discover_mailbox_files(directory: str | Path) -> list[Path]:
    """List account credentials in display order, newest account last.

    Args:
        directory: Directory that holds ``hexdata-mailbox*.json`` files.

    Returns:
        Existing credential files sorted by their account number.
    """
    base = Path(directory)
    if not base.is_dir():
        return []
    found: list[tuple[int, Path]] = []
    for item in base.glob("hexdata-mailbox*.json"):
        index = mailbox_index(item)
        if index is not None and item.is_file():
            found.append((index, item))
    found.sort(key=lambda item: item[0])
    return [path for _, path in found]


class MailboxError(Exception):
    """A credential-free error safe to show to the bot administrator."""


class HexdataMailbox:
    """Keep mailbox access separate from browser and group message content."""

    def __init__(self, credentials_file: Path):
        self.path = Path(credentials_file)
        try:
            self.credentials = json.loads(self.path.read_text(encoding="utf-8-sig"))
            self.base = str(self.credentials["api_base"]).rstrip("/")
            self.address = str(self.credentials["address"]).strip().casefold()
            self.jwt = str(self.credentials["address_jwt"]).strip()
            parsed = urlsplit(self.base)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or parsed.path not in ("", "/")
                or not self.jwt
                or not re.fullmatch(r"[^\s@]+@[^\s@]+", self.address)
            ):
                raise ValueError("Invalid mailbox settings")
            self.password = ""
            password_file = self.credentials.get("site_password_file")
            if password_file:
                self.password = (
                    Path(password_file).read_text(encoding="utf-8-sig").strip()
                )
                if not self.password or "\n" in self.password or "\r" in self.password:
                    raise ValueError("Invalid site password file")
        except (OSError, ValueError, KeyError, TypeError):
            raise MailboxError(
                "查分专用邮箱配置缺失或无效，请机器人管理员检查本机邮箱凭据文件。"
            ) from None

    async def _request(self, path: str) -> dict:
        """Call only the credential's HTTPS origin without following redirects.

        Args:
            path: A fixed, read-only mailbox API path.

        Returns:
            The API response object, without exposing it to logs.

        Raises:
            MailboxError: The mailbox cannot be accessed safely.
        """
        headers = {"Authorization": f"Bearer {self.jwt}", "x-lang": "zh"}
        if self.password:
            headers["x-custom-auth"] = self.password
        try:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=15)
            ) as client:
                async with client.get(
                    self.base + path, headers=headers, allow_redirects=False
                ) as response:
                    if response.status in (401, 403):
                        raise MailboxError(
                            "专用邮箱访问凭据失效，请机器人管理员更新本机配置；不会自动换邮箱注册。"
                        )
                    if response.status == 429:
                        raise MailboxError(
                            "邮箱服务正在限流，本次自动登录已停止，请稍后再试。"
                        )
                    if response.status != 200:
                        raise MailboxError("邮箱服务暂不可用，本次自动登录已停止。")
                    data = await response.json()
                    if not isinstance(data, dict):
                        raise MailboxError("邮箱服务响应格式异常，本次自动登录已停止。")
                    return data
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            raise MailboxError(
                "邮箱服务连接失败，本次自动登录已停止，请稍后再试。"
            ) from None

    async def validate(self) -> None:
        """Verify that the JWT still belongs to the one configured mailbox."""
        info = await self._request("/api/settings")
        if str(info.get("address", "")).strip().casefold() != self.address:
            raise MailboxError("邮箱令牌与专用邮箱地址不一致，已阻止自动登录。")

    async def messages(self) -> list[dict]:
        """Fetch at most 20 messages from this address, never the admin inbox."""
        data = await self._request("/api/parsed_mails?limit=20&offset=0")
        rows = data.get("results")
        if not isinstance(rows, list):
            raise MailboxError("邮箱服务未返回有效邮件列表，本次自动登录已停止。")
        return [row for row in rows[:20] if isinstance(row, dict)]

    def mark_attempt(self) -> None:
        """Persist a ten-minute send cooldown across plugin reloads.

        Raises:
            MailboxError: A recent attempt exists or state cannot be saved.
        """
        stem = self.path.stem
        state_name = (
            "hexdata-login-attempt.json"
            if stem == "hexdata-mailbox"
            else f"{stem}-attempt.json"
        )
        state_file = self.path.with_name(state_name)
        try:
            previous = 0.0
            if state_file.exists():
                previous = float(
                    json.loads(state_file.read_text(encoding="utf-8"))["attempt_at"]
                )
            now = time.time()
            if now - previous < 600:
                raise MailboxError(
                    "自动登录冷却中，请稍后再试，或由管理员使用 /lol 查分 登录 手动处理。"
                )
            temporary = state_file.with_suffix(".tmp")
            temporary.write_text(json.dumps({"attempt_at": now}), encoding="utf-8")
            temporary.replace(state_file)
        except (OSError, ValueError, KeyError, TypeError):
            raise MailboxError("无法安全保存自动登录冷却状态，本次已停止。") from None

    async def wait_for_code(
        self, since: float, seen_ids: set[str], timeout: float = 60
    ) -> str:
        """Select a fresh six-digit Hexdata code, ignoring unrelated messages.

        Args:
            since: UTC epoch time immediately before requesting the code.
            seen_ids: Message IDs observed before the request was submitted.
            timeout: Maximum mailbox polling duration in seconds.

        Returns:
            One code from a recent, correctly addressed Hexdata email.

        Raises:
            MailboxError: No suitable code arrives before the deadline.
        """
        deadline = time.monotonic() + timeout
        interval = 3.0
        while time.monotonic() < deadline:
            for row in await self.messages():
                mail_id = str(row.get("id", ""))
                if not mail_id or mail_id in seen_ids:
                    continue
                seen_ids.add(mail_id)
                recipient = parseaddr(str(row.get("to") or row.get("address") or ""))[
                    1
                ].casefold()
                sender = parseaddr(str(row.get("sender") or row.get("source") or ""))[
                    1
                ].casefold()
                sender_domain = sender.rpartition("@")[2]
                if recipient != self.address or not (
                    sender_domain == "hexdata.com.cn"
                    or sender_domain.endswith(".hexdata.com.cn")
                ):
                    continue
                try:
                    value = row.get("created_at")
                    if isinstance(value, (float, int)):
                        created_at = float(value)
                    else:
                        stamp = datetime.fromisoformat(
                            str(value).replace("Z", "+00:00")
                        )
                        created_at = (
                            stamp
                            if stamp.tzinfo
                            else stamp.replace(tzinfo=timezone.utc)
                        ).timestamp()
                except (ValueError, TypeError, OverflowError):
                    continue
                if not since - 30 <= created_at <= time.time() + 60:
                    continue
                # Compressed inbox rows may omit bodies until one mail is read.
                if not row.get("text") and not row.get("html"):
                    if not mail_id.isdigit():
                        continue
                    detail = await self._request("/api/parsed_mail/" + mail_id)
                    detail_recipient = parseaddr(
                        str(detail.get("to") or detail.get("address") or "")
                    )[1].casefold()
                    detail_sender = parseaddr(
                        str(detail.get("sender") or detail.get("source") or "")
                    )[1].casefold()
                    if detail_recipient != self.address or detail_sender != sender:
                        continue
                    row = detail
                content = str(
                    row.get("text")
                    or html.unescape(re.sub(r"<[^>]+>", " ", str(row.get("html", ""))))
                )
                content = str(row.get("subject", "")) + "\n" + content
                codes = set(
                    re.findall(
                        r"(?:验证码|verification code|login code|one-time code|code)[^0-9]{0,100}([0-9]{6})(?![0-9])",
                        content,
                        flags=re.IGNORECASE,
                    )
                )
                if len(codes) == 1:
                    return codes.pop()
            remaining = deadline - time.monotonic()
            if remaining > 0:
                await asyncio.sleep(min(interval, remaining))
                interval = min(10.0, interval * 1.5)
        raise MailboxError(
            "未及时收到有效的 Hexdata 登录验证码，本次已停止，不会重复发送或更换邮箱。"
        )


def _validate_plain_https_origin(api_base: str) -> str:
    """Reject anything that is not a bare HTTPS origin."""
    base = str(api_base or "").rstrip("/")
    parsed = urlsplit(base)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        raise MailboxError("邮箱服务地址必须是纯 HTTPS 域名，不能带路径或参数。")
    return base


async def read_service_settings(api_base: str, password: str = "") -> dict:
    """Read the safe subset of public mailbox-service settings.

    Args:
        api_base: Bare HTTPS origin of the self-hosted temporary-mail service.
        password: Optional service password sent as ``x-custom-auth``.

    Returns:
        Settings describing domains and whether address creation is allowed.

    Raises:
        MailboxError: The service is unreachable or refuses the request.
    """
    base = _validate_plain_https_origin(api_base)
    headers = {"x-lang": "zh"}
    if password:
        headers["x-custom-auth"] = password
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=20)
        ) as client:
            async with client.get(
                base + "/open_api/settings", headers=headers, allow_redirects=False
            ) as response:
                if response.status != 200:
                    raise MailboxError("邮箱服务未开放地址创建设置，无法自动开户。")
                data = await response.json()
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        raise MailboxError("邮箱服务连接失败，本次未创建任何邮箱。") from None
    if not isinstance(data, dict):
        raise MailboxError("邮箱服务响应格式异常，本次未创建任何邮箱。")
    return data


async def provision_mailbox(
    *,
    api_base: str,
    domain: str,
    name: str,
    credentials_path: Path,
    password: str = "",
    password_file: Path | None = None,
) -> Path:
    """Create one mailbox and persist its credentials atomically.

    只创建一次：请求前先用 ``x`` 模式占位目标文件，失败不会自动重试或改名，
    避免产生无法回收的孤儿邮箱。

    Args:
        api_base: Bare HTTPS origin of the self-hosted temporary-mail service.
        domain: Mail domain offered by that service.
        name: Local part of the new address.
        credentials_path: Destination ``hexdata-mailbox-N.json`` path.
        password: Optional service password (``x-custom-auth``).
        password_file: File that owns the service password, recorded for reuse.

    Returns:
        The path of the newly written credentials file.

    Raises:
        MailboxError: Preflight, creation, or persistence failed.
    """
    base = _validate_plain_https_origin(api_base)
    destination = Path(credentials_path)
    if destination.exists():
        raise MailboxError(f"凭据文件已存在，拒绝覆盖：{destination.name}")

    settings = await read_service_settings(base, password)
    if not settings.get("enableUserCreateEmail") or settings.get(
        "disableAnonymousUserCreateEmail"
    ):
        raise MailboxError("邮箱服务当前不允许自助创建地址，本次未创建。")
    if settings.get("cfTurnstileSiteKey") or settings.get(
        "enableGlobalTurnstileCheck"
    ):
        raise MailboxError("邮箱服务要求人机验证，本次未创建任何邮箱。")
    if domain not in (settings.get("domains") or []):
        raise MailboxError(f"邮箱服务不提供域名 {domain}。")

    headers = {"x-lang": "zh"}
    if password:
        headers["x-custom-auth"] = password
    descriptor = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        # 先占位，确保并发或重跑时不会写坏已有凭据。
        descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=25)
        ) as client:
            async with client.post(
                base + "/api/new_address",
                headers=headers,
                json={"name": name, "domain": domain, "enableRandomSubdomain": False},
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    raise MailboxError("邮箱服务创建地址失败，本次已停止。")
                data = await response.json()
        address = data.get("address") if isinstance(data, dict) else None
        jwt = data.get("jwt") if isinstance(data, dict) else None
        expected = f"{name}@{domain}"
        if (
            not isinstance(address, str)
            or not isinstance(jwt, str)
            or not jwt
            or address.casefold() != expected.casefold()
        ):
            raise MailboxError("邮箱服务返回的身份与请求不一致，需要人工检查。")
        credentials = {
            "api_base": base,
            "address": address,
            "address_jwt": jwt,
            "created_at": time.time(),
        }
        if password_file is not None:
            credentials["site_password_file"] = str(Path(password_file).resolve())
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = None
            json.dump(credentials, stream, ensure_ascii=False, indent=2)
    except MailboxError:
        if descriptor is not None:
            os.close(descriptor)
            descriptor = None
        try:
            destination.unlink()
        except OSError:
            pass
        raise
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
        if descriptor is not None:
            os.close(descriptor)
            descriptor = None
        try:
            destination.unlink()
        except OSError:
            pass
        raise MailboxError("邮箱服务连接或写盘失败，本次未创建任何邮箱。") from None
    return destination

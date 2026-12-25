"""Observe the local client and recover via the official launcher."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

logger = logging.getLogger("lol_presence.client")
LAUNCH_COOLDOWN_SECONDS = 1800
RECOVERY_WINDOW = 6 * 3600
LABELS = {
    "launch": "拉起游戏启动器",
    "restart": "重启失联客户端",
    "patch": "交由启动器检查更新",
    "update": "开始更新",
    "resume": "继续更新",
    "login": "使用启动器快捷登录",
    "start": "启动英雄联盟",
}


@dataclass
class MaintenanceState:
    """Public status. The action journal never includes account or process data."""

    checked_at: float = 0.0
    phase: str = "unknown"
    healthy: bool = False
    game_version: str = ""
    launcher_build: str = ""
    patch_version: str = ""
    patch_percent: float | None = None
    needs_update: bool = False
    reason: str = ""
    actions: list[str] = field(default_factory=list)
    next_attempt: float = 0.0
    last_online: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


class ClientMaintenance:
    """Serialize recovery and re-verify the outcome on the next observation."""

    def __init__(
        self,
        data_dir: Path,
        config: dict,
        ops,
        *,
        get_client=lambda: None,
        presence_healthy=lambda: False,
    ):
        self.state_file = Path(data_dir) / "client_state.json"
        self.config = config or {}
        self.ops = ops
        self.get_client = get_client
        self.presence_healthy = presence_healthy
        self.enabled = bool(self.config.get("enabled", False))
        self.auto_start = bool(self.config.get("auto_start", True))
        self.auto_restart = bool(self.config.get("auto_restart", True))
        self.auto_update = bool(self.config.get("auto_update", True))
        self.auto_login = bool(self.config.get("auto_login", True))
        self.check_interval = max(
            30, min(600, int(self.config.get("check_interval_seconds", 60) or 60))
        )
        self.restart_after_minutes = max(
            5, int(self.config.get("restart_after_minutes", 15) or 15)
        )
        self.update_timeout_minutes = max(
            10, int(self.config.get("update_timeout_minutes", 60) or 60)
        )
        self.restart_cooldown = max(
            600, int(self.config.get("restart_cooldown_minutes", 30) or 30) * 60
        )
        self.update_cooldown = max(
            900, int(self.config.get("update_cooldown_minutes", 60) or 60) * 60
        )
        self._lock = asyncio.Lock()
        self._closed = False
        self._unhealthy_since = 0.0
        self._last_progress = 0.0
        self._progress = None
        self._mismatch_since = 0.0
        self._last_busy = 0.0
        self._waiting_since = 0.0
        self._ready_since = 0.0
        self._state = MaintenanceState()
        previous = self.load_cached_state()
        self._last_version = str(
            previous.get("last_running_version") or previous.get("game_version") or ""
        )[:48]
        self._last_build = str(previous.get("launcher_build") or "")[:24]
        self._client_identity = None
        self._pending_version = ""
        self._last_window_check = 0.0
        self._last_window_result = "none"
        self._state.actions = (
            [s for s in (previous.get("actions") or []) if isinstance(s, str)][-20:]
            if isinstance(previous.get("actions"), list)
            else []
        )
        self._attempts: dict[str, list[float]] = {}
        now = time.time()
        history = previous.get("attempts")
        if isinstance(history, dict):
            for key, items in history.items():
                if key in LABELS and isinstance(items, list):
                    self._attempts[key] = [
                        t
                        for t in items
                        if isinstance(t, (float, int))
                        and 0 <= now - t < RECOVERY_WINDOW
                    ][-3:]
        for key in ("last_online", "last_busy"):
            value = previous.get(key, 0)
            if isinstance(value, (float, int)) and 0 < value <= now:
                if key == "last_online":
                    self._state.last_online = value
                else:
                    self._last_busy = value

    @property
    def state(self) -> MaintenanceState:
        return self._state

    def load_cached_state(self) -> dict:
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8-sig"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _persist(self) -> None:
        tmp = self.state_file.with_suffix(".json.tmp")
        try:
            data = self._state.to_dict()
            data.update(
                attempts=self._attempts,
                last_busy=self._last_busy,
                last_running_version=self._last_version,
            )
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.state_file)
        except OSError as exc:
            logger.warning(
                "[LOL] Cannot persist maintenance state: %s", type(exc).__name__
            )

    def _record(self, action: str) -> None:
        self._state.actions = (
            self._state.actions + [f"{time.strftime('%m-%d %H:%M')} {action}"]
        )[-20:]

    async def observe(self) -> dict:
        """Collect live status without ever triggering a launch or retry."""
        status = await asyncio.to_thread(self.ops.client_status)
        client = self.get_client()
        if client is not None:
            status = await self.ops.enrich_status(status, client)
        return status

    async def tick(self) -> MaintenanceState:
        """Run at most one launcher action per check, never from a status query."""
        async with self._lock:
            if self._closed or not self.enabled:
                return self._state
            try:
                status = await self.observe()
            except Exception as exc:
                self._state.phase = "error"
                self._state.healthy = False
                self._state.checked_at = time.time()
                self._state.reason = "暂时无法读取客户端，已暂停自动操作"
                self._persist()
                logger.warning("[LOL] Cannot inspect client: %s", type(exc).__name__)
                return self._state
            if self._closed:
                return self._state
            now = time.time()
            proc = status.get("process") or {}
            patch = status.get("patch") or {}
            lcu = status.get("lcu") or {}
            old = self._state
            self._state = MaintenanceState(
                checked_at=now,
                healthy=bool(
                    lcu.get("online")
                    or (not lcu.get("login") and self.presence_healthy())
                ),
                launcher_build=status.get("launcher_build") or self._last_build,
                game_version=str(status.get("game_version") or ""),
                patch_version=str(patch.get("version") or ""),
                patch_percent=patch.get("percent"),
                needs_update=bool(status.get("needs_update")),
                actions=old.actions,
                last_online=old.last_online,
            )
            try:
                await self._decide(status, proc, patch, lcu, now)
            except Exception as exc:
                self._state.phase = "error"
                self._state.reason = "巡检异常，已保留现场，下轮重新检查"
                logger.warning("[LOL] Maintenance failed: %s", type(exc).__name__)
            finally:
                self._persist()
            return self._state

    async def _decide(self, status, proc, patch, lcu, now):
        """Prioritize game safety and live downloads before any recovery action."""
        state = self._state
        phase = status.get("phase") or ""
        identity = tuple(proc.get("client_pids") or [])
        if identity != self._client_identity:
            self._unhealthy_since = 0
            self._mismatch_since = 0
            self._client_identity = identity
            self._last_window_result = "none"
            self._last_window_check = 0
        if state.healthy:
            self._unhealthy_since = 0
            self._waiting_since = 0
            state.last_online = now
            if (
                self._last_version
                and state.game_version
                and self._last_version != state.game_version
            ):
                self._record(f"客户端版本 {self._last_version} → {state.game_version}")
            if (
                self._last_build
                and state.launcher_build
                and self._last_build != state.launcher_build
            ):
                self._record(
                    f"WeGame 游戏包 {self._last_build} → {state.launcher_build}"
                )
            self._last_build = state.launcher_build or self._last_build
            self._last_version = state.game_version or self._last_version
        else:
            self._unhealthy_since = self._unhealthy_since or now
        if proc.get("unknown") or len(proc.get("client_pids", [])) > 1:
            state.phase = "unknown"
            state.reason = "无法确认进程状态，已暂停自动操作"
            return
        if proc.get("game") or phase not in {"None", ""}:
            self._last_busy = now
            self._mismatch_since = 0
            state.phase = "protected"
            state.reason = "组队、匹配或对局中，暂缓维护"
            return
        if proc.get("updater") or patch.get("is_updating") or patch.get("is_paused"):
            self._mismatch_since = 0
            await self._watch_download(patch, proc, now)
            return
        if proc.get("league_client") or proc.get("league_ux") or state.healthy:
            self._progress = None
            self._last_progress = 0
        if (
            state.healthy
            and phase == "None"
            and proc.get("wegame")
            and self.auto_update
            and patch.get("checking") is False
        ):
            # A disabled in-client patch service delegates this to the game launcher.
            if now - self._last_window_check >= max(
                300, self.check_interval
            ) or self._last_window_result in {"update", "resume", "downloading"}:
                self._last_window_result = await asyncio.to_thread(
                    self.ops.launcher_action, "inspect"
                )
                self._last_window_check = now
            if self._last_window_result == "downloading":
                state.phase = "updating"
                state.reason = "WeGame 正在下载，请等待安装完成"
                self._mismatch_since = 0
                return
            if self._last_window_result in {"update", "resume"}:
                state.needs_update = True
        target = (
            state.patch_version
            or status.get("installed_version")
            or self._last_window_result
        )
        if not state.needs_update or target != self._pending_version:
            self._mismatch_since = 0
            self._pending_version = target
        if state.healthy and not state.needs_update:
            state.phase = "lcu_online"
            state.reason = "观察号已登录，聊天连接正常"
            return
        if now - self._last_busy < 180:
            state.phase = "protected"
            state.reason = "刚离开对局，等待客户端稳定"
            return
        if state.needs_update:
            self._mismatch_since = self._mismatch_since or now
            state.phase = "update_required"
            state.reason = "检测到更新，等待下一轮复核"
            if not self.auto_update:
                state.reason = "需要更新，自动更新未开启"
                return
            if now - self._mismatch_since < min(60, self.check_interval):
                return
            if proc.get("league_client"):
                if phase != "None":
                    state.reason = "需要更新，暂时无法确认空闲状态"
                    return
                await self._attempt("patch", proc, now, self.update_cooldown)
                return
        if proc.get("league_client") or proc.get("league_ux"):
            state.phase = "connecting"
            state.reason = "客户端已启动，正在等待登录和聊天连接"
            if lcu.get("login") in {
                "IN_PROGRESS",
                "PENDING",
                "LOGGING_IN",
                "AUTHENTICATING",
            }:
                if now - self._unhealthy_since >= self.restart_after_minutes * 60:
                    state.phase = "manual"
                    state.reason = "登录长时间未完成，请检查启动器安全验证"
                return
            if lcu.get("login") in {
                "ERROR",
                "FAILED",
                "LOGGED_OUT",
                "DISCONNECTED",
                "SIGNED_OUT",
            }:
                state.phase = "disconnected"
                state.reason = "QQ 已登录时优先使用 WeGame 快捷登录"
                if not self.auto_login:
                    state.phase = "manual"
                    state.reason = "客户端登录失效，自动登录已关闭"
                    return
                if proc.get("wegame") or proc.get("launcher"):
                    visible = await asyncio.to_thread(
                        self.ops.launcher_action, "inspect"
                    )
                    if visible == "login":
                        await self._attempt("login", proc, now, 300)
                        return
                    if visible in {"manual", "ambiguous"}:
                        state.phase = "manual"
                        state.reason = (
                            "未发现可用的 QQ 快捷登录按钮，请检查 WeGame 登录状态"
                        )
                        return
                state.reason = "未发现 QQ 快捷登录按钮，等待启动器重新连接"
            if now - self._unhealthy_since >= self.restart_after_minutes * 60:
                state.phase = "stuck"
                state.reason = "观察号连接长时间不可用"
                if self.auto_restart and proc.get("league_client"):
                    if phase == "" and proc.get("league_ux"):
                        state.phase = "manual"
                        state.reason = "无法确认客户端是否空闲，暂缓重启"
                        return
                    await self._attempt("restart", proc, now, self.restart_cooldown)
            return
        if not self.auto_start and not state.needs_update and not self.auto_update:
            state.phase = "offline"
            state.reason = "客户端未运行，自动启动已关闭"
            return
        visible = "none"
        if proc.get("launcher") or proc.get("wegame"):
            visible = await asyncio.to_thread(self.ops.launcher_action, "inspect")
        if visible in {"manual", "ambiguous"}:
            state.phase = "manual"
            state.reason = "请在官方启动器完成验证或确认账号，完成后自动接管"
            return
        if visible == "downloading":
            await self._watch_download({"is_updating": True}, proc, now)
            return
        self._progress = None
        self._last_progress = 0
        if visible in {"update", "resume"}:
            state.phase = "update_required"
            state.reason = "启动器有待处理的更新"
            state.needs_update = True
            if self.auto_update:
                await self._attempt(
                    visible,
                    proc,
                    now,
                    self.update_cooldown if visible == "update" else 300,
                )
            return
        if visible in {"login", "start"}:
            state.phase = "waiting_login"
            state.reason = "等待启动器登录或启动游戏"
            if self.auto_start and (visible == "start" or self.auto_login):
                await self._attempt(visible, proc, now, 300)
            return
        if (
            visible == "unknown"
            and proc.get("wegame")
            and not proc.get("launcher")
            and self.auto_start
            and not self._attempts.get("launch")
        ):
            await self._attempt("launch", proc, now, LAUNCH_COOLDOWN_SECONDS)
            return
        if proc.get("launcher") or visible in {"unknown", "busy"}:
            self._waiting_since = self._waiting_since or now
            state.phase = "waiting_login"
            state.reason = "等待启动器完成更新或登录"
            if now - self._waiting_since >= max(180, self.check_interval * 2):
                state.phase = "manual"
                state.reason = "未识别到安全的操作按钮，请在 WeGame 确认登录或更新"
            return
        self._waiting_since = 0
        state.phase = "offline"
        state.reason = "客户端未运行"
        if self.auto_start or (state.needs_update and self.auto_update):
            await self._attempt("launch", proc, now, LAUNCH_COOLDOWN_SECONDS)

    async def _watch_download(self, patch, proc, now):
        """Track the time since the last change, not the total download duration."""
        state = self._state
        percent = state.patch_percent
        marker = (state.patch_version, percent)
        if marker != self._progress:
            self._last_progress = now
            self._progress = marker
        state.phase = "updating"
        state.reason = "启动器正在更新" + (
            f" {percent:g}%" if isinstance(percent, (float, int)) else ""
        )
        if (
            patch.get("is_paused")
            or now - self._last_progress >= self.update_timeout_minutes * 60
        ):
            state.phase = (
                "update_paused" if patch.get("is_paused") else "update_stalled"
            )
            state.reason = (
                "更新暂停，等待继续"
                if patch.get("is_paused")
                else "长时间未获取到新进度，请检查启动器"
            )
            if self.auto_update and not (
                proc.get("league_client") or proc.get("league_ux")
            ):
                if (
                    await asyncio.to_thread(self.ops.launcher_action, "inspect")
                    == "resume"
                ):
                    await self._attempt("resume", proc, now, 300)

    async def _attempt(self, action, proc, now, cooldown):
        """Reserve cooldown before acting and always re-observe after an attempt."""
        if self._closed:
            return
        state = self._state
        history = [
            t for t in self._attempts.get(action, []) if 0 <= now - t < RECOVERY_WINDOW
        ]
        if history and (len(history) >= 3 or now - history[-1] < cooldown):
            state.next_attempt = max(
                history[-1] + cooldown,
                history[0] + RECOVERY_WINDOW if len(history) >= 3 else 0,
            )
            if len(history) >= 3:
                state.phase = "manual"
                state.reason = "已达到恢复次数上限，请检查启动器或等待冷却"
            else:
                state.reason = f"{LABELS[action]}冷却中，等待状态变化"
            return
        self._attempts[action] = history + [now]
        self._persist()
        ok = False
        try:
            if action == "launch":
                ok = await asyncio.to_thread(self.ops.launch_client)
            elif action in {"restart", "patch"}:
                client = self.get_client()
                if client is not None:
                    try:
                        phase = await asyncio.wait_for(
                            client.get("/lol-gameflow/v1/gameflow-phase"), timeout=3
                        )
                    except Exception:
                        phase = None
                    if phase != "None" and (
                        phase or proc.get("league_ux") or action == "patch"
                    ):
                        self._attempts[action] = history
                        state.phase = "protected"
                        state.reason = "无法再次确认空闲状态，暂缓维护"
                        return
                elif proc.get("league_ux") or action == "patch":
                    self._attempts[action] = history
                    state.phase = "protected"
                    state.reason = "客户端在巡检期间发生变化，暂缓维护"
                    return
                if not self._closed:
                    ok = await asyncio.to_thread(
                        self.ops.restart_client, proc.get("client_pids", [])
                    )
            else:
                ok = (
                    await asyncio.to_thread(self.ops.launcher_action, action)
                    == "invoked"
                )
        except Exception as exc:
            logger.warning(
                "[LOL] Recovery action %s failed: %s", action, type(exc).__name__
            )
        state.phase = (
            {
                "restart": "restarting",
                "patch": "updating",
                "update": "updating",
                "resume": "updating",
                "launch": "starting",
                "login": "logging_in",
                "start": "starting",
            }[action]
            if ok
            else "action_failed"
        )
        state.reason = LABELS[action] + (
            "已请求，等待实际结果" if ok else "未执行成功，请检查启动器或进程权限"
        )
        state.next_attempt = now + cooldown
        if ok and action in {"restart", "patch"}:
            self._attempts["launch"] = [
                t for t in self._attempts.get("launch", []) if now - t < RECOVERY_WINDOW
            ][-2:] + [now]
            self._unhealthy_since = now
            state.healthy = False
        self._record(state.reason)
        logger.info("[LOL] Recovery action=%s requested=%s", action, ok)

    async def run_loop(self) -> None:
        if not self.enabled:
            return
        logger.info("[LOL] Maintenance started, interval=%ss", self.check_interval)
        await asyncio.sleep(15)
        while not self._closed:
            try:
                await self.tick()
            except Exception as exc:
                logger.warning("[LOL] Maintenance probe failed: %s", type(exc).__name__)
            await asyncio.sleep(self.check_interval)

    async def close(self) -> None:
        self._closed = True

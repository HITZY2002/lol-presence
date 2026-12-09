"""客户端保活与自动更新（观察号）。

国服客户端由 TCLS（WeGame / 英雄联盟启动器）负责下载与更新：游戏版本更新后，
旧客户端会一直卡在「需要更新 / 正在更新」，lockfile 为空、LCU 不可用，presence
也连不上。以前需要人工退出客户端 → 启动器更新 → 重新登录；本模块把这一步
自动化：

* **自动启动**：客户端与启动器都不在时拉起 TCLS 启动器；
* **自动重启**：核心进程在但 LCU 长时间不可用（卡死 / 更新卡住）时重启；
* **自动更新**：检测到版本不一致或 lcu patch 处于更新态时，关闭旧客户端，
  让启动器接管更新，更新完成后重新拉起客户端；
* **状态可查**：状态写入 ``client_state.json``，供 ``/lol状态`` 展示。

所有外部动作（进程探测 / 启动 / 杀进程）都通过可替换的 ``ops`` 注入，
方便单测；默认实现见 :mod:`services.lol_client_ops`。
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger("lol_presence.client")

STUCK_CHECK_SECONDS = 1800  # 同一状态持续多久后允许干预（防抖）
LAUNCH_COOLDOWN_SECONDS = 1800
RESTART_COOLDOWN_SECONDS = 1800
UPDATE_COOLDOWN_SECONDS = 3600


@dataclass
class MaintenanceState:
    """Persisted, credential-free view of the observe client."""

    checked_at: float = 0.0
    phase: str = "unknown"  # unknown/offline/lcu_online/updating/waiting_login/stuck
    healthy: bool = False
    game_version: str = ""
    patch_version: str = ""
    patch_percent: float | None = None
    needs_update: bool = False
    reason: str = ""
    actions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "checked_at": self.checked_at,
            "phase": self.phase,
            "healthy": self.healthy,
            "game_version": self.game_version,
            "patch_version": self.patch_version,
            "patch_percent": self.patch_percent,
            "needs_update": self.needs_update,
            "reason": self.reason,
            "actions": self.actions[-20:],
        }


class ClientMaintenance:
    """Automate observe-client start / restart / update cycles."""

    def __init__(
        self,
        data_dir: Path,
        config: dict,
        ops,
        *,
        presence_healthy=lambda: False,
    ):
        self.data_dir = Path(data_dir)
        self.state_file = self.data_dir / "client_state.json"
        self.config = config or {}
        self.ops = ops
        # 注入式探针：presence provider 连上即视为客户端在线（国服 lockfile 常为空）。
        self.presence_healthy = presence_healthy
        self.enabled = bool(self.config.get("enabled", False))
        self.auto_start = bool(self.config.get("auto_start", True))
        self.auto_restart = bool(self.config.get("auto_restart", True))
        self.auto_update = bool(self.config.get("auto_update", True))
        self.check_interval = max(30, int(self.config.get("check_interval_seconds", 60) or 60))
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
        self._state = MaintenanceState()
        self._last_version = ""
        self._unhealthy_since = 0.0
        self._last_launch = 0.0
        self._last_restart = 0.0
        self._last_update = 0.0
        self._updating_since = 0.0
        self._waiting_since = 0.0
        self._closed = False

    # ---------- 状态 ----------

    @property
    def state(self) -> MaintenanceState:
        return self._state

    def load_cached_state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _persist(self) -> None:
        try:
            self.state_file.write_text(
                json.dumps(self._state.to_dict(), ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass

    def _record(self, action: str) -> None:
        self._state.actions.append(f"{time.strftime('%m-%d %H:%M')} {action}")
        logger.info("[LOL] 客户端维护：%s", action)

    # ---------- 单轮检查 ----------

    async def tick(self) -> MaintenanceState:
        """Run one maintenance cycle and return the resulting state."""
        status = await asyncio.to_thread(self.ops.client_status)
        state = self._state
        state.checked_at = time.time()
        process = status.get("process") or {}
        patch = status.get("patch") or {}
        lockfile_ok = bool((status.get("lockfile") or {}).get("valid"))
        lcu_online = bool((status.get("lcu") or {}).get("online"))
        presence_ok = bool(self.presence_healthy()) if not self._closed else False
        healthy = lcu_online or presence_ok
        state.healthy = healthy
        state.game_version = str(status.get("game_version") or "")
        state.patch_version = str(patch.get("version") or "") or str(
            status.get("game_version") or ""
        )
        state.patch_percent = patch.get("percent")
        state.needs_update = bool(status.get("needs_update"))
        launcher = bool(process.get("launcher"))
        now = time.time()

        if healthy and not state.needs_update:
            state.phase = "lcu_online"
            state.reason = "客户端在线"
            self._waiting_since = 0.0
            if state.game_version and state.game_version != self._last_version:
                if self._last_version:
                    self._record(f"客户端版本更新：{self._last_version} → {state.game_version}")
                self._last_version = state.game_version
            self._unhealthy_since = 0.0
            self._updating_since = 0.0
            self._persist()
            return state

        if not healthy:
            if not self._unhealthy_since:
                self._unhealthy_since = now

        if patch.get("is_updating"):
            state.phase = "updating"
            state.reason = f"客户端更新中 {patch.get('percent') or '?'}%"
            if not self._updating_since:
                self._updating_since = now
            # 更新卡太久/暂停：重启启动器让它继续
            stalled = bool(patch.get("is_paused")) or (
                self._updating_since
                and now - self._updating_since > self.update_timeout_minutes * 60
            )
            if (
                stalled
                and self.auto_update
                and now - self._last_update > self.update_cooldown
            ):
                self._last_update = now
                await self._run_update(restart_launcher=True)
                self._record("更新疑似卡住，已重启启动器")
                state.phase = "updating"
                state.reason = "更新疑似卡住，已重启启动器"
            self._persist()
            return state

        if state.needs_update and self.auto_update:
            state.phase = "updating"
            state.reason = "检测到版本不一致，开始自动更新"
            if now - self._last_update > self.update_cooldown:
                self._last_update = now
                await self._run_update(restart_launcher=False)
                self._record("关闭旧客户端并交给启动器更新")
                self._updating_since = now
            self._persist()
            return state

        stuck = (
            self._unhealthy_since
            and now - self._unhealthy_since > self.restart_after_minutes * 60
        )
        if stuck and process.get("league_client") and not lockfile_ok:
            state.phase = "stuck"
            state.reason = "客户端进程在但 LCU 长时间不可用"
            if self.auto_restart and now - self._last_restart > self.restart_cooldown:
                self._last_restart = now
                self._last_launch = now
                await asyncio.to_thread(self.ops.restart_client)
                self._record("检测到卡死，已重启客户端（会触发启动器更新）")
                state.phase = "restarting"
            elif self.auto_update and now - self._last_update > self.update_cooldown:
                self._last_update = now
                await self._run_update(restart_launcher=True)
                state.phase = "updating"
                state.reason = "卡死且重启冷却中，改走启动器更新"
            self._persist()
            return state

        if launcher:
            state.phase = "waiting_login"
            state.reason = "启动器已打开，等待登录/更新（不重复拉起）"
            if not self._waiting_since:
                self._waiting_since = now
            elif now - self._waiting_since > self.update_timeout_minutes * 60:
                # 启动器开了很久但客户端始终没起来：重试一次拉起（不杀 WeGame）。
                self._last_launch = now
                launched = await asyncio.to_thread(self.ops.launch_client)
                self._record(
                    "启动器长时间未拉起客户端，已重试拉起"
                    if launched
                    else "启动器长时间未拉起客户端，重试拉起失败"
                )
                self._waiting_since = 0.0
                state.phase = "starting"
            self._persist()
            return state

        if not process.get("league_client"):
            state.phase = "offline"
            state.reason = "客户端未运行"
            if self.auto_start and now - self._last_launch > LAUNCH_COOLDOWN_SECONDS:
                self._last_launch = now
                launched = await asyncio.to_thread(self.ops.launch_client)
                self._record("客户端未运行，已尝试拉起启动器" if launched else "拉起启动器失败")
                state.phase = "starting"
        else:
            state.phase = "unknown"
            state.reason = status.get("reason") or "客户端状态未知"
        self._persist()
        return state

    async def _run_update(self, *, restart_launcher: bool) -> None:
        """Close stale client processes and hand over to the launcher/updater."""
        try:
            await asyncio.to_thread(self.ops.kill_client)
            if restart_launcher:
                await asyncio.to_thread(self.ops.kill_launcher)
            await asyncio.to_thread(self.ops.ensure_riot_client)
            await asyncio.to_thread(self.ops.launch_client)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[LOL] 自动更新动作失败：%s", exc)

    async def run_loop(self) -> None:
        """Background loop that keeps the observe client alive."""
        if not self.enabled:
            return
        logger.info(
            "[LOL] 客户端维护已启用（auto_start=%s auto_restart=%s auto_update=%s）",
            self.auto_start,
            self.auto_restart,
            self.auto_update,
        )
        await asyncio.sleep(15)
        while not self._closed:
            try:
                await self.tick()
            except Exception as exc:  # noqa: BLE001
                logger.debug("[LOL] 客户端巡检异常：%s", exc)
            await asyncio.sleep(self.check_interval)

    async def close(self) -> None:
        self._closed = True

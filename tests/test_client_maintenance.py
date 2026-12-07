"""Client maintenance state machine tests; no real processes or browsers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from astrbot_plugin_lol_presence.services.client_maintenance import ClientMaintenance


class FakeOps:
    """Record actions and return a canned client status."""

    def __init__(self, status: dict):
        self.status = status
        self.calls: list[str] = []

    def client_status(self) -> dict:
        return self.status

    def launch_client(self) -> bool:
        self.calls.append("launch")
        return True

    def restart_client(self) -> bool:
        self.calls.append("restart")
        return True

    def kill_client(self) -> None:
        self.calls.append("kill_client")

    def kill_launcher(self) -> None:
        self.calls.append("kill_launcher")

    def ensure_riot_client(self) -> bool:
        self.calls.append("ensure_riot")
        return True


def status(**overrides) -> dict:
    base = {
        "process": {
            "league_client": False,
            "league_ux": False,
            "riot_client": False,
            "launcher": False,
        },
        "lockfile": {"valid": False},
        "lcu": {"online": False},
        "phase": "",
        "game_version": "",
        "patch": {},
        "needs_update": False,
        "healthy": False,
        "reason": "",
    }
    base.update(overrides)
    return base


def make_service(tmp_path: Path, ops: FakeOps, **config) -> ClientMaintenance:
    base = {
        "enabled": True,
        "auto_start": True,
        "auto_restart": True,
        "auto_update": True,
        "restart_after_minutes": 15,
        "update_timeout_minutes": 60,
    }
    base.update(config)
    return ClientMaintenance(tmp_path, base, ops)


@pytest.mark.asyncio
async def test_healthy_client_is_left_alone(tmp_path: Path) -> None:
    ops = FakeOps(status(healthy=True, lcu={"online": True, "name": "x"}, game_version="16.23"))
    service = make_service(tmp_path, ops)
    state = await service.tick()
    assert state.phase == "lcu_online"
    assert state.healthy
    assert ops.calls == []


@pytest.mark.asyncio
async def test_presence_online_counts_as_healthy(tmp_path: Path) -> None:
    ops = FakeOps(status())
    service = make_service(tmp_path, ops)
    service.presence_healthy = lambda: True
    state = await service.tick()
    assert state.phase == "lcu_online"
    assert ops.calls == []


@pytest.mark.asyncio
async def test_offline_client_is_started(tmp_path: Path) -> None:
    ops = FakeOps(status())
    service = make_service(tmp_path, ops)
    state = await service.tick()
    assert state.phase == "starting"
    assert ops.calls == ["launch"]
    saved = json.loads((tmp_path / "client_state.json").read_text(encoding="utf-8"))
    assert saved["phase"] == "starting"


@pytest.mark.asyncio
async def test_launcher_open_is_not_duplicated(tmp_path: Path) -> None:
    ops = FakeOps(
        status(process={"league_client": False, "launcher": True, "league_ux": False, "riot_client": False})
    )
    service = make_service(tmp_path, ops)
    state = await service.tick()
    assert state.phase == "waiting_login"
    assert ops.calls == []


@pytest.mark.asyncio
async def test_stuck_core_process_is_restarted(tmp_path: Path) -> None:
    ops = FakeOps(
        status(process={"league_client": True, "league_ux": False, "launcher": False, "riot_client": False})
    )
    service = make_service(tmp_path, ops)
    service._unhealthy_since = service.state.checked_at or 1.0
    service._unhealthy_since = 1.0  # 早就开始不可用
    state = await service.tick()
    assert state.phase == "restarting"
    assert ops.calls == ["restart"]


@pytest.mark.asyncio
async def test_version_mismatch_triggers_update_cycle(tmp_path: Path) -> None:
    ops = FakeOps(
        status(
            healthy=True,
            lcu={"online": True},
            game_version="16.22",
            patch={"version": "16.23", "is_updating": False},
            needs_update=True,
        )
    )
    service = make_service(tmp_path, ops)
    state = await service.tick()
    assert state.phase == "updating"
    assert "kill_client" in ops.calls
    assert "launch" in ops.calls


@pytest.mark.asyncio
async def test_paused_update_restarts_launcher(tmp_path: Path) -> None:
    ops = FakeOps(
        status(patch={"is_updating": True, "is_paused": True, "percent": 12.5})
    )
    service = make_service(tmp_path, ops)
    state = await service.tick()
    assert state.phase == "updating"
    assert "kill_client" in ops.calls and "kill_launcher" in ops.calls
    assert any("更新" in action for action in service.state.actions)


@pytest.mark.asyncio
async def test_auto_actions_respect_cooldown(tmp_path: Path) -> None:
    ops = FakeOps(status())
    service = make_service(tmp_path, ops)
    await service.tick()
    await service.tick()
    # 第二次巡检在 30 分钟冷却内，不应重复拉起
    assert ops.calls == ["launch"]


@pytest.mark.asyncio
async def test_disabled_service_does_not_tick_loop(tmp_path: Path) -> None:
    ops = FakeOps(status())
    service = make_service(tmp_path, ops, enabled=False)
    await service.run_loop()  # 直接返回
    assert ops.calls == []

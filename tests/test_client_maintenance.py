"""Client maintenance state machine tests; no real processes or browsers."""

from __future__ import annotations

import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from astrbot_plugin_lol_presence.services import lol_client_ops as ops_module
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

    async def enrich_status(self, status, client):
        return status

    def launch_client(self) -> bool:
        self.calls.append("launch")
        return True

    def restart_client(self, expected_pids: list[int]) -> bool:
        assert len(expected_pids) == 1
        self.calls.append("restart")
        return True

    def launcher_action(self, action: str = "inspect") -> str:
        if action == "inspect":
            return self.status.get("visible", "none")
        self.calls.append(action)
        return "invoked"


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
    ops = FakeOps(
        status(healthy=True, lcu={"online": True, "name": "x"}, game_version="16.23")
    )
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
        status(
            process={
                "league_client": False,
                "launcher": True,
                "league_ux": False,
                "riot_client": False,
            }
        )
    )
    service = make_service(tmp_path, ops)
    state = await service.tick()
    assert state.phase == "waiting_login"
    assert ops.calls == []


@pytest.mark.asyncio
async def test_stuck_core_process_is_restarted(tmp_path: Path) -> None:
    ops = FakeOps(
        status(
            process={
                "league_client": True,
                "client_pids": [41],
                "league_ux": False,
                "launcher": False,
                "riot_client": False,
            }
        )
    )
    service = make_service(tmp_path, ops)
    assert (await service.tick()).phase == "connecting"
    service._unhealthy_since -= 16 * 60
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
            phase="None",
            process={"league_client": True, "client_pids": [41]},
            patch={"version": "16.23", "is_updating": False},
            needs_update=True,
        )
    )
    service = make_service(tmp_path, ops)
    service.get_client = lambda: SimpleNamespace(get=AsyncMock(return_value="None"))
    assert (await service.tick()).phase == "update_required"
    assert not ops.calls
    service._mismatch_since -= 61
    assert (await service.tick()).phase == "updating"
    assert ops.calls == ["restart"]


@pytest.mark.asyncio
async def test_paused_update_uses_visible_resume(tmp_path: Path) -> None:
    ops = FakeOps(
        status(
            visible="resume",
            patch={"is_updating": True, "is_paused": True, "percent": 12.5},
        )
    )
    service = make_service(tmp_path, ops)
    state = await service.tick()
    assert state.phase == "updating"
    assert ops.calls == ["resume"]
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


@pytest.mark.asyncio
async def test_launch_login_update_start_and_reconnect(tmp_path):
    import asyncio

    ops = FakeOps(status())
    service = make_service(tmp_path, ops)
    await asyncio.gather(service.tick(), service.tick())
    assert ops.calls == ["launch"]
    assert not (await service.observe())["healthy"]
    assert ops.calls == ["launch"]
    for visible, expected in (
        ("login", "logging_in"),
        ("update", "updating"),
        ("downloading", "updating"),
        ("resume", "updating"),
        ("start", "starting"),
    ):
        ops.status = status(visible=visible, process={"wegame": True})
        result = await service.tick()
        assert result.phase == expected
        assert not result.healthy
    assert ops.calls == ["launch", "login", "update", "resume", "start"]
    ops.status = status(
        process={"league_client": True, "client_pids": [55]},
        lcu={"online": True},
        phase="None",
        game_version="16.25",
    )
    assert (await service.tick()).phase == "lcu_online"
    assert service.state.last_online
    assert len(ops.calls) == 5


@pytest.mark.asyncio
async def test_logged_out_client_prefers_qq_quick_login(tmp_path):
    ops = FakeOps(
        status(
            process={
                "league_client": True,
                "league_ux": False,
                "wegame": True,
                "client_pids": [55],
            },
            lcu={"login": "FAILED", "online": False},
            visible="login",
        )
    )
    service = make_service(tmp_path, ops)
    result = await service.tick()
    assert result.phase == "logging_in"
    assert ops.calls == ["login"]


@pytest.mark.asyncio
@pytest.mark.parametrize("visible", ["manual", "ambiguous"])
async def test_require_human(tmp_path, visible):
    ops = FakeOps(status(visible=visible, process={"launcher": True}))
    service = make_service(tmp_path, ops)
    assert (await service.tick()).phase == "manual"
    assert ops.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "visible,switch",
    [
        ("login", "auto_login"),
        ("start", "auto_start"),
        ("update", "auto_update"),
        ("resume", "auto_update"),
    ],
)
async def test_honor_disabled_actions(tmp_path, visible, switch):
    ops = FakeOps(status(visible=visible, process={"wegame": True}))
    service = make_service(tmp_path, ops, **{switch: False})
    await service.tick()
    assert ops.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "proc,phase",
    [
        ({"game": True}, "None"),
        ({}, "Lobby"),
        ({}, "Matchmaking"),
        ({}, "ChampSelect"),
        ({}, "InProgress"),
        ({"client_pids": [3, 4]}, "None"),
        ({"unknown": True}, "None"),
    ],
)
async def test_do_not_interrupt_other_activity(tmp_path, proc, phase):
    ops = FakeOps(status(phase=phase, process=proc, needs_update=True))
    service = make_service(tmp_path, ops)
    await service.tick()
    service._mismatch_since -= 300
    await service.tick()
    assert not ops.calls


@pytest.mark.asyncio
@pytest.mark.parametrize("next_phase", ["ChampSelect", None, {}, "InProgress"])
async def test_update_requires_second_confirmation(tmp_path, next_phase):
    ops = FakeOps(
        status(
            phase="None",
            process={"client_pids": [10], "league_client": True},
            needs_update=True,
        )
    )
    service = make_service(tmp_path, ops)
    service.get_client = lambda: SimpleNamespace(get=AsyncMock(return_value=next_phase))
    await service.tick()
    service._mismatch_since -= 70
    assert (await service.tick()).phase == "protected"
    assert not ops.calls and not service._attempts.get("patch")


@pytest.mark.asyncio
async def test_stable_probe_and_absent_launcher(tmp_path):
    ops = FakeOps(status())

    def fail():
        return False

    ops.launch_client = fail
    service = make_service(tmp_path, ops)
    assert (await service.tick()).phase == "action_failed"
    assert "未执行成功" in service.state.reason
    restored = make_service(tmp_path, ops)
    assert (await restored.tick()).next_attempt > time.time()
    assert len(restored.state.actions) == 1


@pytest.mark.asyncio
async def test_update_progress_resets_timer(tmp_path):
    ops = FakeOps(status(patch={"is_updating": True, "percent": 8}))
    service = make_service(tmp_path, ops)
    await service.tick()
    for p in (10, 23.5, 45, 99):
        service._last_progress -= 4000
        ops.status["patch"]["percent"] = p
        assert (await service.tick()).phase == "updating"
    service._last_progress -= 4000
    assert (await service.tick()).phase == "update_stalled"
    assert not ops.calls


@pytest.mark.asyncio
async def test_cooldown_survives_reload_and_caps_retries(tmp_path):
    ops = FakeOps(status(process={"wegame": True}, visible="login"))
    service = make_service(tmp_path, ops)
    for _ in range(3):
        await service.tick()
        service._attempts["login"][-1] -= 301
    assert len(ops.calls) == 3
    service = make_service(tmp_path, ops)
    assert (await service.tick()).phase == "manual"
    assert service.state.next_attempt > time.time()
    assert len(ops.calls) == 3


@pytest.mark.asyncio
async def test_process_change_does_not_inherit_stuck_status(tmp_path):
    ops = FakeOps(status(process={"league_client": True, "client_pids": [21]}))
    service = make_service(tmp_path, ops)
    await service.tick()
    service._unhealthy_since -= 3600
    ops.status["process"]["client_pids"] = [22]
    assert (await service.tick()).phase == "connecting"
    assert not ops.calls


@pytest.mark.asyncio
async def test_update_detected_without_lcu_patcher(tmp_path):
    ops = FakeOps(
        status(
            phase="None",
            process={"wegame": True, "league_client": True, "client_pids": [42]},
            lcu={"online": True},
            patch={"checking": False},
            visible="update",
        )
    )
    service = make_service(tmp_path, ops)
    service.get_client = lambda: SimpleNamespace(get=AsyncMock(return_value="None"))
    assert (await service.tick()).phase == "update_required"
    service._mismatch_since -= 61
    assert (await service.tick()).phase == "updating"
    assert ops.calls == ["restart"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "login,me,healthy",
    [
        ("SUCCEEDED", {"id": "p1"}, True),
        ("FAILED", {"id": "p1"}, False),
        ("SUCCEEDED", {}, False),
        ("SUCCEEDED", {"httpStatus": 404, "id": "error"}, False),
        ("SUCCEEDED", {"summonerId": 1, "availability": "disconnected"}, False),
    ],
)
async def test_real_probe_semantics(login, me, healthy):
    payload = {
        "/lol-chat/v1/me": me,
        "/lol-login/v1/session": {"state": login},
        "/lol-patch/v1/game-version": "16.24.8458005+branch",
        "/lol-gameflow/v1/gameflow-phase": "None",
        "/lol-patch/v1/products/league_of_legends/state": {
            "percentComplete": "NaN",
            "isUpdateRequired": "false",
        },
    }
    result = await ops_module.enrich_status(
        {"installed_version": "16.24.845.8005"},
        SimpleNamespace(get=AsyncMock(side_effect=payload.get)),
    )
    assert result["healthy"] == healthy
    assert not result["needs_update"] and result["patch"]["percent"] is None
    assert ops_module._newer("16.24.846.0001", "16.24.8458005")
    assert not ops_module._newer("16.24.845.0001", "16.24.8450001")
    assert not ops_module._newer("16.24.845.8005", "16.24")

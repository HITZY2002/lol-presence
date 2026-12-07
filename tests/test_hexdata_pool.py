"""Account-pool behaviour for Hexdata lookups; no browser or network calls."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from astrbot_plugin_lol_presence.services.hexdata_browser import (
    HexdataBrowser,
    HexdataCard,
    HexdataError,
    _QuotaExhausted,
)
from astrbot_plugin_lol_presence.services.hexdata_mail import (
    discover_mailbox_files,
    mailbox_index,
)


def write_mailbox(directory: Path, index: int, password_file: Path | None = None) -> Path:
    """Create a syntactically valid mailbox credential for tests."""
    name = "hexdata-mailbox.json" if index == 1 else f"hexdata-mailbox-{index}.json"
    path = directory / name
    data = {
        "api_base": "https://mail.example.test",
        "address": f"account{index}@example.test",
        "address_jwt": f"jwt-{index}",
        "created_at": 1700000000,
    }
    if password_file is not None:
        data["site_password_file"] = str(password_file)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture()
def three_accounts(tmp_path: Path) -> Path:
    """Three isolated mailbox files plus state files that must be ignored."""
    write_mailbox(tmp_path, 1)
    write_mailbox(tmp_path, 2)
    write_mailbox(tmp_path, 3)
    (tmp_path / "hexdata-mailbox-request.json").write_text("{}", encoding="utf-8")
    (tmp_path / "hexdata-login-attempt.json").write_text("{}", encoding="utf-8")
    return tmp_path


def make_browser(tmp_path: Path, *, single: bool = False, **config) -> HexdataBrowser:
    """Build a browser with explicit single-account or pooled discovery."""
    base = {
        "enabled": True,
        "headless": True,
        "auto_login": False,
        "mail_credentials_file": str(tmp_path / "hexdata-mailbox.json") if single else "",
    }
    base.update(config)
    return HexdataBrowser(tmp_path, base)


def test_mailbox_filename_parsing(tmp_path: Path) -> None:
    assert mailbox_index(tmp_path / "hexdata-mailbox.json") == 1
    assert mailbox_index(tmp_path / "hexdata-mailbox-4.json") == 4
    assert mailbox_index(tmp_path / "hexdata-mailbox-request.json") is None
    assert mailbox_index(tmp_path / "hexdata-mailbox-attempt.json") is None
    assert mailbox_index(tmp_path / "something-else.json") is None


def test_discovery_sorts_by_account_number(three_accounts: Path) -> None:
    files = discover_mailbox_files(three_accounts)
    assert [path.name for path in files] == [
        "hexdata-mailbox.json",
        "hexdata-mailbox-2.json",
        "hexdata-mailbox-3.json",
    ]


def test_pool_discovery_assigns_isolated_profiles(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=3)
    assert service.account_count == 3
    assert service.effective_concurrency == 3
    profiles = {account.profile_dir.name for account in service._accounts}
    assert profiles == {"hexdata-browser", "hexdata-browser-2", "hexdata-browser-3"}


def test_explicit_single_mailbox_stays_single(three_accounts: Path) -> None:
    # 显式配置了某个凭据文件时，即使目录里有更多账号，也按单账号模式运行。
    service = make_browser(three_accounts, single=True, concurrency=4)
    assert service.account_count == 1
    assert not service._multiplexed
    assert service.effective_concurrency == 1


def test_concurrency_is_clamped(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=99)
    assert service.effective_concurrency == 3
    service = make_browser(three_accounts, concurrency=0)
    assert service.effective_concurrency == 1


@pytest.mark.asyncio
async def test_pool_runs_two_queries_in_parallel(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=2)
    service._start_browser = AsyncMock()  # type: ignore[assignment]
    entered = asyncio.Event()
    release = asyncio.Event()

    async def fake_generate(game_id: str) -> HexdataCard:
        entered.set()
        await release.wait()
        path = three_accounts / "card.png"
        path.write_bytes(b"fixture")
        return HexdataCard(game_id, path, time.time())

    service._generate_card = fake_generate  # type: ignore[assignment]

    first = asyncio.create_task(service.get_card("张三#11111"))
    second = asyncio.create_task(service.get_card("李四#22222"))
    await entered.wait()
    await asyncio.sleep(0.05)
    # 单账号路径此时会抛"正在生成其他战绩卡"，账号池必须允许并行。
    release.set()
    cards = await asyncio.gather(first, second)
    assert {card.game_id for card in cards} == {"张三#11111", "李四#22222"}


@pytest.mark.asyncio
async def test_pool_serializes_when_concurrency_is_one(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=1)
    service._start_browser = AsyncMock()  # type: ignore[assignment]
    entered = asyncio.Event()
    release = asyncio.Event()

    async def fake_generate(game_id: str) -> HexdataCard:
        entered.set()
        await release.wait()
        path = three_accounts / f"{game_id}.png"
        path.write_bytes(b"fixture")
        return HexdataCard(game_id, path, time.time())

    service._generate_card = fake_generate  # type: ignore[assignment]
    first = asyncio.create_task(service.get_card("张三#11111"))
    await entered.wait()
    second = asyncio.create_task(service.get_card("李四#22222"))
    await asyncio.sleep(0.05)
    assert not second.done()
    release.set()
    await asyncio.gather(first, second)


@pytest.mark.asyncio
async def test_pooled_cache_is_shared(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=2)
    service._start_browser = AsyncMock()  # type: ignore[assignment]
    path = three_accounts / "card.png"
    path.write_bytes(b"fixture")
    calls: list[str] = []

    async def fake_generate(game_id: str) -> HexdataCard:
        calls.append(game_id)
        return HexdataCard(game_id, path, time.time())

    service._generate_card = fake_generate  # type: ignore[assignment]
    first = await service.get_card("张三#11111")
    second = await service.get_card("张三#11111")
    assert not first.cached
    assert second.cached
    assert calls == ["张三#11111"]


def test_account_status_never_leaks_credentials(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=2)
    status = service.account_status()
    assert [row["account"] for row in status] == ["1", "2", "3"]
    text = json.dumps(status, ensure_ascii=False)
    assert "jwt" not in text and "example.test" not in text


@pytest.mark.asyncio
async def test_pooled_failure_releases_account_for_next_query(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=2)
    service._start_browser = AsyncMock()  # type: ignore[assignment]
    context = SimpleNamespace(close=AsyncMock())
    runtime = SimpleNamespace(stop=AsyncMock())
    for account in service._accounts:
        account.context = context
        account.runtime = runtime

    async def fail(_game_id: str) -> HexdataCard:
        raise RuntimeError("closed")

    service._generate_card = fail  # type: ignore[assignment]
    with pytest.raises(HexdataError):
        await service.get_card("张三#11111")

    async def ok(game_id: str) -> HexdataCard:
        path = three_accounts / "ok.png"
        path.write_bytes(b"fixture")
        return HexdataCard(game_id, path, time.time())

    service._generate_card = ok  # type: ignore[assignment]
    card = await service.get_card("李四#22222")
    assert card.game_id == "李四#22222"


@pytest.mark.asyncio
async def test_quota_exhaustion_rotates_to_next_account(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=1)
    service._start_browser = AsyncMock()  # type: ignore[assignment]
    calls: list[str] = []

    async def fake_generate(game_id: str) -> HexdataCard:
        account = service._page_account()
        calls.append(account.label)
        if account.label == "1":
            raise _QuotaExhausted("quota")
        path = three_accounts / "card.png"
        path.write_bytes(b"fixture")
        return HexdataCard(game_id, path, time.time())

    service._generate_card = fake_generate  # type: ignore[assignment]
    card = await service.get_card("张三#11111")
    assert calls == ["1", "2"]
    assert card.game_id == "张三#11111"


@pytest.mark.asyncio
async def test_all_accounts_blocked_reports_reset_time(three_accounts: Path) -> None:
    service = make_browser(three_accounts, concurrency=2)
    service._start_browser = AsyncMock()  # type: ignore[assignment]
    for account in service._accounts:
        account.blocked_until = time.time() + 3600
    with pytest.raises(HexdataError, match="次数都已用完"):
        await service.get_card("张三#11111")


@pytest.mark.asyncio
async def test_single_mode_quota_exhaustion_is_user_facing(three_accounts: Path) -> None:
    service = make_browser(three_accounts, single=True)
    service._start_browser = AsyncMock()  # type: ignore[assignment]
    service._generate_card = AsyncMock(side_effect=_QuotaExhausted("今日额度用尽"))  # type: ignore[assignment]
    with pytest.raises(HexdataError, match="额度用尽"):
        await service.get_card("张三#11111")


@pytest.mark.asyncio
async def test_startup_failure_falls_back_to_recovery_profile(three_accounts: Path) -> None:
    service = make_browser(three_accounts, single=True)
    service._launch_context = AsyncMock(side_effect=[RuntimeError("locked"), None])  # type: ignore[assignment]
    await service._start_browser()
    assert service._accounts[0].profile_dir.name.endswith("-recovery")
    assert service._launch_context.await_count == 2


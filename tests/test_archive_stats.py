"""archive 模块（移植自 astrbot_plugin_lol_archive）的纯函数与缓存回退测试。

覆盖：percentile / assign_scores 单调性、assign_tiers 边界、apply_floors 保底、
parse_adjust / parse_floors、build_player 统计、缓存回退 stale 逻辑。
测试数据全部为虚构（张三/李四/王五 + 假 puuid），不含真实姓名与账号。
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass

import pytest

from astrbot_plugin_lol_presence.archive import stats
from astrbot_plugin_lol_presence.archive.service import ArchiveService
from astrbot_plugin_lol_presence.models.match import MatchParticipant, MatchSummary


# ---------------- 合成数据 ----------------


def make_match(
    game_id: str,
    participants: list[dict],
    *,
    end_ms: int,
    queue_id: int = 420,
    duration: int = 1800,
) -> MatchSummary:
    """用宿主同款 MatchSummary 合成一局战绩。"""
    return MatchSummary(
        game_id=game_id,
        queue_id=queue_id,
        game_duration_seconds=duration,
        game_end_time_ms=end_ms,
        participants=[
            MatchParticipant(
                puuid=item["puuid"],
                champion_id=item.get("champion_id", 0),
                kills=item.get("kills", 0),
                deaths=item.get("deaths", 0),
                assists=item.get("assists", 0),
                win=item.get("win", False),
            )
            for item in participants
        ],
    )


def make_player(qq: str, *, score: float | None = None) -> dict:
    player: dict = {"qq": qq}
    if score is not None:
        player["score"] = score
    return player


def ranked_players(count: int = 10) -> list[dict]:
    """分数从 100 递减到 10 的 count 个玩家。"""
    return [
        make_player(f"1000{index}", score=float(100 - 10 * index))
        for index in range(count)
    ]


# ---------------- 假宿主 ----------------


@dataclass
class FakeBinding:
    qq_id: str
    puuid: str
    game_name: str
    tag_line: str = "TEST"
    enabled: bool = True
    created_at: float = 0.0
    updated_at: float = 0.0


class FakePlayers:
    def __init__(self, bindings: list[FakeBinding]) -> None:
        self.bindings = list(bindings)

    async def all_bindings(self) -> list[FakeBinding]:
        return list(self.bindings)


class FakeMatches:
    def __init__(
        self,
        history: dict[str, list[MatchSummary]] | None = None,
        *,
        fail: bool = False,
    ) -> None:
        self.history = history or {}
        self.fail = fail

    async def get_history(self, puuid: str, count: int = 60) -> list[MatchSummary]:
        if self.fail:
            raise RuntimeError("战绩数据源不可用")
        return list(self.history.get(puuid, []))


class FakeHost:
    """满足 ArchiveService host 约定的最小宿主。"""

    def __init__(
        self,
        data_dir,
        bindings: list[FakeBinding],
        matches: FakeMatches,
        *,
        config: dict | None = None,
    ) -> None:
        self.players = FakePlayers(bindings)
        self.matches = matches
        self.presence = None
        self.hexdata_cards_dir = None
        self.data_dir = data_dir
        self.config = {"enabled": True, **(config or {})}
        self.vision_provider = None


# ---------------- percentile / assign_scores ----------------


def test_percentile_extremes_and_single():
    assert stats.percentile({}) == {}
    assert stats.percentile({"a": 5}) == {"a": 100.0}
    assert stats.percentile({"a": 3, "b": 2, "c": 1}) == {
        "a": 100.0,
        "b": 50.0,
        "c": 0.0,
    }


def test_assign_scores_monotonic():
    players = [
        {
            "qq": "10001",
            "games": 12,
            "winrate": 70.0,
            "kda": 4.0,
            "assists": 30,
        },
        {
            "qq": "10002",
            "games": 12,
            "winrate": 55.0,
            "kda": 3.0,
            "assists": 20,
        },
        {
            "qq": "10003",
            "games": 12,
            "winrate": 40.0,
            "kda": 2.0,
            "assists": 10,
        },
    ]
    stats.assign_scores(players, mode="balanced")
    scores = [p["score"] for p in players]
    assert scores[0] > scores[1] > scores[2]
    # 没有海斗分时按 0 分参与评分（不再算缺失维度）
    assert all(p["data_total"] == 4 for p in players)
    assert all(p["data_coverage"] == 4 for p in players)


def test_assign_scores_missing_data_midpoint():
    players = [{"qq": "10001", "games": 0}, {"qq": "10002", "games": 0}]
    stats.assign_scores(players)
    # 两人都没有海斗/战绩：海斗按 0 分计入，同分并列 → 分数相同
    assert players[0]["score"] == players[1]["score"]
    assert all(p["data_coverage"] == 1 for p in players)


def test_assign_scores_adjust_clamped():
    players = [{"qq": "10001", "games": 0}]
    stats.assign_scores(players, adjust={"10001": 5})
    assert players[0]["score"] == 71.0


# ---------------- assign_tiers ----------------


def test_assign_tiers_boundaries():
    players = ranked_players(10)
    stats.assign_tiers(players)
    by_qq = {p["qq"]: p for p in players}
    expected = ["S", "A", "A", "B", "B", "B", "C", "C", "C", "D"]
    assert [by_qq[f"1000{i}"]["tier"]["key"] for i in range(10)] == expected
    assert by_qq["10000"]["rank_no"] == 1
    assert by_qq["10009"]["rank_no"] == 10
    assert all(p["rank_total"] == 10 for p in players)


def test_assign_tiers_single_player():
    players = [make_player("10001", score=60.0)]
    stats.assign_tiers(players)
    assert players[0]["tier"]["key"] == "S"
    assert players[0]["rank_no"] == 1
    assert players[0]["rank_total"] == 1


# ---------------- apply_floors ----------------


def test_apply_floors_lifts_to_target_tier():
    players = ranked_players(10)
    target = next(p for p in players if p["qq"] == "10009")
    before = target["score"]
    stats.apply_floors(players, {"10009": "A"})
    stats.assign_tiers(players)

    assert target["score"] > before
    assert target["score_bonus"] > 0
    assert target["tier"]["key"] == "A"
    # 其它人分数不受影响
    assert next(p for p in players if p["qq"] == "10000")["score"] == 100.0


def test_apply_floors_ignores_unknown_target_and_noop():
    players = ranked_players(3)
    snapshot = [p["score"] for p in players]
    stats.apply_floors(players, {"19999": "A", "10000": "X"})
    assert [p["score"] for p in players] == snapshot


# ---------------- 配置解析 ----------------


def test_parse_adjust():
    text = "10001=+5\n10002=-60，10003=abc\n10004=3\nnot-a-line"
    assert stats.parse_adjust(text) == {
        "10001": 5.0,
        "10002": -30.0,
        "10004": 3.0,
    }
    assert stats.parse_adjust("") == {}


def test_parse_floors():
    text = "10001=a\n10002=S，10003=Z\n10004=B"
    assert stats.parse_floors(text) == {"10001": "A", "10002": "S", "10004": "B"}


# ---------------- build_player ----------------


def test_normalize_match_and_invalid():
    match = make_match(
        "g1",
        [{"puuid": "puuid-a", "champion_id": 1, "kills": 3}],
        end_ms=1000,
    )
    normalized = stats.normalize_match(match)
    assert normalized is not None
    assert normalized["game_id"] == "g1"
    assert normalized["participants"][0]["kills"] == 3
    assert stats.normalize_match(object()) is None


def test_build_player_stats():
    now_ms = int(time.time() * 1000)
    binding = {
        "qq": "10001",
        "puuid": "puuid-zhangsan",
        "game_name": "张三",
        "tag": "TEST",
    }
    raw = [
        make_match(
            "g1",
            [
                {
                    "puuid": "puuid-zhangsan",
                    "champion_id": 1,
                    "kills": 10,
                    "deaths": 2,
                    "assists": 5,
                    "win": True,
                }
            ],
            end_ms=now_ms - 3_600_000,
        ),
        make_match(
            "g2",
            [
                {
                    "puuid": "puuid-zhangsan",
                    "champion_id": 1,
                    "kills": 8,
                    "deaths": 4,
                    "assists": 6,
                    "win": True,
                }
            ],
            end_ms=now_ms - 2 * 3_600_000,
        ),
        make_match(
            "g3",
            [
                {
                    "puuid": "puuid-zhangsan",
                    "champion_id": 1,
                    "kills": 6,
                    "deaths": 6,
                    "assists": 8,
                    "win": True,
                }
            ],
            end_ms=now_ms - 3 * 3_600_000,
        ),
        make_match(
            "g4",
            [
                {
                    "puuid": "puuid-zhangsan",
                    "champion_id": 2,
                    "kills": 4,
                    "deaths": 8,
                    "assists": 2,
                    "win": False,
                }
            ],
            end_ms=now_ms - 4 * 3_600_000,
        ),
    ]
    matches = [stats.normalize_match(match) for match in raw]
    player = stats.build_player(
        binding,
        [m for m in matches if m],
        {},
        {},
        Counter(),
        {},
    )

    assert player["qq"] == "10001"
    assert player["qq_name"] == "10001"  # 没有群昵称时用 QQ 兜底
    assert player["source"] == "live"
    assert player["games"] == 4
    assert player["wins"] == 3
    assert player["losses"] == 1
    assert player["winrate"] == 75.0
    assert player["kda"] == 2.45  # (28 + 21) / 20
    assert player["kills"] == 7.0
    assert player["deaths"] == 5.0
    assert player["assists"] == 5.2
    assert player["champions"] == [(1, 3), (2, 1)]
    assert player["champion_pool"][0]["champion_id"] == 1
    assert player["champion_pool"][0]["games"] == 3
    assert player["champion_pool"][0]["winrate"] == 100.0
    assert player["queues"] == [("单双排", 4)]
    assert player["recent"][0]["kda"] == "10/2/5"
    assert player["last30"] == 4
    assert len(player["recent"]) == 4
    assert player["hexdata"] == {}


# ---------------- ArchiveService：配置与缓存回退 ----------------


def test_service_defaults(tmp_path):
    host = FakeHost(tmp_path, [], FakeMatches())
    service = ArchiveService(host)
    assert service.max_games == 100
    assert service.cache_seconds == 6 * 3600
    assert service.score_mode == "balanced"
    assert service.theme_name == "random"
    assert service.viewport_width == 1080
    assert service.endpoint == "http://127.0.0.1:6191/text2img"
    assert service.cache_path == tmp_path / "lol_archive_cache.json"


def test_service_nested_config(tmp_path):
    host = FakeHost(
        tmp_path,
        [],
        FakeMatches(),
        config={
            "render": {"endpoint": "http://127.0.0.1:1/t2i", "viewport_width": 1000},
            "score": {"mode": "hex", "adjust": "10001=+5", "floor": "10001=a"},
            "hexdata": {"enable": False},
        },
    )
    service = ArchiveService(host)
    assert service.endpoint == "http://127.0.0.1:1/t2i"
    assert service.viewport_width == 1000
    assert service.score_mode == "hex"
    assert service.adjust == {"10001": 5.0}
    assert service.floors == {"10001": "A"}
    assert service.hexdata_enabled is False


def _two_player_history(now_ms: int) -> dict[str, list[MatchSummary]]:
    shared = [
        {
            "puuid": "puuid-zhangsan",
            "champion_id": 1,
            "kills": 9,
            "deaths": 3,
            "assists": 7,
            "win": True,
        },
        {
            "puuid": "puuid-lisi",
            "champion_id": 2,
            "kills": 4,
            "deaths": 6,
            "assists": 9,
            "win": False,
        },
    ]
    match = make_match("game-1", shared, end_ms=now_ms - 60_000)
    return {
        "puuid-zhangsan": [match],
        "puuid-lisi": [match],
    }


@pytest.mark.asyncio
async def test_players_collect_and_cache_roundtrip(tmp_path):
    now_ms = int(time.time() * 1000)
    bindings = [
        FakeBinding("10001", "puuid-zhangsan", "张三"),
        FakeBinding("10002", "puuid-lisi", "李四"),
        FakeBinding("10003", "puuid-wangwu", "王五", enabled=False),
    ]
    host = FakeHost(tmp_path, bindings, FakeMatches(_two_player_history(now_ms)))
    service = ArchiveService(host)

    players = await service.players(force=True)
    assert len(players) == 2  # enabled=False 的王五被跳过
    assert all(p["source"] == "live" for p in players)
    assert all(p["games"] == 1 for p in players)
    # 2 人时第一名落 S，第二名按 50% 落 B
    assert [p["tier"]["key"] for p in players] == ["S", "B"]
    # 同一局出现 => 互为开黑搭子
    zhang = next(p for p in players if p["qq"] == "10001")
    assert zhang["teammates"][0]["qq"] == "10002"

    assert service.status()["players"] == 2
    assert service.status()["source"] == "live"
    assert (tmp_path / "lol_archive_cache.json").exists()

    # 新实例走磁盘缓存（ttl 内），不重新拉战绩
    other = ArchiveService(host)
    cached = await other.players()
    assert len(cached) == 2
    assert all("stale" not in p for p in cached)
    assert other.status()["source"] == "cache"


@pytest.mark.asyncio
async def test_changed_bindings_never_return_another_members_cache(tmp_path):
    host = FakeHost(
        tmp_path,
        [FakeBinding("10001", "puuid-zhangsan", "A")],
        FakeMatches(_two_player_history(int(time.time() * 1000))),
    )
    service = ArchiveService(host)
    assert (await service.players())[0]["qq"] == "10001"
    host.players.bindings = [FakeBinding("10002", "puuid-zhangsan", "B")]
    host.matches.history.clear()
    for instance in (service, ArchiveService(host)):
        result = await instance.players()
        assert [p["qq"] for p in result] == ["10002"]
        assert not result[0].get("games")
    host.players.bindings.clear()
    assert not await service.players()


@pytest.mark.asyncio
async def test_players_falls_back_to_stale_cache(tmp_path):
    now_ms = int(time.time() * 1000)
    bindings = [
        FakeBinding("10001", "puuid-zhangsan", "张三"),
        FakeBinding("10002", "puuid-lisi", "李四"),
    ]
    matches = FakeMatches(_two_player_history(now_ms))
    host = FakeHost(
        tmp_path,
        bindings,
        matches,
        config={"cache_seconds": 3600},
    )

    first = await ArchiveService(host).players(force=True)
    assert all(p["source"] == "live" for p in first)

    # 数据源挂掉：一条实时战绩都拉不到 => 回退旧缓存并标记 stale
    matches.fail = True
    service = ArchiveService(host)
    stale = await service.players(force=True)

    assert len(stale) == 2
    assert all(p.get("stale") is True for p in stale)
    assert all(p["source"] == "live" for p in stale)
    assert service.status()["source"] == "stale"
    assert service.status()["stale"] == 2
    matches.fail = False
    service._loaded_at -= 301
    recovered = await service.players()
    assert service.status()["source"] == "live"
    assert all(not p.get("stale") for p in recovered)


@pytest.mark.asyncio
async def test_players_without_bindings_returns_empty(tmp_path):
    host = FakeHost(tmp_path, [], FakeMatches())
    service = ArchiveService(host)
    players = await service.players(force=True)
    assert players == []
    assert service.status()["source"] == "empty"


def test_missing_hexdata_title_is_tangcai():
    player = {"qq": "10001", "games": 30, "winrate": 60.0, "kda": 4.0, "hexdata": {}}
    assert stats.make_titles(player, [player]) == ["唐菜"]
    player["hexdata"] = {"score": 2100}
    assert "唐菜" not in stats.make_titles(player, [player])


@pytest.mark.asyncio
async def test_bindings_dedupe_keeps_newest(tmp_path):
    old = FakeBinding("10001", "PU-OLD", "旧号", "111", created_at=100.0)
    new = FakeBinding("10001", "PU-NEW", "新号", "222", created_at=200.0)
    host = FakeHost(tmp_path, [old, new], FakeMatches())
    service = ArchiveService(host)
    bindings = await service._bindings()
    assert len(bindings) == 1
    assert bindings[0]["puuid"] == "PU-NEW"
    assert bindings[0]["game_name"] == "新号"


@pytest.mark.asyncio
async def test_service_players_floor_keeps_me_in_tier_a(tmp_path):
    import time as _time

    now_ms = int(_time.time() * 1000)
    # 11 个玩家：目标 QQ 分数最低，配置 floor 后必须进上等马（A）。
    bindings = [
        FakeBinding(f"2000{i}", f"PU-{i}", f"玩家{i}", f"{i:04d}", created_at=float(i))
        for i in range(11)
    ]
    matches = FakeMatches()
    for i in range(11):
        puuid = f"PU-{i}"
        win = i >= 5  # 前面的人更菜
        matches.history[puuid] = [
            make_match(
                f"G-{i}-{g}",
                [
                    {
                        "puuid": puuid,
                        "kills": 3 + i,
                        "deaths": 8 - i,
                        "assists": 5,
                        "win": win,
                    }
                ],
                end_ms=now_ms - g * 60_000,
            )
            for g in range(20)
        ]
    host = FakeHost(
        tmp_path,
        bindings,
        matches,
        config={"enabled": True, "max_games": 20, "floor": "20000=A"},
    )
    service = ArchiveService(host)
    players = await service.players()
    target = next(p for p in players if p["qq"] == "20000")
    assert target["tier"]["key"] in {"S", "A"}
    assert target["score"] >= 0


# ---------------- 战力榜 7 主题展示层 ----------------


def test_rank_context_seven_themes_and_layout():
    from astrbot_plugin_lol_presence.archive import rank_themes, rank_view

    players = [
        {
            "qq": f"3000{i}",
            "qq_name": f"玩家{i}",
            "game_name": f"Name{i}",
            "tag": f"000{i}",
            "score": 90 - i * 7,
            "winrate": 60 - i * 2,
            "kda": 4 - i * 0.2,
            "titles": [f"称号{i}", "第二称号"],
            "rank_no": i + 1,
            "rank_total": 8,
            "rank_text": "≈铂金 II · 约前23%",
            "games": 95 if i == 3 else 100,
            "tier": {"key": ["S", "S", "A", "A", "B", "B", "C", "D"][i], "name": "x"},
            "hexdata": {"score": 2000 - i * 10} if i != 6 else {},
        }
        for i in range(8)
    ]
    for theme in rank_themes.THEME_KEYS:
        context = rank_view.build_rank_context(players, "测试群", theme_name=theme)
        assert context["theme"]["key"] == theme
        assert context["podium_order"][0]["rank_no"] == 2
        assert context["podium_order"][1]["rank_no"] == 1
        assert context["podium_order"][2]["rank_no"] == 3
        podium_qq = {p["qq"] for p in context["podium"]}
        for group in context["groups"]:
            for row in group["players"]:
                assert row["qq"] not in podium_qq
        assert context["max_games"] == 100
        first_rows = [row for group in context["groups"] for row in group["players"]]
        assert all("<" not in row["rank_main"] for row in first_rows)
        assert any(row["games_badge"] == "[95局]" for row in first_rows)

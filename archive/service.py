"""ArchiveService：LOL 战力档案门面（数据收集 + 缓存 + 渲染）。

移植自独立插件 ``astrbot_plugin_lol_archive``，改为宿主插件的可选内置模块：
不再扫描 ``get_all_stars()`` 找实例、不再直连 sqlite 读 presence 库，
所有数据都通过构造函数注入的 ``host`` 对象取得。

host 约定（鸭子类型，全部用 getattr 兼容）
----------------------------------------
``host.players``
    必选。提供 ``async all_bindings() -> list``。每项至少有
    ``qq_id / puuid / game_name / tag_line / enabled`` 字段或属性。
``host.matches``
    必选。提供 ``async get_history(puuid, count=100) -> list[MatchSummary]``，
    可能抛异常（数据源不可用）。若同一个 matches 服务还提供
    ``async get_ranked(puuid)``（返回带 ``tier / division / league_points /
    queue_type / display`` 的条目列表），则会顺带拉段位；没有就跳过。
``host.presence``
    可选。``PresenceService`` 实例：用 ``all_states()`` 取 ``puuid -> 状态``
    （条目含 ``state / champion_id / queue_id``，字段缺失也没关系）。
``host.hexdata_cards_dir``
    可选，``Path | None``。海斗查分卡截图目录（可能不存在）。
``host.data_dir``
    必选，``Path``。缓存文件写到这里：``lol_archive_cache.json`` 为战绩缓存，
    ``lol_archive_hexdata.json`` 为读卡缓存。
``host.config``
    可选，dict：本模块配置。支持的键（含默认值）：
    ``enabled`` (False, 仅提示宿主是否注册指令，不影响本服务调用) /
    ``max_games`` (100) / ``cache_seconds`` (21600, 即 6 小时) /
    ``score_mode`` (balanced, 可选 hex / performance) /
    ``adjust`` ("", ``QQ=+5`` 行文本) / ``floor`` ("", ``QQ=档位`` 行文本) /
    ``theme`` ("random") /
    ``viewport_width`` (1080) /
    ``t2i_endpoint`` ("http://127.0.0.1:6191/text2img"，源插件同款默认值) /
    ``t2i_token`` ("") / ``hexdata`` (True) / ``hexdata_max_new`` (12)。
    同时兼容 ``render.endpoint`` / ``render.token`` / ``render.viewport_width`` /
    ``render.theme`` / ``score.mode`` / ``score.adjust`` / ``score.floor`` 的
    嵌套写法。
``host.vision_provider``
    可选，AstrBot LLM provider（需支持图片），用于读海斗卡；None 时跳过。
``host.champions``
    可选，``ChampionMap`` 之类的英雄目录（提供 ``display(champion_id)``）。
``host.qq_names``
    可选，``dict`` / 可调用对象 / 协程，QQ → 群昵称，用于展示。
"""

from __future__ import annotations

import asyncio
import copy
import inspect
import json
import logging
import time
from collections import Counter, defaultdict
from pathlib import Path

from . import presentation, rank_view, render, stats
from .hexdata_reader import HexdataReader, attach_hexdata

logger = logging.getLogger("lol_presence.archive")

CACHE_SCHEMA = 2
CACHE_FILENAME = "lol_archive_cache.json"
HEXDATA_CACHE_FILENAME = "lol_archive_hexdata.json"
FETCH_TIMEOUT = 20.0
RANK_TIMEOUT = 15.0

# 能取到数据的时间/人数/来源统计写进 status()，方便宿主指令调试
_DEFAULT_CONFIG: dict = {
    "enabled": False,
    "max_games": 100,
    "cache_seconds": 6 * 3600,
    "score_mode": "balanced",
    "adjust": "",
    "floor": "",
    "theme": "random",
    "viewport_width": 1080,
    "t2i_endpoint": "http://127.0.0.1:6191/text2img",
    "t2i_token": "",
    "hexdata": True,
    "hexdata_max_new": 12,
}


def _lookup(config: dict, *keys: str, default=None):
    """按顺序取配置：先查扁平键，再查 ``a.b`` 嵌套键。"""
    for key in keys:
        if key in config:
            return config[key]
        node = config
        found = True
        for part in key.split("."):
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                found = False
                break
        if found:
            return node
    return default


def _item_get(obj, key: str, default=None):
    """同时兼容 dataclass 属性与 dict 键。"""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


class ArchiveService:
    """战力档案服务。

    构造签名：``ArchiveService(host)``，host 约定见模块 docstring。
    ``config`` 缺省时按 ``_DEFAULT_CONFIG`` 取默认值（随机主题、6 小时缓存、
    每人最多 100 局）。一条实时战绩都拿不到时会回退上一次缓存并把
    ``player["stale"]`` 标记为 True，供模板提示「显示上次缓存」。
    """

    def __init__(self, host) -> None:
        self.host = host
        config = getattr(host, "config", None)
        self.config: dict = dict(config) if isinstance(config, dict) else {}

        self.enabled = bool(_lookup(self.config, "enabled", default=False))
        self.max_games = max(
            1, int(_lookup(self.config, "max_games", default=100) or 60)
        )
        self.cache_seconds = int(
            _lookup(self.config, "cache_seconds", default=6 * 3600) or 0
        )
        self.score_mode = str(
            _lookup(self.config, "score_mode", "score.mode", default="balanced")
            or "balanced"
        )
        self.adjust = stats.parse_adjust(
            str(_lookup(self.config, "adjust", "score.adjust", default="") or "")
        )
        self.floors = stats.parse_floors(
            str(_lookup(self.config, "floor", "score.floor", default="") or "")
        )
        self.theme_name = str(
            _lookup(
                self.config, "theme", "render.theme", default=_DEFAULT_CONFIG["theme"]
            )
            or _DEFAULT_CONFIG["theme"]
        )
        self.viewport_width = int(
            _lookup(
                self.config, "viewport_width", "render.viewport_width", default=1080
            )
            or 1080
        )
        # 单次收集总超时：防止某个 SGP/LCU 请求卡死时 /lol榜 永远不返回。
        self.collect_timeout = float(
            _lookup(self.config, "collect_timeout", default=240) or 240
        )
        # SGP 对同一出口 IP 有并发/频率限制：默认只并发 2 个玩家，失败再重试。
        self.collect_concurrency = max(
            1, int(_lookup(self.config, "collect_concurrency", default=2) or 2)
        )
        self.endpoint = str(
            _lookup(
                self.config,
                "t2i_endpoint",
                "render.endpoint",
                "endpoint",
                default=_DEFAULT_CONFIG["t2i_endpoint"],
            )
            or ""
        )
        self.token = str(
            _lookup(self.config, "t2i_token", "render.token", "token", default="") or ""
        )
        hex_setting = _lookup(self.config, "hexdata", default=True)
        if isinstance(hex_setting, dict):
            # 兼容源插件的嵌套写法：{"hexdata": {"enable": true, "max_new": 12}}
            self.hexdata_enabled = bool(hex_setting.get("enable", True))
            self.hexdata_max_new = int(hex_setting.get("max_new", 12) or 12)
        else:
            self.hexdata_enabled = bool(hex_setting)
            self.hexdata_max_new = int(
                _lookup(self.config, "hexdata_max_new", default=12) or 12
            )

        data_dir = getattr(host, "data_dir", None)
        self.data_dir = Path(data_dir) if data_dir else Path.cwd()
        try:
            self.data_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            logger.warning("[archive] 创建数据目录失败：%s", exc)
        self.cache_path = self.data_dir / CACHE_FILENAME
        self.hexdata_cache_path = self.data_dir / HEXDATA_CACHE_FILENAME

        cards_dir = getattr(host, "hexdata_cards_dir", None)
        self.cards_dir = Path(cards_dir) if cards_dir else None
        self.vision_provider = getattr(host, "vision_provider", None)
        mascot_dir = getattr(host, "mascot_dir", None)
        self.mascot_dir = Path(mascot_dir) if mascot_dir else None

        self._players: list[dict] | None = None
        self._loaded_at = 0.0
        self._source = "none"
        self._signature = ""
        self._loaded_signature = ""
        self._disk_at = 0.0
        self._lock = asyncio.Lock()
        self._hex_reader: HexdataReader | None = None

    # ---------------- 对外接口 ----------------

    def _cache_ttl(self, players: list[dict]) -> int:
        # A temporary provider outage should not freeze a stale board for hours.
        if any(p.get("stale") for p in players) or not any(
            p.get("source") == "live" for p in players
        ):
            return min(300, self.cache_seconds)
        return self.cache_seconds

    async def players(self, force: bool = False) -> list[dict]:
        """收集全部绑定的战力档案。

        流程：绑定 → 拉战绩（每人最多 ``max_games`` 局）→ build_player →
        海斗卡挂载 → 评分 / 保底 / 分档 / 称号 → 写缓存。
        非 force 时优先命中内存缓存与磁盘缓存（``cache_seconds`` 内）。
        """
        bindings = await self._bindings()
        signature = self._bindings_signature(bindings)
        now = time.time()
        if (
            not force
            and self._players is not None
            and signature == self._signature
            and 0 <= now - self._loaded_at < self._cache_ttl(self._players)
        ):
            return self._players
        elif not force and self.cache_seconds > 0 and self._players is None:
            cached = self._load_cache()
            if cached and self._loaded_signature != signature:
                logger.info("[archive] 绑定有变化，忽略旧榜单缓存，重新收集")
                cached = None
            if cached:
                self._score_roster(cached)
                self._players = cached
                self._loaded_at = self._disk_at
                self._source = "cache"
                self._signature = signature
                logger.info("[archive] 命中磁盘缓存：%s 人", len(cached))
                return cached

        async with self._lock:
            if not bindings:
                self._players = []
                self._signature = ""
                self._source = "empty"
                self._loaded_at = time.time()
                return []
            # 并发请求二次检查：别人刚拉完就不要再拉一遍
            if (
                not force
                and self._players is not None
                and self._signature == signature
                and 0
                <= time.time() - self._loaded_at
                < min(300, self._cache_ttl(self._players))
            ):
                return self._players

            logger.info("[archive] 开始收集榜单数据（force=%s）", force)
            try:
                players = await asyncio.wait_for(
                    self._collect(bindings), timeout=self.collect_timeout
                )
            except asyncio.TimeoutError:
                logger.warning(
                    "[archive] 收集超时（%.0f 秒），回退旧缓存", self.collect_timeout
                )
                fallback = self._load_cache(ignore_ttl=True) or []
                if self._loaded_signature != signature:
                    return []
                for player in fallback:
                    player["stale"] = True
                self._score_roster(fallback)
                return fallback
            live = sum(
                1 for p in players if p.get("source") == "live" and not p.get("stale")
            )
            logger.info("[archive] 战绩收集完成：%s 人，实时 %s 人", len(players), live)

            # 一条实时战绩都没抓到：优先返回上一次抓到过实时数据的缓存，
            # 别让用户看到空战绩（源插件同款回退逻辑）。
            cached_live = (self._load_cache(ignore_ttl=True) or []) if live==0 else []
            if any(p.get("source")=="live" for p in cached_live) and self._loaded_signature == signature:
                logger.warning(
                    "[archive] 实时战绩为 0，回退到旧缓存 %s 人", len(cached_live)
                )
                for player in cached_live:
                    player["stale"] = True
                self._score_roster(cached_live)
                self._players = cached_live
                self._signature = signature
                self._loaded_at = time.time()
                self._source = "stale"
                return cached_live

            players.sort(key=lambda p: p.get("rank_no") or 999999)
            self._players = players
            self._signature = signature
            self._loaded_at = time.time()
            self._source = "live" if live else "empty"
            self._save_cache()
            return players

    def group_view(self, players: list[dict], members: dict[str, str]) -> list[dict]:
        """Compute rankings and labels for one verified membership snapshot.

        Args:
            players: Shared match cache. Never mutated by this method.
            members: Platform IDs and current display names for this group.

        Returns:
            Group-local scores, tier boundaries, titles, and teammate aliases.
        """
        scoped = []
        for row in players:
            qq = str(row.get("qq", ""))
            if qq not in members:
                continue
            player = dict(row)
            player["qq_name"] = members[qq] or player.get("game_name") or ""
            player["teammates"] = [
                {**item, "name": members[str(item["qq"])] or "群友"}
                for item in row.get("teammates") or []
                if str(item.get("qq", "")) in members
            ]
            scoped.append(player)
        self._score_roster(scoped)
        return scoped

    def _score_roster(self,players:list[dict])->None:
        """Calculate percentiles only for players with real samples, including old caches."""
        eligible=[p for p in players if stats.can_rank(p)]
        for p in players:
            p.pop("score_bonus",None)
        stats.assign_scores(eligible,mode=self.score_mode,adjust=self.adjust)
        stats.apply_floors(eligible,self.floors)
        stats.assign_tiers(players)
        players.sort(key=lambda p:p.get("rank_no") or 999999)
        for player in eligible:
            player["titles"]=stats.make_titles(player,eligible)

    async def render_card(
        self,
        player: dict,
        group_name: str = "",
        theme: str | None = None,
        *,
        peers: list[dict] | None = None,
    ) -> str:
        """渲染单人战力卡，返回本地图片路径。"""
        # Presence is independent of the six-hour match snapshot.
        current = self._presence_map().get(player.get("puuid"))
        context = await asyncio.to_thread(
            presentation.card_context,
            {**player, "presence": current or {}},
            group_name,
            peers=peers or self._players or [player],
            width=self.viewport_width,
            theme_name=theme or self.theme_name,
            champions=getattr(self.host, "champions", None),
            max_games=self.max_games,
            mascot_dir=self.mascot_dir,
        )
        html = await asyncio.to_thread(render.render_html, "lol_card.html", context)
        return await render.render_to_file(
            self.endpoint, self.token, html, width=context["width"], scale_level="ultra"
        )

    async def render_rank(
        self, players: list[dict], group_name: str = "", theme: str | None = None
    ) -> str:
        """渲染全群战力榜，返回本地图片路径。

        Args:
            theme: 可选主题名（ionia/demacia/darksouls/ai_moe/arcane/
                horseracing/vct/random），不传则用配置里的默认主题。
        """
        context = await asyncio.to_thread(
            rank_view.build_rank_context,
            players,
            group_name,
            theme_name=theme or self.theme_name,
            max_games=self.max_games,
            mascot_dir=self.mascot_dir,
        )
        html = await asyncio.to_thread(render.render_html, "lol_rank.html", context)
        return await render.render_to_file(
            self.endpoint,
            self.token,
            html,
            width=context["width"],
            scale_level="ultra"
            if len(players) <= 82
            else "high"
            if len(players) <= 150
            else "normal",
        )

    def status(self) -> dict:
        """调试用状态：数据时间 / 人数 / 来源 / 缓存位置。"""
        players = self._players or []
        age = round(time.time() - self._loaded_at, 1) if self._loaded_at else None
        return {
            "enabled": self.enabled,
            "players": len(players),
            "source": self._source,
            "loaded_at": self._loaded_at or None,
            "age_seconds": age,
            "stale": sum(1 for p in players if p.get("stale")),
            "cache_path": str(self.cache_path),
            "cache_ttl_seconds": self.cache_seconds,
            "hexdata_cards_dir": str(self.cards_dir) if self.cards_dir else None,
            "hexdata_enabled": self.hexdata_enabled,
        }

    # ---------------- 数据收集 ----------------

    async def _collect(self, bindings: list[dict] | None = None) -> list[dict]:
        bindings = bindings if bindings is not None else await self._bindings()
        if not bindings:
            logger.info("[archive] 没有可用绑定，跳过收集")
            return []
        presence = self._presence_map()
        qq_name = await self._qq_names()
        qq_of = {binding["puuid"]: binding["qq"] for binding in bindings}

        semaphore = asyncio.Semaphore(self.collect_concurrency)
        # 上一次成功抓到的玩家数据：某个玩家这次抓失败时直接复用它，别让整栏变 0。
        previous = {
            (str(player.get("qq")), player.get("puuid")): player
            for player in (self._load_cache(ignore_ttl=True) or [])
            if player.get("puuid") and (player.get("games") or 0) > 0
        }

        async def one(binding: dict) -> tuple[dict, list[dict], dict]:
            puuid = binding["puuid"]
            async with semaphore:
                matches = await self._fetch_live(puuid)
                if not matches:
                    logger.warning(
                        "[archive] %s 本次没有抓到战绩，尝试复用上次数据",
                        binding.get("game_name") or puuid[:8],
                    )
                rank = await self._fetch_rank(puuid)
            return binding, matches, rank

        rows = await asyncio.gather(*(one(binding) for binding in bindings))

        by_game: dict[str, set[str]] = defaultdict(set)
        for _binding, matches, _rank in rows:
            for match in matches:
                by_game[match["game_id"]].update(
                    p["puuid"] for p in match["participants"] if p["puuid"]
                )
        graph = stats.teammate_graph(dict(by_game), qq_of)

        players = []
        reused = 0
        for binding, matches, rank in rows:
            prev = previous.get((str(binding["qq"]), binding["puuid"]))
            if not matches and prev:
                cached = copy.deepcopy(prev)
                cached["stale"] = True
                cached["qq_name"] = qq_name.get(binding["qq"]) or cached.get("qq_name")
                players.append(cached)
                reused += 1
                continue
            players.append(
                stats.build_player(
                    binding,
                    matches,
                    rank,
                    presence.get(binding["puuid"], {}),
                    graph.get(binding["qq"], Counter()),
                    qq_name,
                )
            )
        if reused:
            logger.info("[archive] 复用上次战绩数据：%s 人", reused)

        await self._attach_hexdata(players, bindings)
        stats.apply_hex_rank_fallback(players)
        self._score_roster(players)
        return players

    @staticmethod
    def _bindings_signature(bindings: list[dict]) -> str:
        """绑定集合签名：QQ+puuid 排序拼接，用来判断缓存是否过期（新绑定/换号）。"""
        pairs = sorted(
            f"{binding.get('qq')}:{binding.get('puuid')}" for binding in bindings
        )
        return "|".join(pairs)

    async def _bindings(self) -> list[dict]:
        """读取宿主绑定并归一化；兼容 dict / dataclass 两种绑定形状。"""
        service = getattr(self.host, "players", None)
        fetch = getattr(service, "all_bindings", None)
        if fetch is None:
            logger.warning("[archive] host.players.all_bindings() 不可用")
            return []
        try:
            raw = await fetch()
        except Exception as exc:  # noqa: BLE001
            logger.warning("[archive] 读取绑定失败：%s", exc)
            return []
        bindings = []
        for item in raw or []:
            binding = stats.normalize_binding(item)
            if binding:
                bindings.append(binding)
        # 同一个 QQ 可能残留旧绑定（换号/改名后重复绑定）：只保留最新的一条。
        newest: dict[str, dict] = {}
        for binding in bindings:
            qq = binding["qq"]
            previous = newest.get(qq)
            if previous is None or (
                binding.get("created_at", 0) >= previous.get("created_at", 0)
            ):
                newest[qq] = binding
        return sorted(newest.values(), key=lambda b: b.get("created_at", 0))

    async def _fetch_live(self, puuid: str) -> list[dict]:
        """尽力从宿主 MatchService 拉战绩；不可用/超时都返回空列表。"""
        service = getattr(self.host, "matches", None)
        fetch = getattr(service, "get_history", None)
        if fetch is None:
            return []
        raw = None
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                raw = await asyncio.wait_for(
                    fetch(puuid, count=self.max_games), timeout=FETCH_TIMEOUT
                )
                break
            except asyncio.CancelledError:
                raise
            except asyncio.TimeoutError as exc:
                last_error = exc
            except Exception as exc:  # noqa: BLE001
                last_error = exc
            if attempt < 2:
                await asyncio.sleep(2.0 + attempt * 3.0)
        if raw is None:
            logger.warning(
                "[archive] 拉取 %s 战绩失败（已重试）：%s", puuid[:8], last_error
            )
            return []
        out = []
        for item in raw or []:
            normalized = stats.normalize_match(item)
            if normalized:
                out.append(normalized)
        return out

    async def _fetch_rank(self, puuid: str) -> dict:
        """可选：宿主 matches 服务支持 get_ranked() 时顺带拉官方段位。"""
        service = getattr(self.host, "matches", None)
        fetch = getattr(service, "get_ranked", None)
        if fetch is None:
            return {}
        try:
            rows = await asyncio.wait_for(fetch(puuid), timeout=RANK_TIMEOUT)
        except asyncio.TimeoutError:
            logger.warning("[archive] 拉取 %s 段位超时", puuid[:8])
            return {}
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.debug("[archive] 拉取 %s 段位失败：%s", puuid[:8], exc)
            return {}
        for item in rows or []:
            tier = str(_item_get(item, "tier", "") or "").upper()
            queue_type = str(_item_get(item, "queue_type", "") or "")
            if not tier or "SOLO" not in queue_type.upper():
                continue
            return {
                "tier": tier,
                "division": str(_item_get(item, "division", "") or ""),
                "lp": int(_item_get(item, "league_points", 0) or 0),
                "wins": int(_item_get(item, "wins", 0) or 0),
                "losses": int(_item_get(item, "losses", 0) or 0),
                "display": str(_item_get(item, "display", "") or ""),
            }
        return {}

    def _presence_map(self) -> dict[str, dict]:
        """把宿主 PresenceService 的快照压成 ``puuid -> {state, ...}``。"""
        if hasattr(self.host, "provider"):
            provider = self.host.provider
            if (
                not provider
                or not provider.running
                or not getattr(provider, "roster_ready", True)
            ):
                return {}
        service = getattr(self.host, "presence", None)
        if service is None:
            return {}
        states = None
        fetch = getattr(service, "all_states", None)
        if callable(fetch):
            try:
                states = fetch()
            except Exception:  # noqa: BLE001
                states = None
        if states is None and isinstance(service, dict):
            states = service
        out: dict[str, dict] = {}
        for puuid, item in (states or {}).items():
            state = _item_get(item, "state", "")
            if hasattr(state, "value"):
                state = state.value
            out[str(puuid)] = {
                "state": str(state or ""),
                "champion_id": _item_get(item, "champion_id", None),
                "queue_id": _item_get(item, "queue_id", None),
            }
        return out

    async def _qq_names(self) -> dict[str, str]:
        """可选的 QQ 昵称来源（宿主不提供时用 QQ 号兜底展示）。"""
        source = getattr(self.host, "qq_names", None)
        if source is None:
            return {}
        try:
            value = source() if callable(source) else source
            if inspect.isawaitable(value):
                value = await value
        except Exception as exc:  # noqa: BLE001
            logger.debug("[archive] 读取群昵称失败：%s", exc)
            return {}
        if not isinstance(value, dict):
            return {}
        return {str(k): str(v) for k, v in value.items() if str(v or "").strip()}

    async def _attach_hexdata(self, players: list[dict], bindings: list[dict]) -> None:
        """读海斗卡并挂到玩家身上；没有视觉模型/没有卡片目录时直接跳过。"""
        if not self.hexdata_enabled or not players:
            return
        if self.cards_dir is None:
            return
        # 没有视觉模型时仍允许使用已缓存的读卡结果（无需重新识别）。
        if self._hex_reader is None:
            self._hex_reader = HexdataReader(
                self.cards_dir, self.hexdata_cache_path, provider=self.vision_provider
            )
        else:
            self._hex_reader.provider = self.vision_provider
        try:
            max_new = self.hexdata_max_new if self.vision_provider is not None else 0
            cards = await self._hex_reader.load(max_new=max_new)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[archive] 海斗读卡失败：%s", exc)
            return
        attach_hexdata(players, cards, bindings)
        matched = sum(1 for p in players if p.get("hexdata"))
        logger.info("[archive] 海斗读卡完成：%s 张卡，命中 %s 人", len(cards), matched)

    # ---------------- 缓存 ----------------

    def _load_cache(self, ignore_ttl: bool = False) -> list[dict] | None:
        if not self.cache_path.exists():
            return None
        try:
            payload = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(payload, dict):
            return None
        try:
            at = float(payload.get("at") or 0)
            schema = int(payload.get("schema") or 0)
        except (ValueError, TypeError, OverflowError):
            return None
        if schema != CACHE_SCHEMA:
            return None
        players = payload.get("players")
        if (
            isinstance(players, list)
            and players
            and all(isinstance(p, dict) for p in players)
        ):
            if not ignore_ttl and not 0 <= time.time() - at < self._cache_ttl(players):
                return None
            self._loaded_signature = self._bindings_signature(players)
            self._disk_at = at
            return players
        return None

    def _save_cache(self) -> None:
        players = self._players or []
        if (
            players
            and not any(
                p.get("source") == "live" and not p.get("stale") for p in players
            )
            and self.cache_path.exists()
        ):
            logger.warning("[archive] 本次没抓到实时战绩，保留旧缓存不覆盖")
            return
        try:
            self.cache_path.write_text(
                json.dumps(
                    {
                        "schema": CACHE_SCHEMA,
                        "at": time.time(),
                        "players": players,
                        "bindings": self._signature,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("[archive] 写缓存失败：%s", exc)

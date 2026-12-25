"""LOL 战力档案的纯计算层（移植自 astrbot_plugin_lol_archive/core/lol.py）。

这里只保留可单测的纯函数：对局归一化、战绩统计、组内评分、分档、
隐藏分保底、称号与队列名。数据来源（绑定 / 战绩 / 段位 / 在线状态）
由宿主插件注入的 ``host`` 提供，具体见 ``archive/service.py``；
本模块不读数据库、不发起网络请求。
"""

from __future__ import annotations

import math

import time
from collections import Counter

QUEUE_NAMES = {
    420: "单双排",
    440: "灵活排位",
    430: "匹配",
    450: "极地大乱斗",
    2400: "海克斯大乱斗",
    1700: "斗魂竞技场",
    900: "无限火力",
    1900: "无限乱斗",
}

TIER_ORDER = [
    "IRON",
    "BRONZE",
    "SILVER",
    "GOLD",
    "PLATINUM",
    "EMERALD",
    "DIAMOND",
    "MASTER",
    "GRANDMASTER",
    "CHALLENGER",
]
TIER_CN = {
    "IRON": "黑铁",
    "BRONZE": "黄铜",
    "SILVER": "白银",
    "GOLD": "黄金",
    "PLATINUM": "铂金",
    "EMERALD": "翡翠",
    "DIAMOND": "钻石",
    "MASTER": "大师",
    "GRANDMASTER": "宗师",
    "CHALLENGER": "王者",
}

# 分档：按组内综合战力排名百分比落段
TIERS = [
    {
        "key": "S",
        "name": "天马",
        "range": (0.0, 0.10),
        "color": "#c8a45c",
        "quip": "本群天花板，带飞全场",
    },
    {
        "key": "A",
        "name": "上等马",
        "range": (0.10, 0.30),
        "color": "#8fbf6a",
        "quip": "稳得上分，可以依靠",
    },
    {
        "key": "B",
        "name": "中等马",
        "range": (0.30, 0.60),
        "color": "#7aa7c7",
        "quip": "看状态，偶尔爆种",
    },
    {
        "key": "C",
        "name": "下等马",
        "range": (0.60, 0.85),
        "color": "#c98a5e",
        "quip": "上车需谨慎",
    },
    {
        "key": "D",
        "name": "驮马",
        "range": (0.85, 1.01),
        "color": "#a06b6b",
        "quip": "负责背锅和气氛",
    },
]


# ---------------- 绑定归一化 ----------------


def _get(obj, name: str, default=None):
    """同时兼容 dataclass 属性与 dict 键。"""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def normalize_binding(binding) -> dict | None:
    """把宿主 ``host.players.all_bindings()`` 的条目压成统计需要的字段。

    兼容 ``Binding`` dataclass（``qq_id`` / ``tag_line``）与 dict（``qq`` /
    ``tag``）两种形状；缺少 QQ 或 puuid、显式 ``enabled=False`` 的绑定会被丢弃。
    """
    qq = str(_get(binding, "qq", None) or _get(binding, "qq_id", "") or "").strip()
    puuid = str(_get(binding, "puuid", "") or "").strip()
    enabled = _get(binding, "enabled", True)
    if not qq or not puuid or enabled is False:
        return None
    return {
        "qq": qq,
        "puuid": puuid,
        "game_name": str(_get(binding, "game_name", "") or "").strip(),
        "tag": str(
            _get(binding, "tag", None) or _get(binding, "tag_line", "") or ""
        ).strip(),
        "created_at": float(_get(binding, "created_at", 0) or 0),
        "updated_at": float(_get(binding, "updated_at", 0) or 0),
        "enabled": True,
    }


# ---------------- 对局归一化 ----------------


def normalize_match(match) -> dict | None:
    """把宿主 ``MatchSummary``（或同形对象）压成统计需要的字段。"""
    try:
        game_id = str(getattr(match, "game_id", "") or "")
        end_ms = int(getattr(match, "game_end_time_ms", 0) or 0)
        duration = int(getattr(match, "game_duration_seconds", 0) or 0)
        queue_id = int(getattr(match, "queue_id", 0) or 0)
        parts = getattr(match, "participants", None) or []
    except (TypeError, ValueError):
        return None
    if not game_id or not parts:
        return None
    try:
        participants = [
            {
                "puuid": str(getattr(p, "puuid", "") or ""),
                "champion_id": int(getattr(p, "champion_id", 0) or 0),
                "kills": int(getattr(p, "kills", 0) or 0),
                "deaths": int(getattr(p, "deaths", 0) or 0),
                "assists": int(getattr(p, "assists", 0) or 0),
                "win": bool(getattr(p, "win", False)),
            }
            for p in parts
        ]
    except (TypeError, ValueError):
        return None
    return {
        "game_id": game_id,
        "end_ms": end_ms,
        "duration": duration,
        "queue_id": queue_id,
        "participants": participants,
    }


def teammate_graph(
    by_game: dict[str, set[str]], qq_of: dict[str, str]
) -> dict[str, Counter]:
    """按「同一局出现过」统计开黑搭子。"""
    graph: dict[str, Counter] = {}
    for players in by_game.values():
        qqs = [qq_of.get(p) for p in players]
        qqs = [qq for qq in qqs if qq]
        for a in qqs:
            counter = graph.setdefault(a, Counter())
            for b in qqs:
                if a != b:
                    counter[b] += 1
    return graph


# ---------------- 段位 ----------------


def rank_score(rank: dict) -> float:
    """段位换算成 0-100 的战力分。"""
    tier = rank.get("tier", "")
    if tier not in TIER_ORDER:
        return 0.0
    index = TIER_ORDER.index(tier)
    division = rank.get("division", "IV")
    div_map = {"I": 3, "II": 2, "III": 1, "IV": 0}
    base = index * 10 + div_map.get(division, 0) * 2
    if tier in ("MASTER", "GRANDMASTER", "CHALLENGER"):
        base = index * 10 + min(rank.get("lp", 0) / 200, 9)
    return min(base, 92.0)


_CN_TIER = {
    "黑铁": "IRON",
    "黄铜": "BRONZE",
    "白银": "SILVER",
    "黄金": "GOLD",
    "铂金": "PLATINUM",
    "白金": "PLATINUM",
    "翡翠": "EMERALD",
    "钻石": "DIAMOND",
    "大师": "MASTER",
    "宗师": "GRANDMASTER",
    "王者": "CHALLENGER",
}
_DIV_MAP = {
    "Ⅰ": "I",
    "Ⅱ": "II",
    "Ⅲ": "III",
    "Ⅳ": "IV",
    "I": "I",
    "II": "II",
    "III": "III",
    "IV": "IV",
}


def parse_rank_text(text: str) -> dict:
    """从「翡翠Ⅰ · 约前5.7%」这类文案里解析出段位，用于海斗折合段位。"""
    text = (text or "").strip()
    for cn, tier in _CN_TIER.items():
        if cn in text:
            divisor = ""
            rest = text.split(cn, 1)[1]
            for symbol in rest[:3]:
                if symbol in _DIV_MAP:
                    divisor = _DIV_MAP[symbol]
                    break
            return {
                "tier": tier,
                "division": divisor or "IV",
                "lp": 0,
                "display": text,
                "fallback": True,
            }
    return {}


def apply_hex_rank_fallback(players: list[dict]) -> None:
    """没有官方段位时，用海斗卡的折合段位兜底，避免整列都是「未定级」。"""
    for player in players:
        if (player.get("rank") or {}).get("tier"):
            continue
        hexdata = player.get("hexdata") or {}
        rank = parse_rank_text(str(hexdata.get("rank_text") or ""))
        if rank:
            player["rank"] = rank
            player["rank_text"] = "≈" + rank["display"]
            player["rank_fallback"] = True


# ---------------- 个人统计 ----------------


def _champion_counter(matches: list[dict], puuid: str) -> Counter:
    counter: Counter = Counter()
    for match in matches:
        for p in match["participants"]:
            if p["puuid"] == puuid and p["champion_id"]:
                counter[p["champion_id"]] += 1
    return counter


def _player_matches(matches: list[dict], puuid: str) -> list[dict]:
    out = []
    for match in matches:
        for p in match["participants"]:
            if p["puuid"] == puuid:
                out.append({**match, "me": p})
                break
    return out


def build_player(
    binding: dict,
    matches: list[dict],
    rank: dict,
    presence: dict,
    teammates: Counter,
    qq_name: dict[str, str],
    fallback_index: list[tuple[str, int]] | None = None,
) -> dict:
    """汇总单个玩家的战绩、段位、在线状态与开黑搭子。

    ``matches`` 是 ``normalize_match()`` 的输出；``fallback_index`` 是
    ``[(game_id, end_ms)]`` 的历史索引兜底（宿主没有历史库时传空）。
    """
    puuid = binding["puuid"]
    own = _player_matches(matches, puuid)
    own.sort(key=lambda m: m["end_ms"], reverse=True)

    games = len(own)
    wins = sum(1 for m in own if m["me"]["win"])
    kills = sum(m["me"]["kills"] for m in own)
    deaths = sum(m["me"]["deaths"] for m in own)
    assists = sum(m["me"]["assists"] for m in own)
    kda = (
        round((kills + assists) / deaths, 2) if deaths else float(kills + assists or 0)
    )
    winrate = round(wins / games * 100, 1) if games else 0.0
    champions = _champion_counter(matches, puuid).most_common(4)

    champion_stats: dict[int, dict] = {}
    for m in own:
        cid = int(m["me"].get("champion_id") or 0)
        if not cid:
            continue
        item = champion_stats.setdefault(cid, {"games": 0, "wins": 0})
        item["games"] += 1
        if m["me"].get("win"):
            item["wins"] += 1
    champion_pool = [
        {
            "champion_id": cid,
            "games": item["games"],
            "wins": item["wins"],
            "winrate": round(item["wins"] / item["games"] * 100, 1)
            if item["games"]
            else 0.0,
        }
        for cid, item in sorted(
            champion_stats.items(), key=lambda kv: kv[1]["games"], reverse=True
        )[:6]
    ]
    queues = Counter(
        QUEUE_NAMES.get(m["queue_id"], f"模式{m['queue_id']}") for m in own
    )

    stamps = [m["end_ms"] for m in own if m["end_ms"]]
    if not stamps and fallback_index:
        stamps = [ts for _gid, ts in fallback_index if ts]
    first_ts = min(stamps) if stamps else 0
    last_ts = max(stamps) if stamps else 0
    now = time.time() * 1000
    last30 = sum(1 for ts in stamps if now - ts <= 30 * 86400_000)
    days = len({time.strftime("%Y-%m-%d", time.localtime(ts / 1000)) for ts in stamps})
    hours = [0] * 24
    for ts in stamps:
        hours[time.localtime(ts / 1000).tm_hour] += 1
    streak = 0
    if stamps:
        day_set = {
            time.strftime("%Y-%m-%d", time.localtime(ts / 1000)) for ts in stamps
        }
        cursor = time.localtime(max(stamps) / 1000)
        for _ in range(60):
            key = time.strftime("%Y-%m-%d", cursor)
            if key not in day_set:
                break
            streak += 1
            cursor = time.localtime(time.mktime(cursor) - 86400)

    recent = [
        {
            "win": m["me"]["win"],
            "champion_id": m["me"]["champion_id"],
            "kda": f"{m['me']['kills']}/{m['me']['deaths']}/{m['me']['assists']}",
            "queue": QUEUE_NAMES.get(m["queue_id"], f"模式{m['queue_id']}"),
            "ts": m["end_ms"],
        }
        for m in own[:10]
    ]

    return {
        "qq": binding["qq"],
        "qq_name": qq_name.get(binding["qq"], binding["qq"]),
        "puuid": puuid,
        "source": "live" if matches else "none",
        "riot_id": f"{binding['game_name']}#{binding['tag']}".strip("#"),
        "game_name": binding["game_name"],
        "tag": binding["tag"],
        "rank": rank,
        "rank_text": rank.get("display", "") or ("未定级" if not rank else ""),
        "games": games,
        "wins": wins,
        "losses": games - wins,
        "winrate": winrate,
        "kda": kda,
        "kills": round(kills / games, 1) if games else 0,
        "deaths": round(deaths / games, 1) if games else 0,
        "assists": round(assists / games, 1) if games else 0,
        "champions": champions,
        "champion_pool": champion_pool,
        "queues": queues.most_common(3),
        "recent": recent,
        "first_ts": first_ts,
        "last_ts": last_ts,
        "days": days,
        "last30": last30,
        "streak": streak,
        "hours": hours,
        "teammates": [
            {"qq": qq, "name": qq_name.get(qq, qq), "count": count}
            for qq, count in teammates.most_common(3)
        ],
        "presence": {
            "state": presence.get("state", ""),
            "champion_id": presence.get("champion_id"),
            "queue_id": presence.get("queue_id"),
        }
        if presence
        else {},
        "hexdata": {},
    }


# ---------------- 评分 ----------------


DEFAULT_WEIGHTS = {
    "hex": 0.32,
    "winrate": 0.26,
    "kda": 0.22,
    "team": 0.20,
}

# 三套口径，群主按自己的判断挑一套
SCORE_MODES = {
    "balanced": {
        "label": "均衡",
        "weights": {"hex": 0.32, "winrate": 0.26, "kda": 0.22, "team": 0.20},
    },
    "hex": {
        "label": "海斗分优先",
        "weights": {"hex": 0.55, "winrate": 0.20, "kda": 0.15, "team": 0.10},
    },
    "performance": {
        "label": "临场数据优先",
        "weights": {"hex": 0.10, "winrate": 0.35, "kda": 0.30, "team": 0.25},
    },
}

DIM_LABELS = {
    "hex": "海斗分",
    "winrate": "胜率",
    "kda": "KDA",
    "team": "团队参团",
}


def _dim_values(players: list[dict]) -> dict[str, dict[str, float]]:
    """取出每个人在每个维度上的原始值；没有数据的维度不放进字典。"""
    values: dict[str, dict[str, float]] = {key: {} for key in DEFAULT_WEIGHTS}

    for player in players:
        qq = player["qq"]
        # 要求：没有海斗分也按 0 分参与评分（而不是跳过该维度拿中位分）。
        values["hex"][qq] = _hex_value(player)

        games = player.get("games") or 0
        if player.get("source") in ("index","none"):
            continue
        if games >= 10:
            values["winrate"][qq] = float(player.get("winrate") or 0)
        if games >= 5:
            values["kda"][qq] = float(player.get("kda") or 0)
            values["team"][qq] = float(player.get("assists") or 0)

    return values


def percentile(values: dict[str, float]) -> dict[str, float]:
    """组内百分位：最高 100，最低 0；单人直接 100。"""
    if not values:
        return {}
    ordered = sorted(values.items(), key=lambda item: item[1], reverse=True)
    total = len(ordered)
    if total == 1:
        return {ordered[0][0]: 100.0}
    # 同分同名次：相同数值取相同百分位（按并列组的平均位置），
    # 避免“都没有海斗分”时被随机排成 100/50 造成不公平。
    result: dict[str, float] = {}
    index = 0
    while index < total:
        end = index
        while end + 1 < total and ordered[end + 1][1] == ordered[index][1]:
            end += 1
        position = (index + end) / 2
        pct = round(100 * (total - 1 - position) / (total - 1), 1)
        for offset in range(index, end + 1):
            result[ordered[offset][0]] = pct
        index = end + 1
    return result


def assign_scores(
    players: list[dict],
    mode: str = "balanced",
    adjust: dict[str, float] | None = None,
) -> None:
    """按组内百分位算综合战力。

    官方段位普遍缺失时，用海斗卡里的「折合段位」当段位会变成同一个数字算两遍，
    所以评分只保留海斗分/胜率/KDA/参团四个独立维度；段位和活跃度只作展示。
    缺失维度按中位 50 计，不会因为没抓到数据就垫底。
    """
    weights = dict(SCORE_MODES.get(mode, SCORE_MODES["balanced"])["weights"])
    adjust = adjust or {}
    raw = _dim_values(players)
    pct = {key: percentile(raw[key]) for key in weights}
    weight_sum = sum(weights.values()) or 1.0

    for player in players:
        qq = player["qq"]
        score = 0.0
        dims = []
        for key, weight in weights.items():
            if qq in pct[key]:
                value = pct[key][qq]
                missing = False
                display = raw[key].get(qq)
            else:
                value = 50.0
                missing = True
                display = None
            score += value * weight
            dims.append(
                {
                    "k": DIM_LABELS.get(key, key),
                    "key": key,
                    "pct": round(value, 1),
                    "value": display,
                    "missing": missing,
                    "w": weight,
                }
            )
        score = score / weight_sum
        score += float(adjust.get(qq, 0) or 0)
        player["score"] = round(max(0.0, min(100.0, score)), 1)
        player["dims"] = dims
        player["score_parts"] = [
            {"k": d["k"], "v": d["pct"]} for d in dims if not d["missing"]
        ]
        player["data_coverage"] = sum(1 for d in dims if not d["missing"])
        player["data_total"] = len(dims)


def apply_floors(players: list[dict], floors: dict[str, str] | None = None) -> None:
    """给指定的人一个「隐藏分保底」：至少排进目标档位。

    floors 形如 ``{"10001": "A"}``，A 表示至少要进上等马。
    做法是把分顶到目标档位最后一名的分数之上，再由 assign_tiers 重新分档。
    """
    if not floors or not players:
        return
    total = len(players)
    tier_index = {tier["key"]: idx for idx, tier in enumerate(TIERS)}
    for qq, target in floors.items():
        idx = tier_index.get(str(target).strip().upper())
        if idx is None:
            continue
        target_player = next((p for p in players if str(p.get("qq")) == str(qq)), None)
        if not target_player:
            continue
        _, high = TIERS[idx]["range"]
        # 目标档位的最后一个名次：把分数顶到「该档最后一名 + 0.1」，
        # 自己就会正好补在该档最后一名，而不是抢到靠前的位置。
        last_index = max(0, min(total - 1, math.ceil(total * high) - 1))
        ranked = sorted((p.get("score", 0) for p in players), reverse=True)
        boundary = ranked[last_index] if last_index < len(ranked) else ranked[-1]
        before = target_player.get("score", 0)
        if before < boundary:
            target_player["score"] = round(boundary + 0.1, 1)
            target_player["score_bonus"] = round(target_player["score"] - before, 1)


def parse_adjust(text: str) -> dict[str, float]:
    """解析 ``QQ=+5`` 形式的手动校准表，单条限制在 ±30。"""
    out: dict[str, float] = {}
    for line in (text or "").replace("，", "\n").replace(",", "\n").splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        qq, _, delta = line.partition("=")
        qq, delta = qq.strip(), delta.strip()
        if not qq.isdigit():
            continue
        try:
            out[qq] = max(-30.0, min(30.0, float(delta)))
        except ValueError:
            continue
    return out


def parse_floors(text: str) -> dict[str, str]:
    """解析 ``QQ=档位`` 形式的保底表；档位统一成大写，非法行忽略。"""
    out: dict[str, str] = {}
    valid = {tier["key"] for tier in TIERS}
    for line in (text or "").replace("，", "\n").replace(",", "\n").splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        qq, _, tier = line.partition("=")
        qq, tier = qq.strip(), tier.strip().upper()
        if not qq.isdigit() or tier not in valid:
            continue
        out[qq] = tier
    return out


def can_rank(player: dict) -> bool:
    """Exclude records with only an index or a missing match sample and no score."""
    if "games" not in player and not player.get("source"):
        return player.get("rank_eligible",True)
    return ((player.get("games") or 0)>0 and player.get("source") not in {"index","none"}) or _hex_value(player)>0


def assign_tiers(players: list[dict]) -> None:
    """Rank eligible records and explicitly clear previous results for missing samples."""
    eligible=sorted((p for p in players if can_rank(p)),key=lambda p:p.get("score") or 0,reverse=True)
    total=len(eligible)
    for index, player in enumerate(eligible):
        rank_pct = index / total if total > 1 else 0.0
        for tier in TIERS:
            low, high = tier["range"]
            if low <= rank_pct < high:
                player["tier"] = tier
                break
        else:
            player["tier"] = TIERS[-1]
        player["rank_no"] = index + 1
        player["rank_total"] = total
        player["tier_index"] = TIERS.index(player["tier"])
        player["rank_eligible"]=True
    for player in players:
        if not can_rank(player):
            player.update(rank_eligible=False,rank_no=None,rank_total=total,tier={"key":"?","name":"待定"},tier_index=-1,score=None,dims=[],score_parts=[],titles=[])


# ---------------- 称号 ----------------


def _assist_ratio(player: dict) -> float:
    kills = player.get("kills") or 0
    assists = player.get("assists") or 0
    return assists / max(kills, 0.5)


def _night_share(player: dict) -> float:
    hours = player.get("hours") or []
    total = sum(hours)
    if not total:
        return 0.0
    return sum(hours[0:5]) / total


def _hex_value(player: dict) -> float:
    try:
        return float((player.get("hexdata") or {}).get("score") or 0)
    except (TypeError, ValueError):
        return 0.0


def _champion_share(player: dict) -> float:
    champions = player.get("champions") or []
    games = player.get("games") or 0
    if not champions or not games:
        return 0.0
    return champions[0][1] / games


_METRICS = {
    "winrate": lambda p: p.get("winrate") or 0,
    "kda": lambda p: p.get("kda") or 0,
    "deaths": lambda p: p.get("deaths") or 0,
    "assist": _assist_ratio,
    "hex": _hex_value,
    "active": lambda p: p.get("last30") or 0,
    "night": _night_share,
    "duo": lambda p: (
        (p.get("teammates") or [{}])[0].get("count", 0) if p.get("teammates") else 0
    ),
}


def _top_qqs(
    players: list[dict], metric: str, k: int = 2, bottom: bool = False
) -> set[str]:
    key = _METRICS[metric]
    ordered = sorted(players, key=key, reverse=not bottom)
    picked = [p for p in ordered[:k] if key(p) > 0]
    return {p["qq"] for p in picked}


def make_titles(player: dict, peers: list[dict] | None = None) -> list[str]:
    """按全群相对位置给称号，避免每个人都拿到同一组标签。"""
    peers = peers or [player]
    games = player.get("games") or 0
    if _hex_value(player) <= 0:
        # 没有海斗分：称号固定“唐菜”（不参与其它称号评选）。
        return ["唐菜"]
    qq = player["qq"]
    titles: list[str] = []

    def has(metric: str, k: int = 2, bottom: bool = False) -> bool:
        return qq in _top_qqs(peers, metric, k, bottom)

    if games >= 20 and has("winrate", 2):
        titles.append("上分机器")
    if games >= 20 and has("winrate", 2, bottom=True):
        titles.append("慈善赛点")
    if games >= 10 and has("kda", 2):
        titles.append("人头收割机")
    if games >= 10 and has("deaths", 1):
        titles.append("送头菩萨")
    if games >= 10 and has("assist", 2):
        titles.append("专职做视野")
    if has("hex", 2):
        titles.append("海斗仙人")
    if has("hex", 2, bottom=True):
        titles.append("海斗提款机")
    if has("active", 2):
        titles.append("网瘾钉子户")
    if has("active", 2, bottom=True) and games >= 5:
        titles.append("养老选手")
    if _night_share(player) >= 0.35 and has("night", 2):
        titles.append("夜场之王")
    if _champion_share(player) >= 0.4:
        titles.append("一筋英雄")
    if has("duo", 1):
        titles.append("车队发动机")

    if not titles:
        tier = (player.get("tier") or {}).get("name")
        titles.append(f"{tier}选手" if tier else "普通群友")
    return titles[:3]

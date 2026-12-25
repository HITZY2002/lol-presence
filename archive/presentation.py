"""战力档案的展示层（移植自 astrbot_plugin_lol_archive/main.py 的视图部分）。

原实现是插件的实例方法，依赖 ``self._players`` / ``self._lol_instance()``；
移植后改成显式参数的纯函数：模板上下文与模板变量一一对应，
宿主或 ``ArchiveService`` 负责传入同组玩家（雷达的群平均）和英雄名解析器。
"""

from __future__ import annotations

import logging
import math
import random
import time
from pathlib import Path

from . import rank_themes, rank_view, render, stats, themes

logger = logging.getLogger("lol_presence.archive")

PRESENCE_TEXT = {
    "IN_GAME": "游戏中",
    "ONLINE": "在线",
    "OFFLINE": "离线",
    "UNKNOWN": "状态未知",
    "LOBBY": "在线",
    "MATCHMAKING": "匹配中",
    "CHAMP_SELECT": "选人中",
}


def pct_text(text) -> float | None:
    """把卡片里的 ``"32%"`` 这类百分比文案转成 float。"""
    try:
        return float(str(text).replace("%", ""))
    except (TypeError, ValueError):
        return None


def champion_name(champion_id: int, champions=None) -> str:
    """英雄 ID → 展示名；``champions`` 是宿主 ``ChampionMap`` 之类的目录对象。"""
    if champions is not None:
        try:
            name = champions.display(champion_id)
            if name:
                return str(name)
        except Exception:  # noqa: BLE001 - 目录缺失/未加载时回退数字
            pass
    return f"英雄{champion_id}"


def pick_theme(theme_name: str = "hextech") -> dict:
    """配置成 ``random`` 时每次渲染随机换一套主题。"""
    name = theme_name
    if name in ("", "random"):
        name = random.choice(list(themes.THEMES.keys()))
    return themes.get_theme(name)


def radar_dims(player: dict) -> list[tuple[str, float | None, str, float]]:
    """六维原始值与归一化分（不含海斗隐藏分）。"""
    hexdata = player.get("hexdata") or {}
    has_games = bool(player.get("games")) and player.get("source") not in (
        "index",
        "none",
    )
    dims = [
        (
            "胜率",
            player.get("winrate") if has_games else None,
            "%",
            player.get("winrate") or 0,
        ),
        (
            "KDA",
            player.get("kda") if has_games else None,
            "",
            min(100, (player.get("kda") or 0) / 6 * 100),
        ),
        (
            "场均助攻",
            player.get("assists") if has_games else None,
            "",
            min(100, (player.get("assists") or 0) / 45 * 100),
        ),
        ("伤害", pct_text(hexdata.get("damage")), "%", 0),
        ("承伤", pct_text(hexdata.get("tank")), "%", 0),
        ("经济", pct_text(hexdata.get("gold")), "%", 0),
    ]
    out = []
    for label, raw, unit, pct in dims:
        if label in ("伤害", "承伤", "经济"):
            pct = min(100, (raw or 0) / 40 * 100)
        out.append(
            (label, raw, unit, max(0.0, min(100.0, pct)) if raw is not None else 0.0)
        )
    return out


def radar(player: dict, peers: list[dict] | None = None) -> dict:
    """个人能力雷达：只用对局与海斗数值，不含海斗隐藏分；附带群平均。"""
    dims = radar_dims(player)
    peers = peers or [player]
    others = [radar_dims(p) for p in peers if p.get("qq") != player.get("qq")]
    avg_pcts = []
    for i in range(len(dims)):
        values = [d[i][3] for d in others if d[i][1] is not None]
        avg_pcts.append(sum(values) / len(values) if values else None)

    size, cx, cy, radius = 300, 150, 150, 88
    axes, points, avg_points, ring_polys, table = [], [], [], [], []
    for i, (label, raw, unit, pct) in enumerate(dims):
        angle = math.radians(-90 + i * 60)
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        points.append(
            f"{cx + radius * (pct or 0) / 100 * cos_a:.1f},"
            f"{cy + radius * (pct or 0) / 100 * sin_a:.1f}"
        )
        avg_points.append(
            f"{cx + radius * (avg_pcts[i] or 0) / 100 * cos_a:.1f},"
            f"{cy + radius * (avg_pcts[i] or 0) / 100 * sin_a:.1f}"
        )
        axes.append(
            {
                "label": "助攻" if label == "场均助攻" else label,
                "px": round(cx + radius * cos_a, 1),
                "py": round(cy + radius * sin_a, 1),
                "tx": round(cx + (radius + 22) * cos_a, 1),
                "ty": round(cy + (radius + 20) * sin_a, 1),
                "anchor": "start"
                if cos_a > 0.3
                else ("end" if cos_a < -0.3 else "middle"),
            }
        )
        value_text = (
            "—"
            if raw is None
            else (f"{raw:.2f}" if label == "KDA" else f"{raw:.1f}{unit}")
        )
        table.append({"label": label, "value": value_text})
    for ratio in (0.33, 0.66, 1.0):
        pts = []
        for i in range(6):
            angle = math.radians(-90 + i * 60)
            pts.append(
                f"{cx + radius * ratio * math.cos(angle):.1f},"
                f"{cy + radius * ratio * math.sin(angle):.1f}"
            )
        ring_polys.append(" ".join(pts))
    return {
        "size": size,
        "cx": cx,
        "cy": cy,
        "rings": ring_polys,
        "axes": axes,
        "poly": " ".join(points) if any(d[1] is not None for d in dims) else "",
        "avg_poly": " ".join(avg_points)
        if any(p is not None for p in avg_pcts)
        else "",
        "dims": table,
    }


def _avatar_url(qq: str, size: int) -> str:
    qq = str(qq or "")
    return f"https://q1.qlogo.cn/g?b=qq&nk={qq}&s={size}" if qq.isdigit() else ""


def card_context(
    player: dict,
    group_name: str = "",
    *,
    peers: list[dict] | None = None,
    width: int = 900,
    theme_name: str = "ionia",
    champions=None,
    max_games: int = 100,
    mascot_dir: str | Path | None = None,
) -> dict:
    """``templates/lol_card.html`` 的模板上下文。"""
    eligible=stats.can_rank(player)
    if not eligible:
        player={**player,"rank_no":None,"score":None,"dims":[],"titles":[]}
    pool = []
    for item in player.get("champion_pool") or []:
        cid = int(item.get("champion_id") or 0)
        pool.append(
            {
                "name": champion_name(cid, champions),
                "icon": f"https://cdn.communitydragon.org/latest/champion/{cid}/square",
                "games": item.get("games", 0),
                "winrate": item.get("winrate", 0),
            }
        )
    hours = render.hour_bars(player.get("hours") or [0] * 24)
    presence = player.get("presence") or {}
    presence_text = PRESENCE_TEXT.get(presence.get("state", ""), "")
    if presence.get("champion_id"):
        presence_text += f" · {champion_name(int(presence['champion_id']), champions)}"
    theme = rank_themes.get_theme(theme_name)
    tier = player.get("tier") or stats.TIERS[-1]
    tier_key = tier.get("key", "D")
    mascot = None
    if theme["key"] == "ai_moe":
        if tier_key not in rank_view.MASCOT_FILES or tier_key == "X":
            tier_key = "D"
        mascot = rank_view.load_mascot(
            tier_key,
            Path(mascot_dir) if mascot_dir is not None else rank_view.DEFAULT_MASCOTS,
        )
    recent = [
        {**match, "name": champion_name(match.get("champion_id") or 0, champions)}
        for match in (player.get("recent") or [])[:10]
    ]
    # The service orders matches from newest to oldest. This streak is
    # intentionally limited to the visible sample, not the lifetime record.
    streak = 0
    for match in recent:
        if match.get("win") != recent[0].get("win"):
            break
        streak += 1
    recent_wins = sum(bool(m.get("win")) for m in recent)
    peak = max(range(len(hours)), key=lambda i: hours[i]["count"], default=None)
    qq = str(player.get("qq") or "")
    qq_name = str(player.get("qq_name") or "").strip()
    source = player.get("source")
    return {
        "width": max(640, width),
        "eligible":eligible,
        "theme": theme,
        "cover_url": rank_view.load_cover(theme["key"]),
        "use_crew": mascot
        and (not mascot_dir or Path(mascot_dir) == rank_view.DEFAULT_MASCOTS),
        "laurel": (
            rank_view.load_cover("crest-" + theme["key"])
            or rank_view.load_cover("laurel")
        )
        if player.get("rank_no") in (1, 2, 3)
        else None,
        "mascot": mascot,
        "radar": radar(player, peers),
        "group_name": group_name or "本群",
        "player": player,
        "tier": tier,
        "avatar_url": _avatar_url(qq, 100),
        "qq_name": qq_name if qq_name != qq else "",
        "rank": rank_view.clean_rank(player),
        "sample_limit": max_games,
        "has_games": bool(player.get("games")) and source not in ("index", "none"),
        "source_label": {
            "live": "对局明细",
            "index": "仅历史索引",
            "none": "暂无战绩",
        }.get(source, "战绩样本"),
        "pool": pool,
        "recent": recent,
        "recent_wins": recent_wins,
        "recent_losses": len(recent) - recent_wins,
        "streak": streak,
        "peak_hour": f"{peak:02d}:00"
        if peak is not None and hours[peak]["count"]
        else "",
        "hours": hours,
        "presence_text": presence_text.strip(" ·"),
        "first_play": render.fmt_ts(player.get("first_ts")),
        "last_play": render.fmt_ts(player.get("last_ts")),
        "generated_text": "生成于 " + time.strftime("%Y-%m-%d %H:%M"),
    }


def rank_context(
    players: list[dict],
    group_name: str = "",
    *,
    width: int = 900,
    theme_name: str = "hextech",
    max_games: int = 100,
) -> dict:
    """``templates/lol_rank.html`` 的模板上下文。"""
    players = sorted(players, key=lambda p: p.get("rank_no") or 999999)
    bands = []
    for tier in stats.TIERS:
        count = sum(
            1 for p in players if (p.get("tier") or {}).get("key") == tier["key"]
        )
        bands.append({**tier, "count": count})
    rows = []
    for player in players:
        hexdata = player.get("hexdata") or {}
        rows.append(
            {
                **player,
                "name": player.get("qq_name") or player["qq"],
                "avatar_url": _avatar_url(player["qq"], 100),
                "hexdata_score": hexdata.get("score") or "",
            }
        )
    theme = pick_theme(theme_name)
    return {
        "width": width,
        "theme": theme,
        "theme_css": themes.css_vars(theme),
        "group_name": group_name,
        "total": len(players),
        "max_games": max_games,
        "bands": bands,
        "players": rows,
        "podium": [
            {**row, "medal": medal, "place": index + 1}
            for index, (row, medal) in enumerate(zip(rows[:3], ("1", "2", "3")))
        ],
        "generated_text": time.strftime("%Y-%m-%d %H:%M"),
    }

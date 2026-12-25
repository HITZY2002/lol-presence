"""战力榜展示层：把 players 数据装配成 1080px 长图模板上下文。

与旧版 ``presentation.rank_context`` 的区别：
* 公共布局只依赖这里产出的字段，主题包只管 CSS；
* Top3 与梯队列表严格去重；
* 段位拆成主副两行、场次异常角标、能量条宽度等都在这里算好，模板不做逻辑。
"""

from __future__ import annotations

import base64
import io
import math
import re
import time
import unicodedata
from functools import lru_cache
from pathlib import Path

from . import rank_themes, stats

CANVAS_WIDTH = 1080
DEFAULT_MASCOTS = Path(__file__).resolve().parents[1] / "assets" / "ai_mascots"
RANK_COVERS = DEFAULT_MASCOTS.with_name("rank_covers")

MASCOT_FILES = {
    "S": "gpt_dragon",
    "A": "gemini_hakimi",
    "B": "deepseek_whale",
    "C": "claude_poet",
    "D": "doubao_worker",
    "X": "guest",
}

MASCOT_LABEL = {
    "S": "龙娘 GPT",
    "A": "哈基米 Gemini",
    "B": "大肥鱼 DeepSeek",
    "C": "小克 Claude",
    "D": "豆包 / 外包苦力",
    "X": "客串看板",
}

MASCOT_STICKER = {
    "S": "龙娘认证 · 满血天花板",
    "A": "哈基米 · 调理完毕",
    "B": "蓝色大肥鱼 · 先去吃饭",
    "C": "小克 · 温柔叹气",
    "D": "最直白道歉 / 外包牛马",
    "X": "",
}

# 素材缺失时的内联 SVG 兜底（Q 版徽章，绝不出现裂图/空框）。
MASCOT_SVG = {
    "S": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<circle cx="32" cy="32" r="30" fill="#E9FBF5" stroke="#10A37F" stroke-width="2"/>
<path d="M18 20 L24 8 L28 20" fill="#10A37F"/><path d="M46 20 L40 8 L36 20" fill="#10A37F"/>
<circle cx="32" cy="34" r="16" fill="#FFFFFF" stroke="#181D31" stroke-width="2"/>
<circle cx="26" cy="32" r="2.2" fill="#181D31"/><circle cx="38" cy="32" r="2.2" fill="#181D31"/>
<path d="M25 40 Q32 45 39 40" fill="none" stroke="#10A37F" stroke-width="2" stroke-linecap="round"/>
<path d="M14 12 L18 16 M50 12 L46 16" stroke="#F5C451" stroke-width="2"/></svg>""",
    "A": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="gm" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#4E86F7"/><stop offset=".55" stop-color="#9B72CB"/><stop offset="1" stop-color="#E66694"/></linearGradient></defs>
<circle cx="32" cy="32" r="30" fill="#EEF3FF" stroke="url(#gm)" stroke-width="2"/>
<path d="M18 24 L14 8 L26 18" fill="#9B72CB"/><path d="M46 24 L50 8 L38 18" fill="#E66694"/>
<circle cx="32" cy="35" r="15" fill="#FFFFFF" stroke="#181D31" stroke-width="2"/>
<circle cx="27" cy="34" r="2" fill="#181D31"/><circle cx="37" cy="34" r="2" fill="#181D31"/>
<path d="M27 41 Q32 44 37 41" fill="none" stroke="#E66694" stroke-width="2" stroke-linecap="round"/>
<path d="M52 16 L54 20 L58 22 L54 24 L52 28 L50 24 L46 22 L50 20Z" fill="#FFE135"/></svg>""",
    "B": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<circle cx="32" cy="32" r="30" fill="#EAF0FF" stroke="#3B66F5" stroke-width="2"/>
<path d="M8 38 Q18 28 28 34 Q38 40 46 32 Q56 24 60 34 Q56 48 32 48 Q12 48 8 38Z" fill="#3B66F5" opacity=".9"/>
<circle cx="25" cy="36" r="2.2" fill="#181D31"/><circle cx="39" cy="36" r="2.2" fill="#181D31"/>
<path d="M27 42 Q32 45 37 42" fill="none" stroke="#181D31" stroke-width="2" stroke-linecap="round"/>
<path d="M32 20 Q36 12 44 14" fill="none" stroke="#5CE1E6" stroke-width="3" stroke-linecap="round"/>
<path d="M14 24 Q18 20 22 24" fill="none" stroke="#5CE1E6" stroke-width="2.4" stroke-linecap="round"/></svg>""",
    "C": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<circle cx="32" cy="32" r="30" fill="#FDF1EC" stroke="#D97757" stroke-width="2"/>
<circle cx="32" cy="36" r="15" fill="#FFFFFF" stroke="#181D31" stroke-width="2"/>
<path d="M22 24 Q32 12 42 24" fill="none" stroke="#D97757" stroke-width="3" stroke-linecap="round"/>
<circle cx="27" cy="35" r="2" fill="#181D31"/><circle cx="37" cy="35" r="2" fill="#181D31"/>
<path d="M28 42 Q32 44 36 42" fill="none" stroke="#D97757" stroke-width="1.8" stroke-linecap="round"/>
<path d="M12 46 Q20 34 30 44" fill="none" stroke="#D97757" stroke-width="2" stroke-linecap="round" opacity=".7"/>
<path d="M46 18 L52 14" stroke="#D97757" stroke-width="2"/></svg>""",
    "D": """<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
<circle cx="32" cy="32" r="30" fill="#FFF6F8" stroke="#FF3366" stroke-width="2"/>
<path d="M14 16 L50 16" stroke="#181D31" stroke-width="4"/>
<path d="M18 16 L14 26 L22 22Z" fill="#FFE135" stroke="#181D31" stroke-width="1.4"/>
<circle cx="32" cy="38" r="14" fill="#FFFFFF" stroke="#181D31" stroke-width="2"/>
<path d="M26 34 L30 36 M38 34 L34 36" stroke="#181D31" stroke-width="2" stroke-linecap="round"/>
<path d="M27 44 Q32 41 37 44" fill="none" stroke="#FF3366" stroke-width="2" stroke-linecap="round"/>
<path d="M22 48 L18 56 M42 48 L46 56" stroke="#FF3366" stroke-width="2" stroke-linecap="round" opacity=".6"/></svg>""",
}


def _get(player: dict, key: str, default=None):
    value = player.get(key, default)
    return default if value is None else value


def clean_rank(player: dict) -> dict:
    """段位文案清洗：主行段位名 + 副行 TOP 占比，零省略号。"""
    text = str(player.get("rank_text") or "").strip()
    rank = player.get("rank") or {}
    if isinstance(rank, dict) and rank.get("display"):
        text = text or str(rank.get("display"))
    if not text:
        return {"main": "未定级", "sub": "--"}
    cleaned = (
        text.replace("≈", "")
        .replace("约", "")
        .replace("～", "")
        .replace("~", "")
        .replace("当前", "")
        .strip()
    )
    parts = [part.strip() for part in re.split(r"[·|,，]", cleaned) if part.strip()]
    main = parts[0] if parts else ""
    sub = ""
    joined = " ".join(parts[1:]) if len(parts) > 1 else ""
    match = re.search(r"(?:前|TOP)\s*([\d.]+)\s*%", joined or cleaned, re.I)
    if match:
        value = match.group(1).rstrip(".")
        sub = f"TOP {value}%"
    if not main or any(
        label in main for label in ("未定级", "暂无", "未排位", "无段位")
    ):
        return {"main": "未定级", "sub": "--"}
    main = re.sub(r"(?:前|TOP)\s*[\d.]+\s*%.*$", "", main, flags=re.I)
    main = re.sub(r"\s*\d+\s*(?:LP|胜点).*$", "", main, flags=re.I).strip()
    main = unicodedata.normalize("NFKC", main)
    division = re.fullmatch(
        r"(黑铁|青铜|白银|黄金|铂金|翡翠|钻石|大师|宗师|王者)\s*([1-4]|IV|III|II|I)",
        main,
    )
    if division:
        tier, level = division.groups()
        main = f"{tier} {('I', 'II', 'III', 'IV')[int(level) - 1] if level.isdigit() else level}"
    return {"main": main, "sub": sub or "--"}


def _avatar(qq: str) -> str:
    return f"https://q1.qlogo.cn/g?b=qq&nk={qq}&s=100" if qq.isdigit() else ""


def _hai(player: dict) -> str:
    hexdata = player.get("hexdata") or {}
    value = hexdata.get("score")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "--"
    return f"{number:.0f}" if math.isfinite(number) else "--"


def _games_badge(player: dict, max_games: int) -> str:
    games = int(player.get("games") or 0)
    if player.get("games") is not None and games < max_games:
        return f"[{games}局]"
    return ""


def _win_class(player: dict) -> str:
    try:
        winrate = float(player.get("winrate") or 0)
    except (TypeError, ValueError):
        return "win-mid"
    if winrate >= 55:
        return "win-good"
    if winrate <= 49:
        return "win-low"
    return "win-mid"


def _clamp_bar(score) -> str:
    try:
        value = float(score)
    except (TypeError, ValueError):
        value = 0.0
    value = max(6.0, min(100.0, value))
    return f"{value:.1f}%"


def load_mascot(tier_key: str, mascot_dir: Path | None) -> dict:
    """Embed a verified local PNG, or use the matching vector portrait.

    Args:
        tier_key: The S–D tier assigned to the mascot.
        mascot_dir: Directory with optional raster portraits.

    Returns:
        Portrait data and a source indicator for the template and QA.
    """
    svg = (
        MASCOT_SVG.get(tier_key, "")
        .replace('id="gm"', 'id="mascot-gm-{id}"')
        .replace("url(#gm)", "url(#mascot-gm-{id})")
    )
    uri = None
    if mascot_dir is not None:
        candidate = mascot_dir / (MASCOT_FILES[tier_key] + ".png")
        try:
            from PIL import Image

            with candidate.open("rb") as handle:
                data = handle.read(4 * 1024 * 1024 + 1)
            if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) <= 4 * 1024 * 1024:
                with Image.open(io.BytesIO(data)) as image:
                    if (
                        image.format == "PNG"
                        and min(image.size) > 100
                        and max(image.size) <= 4096
                    ):
                        image.verify()
                        with Image.open(io.BytesIO(data)) as original:
                            original.thumbnail((320, 560))
                            packed = io.BytesIO()
                            original.save(packed, format="PNG")
                        uri = "data:image/png;base64," + base64.b64encode(
                            packed.getvalue()
                        ).decode("ascii")
        except (ImportError, OSError, ValueError, SyntaxError):
            pass
    return {
        "key": tier_key,
        "svg": svg,
        "img": uri,
        "label": MASCOT_LABEL[tier_key],
        "sticker": MASCOT_STICKER[tier_key],
        "source": "local" if uri else "svg",
    }


@lru_cache(maxsize=16)
def load_cover(theme_key: str) -> str | None:
    """Return an embedded cover from the built-in seven-theme set."""
    if (
        theme_key in rank_themes.THEMES
        or theme_key in {"beacon", "laurel"}
        or (theme_key.startswith("crest-") and theme_key[6:] in rank_themes.THEMES)
    ):
        try:
            with (RANK_COVERS / f"{theme_key}.webp").open("rb") as handle:
                cover = handle.read(1024 * 1024 + 1)
            if (
                len(cover) <= 1024 * 1024
                and cover[:4] == b"RIFF"
                and cover[8:12] == b"WEBP"
            ):
                return "data:image/webp;base64," + base64.b64encode(cover).decode(
                    "ascii"
                )
        except OSError:
            pass
    return None


def build_rank_context(
    players: list[dict],
    group_name: str = "",
    *,
    width: int = 1080,
    theme_name: str = "ionia",
    max_games: int = 100,
    mascot_dir: str | Path | None = None,
) -> dict:
    """装配 1080px 战力榜长图上下文（Top3 领奖台 + 4 名之后梯队列表）。"""
    theme = rank_themes.get_theme(theme_name)
    cover_url = load_cover(theme["key"])
    ordered=sorted((p for p in players if stats.can_rank(p)),key=lambda p:p.get("rank_no") or 999999)
    unranked=[p for p in players if not stats.can_rank(p)]
    total=len(ordered)
    tier_color = {tier["key"]: tier["color"] for tier in stats.TIERS}
    tier_name = {tier["key"]: tier["name"] for tier in stats.TIERS}

    def row(player: dict, index: int) -> dict:
        rank = clean_rank(player)
        titles = [str(t) for t in (player.get("titles") or []) if str(t).strip()]
        tier = player.get("tier") or {}
        key = str(tier.get("key") or "D")
        if key not in tier_name:
            key = "D"
        nickname = str(player.get("qq_name") or "").strip()
        if not nickname or nickname == str(player.get("qq")):
            nickname = player.get("game_name") or "召唤师"
        has_games = bool(player.get("games")) and player.get("source") not in (
            "none",
            "index",
        )
        wr = player.get("winrate") if has_games else None
        kda = player.get("kda") if has_games else None
        return {
            "qq": player.get("qq"),
            "player_key": index,
            "name": nickname,
            "stale": bool(player.get("stale")),
            "has_games": has_games,
            "estimated": bool(player.get("rank_fallback")),
            "game_name": player.get("game_name") or "",
            "tag": player.get("tag") or "",
            "avatar_url": _avatar(str(player.get("qq") or "")),
            "title": titles[0] if titles else "",
            "titles": titles,
            "score": player.get("score", 0),
            "score_text": "待定"
            if not player.get("rank_eligible", True)
            else f"{float(player.get('score') or 0):.1f}",
            "bar": ""
            if not player.get("rank_eligible", True)
            else _clamp_bar(player.get("score")),
            "winrate": player.get("winrate") or 0,
            "winrate_text": f"{float(wr):.1f}%" if wr is not None else "—",
            "win_class": _win_class(player) if wr is not None else "win-mid",
            "kda": f"{float(kda):.2f}" if kda is not None else "—",
            "rank_main": rank["main"],
            "rank_sub": rank["sub"],
            "hai": _hai(player),
            "games": int(player.get("games") or 0),
            "games_badge": _games_badge(player, max_games),
            "tier_key": key,
            "tier_name": tier.get("name") or tier_name.get(key, ""),
            "tier_color": tier.get("color") or tier_color.get(key, "#888"),
            "rank_no": index,
            "rank_eligible": bool(player.get("rank_eligible", True)),
            "rank_total": int(player.get("rank_total") or total),
        }

    rows = [row(player, index) for index, player in enumerate(ordered, 1)]
    podium = rows[:3]
    medal_text = {1: "1", 2: "2", 3: "3"}
    for item in podium:
        item["medal"] = medal_text.get(item["rank_no"], "")
        item["place_key"] = f"p{item['rank_no']}"

    if len(podium) >= 3:
        podium_order = [podium[1], podium[0], podium[2]]  # 2 - 1 - 3 错落
    else:
        podium_order = list(podium)
    podium_keys = {item["player_key"] for item in podium}
    portrait_dir = (
        (Path(mascot_dir) if mascot_dir is not None else DEFAULT_MASCOTS)
        if theme["key"] == "ai_moe"
        else None
    )
    groups = []
    for tier in stats.TIERS:
        key = tier["key"]
        tier_all = [item for item in rows if item["tier_key"] == key]
        rest = [item for item in tier_all if item["player_key"] not in podium_keys]
        note = ""
        if key == "S" and tier_all and not rest:
            note = f"S · 天马 — 全员已登顶领奖台（{len(tier_all)}人）"
        groups.append(
            {
                "key": key,
                "name": tier["name"],
                "color": tier["color"],
                "color2": tier.get("color2") or tier["color"],
                "count": len(tier_all),
                "players": rest,
                "note": note,
                "mascot": load_mascot(key, portrait_dir),
                "hollow": "HOLLOWED" if key == "D" else "",
            }
        )

    # Read the actual scoring snapshot, including custom modes and old caches.
    active = next((p.get("dims") for p in ordered if p.get("dims")), [])
    scored = {d["key"]: d["w"] for d in active if d.get("key") and "w" in d}
    if scored.keys() != stats.DEFAULT_WEIGHTS.keys():
        scored = stats.DEFAULT_WEIGHTS
    weights = [
        {"name": stats.DIM_LABELS[k], "value": round(scored[k] * 100), "color": color}
        for k, color in zip(
            stats.DEFAULT_WEIGHTS,
            ("#3B66F5", "#4E86F7", "#10A37F", "#FF3366"),
            strict=True,
        )
    ]
    return {
        "width": CANVAS_WIDTH,
        "theme": theme,
        "cover_url": cover_url,
        "laurel": load_cover("crest-" + theme["key"]) or load_cover("laurel"),
        "use_crew": portrait_dir == DEFAULT_MASCOTS,
        "with_games": sum(p["has_games"] for p in rows),
        "stale_count": sum(p["stale"] for p in rows),
        "has_estimates": any(p["estimated"] for p in rows),
        "group_name": group_name or "本群",
        "total": total,
        "waiting":[{**row(p,i),"title":"","titles":[]} for i,p in enumerate(unranked,total+1)],
        "max_games": max_games,
        "generated_text": time.strftime("%Y-%m-%d %H:%M"),
        "podium": podium,
        "podium_order": podium_order,
        "groups": groups,
        "guest": load_mascot("X", portrait_dir),
        "has_tier_rows": any(group["players"] for group in groups),
        "weights": weights,
        "weights_total": sum(item["value"] for item in weights),
        "footer_formula": "海斗缺分按 0 排序，其他缺项按 50 计。参团参考场均助攻。",
        "footer_command": "/lol档案 @某人 看单人详情",
        "tier_legend": [
            {"key": tier["key"], "name": tier["name"], "color": tier["color"]}
            for tier in stats.TIERS
        ],
        # 旧模板兼容字段
        "rows": rows,
        "bands": [
            {
                "key": tier["key"],
                "name": tier["name"],
                "color": tier["color"],
                "count": sum(1 for item in rows if item["tier_key"] == tier["key"]),
            }
            for tier in stats.TIERS
        ],
    }

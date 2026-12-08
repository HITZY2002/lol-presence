"""LOL 战力榜：7 套高风格化主题包（与公共布局解耦）。

Palette and editorial labels for the shared scoreboard template.
Visual styling is in templates/rank/themes.css.
"""

from __future__ import annotations

THEME_KEYS = [
    "ionia",
    "demacia",
    "darksouls",
    "ai_moe",
    "arcane",
    "horseracing",
    "vct",
]

# 旧主题名 -> 新主题（保持向后兼容）
LEGACY = {
    "hextech": "arcane",
    "atri": "ai_moe",
    "bluearchive": "ai_moe",
    "art_nouveau": "ionia",
    "retro_futurism": "vct",
    "miku": "ai_moe",
    "random": "random",
}

FONT_SANS = (
    '"Noto Sans SC","Source Han Sans SC","PingFang SC","Microsoft YaHei",sans-serif'
)
FONT_SERIF = '"Noto Serif SC","Source Han Serif SC","Songti SC","SimSun",serif'
FONT_NUM = '"DIN Alternate","Barlow Condensed","Bahnschrift","JetBrains Mono","Consolas",monospace'


def _base_vars(over: dict | None = None) -> dict:
    base = {
        "--font-sans": FONT_SANS,
        "--font-serif": FONT_SERIF,
        "--font-num": FONT_NUM,
        "--text": "#F3EFE6",
        "--muted": "#93A4AE",
        "--bg": "#0A1014",
        "--panel": "rgba(17,26,33,.90)",
        "--panel2": "rgba(20,31,40,.72)",
        "--line": "rgba(214,181,114,.24)",
        "--line-strong": "#D6B572",
        "--gold": "#D6B572",
        "--gold2": "#F0D9A2",
        "--accent": "#E86396",
        "--accent2": "#38C6B6",
        "--win": "#7ADFAE",
        "--lose": "#C9D0D6",
        "--radius": "10px",
        "--tier-s": "#E2C275",
        "--tier-s2": "#E86396",
        "--tier-a": "#38C6B6",
        "--tier-b": "#5A8EC9",
        "--tier-c": "#7A8994",
        "--tier-d": "#C94A58",
        "--row-h": "54px",
        "--anchor-w": "88px",
        "--stack1": "#38C6B6",
        "--stack2": "#E2C275",
        "--stack3": "#5A8EC9",
        "--stack4": "#C94A58",
    }
    base.update(over or {})
    return base


THEMES: dict[str, dict] = {}

# ---------------- 1. ionia ----------------
THEMES["ionia"] = {
    "label": "艾欧尼亚 · 灵花墨影",
    "desc": "东方暗黑奇幻电竞",
    "mascot": "灵花",
    "vars": _base_vars(),
}

# ---------------- 2. demacia ----------------
THEMES["demacia"] = {
    "label": "德玛西亚 · 禁魔白石",
    "desc": "高对比亮色建筑史诗",
    "mascot": "圣剑",
    "vars": _base_vars(
        {
            "--bg": "#EFECE6",
            "--text": "#121B2B",
            "--muted": "#5B677B",
            "--panel": "#FAF9F6",
            "--panel2": "rgba(255,255,255,.92)",
            "--line": "#D4CEBF",
            "--line-strong": "#B89246",
            "--gold": "#B89246",
            "--gold2": "#DFC178",
            "--accent": "#0F1C34",
            "--accent2": "#1E56A0",
            "--win": "#1E56A0",
            "--lose": "#8A93A3",
            "--radius": "2px",
            "--tier-s": "#B89246",
            "--tier-s2": "#DFC178",
            "--tier-a": "#1E56A0",
            "--tier-b": "#4A75A8",
            "--tier-c": "#7C8694",
            "--stack1": "#B89246",
            "--stack2": "#1E56A0",
            "--stack3": "#DFC178",
            "--stack4": "#B83B3B",
            "--tier-d": "#B83B3B",
        }
    ),
}

# ---------------- 3. darksouls ----------------
THEMES["darksouls"] = {
    "label": "黑暗之魂 · 传火余烬",
    "desc": "哥特暗黑魂系 HUD",
    "mascot": "篝火",
    "vars": _base_vars(
        {
            "--bg": "#090808",
            "--text": "#E5DEC9",
            "--muted": "#8E8578",
            "--panel": "#141211",
            "--panel2": "rgba(20,18,17,.94)",
            "--line": "#5A4A36",
            "--line-strong": "#B88B4A",
            "--gold": "#B88B4A",
            "--gold2": "#D4A459",
            "--accent": "#E06224",
            "--accent2": "#C89B54",
            "--win": "#C8B98F",
            "--lose": "#7D7264",
            "--radius": "0",
            "--tier-s": "#E06224",
            "--tier-s2": "#D4A459",
            "--tier-a": "#C89B54",
            "--tier-b": "#7D8E9F",
            "--tier-c": "#6E6860",
            "--stack1": "#E06224",
            "--stack2": "#C89B54",
            "--stack3": "#7D8E9F",
            "--stack4": "#9A2B2B",
            "--tier-d": "#9A2B2B",
        }
    ),
}

# ---------------- 4. ai_moe ----------------
THEMES["ai_moe"] = {
    "label": "AI 娘化天团 · 机能战力板",
    "desc": "中文互联网 AI 二游机能",
    "mascot": "AI",
    "vars": _base_vars(
        {
            "--bg": "#F3F6FB",
            "--text": "#181D31",
            "--muted": "#5B6478",
            "--panel": "#FFFFFF",
            "--panel2": "rgba(255,255,255,.94)",
            "--line": "#181D31",
            "--line-strong": "#181D31",
            "--gold": "#10A37F",
            "--gold2": "#FFE135",
            "--accent": "#FF3366",
            "--accent2": "#4E86F7",
            "--win": "#10A37F",
            "--lose": "#7A8398",
            "--radius": "10px",
            "--tier-s": "#10A37F",
            "--tier-s2": "#F5C451",
            "--tier-a": "#4E86F7",
            "--tier-b": "#3B66F5",
            "--tier-c": "#D97757",
            "--stack1": "#3B66F5",
            "--stack2": "#4E86F7",
            "--stack3": "#10A37F",
            "--stack4": "#FF3366",
            "--tier-d": "#FF3366",
        }
    ),
}

# ---------------- 5. arcane ----------------
THEMES["arcane"] = {
    "label": "皮城与祖安 · 海克斯双城",
    "desc": "海克斯微光双城终端",
    "mascot": "海克斯",
    "vars": _base_vars(
        {
            "--bg": "#091320",
            "--text": "#F2F6F5",
            "--muted": "#8FA3A6",
            "--panel": "#111E2E",
            "--panel2": "rgba(17,30,46,.92)",
            "--line": "rgba(200,155,60,.35)",
            "--line-strong": "#C89B3C",
            "--gold": "#C89B3C",
            "--gold2": "#F0D89A",
            "--accent": "#0AC8B9",
            "--accent2": "#E62E9D",
            "--win": "#32E875",
            "--lose": "#93A3A6",
            "--radius": "6px",
            "--tier-s": "#C89B3C",
            "--tier-s2": "#0AC8B9",
            "--tier-a": "#28B5E8",
            "--tier-b": "#A67C52",
            "--tier-c": "#32E875",
            "--stack1": "#0AC8B9",
            "--stack2": "#28B5E8",
            "--stack3": "#C89B3C",
            "--stack4": "#32E875",
            "--tier-d": "#E62E9D",
        }
    ),
}

# ---------------- 6. horseracing ----------------
THEMES["horseracing"] = {
    "label": "港式《马经》战力日报",
    "desc": "复古赛马场赔率头版",
    "mascot": "头马",
    "vars": _base_vars(
        {
            "--bg": "#F2EBD9",
            "--text": "#171717",
            "--muted": "#5C574D",
            "--panel": "#FAF6EC",
            "--panel2": "rgba(250,246,236,.95)",
            "--line": "#171717",
            "--line-strong": "#171717",
            "--gold": "#C42B1C",
            "--gold2": "#8F1D14",
            "--accent": "#C42B1C",
            "--accent2": "#165B33",
            "--win": "#165B33",
            "--lose": "#5C574D",
            "--radius": "0",
            "--tier-s": "#C42B1C",
            "--tier-s2": "#8F1D14",
            "--tier-a": "#165B33",
            "--tier-b": "#1E4D7B",
            "--tier-c": "#6B5E4F",
            "--stack1": "#165B33",
            "--stack2": "#1E4D7B",
            "--stack3": "#C42B1C",
            "--stack4": "#6B5E4F",
            "--tier-d": "#8F1D14",
        }
    ),
}

# ---------------- 7. vct ----------------
THEMES["vct"] = {
    "label": "VCT · 赛事转播 HUD",
    "desc": "硬核竞技转播台",
    "mascot": "准星",
    "vars": _base_vars(
        {
            "--bg": "#0F1923",
            "--text": "#ECE8E1",
            "--muted": "#8B978F",
            "--panel": "#172430",
            "--panel2": "rgba(23,36,48,.94)",
            "--line": "rgba(236,232,225,.14)",
            "--line-strong": "#FF4655",
            "--gold": "#FF4655",
            "--gold2": "#ECE8E1",
            "--accent": "#FF4655",
            "--accent2": "#38BDF8",
            "--win": "#7EE787",
            "--lose": "#8B978F",
            "--radius": "0",
            "--tier-s": "#FF4655",
            "--tier-s2": "#ECE8E1",
            "--tier-a": "#ECE8E1",
            "--tier-b": "#38BDF8",
            "--tier-c": "#64748B",
            "--stack1": "#FF4655",
            "--stack2": "#ECE8E1",
            "--stack3": "#38BDF8",
            "--stack4": "#64748B",
            "--tier-d": "#991B1B",
        }
    ),
}


EDITION_FIELDS = ("code", "subtitle", "places", "list_title", "power_label", "warning")
EDITIONS = {
    "ionia": (
        "01 / IONIA",
        "SPIRIT BLOSSOM · RANKING SCROLL",
        ("灵榜魁首", "次席", "探花"),
        "灵花梯队",
        "灵力 / POWER",
        "绛痕",
    ),
    "demacia": (
        "02 / DEMACIA",
        "THE PETRICITE HALL · ROYAL REGISTER",
        ("御前魁首", "银盾席", "铜翼席"),
        "王国武勋名册",
        "武勋 / POWER",
        "警戒",
    ),
    "darksouls": (
        "03 / LORDRAN",
        "CONFLAGRATION REGISTER · AGE OF FIRE",
        ("传火者", "太阳骑士", "暗月之剑"),
        "灰烬石碑",
        "EMBER / 战力",
        "HOLLOWED",
    ),
    "ai_moe": (
        "04 / AI MOE",
        "MODEL ARENA · COMPUTE BENCHMARK",
        ("满血天花板", "次级算力", "三号机"),
        "算力分档",
        "POWER / 算力",
        "",
    ),
    "arcane": (
        "05 / PILTOVER",
        "HEXTECH REGISTRY · PILTOVER ↔ ZAUN",
        ("海克斯核心", "上城议席", "工坊精英"),
        "双城实验记录",
        "晶核 / POWER",
        "UNDERCITY",
    ),
    "horseracing": (
        "06 / 馬經",
        "HONG KONG RACING FORM · 頭版特刊",
        ("頭馬大熱", "二馬追勢", "三馬入位"),
        "五檔賽果",
        "戰力指數",
        "",
    ),
    "vct": (
        "07 / ON AIR",
        "MATCH-SAMPLE // 100G · POWER RANKINGS",
        ("CHAMPION", "RUNNER-UP", "THIRD PLACE"),
        "转播积分板",
        "POWER RATING",
        "ELIMINATED",
    ),
}


def resolve_theme(name: str | None) -> str:
    """把外部传入的主题名解析为合法主题键（默认 ionia，兼容旧主题名）。"""
    key = str(name or "ionia").strip().lower()
    key = LEGACY.get(key, key)
    if key == "random":
        import random

        return random.choice(THEME_KEYS)
    return key if key in THEMES else "ionia"


def get_theme(name: str | None) -> dict:
    """Return the selected palette, edition titles, and theme key."""
    key = resolve_theme(name)
    theme = dict(THEMES[key])
    theme["key"] = key
    theme.update(zip(EDITION_FIELDS, EDITIONS[key], strict=True))
    theme["vars_css"] = "".join(f"{k}:{v};" for k, v in theme["vars"].items())
    return theme


def css_vars(theme: dict) -> str:
    """兼容旧接口：只输出 CSS 变量串。"""
    return theme.get("vars_css") or "".join(
        f"{k}:{v};" for k, v in theme.get("vars", {}).items()
    )

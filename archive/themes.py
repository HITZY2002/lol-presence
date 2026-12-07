# -*- coding: utf-8 -*-
"""LOL 战力档案的视觉主题（移植自 astrbot_plugin_lol_archive/core/themes.py）。

配色语言沿用原独立插件，结构不变、只换皮：每个主题提供一套 CSS 变量，
渲染时通过 ``css_vars()`` 覆盖模板里的 ``:root``。
"""

from __future__ import annotations

THEMES: dict[str, dict] = {
    "hextech": {
        "label": "海克斯（默认）",
        "dark": True,
        "board": (
            "radial-gradient(900px 420px at 82% -8%, rgba(214,178,106,.16), transparent 60%),"
            "radial-gradient(760px 460px at 0% 12%, rgba(64,132,190,.16), transparent 62%),"
            "linear-gradient(165deg, #0e1822 0%, #0a1219 48%, #0c1620 100%)"
        ),
        "bg": "#070b10",
        "panel": "rgba(255,255,255,.035)",
        "line": "#263a4d",
        "line2": "#22303e",
        "gold": "#d6b26a",
        "gold2": "#f5d78e",
        "text": "#f4efe2",
        "muted": "#8ea3b8",
        "chip": "#a8bccd",
        "win": "#7be0a2",
        "lose": "#ff9c9c",
        "badge_bg": "rgba(10,18,26,.6)",
    },
    "atri": {
        "label": "ATRI 海风",
        "dark": False,
        "board": (
            "radial-gradient(900px 420px at 84% -8%, rgba(255,179,198,.35), transparent 60%),"
            "radial-gradient(760px 460px at 0% 14%, rgba(143,197,255,.35), transparent 62%),"
            "linear-gradient(165deg, #f5f8ff 0%, #fffdfc 52%, #eef4ff 100%)"
        ),
        "bg": "#eef3fb",
        "panel": "rgba(255,255,255,.78)",
        "line": "#cfe0f5",
        "line2": "#dbe7f6",
        "gold": "#6d9afa",
        "gold2": "#ff9db8",
        "text": "#5a4c5a",
        "muted": "#8d818a",
        "chip": "#6d9afa",
        "win": "#3cae7a",
        "lose": "#e0627f",
        "badge_bg": "rgba(255,255,255,.85)",
    },
    "bluearchive": {
        "label": "蔚蓝档案",
        "dark": False,
        "board": (
            "radial-gradient(900px 420px at 86% -8%, rgba(53,147,243,.28), transparent 60%),"
            "radial-gradient(760px 460px at 0% 16%, rgba(88,195,229,.26), transparent 62%),"
            "linear-gradient(165deg, #edf5fc 0%, #ffffff 55%, #d5eefc 100%)"
        ),
        "bg": "#e8f2fb",
        "panel": "rgba(255,255,255,.9)",
        "line": "#b3e5fc",
        "line2": "#cfe8fa",
        "gold": "#3593f3",
        "gold2": "#2b6cc4",
        "text": "#3a456e",
        "muted": "#6b7a99",
        "chip": "#2b6cc4",
        "win": "#2e9e6b",
        "lose": "#e0556f",
        "badge_bg": "rgba(255,255,255,.92)",
    },
    "art_nouveau": {
        "label": "新艺术",
        "dark": False,
        "board": (
            "radial-gradient(900px 420px at 84% -8%, rgba(201,162,39,.22), transparent 60%),"
            "radial-gradient(760px 460px at 0% 14%, rgba(74,124,63,.18), transparent 62%),"
            "linear-gradient(165deg, #f5f0e1 0%, #fcfaf4 55%, #ede4d1 100%)"
        ),
        "bg": "#efe9d9",
        "panel": "rgba(252,250,244,.9)",
        "line": "#d8cbaa",
        "line2": "#e4d8bd",
        "gold": "#967515",
        "gold2": "#2d5016",
        "text": "#1a330e",
        "muted": "#6b7a52",
        "chip": "#2d5016",
        "win": "#3f7a2e",
        "lose": "#b2503f",
        "badge_bg": "rgba(252,250,244,.92)",
    },
    "retro_futurism": {
        "label": "复古未来",
        "dark": False,
        "board": (
            "linear-gradient(rgba(26,26,26,.045) 1px, transparent 1px),"
            "linear-gradient(90deg, rgba(26,26,26,.045) 1px, transparent 1px),"
            "linear-gradient(165deg, #f8f4e8 0%, #fdfaf0 55%, #f3ecdc 100%)"
        ),
        "bg": "#f2ecdd",
        "panel": "rgba(255,255,255,.72)",
        "line": "#e0d3b8",
        "line2": "#eadfc8",
        "gold": "#d35400",
        "gold2": "#8a3b00",
        "text": "#1a1a1a",
        "muted": "#7a6a55",
        "chip": "#d35400",
        "win": "#2f7a4a",
        "lose": "#b23a3a",
        "badge_bg": "rgba(255,255,255,.85)",
    },
    "miku": {
        "label": "初音",
        "dark": True,
        "board": (
            "radial-gradient(900px 420px at 82% -8%, rgba(57,197,187,.22), transparent 60%),"
            "radial-gradient(760px 460px at 0% 14%, rgba(57,197,187,.12), transparent 62%),"
            "linear-gradient(165deg, #0c1a1c 0%, #081214 50%, #0b1a1d 100%)"
        ),
        "bg": "#060e10",
        "panel": "rgba(255,255,255,.04)",
        "line": "#1f4a4c",
        "line2": "#173a3c",
        "gold": "#39c5bb",
        "gold2": "#8ff0e8",
        "text": "#e9fbfa",
        "muted": "#86a9a8",
        "chip": "#9fd9d5",
        "win": "#66e0b0",
        "lose": "#ff9c9c",
        "badge_bg": "rgba(8,18,20,.7)",
    },
}


def get_theme(name: str) -> dict:
    """按名字取主题，未知名字回落到海克斯。"""
    theme = dict(THEMES.get(str(name or "").strip(), THEMES["hextech"]))
    theme["name"] = str(name or "hextech")
    if theme["name"] not in THEMES:
        theme["name"] = "hextech"
    return theme


def css_vars(theme: dict) -> str:
    """把主题转成 :root 变量，供模板覆盖。"""
    return (
        f"--bg:{theme['bg']};--panel:{theme['panel']};--line:{theme['line']};"
        f"--line2:{theme['line2']};--gold:{theme['gold']};--gold2:{theme['gold2']};"
        f"--text:{theme['text']};--muted:{theme['muted']};--chip:{theme['chip']};"
        f"--win:{theme['win']};--lose:{theme['lose']};--badge-bg:{theme['badge_bg']};"
        f"--board-bg:{theme['board']};"
    )

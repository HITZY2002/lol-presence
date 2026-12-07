# -*- coding: utf-8 -*-
"""LOL 战力榜：7 套高风格化主题包（与公共布局解耦）。

公共布局（templates/lol_rank.html）只消费 CSS 变量 + 少量 theme 类；
每个主题在这里提供色板变量和专属装饰 CSS（全部纯 CSS / 内联 SVG，无外部图片）。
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
    '"Noto Sans SC","Source Han Sans SC","PingFang SC",'
    '"Microsoft YaHei",sans-serif'
)
FONT_SERIF = (
    '"Noto Serif SC","Source Han Serif SC","Songti SC","SimSun",serif'
)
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
    "css": r"""
[data-theme="ionia"] body,[data-theme="ionia"]{background:#0A1014;color:var(--text);font-family:var(--font-sans)}
[data-theme="ionia"] .board{background:
  radial-gradient(880px 420px at 8% -6%, rgba(232,99,150,.14), transparent 62%),
  radial-gradient(780px 420px at 96% 2%, rgba(56,198,182,.10), transparent 60%),
  #0A1014;padding:26px 26px 22px}
[data-theme="ionia"] .head{position:relative;padding:22px 24px 20px;border:1px solid var(--line);
  background:linear-gradient(180deg,rgba(20,31,40,.92),rgba(12,19,25,.92));
  clip-path:polygon(10px 0,100% 0,100% calc(100% - 10px),calc(100% - 10px) 100%,0 100%,0 10px)}
[data-theme="ionia"] .head::before{content:"";position:absolute;inset:0;
  background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='900' height='160' viewBox='0 0 900 160'><g fill='none' stroke='%23D6B572' stroke-opacity='.16' stroke-width='1.4'><path d='M0 120 Q160 70 330 108 T640 96 T900 128'/><path d='M0 140 Q190 96 360 126 T680 118 T900 146'/><path d='M60 30 Q86 12 108 30 Q86 48 60 30Z'/><path d='M700 36 Q726 18 748 36 Q726 54 700 36Z'/><path d='M520 60 Q540 48 558 60 Q540 72 520 60Z'/></g></svg>");
  background-repeat:no-repeat;background-position:center 18px;opacity:.9;pointer-events:none}
[data-theme="ionia"] h1{font-family:var(--font-serif);font-size:50px;letter-spacing:.06em;line-height:1.05;
  background:linear-gradient(92deg,#F3EFE6 10%,#F0D9A2 58%,#E8B98C 92%);-webkit-background-clip:text;
  -webkit-text-fill-color:transparent;font-weight:800}
[data-theme="ionia"] .head .sub{font-family:var(--font-serif);letter-spacing:.34em;color:var(--gold);font-size:13px;margin-top:8px}
[data-theme="ionia"] .head .meta{color:var(--muted);font-size:12px;margin-top:10px;letter-spacing:.06em}
[data-theme="ionia"] .head-right .reg{color:var(--gold);letter-spacing:.22em;font-size:11px}
[data-theme="ionia"] .head-right .num{font-family:var(--font-num);font-size:52px;color:var(--gold2);line-height:1}
[data-theme="ionia"] .head-right .ts{color:var(--muted);font-size:11px;font-family:var(--font-num)}
[data-theme="ionia"] .head-hr{height:2px;margin:0;background:linear-gradient(90deg,transparent,var(--gold),transparent);position:relative}
[data-theme="ionia"] .seal{position:absolute;left:50%;top:100%;transform:translate(-50%,-50%) rotate(45deg);
  width:22px;height:22px;border:1px solid var(--gold);background:#0d151a;display:flex;align-items:center;justify-content:center}
[data-theme="ionia"] .seal::after{content:"";width:10px;height:10px;border:1px solid rgba(56,198,182,.8);transform:rotate(45deg)}
[data-theme="ionia"] .podium-card{background:linear-gradient(180deg,rgba(22,33,42,.96),rgba(13,21,27,.96));
  border:1px solid var(--line);clip-path:polygon(10px 0,100% 0,100% calc(100% - 10px),calc(100% - 10px) 100%,0 100%,0 10px)}
[data-theme="ionia"] .podium-card.p1{border-color:rgba(226,194,117,.72);
  box-shadow:0 0 0 1px rgba(232,99,150,.18) inset,0 12px 30px rgba(0,0,0,.45)}
[data-theme="ionia"] .podium-card.p1 .pn{color:#F0D9A2}
[data-theme="ionia"] .tier-anchor{background:linear-gradient(180deg,rgba(20,31,40,.9),rgba(12,19,25,.9));
  border:1px solid var(--line);clip-path:polygon(8px 0,100% 0,100% calc(100% - 8px),calc(100% - 8px) 100%,0 100%,0 8px)}
[data-theme="ionia"] .trow, [data-theme="ionia"] .thead{background:rgba(16,25,32,.66);border:1px solid rgba(214,181,114,.16)}
[data-theme="ionia"] .trow:hover{background:rgba(24,37,46,.9)}
[data-theme="ionia"] .tier-anchor .letter{font-family:var(--font-serif);color:var(--gold2)}
[data-theme="ionia"] .tier-anchor .tname{font-family:var(--font-serif);letter-spacing:.12em}
[data-theme="ionia"] .chip.title{background:rgba(214,181,114,.10);border:1px solid rgba(214,181,114,.35);
  border-left:3px solid var(--gold);border-radius:2px;color:#E8D9B4}
[data-theme="ionia"] .bar{background:rgba(255,255,255,.06);height:7px;border-radius:1px;position:relative}
[data-theme="ionia"] .bar i{background:linear-gradient(90deg,#38C6B6,#E2C275 70%,#E86396);
  box-shadow:0 0 10px rgba(226,194,117,.55);border-radius:1px}
[data-theme="ionia"] .bar i::after{content:"";position:absolute;right:-1px;top:-1px;width:3px;height:9px;
  background:#F0D9A2;box-shadow:0 0 8px #E2C275;border-radius:1px}
[data-theme="ionia"] .tier-group.s .tier-anchor{border-color:rgba(226,194,117,.6);
  background:linear-gradient(180deg,rgba(232,99,150,.16),rgba(20,31,40,.92))}
[data-theme="ionia"] .tier-group.a .tier-anchor{border-color:rgba(56,198,182,.5)}
[data-theme="ionia"] .tier-group.d .tier-anchor{background:
  repeating-linear-gradient(135deg,rgba(201,74,88,.14) 0 6px,transparent 6px 12px),
  linear-gradient(180deg,rgba(36,16,20,.9),rgba(20,12,15,.9));border-color:rgba(201,74,88,.55)}
[data-theme="ionia"] .foot{color:var(--muted);border-top:1px solid rgba(214,181,114,.2)}
[data-theme="ionia"] .stack i:nth-child(1){background:#38C6B6}
[data-theme="ionia"] .stack i:nth-child(2){background:#5A8EC9}
[data-theme="ionia"] .stack i:nth-child(3){background:#E2C275}
[data-theme="ionia"] .stack i:nth-child(4){background:#E86396}
""",
}

# ---------------- 2. demacia ----------------
THEMES["demacia"] = {
    "label": "德玛西亚 · 禁魔白石",
    "desc": "高对比亮色建筑史诗",
    "mascot": "圣剑",
    "vars": _base_vars({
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
    }),
    "css": r"""
[data-theme="demacia"] body,[data-theme="demacia"]{background:#EFECE6;color:#121B2B;font-family:var(--font-sans)}
[data-theme="demacia"] .board{background:
  repeating-linear-gradient(45deg,rgba(18,27,43,.04) 0 1px,transparent 1px 38px),
  repeating-linear-gradient(-45deg,rgba(18,27,43,.04) 0 1px,transparent 1px 38px),#EFECE6;padding:26px}
[data-theme="demacia"] .head{background:#0F1C34;color:#F7F4EC;padding:24px 26px 30px;position:relative;border:2px solid #B89246;border-bottom:6px solid #B89246}
[data-theme="demacia"] .head::after{content:"";position:absolute;left:50%;bottom:-1px;transform:translate(-50%,10px);
  width:190px;height:44px;background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='190' height='44' viewBox='0 0 190 44'><g fill='none' stroke='%23DFC178' stroke-width='1.6' stroke-linejoin='miter'><path d='M95 4 L99 20 L95 34 L91 20Z'/><path d='M95 20 L30 12 L46 22 L30 32Z'/><path d='M95 20 L160 12 L144 22 L160 32Z'/><path d='M60 15 L70 22 L60 29'/><path d='M130 15 L120 22 L130 29'/></g></svg>");
  background-repeat:no-repeat;background-position:center;background-color:#0F1C34;border:1px solid rgba(223,193,120,.6)}
[data-theme="demacia"] h1{font-family:var(--font-serif);font-size:50px;letter-spacing:.04em;color:#F7F4EC;font-weight:900}
[data-theme="demacia"] .head .sub{color:#DFC178;letter-spacing:.34em;font-size:13px;margin-top:8px;font-family:var(--font-serif)}
[data-theme="demacia"] .head .meta{color:#A9B6CB;font-size:12px;margin-top:10px;letter-spacing:.05em}
[data-theme="demacia"] .head-right .reg{color:#DFC178;letter-spacing:.22em;font-size:11px}
[data-theme="demacia"] .head-right .num{font-family:var(--font-num);font-size:52px;color:#DFC178;line-height:1}
[data-theme="demacia"] .head-right .ts{color:#A9B6CB;font-size:11px;font-family:var(--font-num)}
[data-theme="demacia"] .podium-card{background:#FAF9F6;border:1px solid #D4CEBF;box-shadow:none}
[data-theme="demacia"] .podium-card.p1{background:linear-gradient(180deg,#13233F,#0F1C34);color:#F7F4EC;border:2px solid #B89246}
[data-theme="demacia"] .podium-card.p2{border:1px solid #B9B2A2;box-shadow:inset 0 0 0 1px rgba(255,255,255,.7)}
[data-theme="demacia"] .podium-card.p3{border:1px solid #C08A55}
[data-theme="demacia"] .tier-group{background:transparent}
[data-theme="demacia"] .tier-anchor{background:#FAF9F6;border:1px solid #D4CEBF;box-shadow:inset 0 0 0 1px rgba(184,146,70,.18)}
[data-theme="demacia"] .tier-group.s .tier-anchor{background:#0F1C34;color:#F7F4EC}
[data-theme="demacia"] .tier-group.a .tier-anchor{background:#1E56A0;color:#F7F4EC}
[data-theme="demacia"] .tier-group.b .tier-anchor{background:#4A75A8;color:#F7F4EC}
[data-theme="demacia"] .tier-group.c .tier-anchor{background:#7C8694;color:#F7F4EC}
[data-theme="demacia"] .tier-group.d .tier-anchor{background:#F6E7E3;color:#B83B3B;border:1px solid #B83B3B}
[data-theme="demacia"] .tier-anchor .letter{font-family:var(--font-serif)}
[data-theme="demacia"] .thead, [data-theme="demacia"] .trow{background:#FAF9F6;border:1px solid #D4CEBF;border-left:3px solid #B89246}
[data-theme="demacia"] .trow:hover{background:#FFFFFF}
[data-theme="demacia"] .tier-group.d .trow{border-left-color:#B83B3B}
[data-theme="demacia"] .chip.title{background:#0F1C34;color:#DFC178;border:1px solid #B89246;border-radius:1px}
[data-theme="demacia"] .bar{height:8px;background:#E4DFD3;border:1px solid #CFC8B7;border-radius:0;position:relative}
[data-theme="demacia"] .bar i{background:linear-gradient(90deg,#B89246,#DFC178);border-radius:0}
[data-theme="demacia"] .bar::before{content:"";position:absolute;inset:0;pointer-events:none;
  background:repeating-linear-gradient(90deg,transparent 0 calc(25% - 1px),rgba(90,80,55,.5) calc(25% - 1px) 25%)}
[data-theme="demacia"] .foot{border-top:2px solid #0F1C34;color:#5B677B}
[data-theme="demacia"] .stack i:nth-child(1){background:#1E56A0}
[data-theme="demacia"] .stack i:nth-child(2){background:#4A75A8}
[data-theme="demacia"] .stack i:nth-child(3){background:#B89246}
[data-theme="demacia"] .stack i:nth-child(4){background:#B83B3B}
""",
}

# ---------------- 3. darksouls ----------------
THEMES["darksouls"] = {
    "label": "黑暗之魂 · 传火余烬",
    "desc": "哥特暗黑魂系 HUD",
    "mascot": "篝火",
    "vars": _base_vars({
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
    }),
    "css": r"""
[data-theme="darksouls"] body,[data-theme="darksouls"]{background:#090808;color:#E5DEC9;font-family:var(--font-serif)}
[data-theme="darksouls"] .board{position:relative;background:
  radial-gradient(760px 320px at 50% 108%, rgba(224,98,36,.12), transparent 62%),#090808;padding:28px}
[data-theme="darksouls"] .board::before{content:"";position:absolute;inset:0;pointer-events:none;opacity:.06;
  background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='3'/></filter><rect width='160' height='160' filter='url(%23n)'/></svg>")}
[data-theme="darksouls"] .head{position:relative;background:linear-gradient(180deg,#171311,#0f0d0c);border:1px solid #5A4A36;padding:22px 24px 34px}
[data-theme="darksouls"] .head::after{content:"";position:absolute;left:50%;bottom:-16px;transform:translateX(-50%);
  width:120px;height:40px;background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='120' height='40'><g fill='none' stroke='%23B88B4A' stroke-width='1.6'><path d='M60 4 C50 14 52 22 60 30 C68 22 70 14 60 4Z'/><path d='M46 34 L74 34'/><path d='M52 30 L52 38 M68 30 L68 38'/></g></svg>");
  background-repeat:no-repeat;background-position:center;background-color:#0d0b0a}
[data-theme="darksouls"] .head-hr{height:1px;background:linear-gradient(90deg,transparent,#5A4A36 20%,#B88B4A 50%,#5A4A36 80%,transparent)}
[data-theme="darksouls"] h1{font-family:var(--font-serif);font-size:48px;letter-spacing:.14em;color:#E5DEC9;font-weight:700;text-shadow:0 2px 0 #000}
[data-theme="darksouls"] .head .sub{color:#B88B4A;letter-spacing:.4em;font-size:12px;margin-top:10px}
[data-theme="darksouls"] .head .meta{color:#8E8578;font-size:12px;margin-top:10px;letter-spacing:.08em}
[data-theme="darksouls"] .head-right .reg{color:#B88B4A;letter-spacing:.24em;font-size:11px}
[data-theme="darksouls"] .head-right .num{font-family:var(--font-num);font-size:50px;color:#D4A459;line-height:1}
[data-theme="darksouls"] .head-right .ts{color:#8E8578;font-size:11px;font-family:var(--font-num)}
[data-theme="darksouls"] .podium-card{background:linear-gradient(180deg,#191514,#12100f);border:1px solid #5A4A36;position:relative}
[data-theme="darksouls"] .podium-card::before,[data-theme="darksouls"] .podium-card::after{content:"";position:absolute;width:5px;height:5px;background:#B88B4A;transform:rotate(45deg);opacity:.7}
[data-theme="darksouls"] .podium-card::before{left:5px;top:5px}
[data-theme="darksouls"] .podium-card::after{right:5px;bottom:5px}
[data-theme="darksouls"] .podium-card.p1{border-color:#B88B4A;box-shadow:0 0 24px rgba(224,98,36,.14) inset}
[data-theme="darksouls"] .tier-anchor{background:linear-gradient(180deg,#191514,#100e0d);border:1px solid #5A4A36}
[data-theme="darksouls"] .tier-anchor .letter{font-family:var(--font-serif);color:#D4A459}
[data-theme="darksouls"] .tier-anchor .tname{font-family:var(--font-serif);letter-spacing:.18em}
[data-theme="darksouls"] .tier-group.d .tier-anchor{background:linear-gradient(180deg,#1b0f0f,#120a0a);border-color:#5A2A2A}
[data-theme="darksouls"] .tier-group.d .tier-anchor .hollow{display:block;font-family:var(--font-serif);font-size:9px;letter-spacing:.28em;color:#9A2B2B;margin-top:4px}
[data-theme="darksouls"] .thead,[data-theme="darksouls"] .trow{background:#0f0d0c;border:1px solid #3B3127}
[data-theme="darksouls"] .trow{border-left:2px solid #5A4A36}
[data-theme="darksouls"] .trow:hover{background:#171310;border-left-color:#B88B4A}
[data-theme="darksouls"] .chip.title{background:transparent;border:0;border-top:1px solid #5A4A36;border-bottom:1px solid #5A4A36;
  border-radius:0;color:#C8B98F;letter-spacing:.12em}
[data-theme="darksouls"] .bar{height:6px;background:#1a1512;border-top:1px solid #5A4A36;border-bottom:1px solid #5A4A36;border-radius:0;position:relative}
[data-theme="darksouls"] .bar i{background:linear-gradient(90deg,#4a1a14,#E06224 72%,#D4A459);border-radius:0}
[data-theme="darksouls"] .foot{border-top:1px solid #5A4A36;color:#8E8578;font-family:var(--font-serif)}
[data-theme="darksouls"] .stack i:nth-child(1){background:#E06224}
[data-theme="darksouls"] .stack i:nth-child(2){background:#9A2B2B}
[data-theme="darksouls"] .stack i:nth-child(3){background:#C89B54}
[data-theme="darksouls"] .stack i:nth-child(4){background:#5A4A36}
""",
}

# ---------------- 4. ai_moe ----------------
THEMES["ai_moe"] = {
    "label": "AI 娘化天团 · 机能战力板",
    "desc": "中文互联网 AI 二游机能",
    "mascot": "AI",
    "vars": _base_vars({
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
    }),
    "css": r"""
[data-theme="ai_moe"] body,[data-theme="ai_moe"]{background:#F3F6FB;color:#181D31;font-family:var(--font-sans)}
[data-theme="ai_moe"] .board{background:
  radial-gradient(circle at 1px 1px, rgba(24,29,49,.06) 1px, transparent 0) 0 0/16px 16px,#F3F6FB;padding:26px}
[data-theme="ai_moe"] .head{background:#FFFFFF;border:2px solid #181D31;border-radius:10px;box-shadow:4px 4px 0 #181D31;padding:22px 24px;position:relative}
[data-theme="ai_moe"] .head::after{content:"本群算力评测";position:absolute;right:220px;top:16px;background:#181D31;color:#FFE135;
  font-size:11px;padding:4px 9px;border-radius:99px;transform:rotate(-4deg)}
[data-theme="ai_moe"] h1{font-family:var(--font-sans);font-size:46px;font-weight:900;letter-spacing:-.01em;color:#181D31}
[data-theme="ai_moe"] h1::after{content:"AI MOE";margin-left:10px;font-family:var(--font-num);font-size:16px;color:#10A37F;letter-spacing:.2em}
[data-theme="ai_moe"] .head .sub{color:#4E86F7;letter-spacing:.26em;font-size:12px;margin-top:8px;font-weight:700}
[data-theme="ai_moe"] .head .meta{color:#5B6478;font-size:12px;margin-top:8px}
[data-theme="ai_moe"] .head-right .reg{color:#10A37F;letter-spacing:.2em;font-size:11px;font-weight:800}
[data-theme="ai_moe"] .head-right .num{font-family:var(--font-num);font-size:52px;color:#181D31;line-height:1;font-weight:900}
[data-theme="ai_moe"] .head-right .ts{color:#5B6478;font-size:11px;font-family:var(--font-num)}
[data-theme="ai_moe"] .podium-card{background:#FFFFFF;border:2px solid #181D31;border-radius:10px;box-shadow:4px 4px 0 #181D31}
[data-theme="ai_moe"] .podium-card.p1{box-shadow:4px 4px 0 #10A37F;border-color:#10A37F}
[data-theme="ai_moe"] .podium-card.p2{box-shadow:4px 4px 0 #9B72CB}
[data-theme="ai_moe"] .podium-card.p3{box-shadow:4px 4px 0 #3B66F5}
[data-theme="ai_moe"] .tier-anchor{background:#FFFFFF;border:2px solid #181D31;border-radius:8px;box-shadow:3px 3px 0 #181D31;position:relative;overflow:hidden}
[data-theme="ai_moe"] .tier-anchor .letter{font-weight:900;transform:skewX(-10deg)}
[data-theme="ai_moe"] .tier-anchor .tname{font-weight:800}
[data-theme="ai_moe"] .tier-anchor .mascot{width:44px;height:44px;margin:0 auto 4px;display:block}
[data-theme="ai_moe"] .tier-group.s .tier-anchor{background:linear-gradient(180deg,#E9FBF5,#FFFFFF);border-color:#10A37F}
[data-theme="ai_moe"] .tier-group.a .tier-anchor{background:linear-gradient(180deg,#EEF3FF,#FFFFFF);border-color:#4E86F7}
[data-theme="ai_moe"] .tier-group.b .tier-anchor{background:linear-gradient(180deg,#EAF0FF,#FFFFFF);border-color:#3B66F5}
[data-theme="ai_moe"] .tier-group.c .tier-anchor{background:linear-gradient(180deg,#FDF1EC,#FFFFFF);border-color:#D97757}
[data-theme="ai_moe"] .tier-group.d .tier-anchor{background:
  repeating-linear-gradient(-45deg,rgba(24,29,49,.10) 0 7px,rgba(255,225,53,.16) 7px 14px),#FFF6F8;border-color:#FF3366}
[data-theme="ai_moe"] .thead,[data-theme="ai_moe"] .trow{background:#FFFFFF;border:2px solid #181D31;border-radius:8px}
[data-theme="ai_moe"] .trow:hover{transform:translate(-1px,-1px);box-shadow:2px 2px 0 #181D31}
[data-theme="ai_moe"] .thead{background:#181D31;color:#F3F6FB;border-color:#181D31}
[data-theme="ai_moe"] .thead>*{color:#F3F6FB!important}
[data-theme="ai_moe"] .chip.title{background:#181D31;color:#FFE135;border:2px solid #181D31;border-radius:6px;font-weight:800;transform:skewX(-8deg)}
[data-theme="ai_moe"] .chip.title>span{display:inline-block;transform:skewX(8deg)}
[data-theme="ai_moe"] .rank-num{background:#181D31;color:#FFE135;transform:skewX(-10deg);border-radius:4px}
[data-theme="ai_moe"] .rank-num>span{display:inline-block;transform:skewX(10deg)}
[data-theme="ai_moe"] .tier-badge{transform:skewX(-10deg);border:2px solid #181D31;border-radius:4px;font-weight:900}
[data-theme="ai_moe"] .tier-badge>span{display:inline-block;transform:skewX(10deg)}
[data-theme="ai_moe"] .bar{height:10px;background:#EDF0F7;border:2px solid #181D31;border-radius:3px;overflow:hidden;transform:skewX(-10deg)}
[data-theme="ai_moe"] .bar i{background:repeating-linear-gradient(90deg,#4E86F7 0 12%,transparent 12% 14%);box-shadow:none;border-radius:0}
[data-theme="ai_moe"] .tier-group.s .bar i{background:repeating-linear-gradient(90deg,#10A37F 0 12%,transparent 12% 14%)}
[data-theme="ai_moe"] .tier-group.b .bar i{background:repeating-linear-gradient(90deg,#3B66F5 0 12%,transparent 12% 14%)}
[data-theme="ai_moe"] .tier-group.c .bar i{background:repeating-linear-gradient(90deg,#D97757 0 12%,transparent 12% 14%)}
[data-theme="ai_moe"] .tier-group.d .bar i{background:repeating-linear-gradient(90deg,#FF3366 0 12%,transparent 12% 14%)}
[data-theme="ai_moe"] .podium .pn{color:#181D31;font-weight:900}
[data-theme="ai_moe"] .foot{border-top:2px dashed #181D31;color:#5B6478}
[data-theme="ai_moe"] .stack i:nth-child(1){background:#3B66F5}
[data-theme="ai_moe"] .stack i:nth-child(2){background:#4E86F7}
[data-theme="ai_moe"] .stack i:nth-child(3){background:#10A37F}
[data-theme="ai_moe"] .stack i:nth-child(4){background:#FF3366}
""",
}

# ---------------- 5. arcane ----------------
THEMES["arcane"] = {
    "label": "皮城与祖安 · 海克斯双城",
    "desc": "海克斯微光双城终端",
    "mascot": "海克斯",
    "vars": _base_vars({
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
    }),
    "css": r"""
[data-theme="arcane"] body,[data-theme="arcane"]{background:#091320;color:#F2F6F5;font-family:var(--font-sans)}
[data-theme="arcane"] .board{background:
  radial-gradient(800px 380px at 88% -6%, rgba(10,200,185,.12), transparent 60%),
  radial-gradient(760px 420px at 6% 104%, rgba(230,46,157,.12), transparent 62%),
  linear-gradient(180deg,#091320 0%,#0A1520 48%,#0F1713 100%);padding:26px}
[data-theme="arcane"] .head{background:linear-gradient(180deg,rgba(17,30,46,.96),rgba(10,20,32,.96));border:1px solid rgba(200,155,60,.5);
  border-radius:6px;position:relative;overflow:hidden}
[data-theme="arcane"] .head::before{content:"";position:absolute;inset:0;opacity:.5;
  background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='420' height='120' viewBox='0 0 420 120'><g fill='none' stroke='%23C89B3C' stroke-opacity='.4'><circle cx='60' cy='40' r='18'/><circle cx='60' cy='40' r='6'/><path d='M78 40 h24 M60 58 v24 M42 40 h-24'/><circle cx='340' cy='70' r='26'/><circle cx='340' cy='70' r='9'/><path d='M340 44 v-16 M366 70 h16 M340 96 v16 M314 70 h-16'/></g></svg>");
  background-repeat:no-repeat;background-position:right -20px bottom -10px}
[data-theme="arcane"] h1{font-family:var(--font-serif);font-size:48px;font-weight:800;letter-spacing:.03em;
  background:linear-gradient(92deg,#F2F6F5,#C89B3C 55%,#0AC8B9);-webkit-background-clip:text;-webkit-text-fill-color:transparent}
[data-theme="arcane"] .head .sub{color:#0AC8B9;letter-spacing:.3em;font-size:12px;margin-top:8px}
[data-theme="arcane"] .head .meta{color:#8FA3A6;font-size:12px;margin-top:8px}
[data-theme="arcane"] .head-right .reg{color:#C89B3C;letter-spacing:.22em;font-size:11px}
[data-theme="arcane"] .head-right .num{font-family:var(--font-num);font-size:52px;color:#F0D89A;line-height:1}
[data-theme="arcane"] .head-right .ts{color:#8FA3A6;font-size:11px;font-family:var(--font-num)}
[data-theme="arcane"] .podium-card{background:linear-gradient(180deg,#111E2E,#0E1A28);border:1px solid rgba(200,155,60,.4);border-radius:6px;position:relative}
[data-theme="arcane"] .podium-card.p1{border-color:#C89B3C;box-shadow:0 0 0 1px rgba(10,200,185,.3) inset,0 0 26px rgba(200,155,60,.14)}
[data-theme="arcane"] .podium-card::after,[data-theme="arcane"] .podium-card::before{content:"";position:absolute;width:6px;height:6px;border-radius:50%;background:#C89B3C;opacity:.8}
[data-theme="arcane"] .podium-card::before{left:6px;top:6px}
[data-theme="arcane"] .podium-card::after{right:6px;bottom:6px}
[data-theme="arcane"] .tier-anchor{background:linear-gradient(180deg,#111E2E,#0E1A28);border:1px solid rgba(200,155,60,.35);border-radius:6px;position:relative}
[data-theme="arcane"] .tier-anchor::before{content:"";position:absolute;left:6px;right:6px;top:-1px;height:1px;background:linear-gradient(90deg,transparent,#C89B3C,transparent)}
[data-theme="arcane"] .tier-group.d .tier-anchor{background:linear-gradient(180deg,#141D18,#10130f);border-color:rgba(230,46,157,.5)}
[data-theme="arcane"] .tier-group.d .tier-anchor .letter{color:#E62E9D}
[data-theme="arcane"] .tier-anchor .letter{font-family:var(--font-num);color:#F0D89A}
[data-theme="arcane"] .thead,[data-theme="arcane"] .trow{background:rgba(17,30,46,.72);border:1px solid rgba(200,155,60,.2);border-radius:4px}
[data-theme="arcane"] .tier-group.c .trow{border-left:2px solid #32E875}
[data-theme="arcane"] .tier-group.d .trow{border-left:2px solid #E62E9D}
[data-theme="arcane"] .trow:hover{background:rgba(24,40,58,.9)}
[data-theme="arcane"] .chip.title{background:rgba(200,155,60,.12);border:1px solid rgba(200,155,60,.45);border-radius:3px;color:#F0D89A}
[data-theme="arcane"] .bar{height:10px;background:rgba(10,20,32,.9);border:1px solid rgba(200,155,60,.35);border-radius:3px;
  position:relative;box-shadow:inset 0 0 8px rgba(0,0,0,.6)}
[data-theme="arcane"] .bar::before,[data-theme="arcane"] .bar::after{content:"";position:absolute;top:-2px;bottom:-2px;width:3px;background:#C89B3C;border-radius:1px}
[data-theme="arcane"] .bar::before{left:-2px}
[data-theme="arcane"] .bar::after{right:-2px}
[data-theme="arcane"] .bar i{background:linear-gradient(90deg,#0AC8B9,#7AF0E6);border-radius:1px;box-shadow:0 0 10px rgba(10,200,185,.6)}
[data-theme="arcane"] .tier-group.d .bar i{background:linear-gradient(90deg,#E62E9D,#B76CFF);box-shadow:0 0 10px rgba(230,46,157,.5)}
[data-theme="arcane"] .foot{border-top:1px solid rgba(200,155,60,.3);color:#8FA3A6}
[data-theme="arcane"] .stack i:nth-child(1){background:#0AC8B9}
[data-theme="arcane"] .stack i:nth-child(2){background:#28B5E8}
[data-theme="arcane"] .stack i:nth-child(3){background:#C89B3C}
[data-theme="arcane"] .stack i:nth-child(4){background:#32E875}
""",
}

# ---------------- 6. horseracing ----------------
THEMES["horseracing"] = {
    "label": "港式《马经》战力日报",
    "desc": "复古赛马场赔率头版",
    "mascot": "头马",
    "vars": _base_vars({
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
    }),
    "css": r"""
[data-theme="horseracing"] body,[data-theme="horseracing"]{background:#F2EBD9;color:#171717;font-family:var(--font-serif)}
[data-theme="horseracing"] .board{background:
  radial-gradient(900px 500px at 50% 0%, rgba(196,43,28,.05), transparent 60%),
  repeating-linear-gradient(0deg,rgba(23,23,23,.022) 0 1px,transparent 1px 4px),
  #F2EBD9;padding:24px}
[data-theme="horseracing"] .head{border-top:6px solid #171717;border-bottom:3px double #171717;padding:16px 18px 18px;position:relative;background:transparent}
[data-theme="horseracing"] h1{font-family:var(--font-serif);font-size:52px;font-weight:900;letter-spacing:.08em;color:#171717}
[data-theme="horseracing"] .head .sub{font-family:var(--font-serif);font-size:12px;letter-spacing:.5em;color:#C42B1C;margin-top:8px}
[data-theme="horseracing"] .head .meta{font-size:12px;color:#5C574D;margin-top:8px;letter-spacing:.06em}
[data-theme="horseracing"] .head-right .reg{font-size:11px;letter-spacing:.3em;color:#5C574D}
[data-theme="horseracing"] .head-right .num{font-family:var(--font-num);font-size:54px;color:#C42B1C;line-height:1;font-weight:900}
[data-theme="horseracing"] .head-right .ts{font-size:11px;color:#5C574D;font-family:var(--font-num)}
[data-theme="horseracing"] .head .stamp{position:absolute;right:16px;bottom:10px;border:2px solid #C42B1C;color:#C42B1C;
  font-size:12px;letter-spacing:.24em;padding:4px 8px;transform:rotate(-4deg)}
[data-theme="horseracing"] .podium-card{background:#FAF6EC;border:1px solid #171717;border-radius:0}
[data-theme="horseracing"] .podium-card.p1{border:3px solid #C42B1C;background:#FFF9F0}
[data-theme="horseracing"] .podium-card.p1::after{content:"头马大热";position:absolute;right:8px;top:8px;border:2px solid #C42B1C;
  color:#C42B1C;font-size:10px;letter-spacing:.2em;padding:2px 5px;transform:rotate(-8deg)}
[data-theme="horseracing"] .tier-anchor{background:#FAF6EC;border:2px solid #171717;
  display:flex;flex-direction:column;align-items:center;justify-content:flex-start;gap:3px;padding:9px 4px}
[data-theme="horseracing"] .tier-anchor .letter{font-size:26px;font-weight:900;font-family:var(--font-serif);line-height:1}
[data-theme="horseracing"] .tier-anchor .tname{font-size:11px;letter-spacing:.18em;white-space:nowrap}
[data-theme="horseracing"] .tier-anchor .count{font-family:var(--font-num);font-size:13px}
[data-theme="horseracing"] .stamp-seal{display:inline-block;border:2px solid #C42B1C;color:#C42B1C;font-size:9px;letter-spacing:.18em;
  padding:1px 4px;transform:rotate(-6deg);margin-top:4px}
[data-theme="horseracing"] .tier-group.a .stamp-seal{color:#165B33;border-color:#165B33}
[data-theme="horseracing"] .tier-group.b .stamp-seal{color:#1E4D7B;border-color:#1E4D7B}
[data-theme="horseracing"] .tier-group.c .stamp-seal{color:#6B5E4F;border-color:#6B5E4F}
[data-theme="horseracing"] .tier-group.d .stamp-seal{color:#8F1D14;border-color:#8F1D14}
[data-theme="horseracing"] .thead,[data-theme="horseracing"] .trow{background:#FAF6EC;border:1px solid #171717;border-radius:0}
[data-theme="horseracing"] .thead{background:#171717;color:#F2EBD9}
[data-theme="horseracing"] .thead>*{color:#F2EBD9!important}
[data-theme="horseracing"] .trow:nth-child(even){background:#F4EEE0}
[data-theme="horseracing"] .chip.title{background:#C42B1C;color:#FFF9F0;border:0;border-radius:0;font-size:10px;letter-spacing:.08em;padding:2px 7px}
[data-theme="horseracing"] .bar{height:8px;background:#E4DAC4;border:1px solid #171717;border-radius:0;
  background-image:repeating-linear-gradient(45deg,rgba(23,23,23,.16) 0 2px,transparent 2px 5px)}
[data-theme="horseracing"] .bar i{background:#C42B1C;border-radius:0;opacity:.92}
[data-theme="horseracing"] .foot{border-top:3px double #171717;color:#5C574D;font-family:var(--font-serif)}
[data-theme="horseracing"] .stack{border:1px solid #171717}
[data-theme="horseracing"] .stack i:nth-child(1){background:#165B33}
[data-theme="horseracing"] .stack i:nth-child(2){background:#1E4D7B}
[data-theme="horseracing"] .stack i:nth-child(3){background:#C42B1C}
[data-theme="horseracing"] .stack i:nth-child(4){background:#6B5E4F}
""",
}

# ---------------- 7. vct ----------------
THEMES["vct"] = {
    "label": "VCT · 赛事转播 HUD",
    "desc": "硬核竞技转播台",
    "mascot": "准星",
    "vars": _base_vars({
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
    }),
    "css": r"""
[data-theme="vct"] body,[data-theme="vct"]{background:#0F1923;color:#ECE8E1;font-family:var(--font-sans)}
[data-theme="vct"] .board{position:relative;background:
  linear-gradient(115deg,transparent 0 62%,rgba(255,70,85,.05) 62% 63%,transparent 63%),
  linear-gradient(115deg,transparent 0 72%,rgba(255,70,85,.04) 72% 73%,transparent 73%),#0F1923;padding:26px}
[data-theme="vct"] .head{background:linear-gradient(100deg,#172430 0 72%,#13202B 72% 100%);border:0;
  border-left:4px solid #FF4655;padding:20px 24px;position:relative;border-radius:0}
[data-theme="vct"] .head::after{content:"";position:absolute;right:18px;top:14px;width:120px;height:26px;background:
  repeating-linear-gradient(90deg,#ECE8E1 0 2px,transparent 2px 5px);opacity:.6}
[data-theme="vct"] .head .corner{position:absolute;right:-1px;bottom:-1px;width:20px;height:20px;background:#FF4655}
[data-theme="vct"] h1{font-family:var(--font-sans);font-size:50px;font-weight:900;letter-spacing:-.01em;color:#ECE8E1;font-style:italic;text-transform:uppercase}
[data-theme="vct"] h1::before{content:"";display:inline-block;width:10px;height:10px;margin-right:14px;vertical-align:middle;
  background:radial-gradient(circle,#FF4655 0 2px,transparent 2px),linear-gradient(#FF4655,#FF4655) center/10px 2px no-repeat,
  linear-gradient(#FF4655,#FF4655) center/2px 10px no-repeat;border:1px solid rgba(255,70,85,.5)}
[data-theme="vct"] .head .sub{color:#FF4655;letter-spacing:.3em;font-size:12px;margin-top:8px;font-style:italic;font-weight:700}
[data-theme="vct"] .head .meta{color:#8B978F;font-size:12px;margin-top:8px;letter-spacing:.04em}
[data-theme="vct"] .head-right .reg{color:#FF4655;letter-spacing:.24em;font-size:11px;font-style:italic}
[data-theme="vct"] .head-right .num{font-family:var(--font-num);font-size:54px;color:#ECE8E1;line-height:1;font-style:italic;font-weight:900}
[data-theme="vct"] .head-right .ts{color:#8B978F;font-size:11px;font-family:var(--font-num);letter-spacing:.1em}
[data-theme="vct"] .podium-card{background:#172430;border:0;border-top:3px solid #ECE8E1;border-radius:0;position:relative}
[data-theme="vct"] .podium-card.p1{border-top-color:#FF4655;background:linear-gradient(180deg,#1A2836,#152230)}
[data-theme="vct"] .podium-card::after{content:"";position:absolute;right:0;bottom:0;width:28px;height:28px;background:
  linear-gradient(135deg,transparent 49%,#FF4655 50% 100%)}
[data-theme="vct"] .tier-anchor{background:#141F2A;border-left:3px solid var(--tier-color,#ECE8E1);border-radius:0;position:relative;overflow:hidden}
[data-theme="vct"] .tier-anchor::after{content:attr(data-wm);position:absolute;left:50%;top:50%;transform:translate(-50%,-50%) rotate(-90deg);
  font-size:56px;font-style:italic;font-weight:900;color:rgba(236,232,225,.05);white-space:nowrap}
[data-theme="vct"] .tier-group.s .tier-anchor{border-left-color:#FF4655}
[data-theme="vct"] .tier-group.a .tier-anchor{border-left-color:#ECE8E1}
[data-theme="vct"] .tier-group.b .tier-anchor{border-left-color:#38BDF8}
[data-theme="vct"] .tier-group.c .tier-anchor{border-left-color:#64748B}
[data-theme="vct"] .tier-group.d .tier-anchor{border-left-color:#991B1B}
[data-theme="vct"] .tier-group.d .tier-anchor::before{content:"ELIMINATED";position:absolute;left:50%;top:8px;transform:translateX(-50%) rotate(-10deg);
  font-size:8px;letter-spacing:.18em;color:#E05656;border:1px solid rgba(153,27,27,.7);padding:1px 4px}
[data-theme="vct"] .thead,[data-theme="vct"] .trow{background:#172430;border:0;border-bottom:1px solid rgba(236,232,225,.12);border-radius:0}
[data-theme="vct"] .thead{background:#13202B;color:#8B978F;text-transform:uppercase;letter-spacing:.12em;font-size:10px}
[data-theme="vct"] .trow:hover{background:#1B2A38}
[data-theme="vct"] .chip.title{background:transparent;border:0;border-left:2px solid #FF4655;border-radius:0;
  color:#ECE8E1;text-transform:uppercase;letter-spacing:.12em;font-size:9.5px;padding-left:6px}
[data-theme="vct"] .bar{display:flex;gap:2px;background:transparent;height:10px;padding:0}
[data-theme="vct"] .bar i{background:#FF4655;height:100%;margin-right:0;border-radius:0}
[data-theme="vct"] .bar{background-image:repeating-linear-gradient(90deg,transparent 0 calc(10% - 2px),#0F1923 calc(10% - 2px) 10%)}
[data-theme="vct"] .tier-group.d .bar i{background:#991B1B}
[data-theme="vct"] .foot{border-top:2px solid #FF4655;color:#8B978F}
[data-theme="vct"] .stack i:nth-child(1){background:#FF4655}
[data-theme="vct"] .stack i:nth-child(2){background:#ECE8E1}
[data-theme="vct"] .stack i:nth-child(3){background:#38BDF8}
[data-theme="vct"] .stack i:nth-child(4){background:#64748B}
""",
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
    """返回主题结构：label / vars / css / key。"""
    key = resolve_theme(name)
    theme = dict(THEMES[key])
    theme["key"] = key
    theme["vars_css"] = "".join(f"{k}:{v};" for k, v in theme["vars"].items())
    return theme


def css_vars(theme: dict) -> str:
    """兼容旧接口：只输出 CSS 变量串。"""
    return theme.get("vars_css") or "".join(
        f"{k}:{v};" for k, v in theme.get("vars", {}).items()
    )

"""Rebuild docs/images from synthetic fixtures only. No bot, cache or game login."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import conftest  # noqa: E402,F401 - standalone AstrBot test doubles
from astrbot_plugin_lol_presence.archive import (  # noqa: E402
    observer,
    presentation,
    rank_themes,
    rank_view,
    render,
    stats,
)
from astrbot_plugin_lol_presence.commands.bind import _bind_result  # noqa: E402

GROUP = "峡谷研习社 · 示例"
NAME, TAG = "••••", "•••••"
MASK = f"{NAME}#{TAG}"
ALIASES = "山岚 雨巷 小满 黎明 青柠 南风 雾岛 七弦 流萤 月牙 冬青 白夜 海盐 星屿 潮汐 墨石".split()
HEROES = {103: "阿狸", 81: "伊泽瑞尔", 222: "金克丝", 99: "拉克丝", 777: "永恩"}
GAMES = [
    "16/3/21",
    "9/4/27",
    "12/5/18",
    "5/8/12",
    "17/6/14",
    "7/5/25",
    "10/9/11",
    "3/8/15",
    "14/4/16",
    "8/3/19",
]


def roster() -> list[dict]:
    """No numeric QQ or character identifiers, even in the intermediate HTML."""
    seats = []
    ranks = "钻石II 大师 钻石IV 翡翠I 钻石IV 翡翠III 铂金I 翡翠II 铂金II 黄金I 黄金IV 黄金II 白银I 黄金III 白银III 青铜I".split()
    percentiles = [2.4, 0.8, 5.6, 7.2, 5.6, 12, 17, 9.5, 22, 30, 46, 36, 51, 41, 63, 74]
    for i, alias in enumerate(ALIASES):
        wins = [62, 57, 60, 56, 59, 51, 55, 49, 53, 52, 46, 50, 47, 45, 48, 44][i]
        kills = round(10.7 - (i * 7 % 11) * 0.5, 1)
        deaths = round(5.2 + (i * 3 % 8) * 0.4, 1)
        assists = [
            16.5,
            21.3,
            15.7,
            18.4,
            13.5,
            17.1,
            15,
            20.4,
            14.8,
            12.9,
            15.8,
            16.7,
            12.7,
            11.3,
            14.2,
            11.6,
        ][i]
        seats.append(
            dict(
                qq=f"demo-{i}",
                qq_name=alias,
                game_name=NAME,
                tag=TAG,
                source="live",
                games=100,
                wins=wins,
                losses=100 - wins,
                winrate=wins,
                kda=round((kills + assists) / deaths, 2),
                kills=kills,
                deaths=deaths,
                assists=assists,
                rank_text=f"{ranks[i]} · 前 {percentiles[i]}%",
                hexdata={"score": 2470 - i * 63 + (i * 37 % 105)},
                last30=100 - (i * 7 % 51),
            )
        )
    stats.assign_scores(seats)
    stats.assign_tiers(seats)
    seats.sort(key=lambda p: p["rank_no"])
    for player in seats:
        player["titles"] = stats.make_titles(player, seats)
    top = seats[0]
    top["hexdata"].update(
        recent_score=8.7,
        record="18胜12负",
        kda=4.52,
        winrate="60%",
        damage="29.1%",
        kp="72%",
        tank="16.8%",
        gold="24.3%",
        conversion="162%",
        streak=3,
    )
    top.update(
        presence={"state": "ONLINE"},
        queues=[("海克斯大乱斗", 68), ("单双排", 22), ("极地大乱斗", 10)],
        champion_pool=[
            dict(champion_id=cid, games=n, winrate=round(w * 100 / n, 1))
            for cid, n, w in zip(
                HEROES, (18, 15, 12, 10, 8), (12, 9, 8, 6, 5), strict=True
            )
        ],
        recent=[
            dict(
                win=v == "W",
                champion_id=list(HEROES)[i % 5],
                kda=GAMES[i],
                queue="海克斯大乱斗" if i % 3 else "单双排",
            )
            for i, v in enumerate("WWWLWWLLWW")
        ],
        teammates=[
            dict(name=p["qq_name"], count=n)
            for p, n in zip(seats[1:4], [26, 17, 13], strict=True)
        ],
        hours=[
            4,
            2,
            1,
            0,
            0,
            0,
            0,
            0,
            1,
            1,
            2,
            3,
            5,
            3,
            4,
            3,
            3,
            4,
            6,
            9,
            12,
            17,
            12,
            8,
        ],
    )
    return seats


def binding_example():
    """Same messages as /lol 绑定, displayed side by side for the docs."""
    from jinja2 import Environment, FileSystemLoader

    def reply(observable):
        status = SimpleNamespace(observable=observable, observer_display_name=MASK)
        return _bind_result("✅ 绑定成功", MASK, status)

    env = Environment(loader=FileSystemLoader(ROOT / "docs"), autoescape=True)
    return env.get_template("binding.html").render(
        mask=MASK, yes=reply(True), no=reply(False)
    )


def status_example():
    data = observer.context(
        {
            "healthy": True,
            "launcher_name": "WeGame",
            "lcu": {
                "login": "SUCCEEDED",
                "chat_ready": True,
            },
            "patch": {"checking": False},
            "game_version": "16.1.0",
            "installed_version": "16.1.0",
        },
        {
            "phase": "lcu_online",
            "actions": [
                "20:12  已启动 WeGame，等待登录",
                "20:13  已连接客户端",
                "20:14  好友列表已就绪",
            ],
        },
        True,
        True,
    )
    data["timestamp"] = "演示数据 · 20:15"
    return render.render_html("client_status.html", data)


def pages():
    players = roster()
    # Even a local checkout with optional private portraits must use public artwork.
    yield "binding", binding_example(), 1080, 5
    yield "observer", status_example(), 960, 0
    for theme in rank_themes.THEME_KEYS:
        ctx = rank_view.build_rank_context(players, GROUP, theme_name=theme)
        ctx["generated_text"] = "12-26 20:15"
        yield (
            f"rank-{theme}",
            render.render_html("lol_rank.html", ctx),
            1080,
            len(players),
        )
    card = presentation.card_context(
        players[0],
        GROUP,
        peers=players,
        theme_name="ionia",
        width=1080,
        champions=SimpleNamespace(display=HEROES.get),
    )
    card.update(
        generated_text="演示数据 · 12-26 20:15",
        first_play="2026-11-18",
        last_play="2026-12-26",
    )
    # Use the built-in initials instead of downloading hero avatars.
    for item in card["pool"]:
        item["icon"] = "data:,"
    yield "profile-ionia", render.render_html("lol_card.html", card), 1080, 1


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        options = {"headless": True}
        if sys.platform == "win32" and not Path(pw.chromium.executable_path).exists():
            options["channel"] = "msedge"
        browser = pw.chromium.launch(**options)
        try:
            page = browser.new_page(offline=True, device_scale_factor=1, locale="zh-CN")
            page.route("**/*", lambda route: route.abort())
            for name, html, width, expected in pages():
                if "qlogo.cn/" in html or "communitydragon.org/" in html:
                    raise ValueError("Unexpected remote image URL")
                page.set_viewport_size({"width": width, "height": 400})
                page.set_content(html, wait_until="load")
                page.evaluate("async () => { await document.fonts.ready }")
                page.wait_for_function(
                    "[...document.images].every(i => i.complete && i.naturalWidth > 0)"
                )
                visible = page.locator("body").inner_text()
                # The card lays out name and tag in separate flex children.
                masked = re.sub(r"\s+(?=#•)", "", visible)
                if masked.count(MASK) != expected or re.search(
                    r"#\s*\d{4,}|\d{7,}", visible
                ):
                    raise ValueError(f"{name}: check the masked IDs before publishing")
                if page.evaluate("document.documentElement.scrollWidth") != width:
                    raise ValueError(f"{name}: horizontal overflow")
                if name.startswith("rank-") and page.locator(".cover-art").count() != 1:
                    raise ValueError(f"{name}: missing cover")
                page.screenshot(path=OUT / f"{name}.jpg", full_page=True, quality=90)
                print(
                    name, width, page.evaluate("document.documentElement.scrollHeight")
                )
        finally:
            browser.close()


if __name__ == "__main__":
    with patch.object(rank_view, "DEFAULT_MASCOTS", None):
        main()

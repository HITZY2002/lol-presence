"""Render private cached rankings and check geometry before taking screenshots.

Run with the plugin requirements and a Chromium executable installed. Do not
commit the screenshots or cache: both may contain real player information.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from archive import rank_themes, rank_view, render, stats  # noqa: E402

VALIDATE = r"""
() => {
  const all = (s) => [...document.querySelectorAll(s)];
  const rect = (e) => e.getBoundingClientRect();
  const podium = all('.podium-card');
  const rows = all('.trow');
  const grids = all('.grid-row');
  const chips = all('.chip.title');
  const ranks = all('.rank > span');
  const images = [...document.images];
  const podiumIds = new Set(podium.map(el => el.dataset.player));
  const drift = grids.length ? [3,4,5,6,7].map(i => {
    const xs = grids.map(el => rect(el.children[i]).x);
    return Math.max(...xs) - Math.min(...xs);
  }) : [0,0,0,0,0];
  const width = document.documentElement.scrollWidth;
  const broken = images.filter(img => !img.complete || !img.naturalWidth).length;
  const badChips = chips.filter(el => {
    const grid = el.closest('.trow');
    return rect(el).height > 28 ||
      (grid && rect(el).right > rect(grid.children[3]).left)
      || getComputedStyle(el).whiteSpace !== 'nowrap';
  }).length;
  const badRanks = ranks.filter(el => el.scrollWidth > el.clientWidth ||
    getComputedStyle(el).textOverflow === 'ellipsis').length;
  const duplicates = rows.filter(el => podiumIds.has(el.dataset.player)).length;
  const checks = {
    canvas: width === 1080 && devicePixelRatio === 2 && scrollX === 0,
    tracks: drift.every(value => value === 0) && grids.every(el => el.children.length === 8),
    chips: badChips === 0,
    ranks: badRanks === 0,
    images: broken === 0,
    podium: duplicates === 0
  };
  const mascots = Object.fromEntries(all('[data-mascot]').map(el => [
    el.dataset.mascot, el.dataset.source === 'local' && el.querySelector('img')?.naturalWidth
      ? 'local' : 'svg'
  ]));
  return {
    checks, width, height: document.documentElement.scrollHeight, drift,
    badChips, badRanks, broken, duplicates, mascots,
    avatarFallbacks: all('.avatar[data-fallback]').length,
    cover: all('.cover-art').some(el => el.complete && el.naturalWidth > 0),
    players: rows.length + podium.length,
    order: podium.map(el => Number(el.dataset.place)),
    playerCounts: [podium.length, rows.length],
    badge95: all('.games-badge').some(el => el.textContent === '[95局]'),
    unranked: ranks.some(el => el.textContent === '未定级'),
    clippedNicknames: all('.trow .nick').filter(el => el.scrollWidth > el.clientWidth).length,
    lowScore: all('[data-tier="D"] .score-v').some(el => el.textContent === '16.5'),
    podiumRise: podium.length === 3 ? rect(podium[0]).y - rect(podium[1]).y : null
  };
}
"""


async def main() -> None:
    """Run geometry checks for real cached data plus isolated edge cases."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--browser", type=Path)
    parser.add_argument("--require-covers", action="store_true")
    args = parser.parse_args()
    players = sorted(
        json.loads(args.cache.read_text(encoding="utf-8"))["players"],
        key=lambda player: player.get("rank_no", 999),
    )
    if len(players) < 4:
        raise SystemExit(
            "A cache with at least four players is needed to check both layouts."
        )
    args.output.mkdir(parents=True, exist_ok=True)
    results = {}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            executable_path=args.browser, headless=True, args=["--hide-scrollbars"]
        )
        page = await browser.new_page(
            viewport={"width": 1080, "height": 700}, device_scale_factor=2
        )
        # These are screenshot assets, not player data. Bound failed remote avatars.
        await page.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith("https://q1.qlogo.cn/")
                else route.abort()
            ),
        )
        for theme in rank_themes.THEME_KEYS:
            board = rank_view.build_rank_context(players, "本群", theme_name=theme)
            await page.set_content(
                render.render_html("lol_rank.html", board),
                wait_until="domcontentloaded",
            )
            await page.wait_for_function(
                "document.fonts.status === 'loaded' && "
                "[...document.images].every(i => i.complete && i.naturalWidth > 0)"
            )
            result = await page.evaluate(VALIDATE)
            if (
                not all(result["checks"].values())
                or result["order"] != [2, 1, 3]
                or result["playerCounts"] != [3, len(players) - 3]
                or result["podiumRise"] != 24
                or (args.require_covers and theme != "ai_moe" and not result["cover"])
                or (
                    theme == "ai_moe"
                    and not set("SAB") <= set(result["mascots"]) <= set("SABCDX")
                )
            ):
                raise AssertionError((theme, result))
            path = args.output / f"preview_{theme}.png"
            await page.screenshot(path=path, full_page=True, animations="disabled")
            result["path"] = str(path.resolve())
            print(theme, result, flush=True)

            # Exercise layout edge cases without altering the real screenshots or cache.
            edge = [
                dict(
                    player,
                    games=95,
                    qq_name="小牛广博的超级无敌大牛牛" * 5,
                    score=16.5,
                    tier=stats.TIERS[-1],
                    rank_text="未定级",
                    rank={},
                )
                if i == 3
                else player
                for i, player in enumerate(players)
            ]
            board = rank_view.build_rank_context(edge, "验收", theme_name=theme)
            await page.set_content(
                render.render_html("lol_rank.html", board),
                wait_until="domcontentloaded",
            )
            await page.wait_for_function(
                "document.fonts.status === 'loaded' && "
                "[...document.images].every(i => i.complete && i.naturalWidth > 0)"
            )
            edge_result = await page.evaluate(VALIDATE)
            if (
                not edge_result["badge95"]
                or not edge_result["clippedNicknames"]
                or not edge_result["unranked"]
                or not edge_result["lowScore"]
                or not all(edge_result["checks"].values())
            ):
                raise AssertionError((theme, "95-game fixture", edge_result))
            result["fixture95_pass"] = True
            result["longNicknamePass"] = True
            results[theme] = result

        board = rank_view.build_rank_context(
            players, "验收", theme_name="ai_moe", mascot_dir=args.output / "missing"
        )
        await page.set_content(
            render.render_html("lol_rank.html", board), wait_until="domcontentloaded"
        )
        await page.wait_for_function(
            "document.fonts.status === 'loaded' && "
            "[...document.images].every(i => i.complete && i.naturalWidth > 0)"
        )
        small = await page.evaluate(VALIDATE)
        if (
            not all(small["checks"].values())
            or not set("SAB") <= set(small["mascots"]) <= set("SABCD")
            or set(small["mascots"].values()) != {"svg"}
        ):
            raise AssertionError(("offline mascots", small))
        results["ai_moe"]["svgFallbackVerified"] = small["mascots"]
        for count in (1, 2, 3):
            board = rank_view.build_rank_context(players[:count], "验收")
            await page.set_content(render.render_html("lol_rank.html", board))
            if (
                await page.locator(".standings").count()
                or await page.locator(".podium-card").count() != count
            ):
                raise AssertionError(("small group should only show podium", count))
        await browser.close()
    (args.output / "validation.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    asyncio.run(main())

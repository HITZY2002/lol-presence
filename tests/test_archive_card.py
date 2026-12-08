from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from astrbot.api.message_components import At
from PIL import Image

from astrbot_plugin_lol_presence.archive import presentation, rank_themes, render
from astrbot_plugin_lol_presence.archive.service import ArchiveService
from astrbot_plugin_lol_presence.main import LolPresencePlugin


def test_card_reuses_rank_assets_and_shows_sample_scope(tmp_path):
    player = {
        "qq": "123456789",
        "qq_name": "群友",
        "game_name": "召唤师",
        "tag": "1234",
        "rank_no": 2,
        "rank_total": 8,
        "rank_text": "≈钻石 2 · 约前 4.5%",
        "source": "live",
        "games": 95,
        "wins": 0,
        "losses": 95,
        "winrate": 0.0,
        "kda": 0.0,
        "score": 0.0,
        "hexdata": {"score": 0, "streak": 0},
        "stale": True,
    }
    for theme in rank_themes.THEME_KEYS:
        context = presentation.card_context(
            player, theme_name=theme, max_games=100, mascot_dir=tmp_path
        )
        html = render.render_html("lol_card.html", context)
        assert f'data-theme="{theme}"' in html
        assert "实际 95 局 · 取样上限 100 局" in html
        assert "上次缓存" in html
        assert "钻石 II" in html
        assert "TOP 4.5%" in html
        assert "<strong>0.0%</strong>" in html
        assert "<strong>0</strong>" in html
        assert "QQ 123456789" not in html
        if theme == "ai_moe":
            assert context["mascot"]["key"] == "D"
            assert 'data-source="svg"' in html
        else:
            assert context["cover_url"].startswith("data:image/webp;base64,")


def test_card_marks_index_only_and_uses_no_phantom_peer_average():
    player = {"qq": "10", "games": 7, "source": "index", "winrate": 0, "kda": 0}
    other = {"qq": "11", "games": 2, "source": "index", "winrate": 0, "kda": 0}
    context = presentation.card_context(player, peers=[player, other], width=300)
    assert context["width"] == 640
    assert not context["has_games"]
    assert context["source_label"] == "仅历史索引"
    assert not context["radar"]["poly"] and not context["radar"]["avg_poly"]
    assert all(d["value"] == "—" for d in context["radar"]["dims"])
    html = render.render_html("lol_card.html", context)
    assert "实际 7 局" in html
    assert "无对局明细" in html
    assert "未定级" in html


@pytest.mark.asyncio
@pytest.mark.parametrize("reject_image", [False, True])
async def test_dossier_uses_member_mention_and_handles_delivery(reject_image):
    requested = {"qq": "97", "game_name": "被查询玩家", "score": 62}
    plugin = LolPresencePlugin.__new__(LolPresencePlugin)
    plugin.archive = SimpleNamespace(
        players=AsyncMock(return_value=[{"qq": "23"}, requested]),
        render_card=AsyncMock(return_value="lol_archive.jpg"),
    )
    event = SimpleNamespace(
        message_str="lol档案 @被查询成员(97)",
        get_messages=lambda: [At(qq="10"), At(qq=97)],
        get_self_id=lambda: "10",
        get_sender_id=lambda: "23",
        get_group=AsyncMock(return_value=SimpleNamespace(group_name="测试群")),
        send=AsyncMock(side_effect=RuntimeError("rejected") if reject_image else None),
        plain_result=lambda text: text,
    )

    results = [result async for result in plugin.cmd_archive_card(event)]

    plugin.archive.render_card.assert_awaited_once_with(requested, "测试群")
    event.send.assert_awaited_once()
    assert event.send.await_args.args[0][0].file == "lol_archive.jpg"
    if reject_image:
        assert results == [
            "「被查询玩家」档案图片发送失败。综合战力：62/100。请稍后重试。"
        ]
    else:
        assert not results


@pytest.mark.asyncio
async def test_archive_default_draws_a_theme_for_each_render(tmp_path, monkeypatch):
    selections = iter(("ionia", "demacia", "vct", "arcane"))

    def draw(options):
        assert options == rank_themes.THEME_KEYS
        return next(selections)

    monkeypatch.setattr("random.choice", draw)
    send = AsyncMock(return_value="lol_archive.jpg")
    monkeypatch.setattr(render, "render_to_file", send)
    service = ArchiveService(SimpleNamespace(config={}, data_dir=tmp_path))
    player = {"qq": "23", "rank_no": 1, "rank_total": 1}
    await service.render_rank([player])
    await service.render_rank([player])
    await service.render_card(player)
    await service.render_card(player)
    for call, key in zip(
        send.await_args_list, ("ionia", "demacia", "vct", "arcane"), strict=True
    ):
        assert f'data-theme="{key}"' in call.args[2]


@pytest.mark.parametrize(("fmt", "suffix"), [("JPEG", ".jpg"), ("PNG", ".png")])
def test_archive_image_extension_matches_payload(tmp_path, monkeypatch, fmt, suffix):
    monkeypatch.setattr(render.tempfile, "tempdir", str(tmp_path))
    data = BytesIO()
    Image.new("RGB", (2, 2)).save(data, format=fmt)
    path = Path(render._save_temp_img(data.getvalue()))
    assert path.suffix == suffix
    with Image.open(path) as img:
        assert img.format == fmt

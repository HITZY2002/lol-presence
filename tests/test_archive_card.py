from astrbot_plugin_lol_presence.archive import presentation, rank_themes, render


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

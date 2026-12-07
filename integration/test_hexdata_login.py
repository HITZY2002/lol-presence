"""Exercise automatic email login against isolated local UI, not real accounts."""

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from astrbot_plugin_lol_presence.services import hexdata_browser
from astrbot_plugin_lol_presence.services.hexdata_browser import (
    HexdataBrowser,
    HexdataError,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("HEXDATA_BROWSER_TESTS") != "1",
    reason="Opt-in isolated browser tests",
)

HTML = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><body>
<article data-matchmaking-state="idle">
<label for="game">游戏 ID</label><input id="game">
<button id="query" onclick="query()">登录后查询</button>
<section role="region" aria-label="战绩卡" data-card-state="idle" hidden>
<button onclick="card()">生成战绩卡</button></section></article>
<script>
let authenticated = false;
function login() {
  document.body.insertAdjacentHTML('beforeend',`<div role="dialog">
    <p>验证码登录 / 注册 LOGIN_CHALLENGE</p>
    <button onclick="void 0">验证码登录 / 注册</button>
    <label for="email">邮箱</label><input id="email">
    <button onclick="send()">获取验证码</button></div>`);
}
function send() {
  document.querySelector('[role="dialog"]').innerHTML = `<label for="code">验证码</label><input id="code">
    <button onclick="submit()">登录/注册</button>`;
}
function submit() {
  if(document.getElementById('code').value !== '123456') return;
  if (NEW_ACCOUNT) document.querySelector('[role="dialog"]').innerHTML = '<p>已为专用邮箱新建账号。</p><button onclick="complete()">继续</button>';
  else complete();
}
function complete() {
  authenticated = true;
  document.querySelector('[role="dialog"]').remove();
  document.getElementById('query').textContent = '查分';
}
function query() {
  if(!authenticated) { login(); return; }
  document.querySelector('article').dataset.matchmakingState = 'ready';
  document.querySelector('section').hidden = false;
}
function card() {
  const section=document.querySelector('section'), canvas=document.createElement('canvas');
  canvas.width=32;canvas.height=48;
  const image=new Image();image.alt=document.getElementById('game').value+' 的 Hexdata 战绩卡';
  image.onload=()=>section.dataset.cardState='ready';image.src=canvas.toDataURL('image/png');section.append(image);
}
if (AFTER_QUERY) document.getElementById('query').textContent='查分';
</script></body></html>"""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "new_account,after_query,challenge",
    [
        (False, False, False),
        (True, False, False),
        (False, True, False),
        (False, False, True),
    ],
)
async def test_auto_login_once_then_original_card(
    tmp_path, monkeypatch, new_account, after_query, challenge
):
    mailbox = SimpleNamespace(
        address="bot@example.test",
        validate=AsyncMock(),
        messages=AsyncMock(return_value=[]),
        mark_attempt=Mock(),
        wait_for_code=AsyncMock(return_value="123456"),
    )
    monkeypatch.setattr(hexdata_browser, "HexdataMailbox", lambda _: mailbox)
    service = HexdataBrowser(
        tmp_path,
        {
            "enabled": True,
            "auto_login": True,
            "headless": True,
            "browser_channel": os.environ.get("HEXDATA_TEST_CHANNEL", "msedge"),
        },
    )
    try:
        await service._start_browser()
        fixture = (
            HTML.replace("NEW_ACCOUNT", "true" if new_account else "false")
            .replace("AFTER_QUERY", "true" if after_query else "false")
            .replace("LOGIN_CHALLENGE", "安全验证" if challenge else "")
        )
        await service._context.route(
            "**/*",
            lambda route: route.fulfill(
                status=200, content_type="text/html", body=fixture
            ),
        )
        if challenge:
            with pytest.raises(HexdataError, match="人工验证"):
                await service.get_card("测试#12345")
            mailbox.mark_attempt.assert_not_called()
            mailbox.wait_for_code.assert_not_awaited()
        else:
            result = await service.get_card("测试#12345")
            assert result.path.is_file()
            mailbox.mark_attempt.assert_called_once()
            mailbox.wait_for_code.assert_awaited_once()
            assert (await service.get_card("测试#12345")).cached
            mailbox.mark_attempt.assert_called_once()
    finally:
        await service.close()

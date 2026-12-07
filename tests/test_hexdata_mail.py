"""Mailbox isolation, freshness, polling, and persistent cooldown tests."""

import json
import time
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from astrbot_plugin_lol_presence.services import hexdata_mail
from astrbot_plugin_lol_presence.services.hexdata_mail import (
    HexdataMailbox,
    MailboxError,
)


@pytest.fixture
def mailbox(tmp_path):
    path = tmp_path / "hexdata-mailbox.json"
    path.write_text(
        json.dumps(
            {
                "api_base": "https://mail.example.test",
                "address": "bot@example.test",
                "address_jwt": "private-test-jwt",
            }
        ),
        encoding="utf-8",
    )
    return HexdataMailbox(path)


def message(**updates):
    row = {
        "id": 1,
        "address": "bot@example.test",
        "sender": "Hexdata <noreply@hexdata.com.cn>",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "subject": "Hexdata 登录验证码",
        "text": "验证码：123456",
    }
    row.update(updates)
    return row


@pytest.mark.asyncio
async def test_only_fresh_matching_mail_is_used(mailbox):
    mailbox.messages = AsyncMock(
        return_value=[
            message(id=1),
            message(id=2, address="someone@example.test"),
            message(id=3, sender="fake@not-hexdata.com.cn"),
            message(id=4, created_at="2000-01-01 00:00:00"),
            message(id=5, created_at="invalid"),
            message(id=6, text="验证码：123456 或 另一个验证码：654321"),
            message(
                id=7,
                sender="Hexdata <login@mail.hexdata.com.cn>",
                text="验证码为 987654",
            ),
        ]
    )
    assert await mailbox.wait_for_code(time.time(), {"1"}) == "987654"


@pytest.mark.asyncio
async def test_html_code_and_utc_timestamp(mailbox):
    mailbox.messages = AsyncMock(
        return_value=[
            message(
                text="",
                html="<p>验证码：<b>456789</b></p>",
                created_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            )
        ]
    )
    assert await mailbox.wait_for_code(time.time(), set()) == "456789"


@pytest.mark.asyncio
async def test_compressed_mail_body_is_read_from_detail(mailbox):
    mailbox.messages = AsyncMock(return_value=[message(text="", html="")])
    mailbox._request = AsyncMock(
        return_value=message(
            text="",
            html="<h2>HexBox 验证码</h2><p>您好，请使用以下验证码登录 HexBox：</p><b>345678</b><p>验证码有效期10分钟。</p>",
        )
    )
    assert await mailbox.wait_for_code(time.time(), set()) == "345678"
    mailbox._request.assert_awaited_once_with("/api/parsed_mail/1")


@pytest.mark.asyncio
async def test_detail_identity_must_also_match(mailbox):
    mailbox.messages = AsyncMock(return_value=[message(text="", html="")])
    mailbox._request = AsyncMock(return_value=message(address="other@example.test"))
    with pytest.raises(MailboxError):
        await mailbox.wait_for_code(time.time(), set(), timeout=0.01)


@pytest.mark.asyncio
async def test_polling_does_not_reuse_unrelated_or_old_mail(mailbox):
    mailbox.messages = AsyncMock(return_value=[message(sender="noreply@example.test")])
    with pytest.raises(MailboxError, match="不会重复发送"):
        await mailbox.wait_for_code(time.time(), set(), timeout=0.01)


def test_cooldown_survives_reload(mailbox):
    mailbox.mark_attempt()
    reloaded = HexdataMailbox(mailbox.path)
    with pytest.raises(MailboxError, match="冷却"):
        reloaded.mark_attempt()


def test_broken_cooldown_fails_closed(mailbox):
    mailbox.path.with_name("hexdata-login-attempt.json").write_text(
        "broken", encoding="utf-8"
    )
    with pytest.raises(MailboxError, match="冷却状态"):
        mailbox.mark_attempt()


@pytest.mark.parametrize(
    "base",
    [
        "http://mail.example.test",
        "https://user:pass@mail.example.test",
        "https://mail.example.test?key=secret",
        "https://mail.example.test/api",
    ],
)
def test_unsafe_api_origin_is_rejected(tmp_path, base):
    path = tmp_path / "hexdata-mailbox.json"
    path.write_text(
        json.dumps(
            {
                "api_base": base,
                "address": "bot@example.test",
                "address_jwt": "private-test-jwt",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(MailboxError) as error:
        HexdataMailbox(path)
    assert "private-test-jwt" not in str(error.value)


@pytest.mark.asyncio
async def test_jwt_must_match_exact_mailbox(mailbox):
    mailbox._request = AsyncMock(return_value={"address": "other@example.test"})
    with pytest.raises(MailboxError, match="不一致"):
        await mailbox.validate()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [302, 401, 403, 429, 500])
async def test_http_errors_do_not_leak_credentials(mailbox, monkeypatch, status):
    class Response:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def json(self):
            return {"address": "bot@example.test", "private": "private-test-jwt"}

    Response.status = status

    class Client(Response):
        def __init__(self, **_):
            pass

        def get(self, url, **kwargs):
            assert kwargs["allow_redirects"] is False
            assert url == "https://mail.example.test/api/settings"
            assert kwargs["headers"]["Authorization"] == "Bearer private-test-jwt"
            return Response()

    monkeypatch.setattr(hexdata_mail.aiohttp, "ClientSession", Client)
    with pytest.raises(MailboxError) as error:
        await mailbox.validate()
    assert "private-test-jwt" not in str(error.value)

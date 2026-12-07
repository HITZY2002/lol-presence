"""Provision one persistent Hexdata mailbox without printing its credentials."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.hexdata_mail import HexdataMailbox, MailboxError  # noqa: E402


async def main() -> None:
    """Create only when no credential file exists; never rotate on failure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--api-base", required=True)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--site-password-file", type=Path)
    args = parser.parse_args()
    path = args.data_dir / "hexdata-mailbox.json"
    if path.exists():
        mailbox = HexdataMailbox(path)
        await mailbox.validate()
        print(
            json.dumps(
                {
                    "ok": True,
                    "reused": True,
                    "address": mailbox.address,
                    "credentials_file": str(path),
                }
            ),
            flush=True,
        )
        return
    base = args.api_base.rstrip("/")
    parsed = urlsplit(base)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path
    ):
        raise MailboxError("Use a plain HTTPS API origin")
    headers = {"x-lang": "zh"}
    if args.site_password_file:
        password = args.site_password_file.read_text(encoding="utf-8-sig").strip()
        if not password or "\n" in password or "\r" in password:
            raise MailboxError("The service password file is invalid")
        headers["x-custom-auth"] = password
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as client:
        async with client.get(
            base + "/open_api/settings", headers=headers, allow_redirects=False
        ) as response:
            if response.status != 200:
                raise MailboxError("Cannot read mailbox creation settings")
            settings = await response.json()
        if not settings.get("enableUserCreateEmail") or settings.get(
            "disableAnonymousUserCreateEmail"
        ):
            raise MailboxError("Mailbox creation requires manual authorization")
        if settings.get("cfTurnstileSiteKey") or settings.get(
            "enableGlobalTurnstileCheck"
        ):
            raise MailboxError(
                "Mailbox creation requires human verification; no request was submitted"
            )
        if args.domain not in settings.get("domains", []):
            raise MailboxError("The requested domain is not available")
        args.data_dir.mkdir(parents=True, exist_ok=True)
        intent = args.data_dir / "hexdata-mailbox-request.json"
        if intent.exists():
            raise MailboxError(
                "A previous creation result needs manual recovery; a second mailbox will not be created"
            )
        name = "lolpresence" + secrets.token_hex(6)
        with intent.open("x", encoding="utf-8") as stream:
            json.dump(
                {"name": name, "domain": args.domain, "created_at": time.time()}, stream
            )
        async with client.post(
            base + "/api/new_address",
            headers=headers,
            json={"name": name, "domain": args.domain, "enableRandomSubdomain": False},
            allow_redirects=False,
        ) as response:
            if response.status != 200:
                raise MailboxError(
                    "Mailbox creation failed; no automatic retry was performed"
                )
            data = await response.json()
        address, jwt = data.get("address"), data.get("jwt")
        if (
            not isinstance(address, str)
            or not isinstance(jwt, str)
            or not jwt
            or address.casefold() != f"{name}@{args.domain}".casefold()
        ):
            raise MailboxError(
                "Mailbox creation returned an unexpected identity; manual recovery is required"
            )
        credentials = {
            "api_base": base,
            "address": address,
            "address_jwt": jwt,
            "created_at": time.time(),
        }
        if args.site_password_file:
            credentials["site_password_file"] = str(args.site_password_file.resolve())
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(credentials, stream, ensure_ascii=False, indent=2)
    mailbox = HexdataMailbox(path)
    await mailbox.validate()
    await mailbox.messages()
    print(
        json.dumps(
            {
                "ok": True,
                "reused": False,
                "address": mailbox.address,
                "credentials_file": str(path),
                "inbox_available": True,
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (
        MailboxError,
        aiohttp.ClientError,
        OSError,
        ValueError,
        asyncio.TimeoutError,
    ) as exc:
        print(
            str(exc)
            if isinstance(exc, MailboxError)
            else f"Mailbox setup failed ({type(exc).__name__}); credentials were not printed",
            file=sys.stderr,
        )
        raise SystemExit(1) from None

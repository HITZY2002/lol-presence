"""Provision extra plugin-owned mailboxes for concurrent Hexdata lookups.

用法（在 AstrBot venv 里执行）：

    python scripts/hexdata_accounts_setup.py --data-dir <插件数据目录> --count 3

脚本只会 **新增** ``hexdata-mailbox-N.json``，从不覆盖或轮换已有凭据。
邮箱首次使用时由 ``/lol 查分`` 的自动续登流程完成 Hexdata 注册/登录（验证码
登录/注册一体），不需要手动输入密码。只打印邮箱地址，不打印任何 JWT 或密码。
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.hexdata_mail import (  # noqa: E402
    HexdataMailbox,
    MailboxError,
    discover_mailbox_files,
    mailbox_index,
    provision_mailbox,
    read_service_settings,
)

MAX_ACCOUNTS = 12


def _load_primary(paths: list[Path]) -> tuple[str, str, str, Path]:
    """Read base/domain/password reference from the first provisioned mailbox."""
    if not paths:
        raise MailboxError(
            "还没有任何邮箱凭据。先按 README 用 scripts/hexdata_mail_setup.py 创建第一个邮箱。"
        )
    data = json.loads(paths[0].read_text(encoding="utf-8-sig"))
    api_base = str(data.get("api_base") or "").rstrip("/")
    address = str(data.get("address") or "")
    if "@" not in address:
        raise MailboxError("已有邮箱凭据缺少有效地址，请人工检查。")
    domain = address.rsplit("@", 1)[1].strip()
    password_file = data.get("site_password_file")
    if not password_file:
        raise MailboxError(
            "已有邮箱凭据没有记录邮箱服务密码文件，无法自动开户；请用 --site-password-file 指定。"
        )
    return api_base, domain, str(password_file), paths[0]


def main() -> None:
    """Create the requested number of mailboxes without touching existing ones."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--count", type=int, default=2, help="要新建的邮箱数量（默认 2）")
    parser.add_argument("--api-base", help="覆盖邮箱服务地址（默认取已有凭据）")
    parser.add_argument("--domain", help="覆盖邮箱域名（默认取已有凭据）")
    parser.add_argument(
        "--site-password-file", type=Path, help="邮箱服务密码文件（x-custom-auth）"
    )
    args = parser.parse_args()

    data_dir: Path = args.data_dir
    if not data_dir.is_dir():
        raise MailboxError(f"数据目录不存在：{data_dir}")
    if args.count < 1:
        raise MailboxError("--count 必须大于 0。")

    paths = discover_mailbox_files(data_dir)
    api_base, domain, password_file, _primary = _load_primary(paths)
    api_base = args.api_base.rstrip("/") if args.api_base else api_base
    domain = args.domain or domain
    password_file_path = args.site_password_file or Path(password_file)
    password = password_file_path.read_text(encoding="utf-8-sig").strip()
    if not password:
        raise MailboxError("邮箱服务密码文件为空，本次未创建任何邮箱。")

    indexes = [index for index in (mailbox_index(p) for p in paths) if index]
    next_index = max(indexes, default=1) + 1
    if next_index + args.count - 1 > MAX_ACCOUNTS:
        raise MailboxError(
            f"账号总数不能超过 {MAX_ACCOUNTS} 个，本次未创建任何邮箱。"
        )

    settings = None
    created: list[Path] = []
    try:
        import asyncio

        settings = asyncio.run(read_service_settings(api_base, password))
        if not settings.get("enableUserCreateEmail") or settings.get(
            "disableAnonymousUserCreateEmail"
        ):
            raise MailboxError("邮箱服务当前不允许自助创建地址，本次未创建。")
        if settings.get("cfTurnstileSiteKey") or settings.get(
            "enableGlobalTurnstileCheck"
        ):
            raise MailboxError("邮箱服务要求人机验证，本次未创建任何邮箱。")
        if domain not in (settings.get("domains") or []):
            raise MailboxError(f"邮箱服务不提供域名 {domain}，本次未创建。")

        for offset in range(args.count):
            index = next_index + offset
            name = "lolpresence" + secrets.token_hex(6)
            destination = data_dir / (
                "hexdata-mailbox.json" if index == 1 else f"hexdata-mailbox-{index}.json"
            )
            if destination.exists():
                raise MailboxError(f"目标凭据已存在，拒绝覆盖：{destination.name}")
            asyncio.run(
                provision_mailbox(
                    api_base=api_base,
                    domain=domain,
                    name=name,
                    credentials_path=destination,
                    password=password,
                    password_file=password_file_path,
                )
            )
            mailbox = HexdataMailbox(destination)
            asyncio.run(mailbox.validate())
            asyncio.run(mailbox.messages())
            created.append(destination)
    except Exception:
        for path in created:
            try:
                path.unlink()
            except OSError:
                pass
        raise

    print(
        json.dumps(
            {
                "ok": True,
                "created": [
                    {
                        "file": path.name,
                        "address": json.loads(
                            path.read_text(encoding="utf-8-sig")
                        ).get("address", ""),
                    }
                    for path in created
                ],
                "total_accounts": len(discover_mailbox_files(data_dir)),
                "note": "首次 /lol 查分 会自动走验证码登录/注册，无需手动输入密码。",
            },
            ensure_ascii=False,
            indent=1,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except MailboxError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from None
    except Exception as exc:  # noqa: BLE001
        print(f"开户失败（{type(exc).__name__}），未打印任何密钥。", file=sys.stderr)
        raise SystemExit(1) from None

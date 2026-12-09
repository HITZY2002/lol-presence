"""Generate a WireSock profile that only routes Tencent SGP/RSO traffic.

国服 SGP（``*.lol.qq.com:21019``）在部分出口网络会被 TLS 重置。推荐做法：用
WireGuard/WireSock 连一台国内中转（如阿里云），并让**只有 SGP/RSO 目标 IP**
走隧道，其它流量保持原样。

用法（在任一 Python 3.10+ 环境）：

    python scripts/wiresock_sgp_profile.py \
        --input  D:\path\to\full-tunnel.conf \
        --output D:\path\to\lol-sgp-all.conf

脚本只改 ``AllowedIPs``（按当前 DNS 解析结果生成 SGP/RSO 的 /32 与 /24 网段），
并移除 ``#@ws:AllowedApps`` 限制（按目标捕获而非按应用捕获，避免与其它 TUN
冲突）；**不会输出或上传私钥**。生成后：

    wiresock-connect-cli import D:\path\to\lol-sgp-all.conf
    wiresock-connect-cli connect lol-sgp-all -exit

同时把插件配置 ``match_provider.proxy`` 留空（否则 SGP 请求会被 HTTP 代理
再次带走，绕过隧道）。
"""

from __future__ import annotations

import argparse
import socket
from pathlib import Path

SGP_HOSTS = [
    "nj100-sgp.lol.qq.com",
    "hn1-k8s-sgp.lol.qq.com",
    "hn10-k8s-sgp.lol.qq.com",
    "tj100-sgp.lol.qq.com",
    "tj101-sgp.lol.qq.com",
    "gz100-sgp.lol.qq.com",
    "cq100-sgp.lol.qq.com",
    "bgp2-k8s-sgp.lol.qq.com",
    "pbe-sgp.lol.qq.com",
    "prepbe-sgp.lol.qq.com",
    "prod-rso.lol.qq.com",
]


def resolve_ranges(hosts: list[str]) -> list[str]:
    """Resolve hosts to /32 plus their /24, so nearby gateway IPs also match."""
    ranges: set[str] = set()
    for host in hosts:
        try:
            infos = socket.getaddrinfo(host, None)
        except OSError:
            continue
        for info in infos:
            address = info[4][0]
            if ":" in address:
                continue
            ranges.add(address + "/32")
            ranges.add(".".join(address.split(".")[:3]) + ".0/24")
    return sorted(ranges)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="现有全量隧道配置")
    parser.add_argument("--output", type=Path, required=True, help="输出的分流配置")
    parser.add_argument(
        "--mode",
        choices=("full", "sgp-only"),
        default="full",
        help=(
            "full=整个系统流量走中转（推荐：游戏登录与 SGP 都能通）；"
            "sgp-only=只把腾讯 SGP/RSO 目标 IP 走中转（仅机器人查战绩，游戏本体仍走本地网络）"
        ),
    )
    args = parser.parse_args()

    ranges = resolve_ranges(SGP_HOSTS)
    if not ranges:
        raise SystemExit("无法解析任何 SGP 域名，请检查 DNS")
    lines: list[str] = []
    for line in args.input.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if stripped.startswith("AllowedIPs"):
            if args.mode == "full":
                lines.append("AllowedIPs = 0.0.0.0/0")
            else:
                lines.append("AllowedIPs = " + ",".join(ranges))
        elif stripped.startswith("#@ws:AllowedApps"):
            # 不按应用捕获：按目标（或全量）捕获，避免与 Clash TUN 等其它 VPN 冲突。
            continue
        else:
            lines.append(line)
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written {args.output} with {len(ranges)} SGP/RSO ranges")


if __name__ == "__main__":
    main()

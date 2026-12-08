"""HTML 渲染（移植自 astrbot_plugin_lol_archive/core/render.py）。

沿用原插件的 T2I 方案：本地 HTTP 渲染服务（默认
``http://127.0.0.1:6191/text2img``）+ jinja2 模板，返回临时图片路径。
jinja2 是 AstrBot 运行环境的既有依赖，这里做延迟导入：
没有装 jinja2 的环境仍可导入本模块，只有真正渲染时才报 ``RenderError``。
"""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import aiohttp

logger = logging.getLogger("lol_presence.archive")

_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"
_ENV = None


class RenderError(RuntimeError):
    """渲染流程失败（T2I 服务不可用 / 模板缺失 / 依赖缺失）。"""


def _env():
    """惰性构建 jinja2 环境（模板目录固定在本模块 templates/ 下）。"""
    global _ENV
    if _ENV is None:
        try:
            import jinja2
        except ImportError as exc:  # pragma: no cover - AstrBot 环境自带 jinja2
            raise RenderError("渲染需要 jinja2，请先安装：pip install jinja2") from exc
        _ENV = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(_TEMPLATE_DIR)),
            autoescape=True,
            trim_blocks=True,
            lstrip_blocks=True,
        )
    return _ENV


def render_html(template_name: str, data: dict[str, Any]) -> str:
    """把数据套进模板，返回 HTML 文本。"""
    return _env().get_template(template_name).render(**data)


async def render_image(
    endpoint: str,
    token: str,
    html: str,
    *,
    width: int = 900,
    timeout_sec: int = 60,
    scale_level: str = "high",
) -> bytes:
    """调用 T2I 服务把 HTML 渲染成 PNG/JPEG 字节。"""
    if not endpoint:
        raise RenderError("没有配置 T2I 服务地址")
    url = endpoint.rstrip("/")
    if not url.endswith("/generate"):
        url += "/generate"
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    payload = {
        "html": html,
        "json": False,
        "options": {
            "full_page": True,
            "type": "jpeg",
            "quality": 90,
            "viewport_width": width,
            "viewport_height": 900,
            "device_scale_factor_level": scale_level,
            "timeout": 45000,
        },
    }
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=timeout_sec)
        ) as session:
            async with session.post(url, json=payload, headers=headers) as resp:
                body = await resp.read()
                if resp.status != 200:
                    raise RenderError(f"T2I 服务返回 HTTP {resp.status}")
    except asyncio.TimeoutError as exc:
        raise RenderError("T2I 服务超时") from exc
    except aiohttp.ClientError as exc:
        raise RenderError(f"无法连接 T2I 服务：{exc}") from exc
    if not body.startswith((b"\x89PNG", b"\xff\xd8")):
        raise RenderError("T2I 服务没有返回图片")
    return body


def _save_temp_img(data: bytes) -> str:
    """Save a screenshot with an extension matching its payload."""
    try:
        from astrbot.core.utils.astrbot_path import get_astrbot_temp_path
    except ImportError:
        directory = None
    else:
        directory = Path(get_astrbot_temp_path())
        directory.mkdir(parents=True, exist_ok=True)
    suffix = ".png" if data.startswith(b"\x89PNG") else ".jpg"
    fd, path = tempfile.mkstemp(prefix="lol_archive_", suffix=suffix, dir=directory)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    return path


async def render_to_file(
    endpoint: str, token: str, html: str, *, width: int = 900, scale_level: str = "high"
) -> str:
    """渲染并落盘，返回本地图片路径。"""
    data = await render_image(
        endpoint, token, html, width=width, scale_level=scale_level
    )
    return await asyncio.get_running_loop().run_in_executor(None, _save_temp_img, data)


def fmt_ts(ts_ms: int | float | None) -> str:
    if not ts_ms:
        return "—"
    return time.strftime("%Y-%m-%d", time.localtime(int(ts_ms) / 1000))


def ago_text(ts_ms: int | float | None) -> str:
    if not ts_ms:
        return "从未"
    delta = time.time() - int(ts_ms) / 1000
    if delta < 3600:
        return f"{max(1, int(delta // 60))} 分钟前"
    if delta < 86400:
        return f"{int(delta // 3600)} 小时前"
    return f"{int(delta // 86400)} 天前"


def hour_bars(hours: list[int]) -> list[dict]:
    peak = max(hours) if hours else 0
    return [
        {
            "count": count,
            "pct": max(round(count / peak * 100), 2 if count else 0) if peak else 0,
        }
        for count in hours
    ]


HOUR_LABELS = [
    "0",
    "",
    "",
    "3",
    "",
    "",
    "6",
    "",
    "",
    "9",
    "",
    "",
    "12",
    "",
    "",
    "15",
    "",
    "",
    "18",
    "",
    "",
    "21",
    "",
    "",
]

QUEUE_ICON = {
    "单双排": "单双",
    "灵活排位": "灵活",
    "海克斯大乱斗": "海斗",
    "极地大乱斗": "大乱斗",
}

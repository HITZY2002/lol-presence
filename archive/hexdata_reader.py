"""从 Hexdata 海斗查分卡里读出数值（移植自 astrbot_plugin_lol_archive/core/hexdata.py）。

查分插件只把卡片截图落盘，没有结构化数据；这里用支持图片的模型读一次，
按文件大小 + 修改时间缓存，之后不再重复调用。视觉 provider 由宿主插件注入
（``host.vision_provider``），为 None 时直接跳过海斗数据。
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import time
from pathlib import Path

logger = logging.getLogger("lol_presence.archive")

PROMPT = (
    "这是一张 Hexdata 英雄联盟海斗战绩卡。请读出卡上的数值，"
    "只输出一个 JSON，不要解释、不要 Markdown：\n"
    '{"riot_id":"游戏名#标签","score":海斗隐藏分,"rank_text":"折合段位",'
    '"recent_score":近期局内表现评分,"record":"近30局胜-负","streak":连胜数,'
    '"damage":"伤害占比","tank":"承伤占比","gold":"经济占比","conversion":伤害转化,'
    '"kp":"参团率","kda":场均KDA,"winrate":"胜率","persona":"海斗人格"}'
)


def _parse_json(raw: str) -> dict | None:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.split("```")[1] if "```" in text[3:] else text[3:]
        text = text.removeprefix("json").strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _to_data_uri(path: Path, max_width: int = 900) -> str:
    """把卡片截图压成 data URI；Pillow 只在这一步惰性导入。"""
    from PIL import Image

    with Image.open(path) as img:
        img = img.convert("RGB")
        width, height = img.size
        if width > max_width:
            img = img.resize(
                (max_width, int(height * max_width / width)), Image.LANCZOS
            )
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


class HexdataReader:
    """按目录扫描海斗卡，调用视觉模型读卡，结果按文件指纹缓存。"""

    def __init__(self, cards_dir: Path, cache_path: Path, provider=None) -> None:
        self.cards_dir = Path(cards_dir)
        self.cache_path = Path(cache_path)
        self.provider = provider
        self._cache = self._load_cache()
        self.failed = False

    def _load_cache(self) -> dict:
        if not self.cache_path.exists():
            return {}
        try:
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_cache(self) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(
                json.dumps(self._cache, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("[archive] 写海斗缓存失败：%s", exc)

    def _stamp(self, path: Path) -> str:
        stat = path.stat()
        return hashlib.md5(
            f"{path.name}:{stat.st_size}:{int(stat.st_mtime)}".encode()
        ).hexdigest()[:12]

    async def _read_card(self, path: Path) -> dict | None:
        if self.provider is None or self.failed:
            return None
        try:
            uri = _to_data_uri(path)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[archive] 读取卡片失败 %s：%s", path.name, exc)
            return None
        try:
            response = await asyncio.wait_for(
                self.provider.text_chat(
                    system_prompt="你是 OCR 助手，只输出 JSON。",
                    prompt=PROMPT,
                    image_urls=[uri],
                    contexts=[],
                ),
                timeout=45,
            )
        except asyncio.TimeoutError:
            logger.warning("[archive] 视觉读卡超时，本次跳过海斗数据")
            self.failed = True
            return None
        except Exception as exc:  # noqa: BLE001
            logger.warning("[archive] 视觉读卡失败，本次跳过海斗数据：%s", exc)
            self.failed = True
            return None
        data = _parse_json(getattr(response, "completion_text", "") or "")
        if not data:
            logger.warning("[archive] 读卡没有返回可解析 JSON：%s", path.name)
            return None
        return data

    async def load(self, max_new: int = 12) -> dict[str, dict]:
        """返回 ``{卡片文件名: 读出的数据}``；新卡片最多读 ``max_new`` 张。"""
        if not self.cards_dir.is_dir():
            return {}
        cards = sorted(
            self.cards_dir.glob("*.png"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:32]
        new_count = 0
        result: dict[str, dict] = {}
        for path in cards:
            stamp = self._stamp(path)
            cached = self._cache.get(path.name)
            if cached and cached.get("stamp") == stamp:
                result[path.name] = cached["data"]
                continue
            if new_count >= max_new:
                continue
            data = await self._read_card(path)
            new_count += 1
            if not data:
                continue
            self._cache[path.name] = {"stamp": stamp, "data": data, "at": time.time()}
            result[path.name] = data
        if new_count:
            self._save_cache()
        return result


def attach_hexdata(
    players: list[dict], cards: dict[str, dict], bindings: list[dict]
) -> None:
    """按标签号（# 后面那串）把卡片挂到人身上，找不到再退回游戏名包含匹配。"""
    tag_to_qq: dict[str, str] = {}
    name_to_qq: dict[str, str] = {}
    for binding in bindings:
        tag = str(binding.get("tag") or "").strip()
        if tag:
            tag_to_qq[tag] = binding["qq"]
        name = str(binding.get("game_name") or "").strip()
        if name:
            name_to_qq[name] = binding["qq"]

    by_qq: dict[str, dict] = {}
    for _filename, data in cards.items():
        riot_id = str(data.get("riot_id") or "")
        tag = riot_id.rsplit("#", 1)[-1].strip() if "#" in riot_id else ""
        qq = tag_to_qq.get(tag)
        if not qq:
            for name, candidate in name_to_qq.items():
                if name and name in riot_id:
                    qq = candidate
                    break
        if not qq:
            continue
        # 同一人有多张卡时保留先到的那张（文件名无序，取分数最高的会失真）
        by_qq.setdefault(qq, data)

    for player in players:
        data = by_qq.get(player["qq"])
        if data:
            player["hexdata"] = data

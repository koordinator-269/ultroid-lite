"""Баннер (аниме-картинка) для ответов юзербота.

Файл лежит в assets/banner.jpg. Включается и выключается настройкой
`banner` в базе. Скачивается через .setbanner (реплай на фото или ссылка).
"""

from __future__ import annotations

import logging
import urllib.request

from . import config
from .database import db

log = logging.getLogger("userbot.banner")

CAPTION_LIMIT = 1000


def path() -> str | None:
    """Путь к файлу баннера, если он есть и включён."""
    if not db.get("banner", True):
        return None
    if not config.BANNER_PATH.exists():
        return None
    return str(config.BANNER_PATH)


def set_enabled(value: bool) -> None:
    db.set("banner", bool(value))


def is_enabled() -> bool:
    return bool(db.get("banner", True))


async def save_from_message(message) -> bool:
    """Скачать фото/видео из сообщения в assets/banner.jpg."""
    if message is None or not getattr(message, "media", None):
        return False
    data = await message.download_media(bytes)
    if not data:
        return False
    return _write(data)


def save_from_url(url: str) -> bool:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read()
    if not data:
        return False
    return _write(data)


def clear() -> bool:
    if config.BANNER_PATH.exists():
        config.BANNER_PATH.unlink()
        return True
    return False


def _write(data: bytes) -> bool:
    config.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    config.BANNER_PATH.write_bytes(data)
    log.info("Баннер обновлён (%s байт)", len(data))
    return True

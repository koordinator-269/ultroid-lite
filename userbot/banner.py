"""Баннер (аниме-картинка) для ответов юзербота.

В assets/ лежат:
    banner.gif — анимированный баннер (идёт в обычные ответы)
    banner.jpg — статичный кадр (нужен для инлайн-форм с кнопками)

Включается и выключается настройкой `banner` в базе.
Скачивается через .setbanner (реплай на фото или ссылка).
"""

from __future__ import annotations

import logging
import urllib.request

from . import config
from .database import db

log = logging.getLogger("userbot.banner")

CAPTION_LIMIT = 1000


def is_enabled() -> bool:
    return bool(db.get("banner", True))


def set_enabled(value: bool) -> None:
    db.set("banner", bool(value))


def path() -> str | None:
    """Файл для обычного ответа: гифка, если есть, иначе картинка."""
    if not is_enabled():
        return None
    if config.BANNER_GIF.exists():
        return str(config.BANNER_GIF)
    if config.BANNER_PATH.exists():
        return str(config.BANNER_PATH)
    return None


def photo_path() -> str | None:
    """Статичная картинка — для инлайн-результатов и превью."""
    if not is_enabled():
        return None
    if config.BANNER_PATH.exists():
        return str(config.BANNER_PATH)
    return None


async def save_from_message(message) -> bool:
    """Скачать фото/видео/гифку из сообщения в assets/."""
    if message is None or not getattr(message, "media", None):
        return False
    data = await message.download_media(bytes)
    if not data:
        return False
    return save_bytes(data)


def save_from_url(url: str) -> bool:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read()
    if not data:
        return False
    return save_bytes(data)


def save_bytes(data: bytes) -> bool:
    """Разложить файл: гифка отдельно, статичная картинка отдельно."""
    config.ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    if data[:6] in (b"GIF87a", b"GIF89a"):
        config.BANNER_GIF.write_bytes(data)
        _make_static(data)
        log.info("Баннер (gif) обновлён, %s байт", len(data))
        return True

    config.BANNER_GIF.unlink(missing_ok=True)
    if data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:4] == b"RIFF":
        config.BANNER_PATH.write_bytes(data)
    else:
        _make_static(data)
    log.info("Баннер обновлён, %s байт", len(data))
    return True


def _make_static(data: bytes) -> None:
    """Сделать статичный кадр из гифки/видео (нужен Pillow)."""
    try:
        import io

        from PIL import Image

        image = Image.open(io.BytesIO(data))
        frames = getattr(image, "n_frames", 1)
        if frames > 1:
            image.seek(min(4, frames - 1))
        image = image.convert("RGB")
        image.thumbnail((1280, 1280))
        image.save(config.BANNER_PATH, "JPEG", quality=90)
    except Exception:
        log.warning("Не удалось сделать статичный кадр баннера", exc_info=True)


def clear() -> bool:
    removed = False
    for file in (config.BANNER_GIF, config.BANNER_PATH):
        if file.exists():
            file.unlink()
            removed = True
    return removed

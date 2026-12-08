"""Поддержка прокси из переменной окружения PROXY.

Форматы:
    PROXY=socks5://user:pass@host:1080
    PROXY=http://127.0.0.1:7890
    PROXY=127.0.0.1:1080          (по умолчанию socks5)
"""

from __future__ import annotations

from urllib.parse import urlparse

from . import config

SCHEMES = {"socks5": "socks5", "socks4": "socks4", "http": "http", "https": "http"}


def get_proxy() -> tuple | None:
    """Вернуть прокси в формате Telethon или None."""
    raw = config.PROXY
    if not raw:
        return None

    parsed = urlparse(raw if "://" in raw else f"socks5://{raw}")
    scheme = (parsed.scheme or "socks5").lower()
    if scheme not in SCHEMES:
        raise ValueError(f"Неподдерживаемый тип прокси: {scheme}")
    if not parsed.hostname or not parsed.port:
        raise ValueError("PROXY должен содержать хост и порт, например socks5://127.0.0.1:1080")

    return (
        SCHEMES[scheme],
        parsed.hostname,
        parsed.port,
        True,  # удалённый DNS
        parsed.username,
        parsed.password,
    )

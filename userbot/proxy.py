"""Сеть: прокси и тип транспорта из переменных окружения.

PROXY:
    socks5://user:pass@host:1080
    http://127.0.0.1:7890
    127.0.0.1:1080                       (по умолчанию socks5)
    mtproxy://127.0.0.1:1443/<secret>    (локальный MTProxy, например TgWsProxy)

TRANSPORT:
    obfuscated (по умолчанию) — маскирует трафик, помогает при блокировках
    full | abridged | intermediate
    Для MTProxy транспорт выбирается автоматически (mtproxy_abridged).
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from telethon.network.connection import (
    ConnectionTcpAbridged,
    ConnectionTcpFull,
    ConnectionTcpIntermediate,
    ConnectionTcpMTProxyAbridged,
    ConnectionTcpMTProxyRandomizedIntermediate,
    ConnectionTcpObfuscated,
)

from . import config

SCHEMES = {"socks5": "socks5", "socks4": "socks4", "http": "http", "https": "http"}

TRANSPORTS = {
    "obfuscated": ConnectionTcpObfuscated,
    "full": ConnectionTcpFull,
    "abridged": ConnectionTcpAbridged,
    "intermediate": ConnectionTcpIntermediate,
    "mtproxy_abridged": ConnectionTcpMTProxyAbridged,
    "mtproxy_randomized": ConnectionTcpMTProxyRandomizedIntermediate,
}


def _is_mtproxy(raw: str) -> bool:
    return raw.lower().startswith("mtproxy://")


def _mtproxy_secret(parsed) -> str:
    secret = (parsed.path or "").lstrip("/")
    if not secret:
        query = parse_qs(parsed.query)
        secret = (query.get("secret") or [""])[0]
    secret = secret.strip().lower()
    if not secret:
        raise ValueError(
            "Укажи секрет MTProxy: mtproxy://127.0.0.1:1443/<hex-секрет>"
        )
    try:
        bytes.fromhex(secret)
    except ValueError:
        raise ValueError(
            "Секрет MTProxy должен быть в hex, например "
            "mtproxy://127.0.0.1:1443/edf435fa4b9c7dcfcf6641c02f8a5ddd"
        ) from None
    return secret


def get_proxy() -> tuple | None:
    """Вернуть прокси в формате Telethon или None."""
    raw = config.PROXY
    if not raw:
        return None

    parsed = urlparse(raw if "://" in raw else f"socks5://{raw}")
    scheme = (parsed.scheme or "socks5").lower()

    if scheme == "mtproxy":
        if not parsed.hostname or not parsed.port:
            raise ValueError("MTProxy: укажи хост и порт, например mtproxy://127.0.0.1:1443/<secret>")
        return (parsed.hostname, parsed.port, _mtproxy_secret(parsed))

    if scheme not in SCHEMES:
        raise ValueError(f"Неподдерживаемый тип прокси: {scheme}")
    if not parsed.hostname or not parsed.port:
        raise ValueError(
            "PROXY должен содержать хост и порт, например socks5://127.0.0.1:1080"
        )

    return (
        SCHEMES[scheme],
        parsed.hostname,
        parsed.port,
        True,  # удалённый DNS
        parsed.username,
        parsed.password,
    )


def get_connection():
    """Класс транспорта для TelegramClient."""
    if _is_mtproxy(config.PROXY):
        secret = get_proxy()[2]
        if secret.startswith("dd"):
            return TRANSPORTS["mtproxy_randomized"]
        return TRANSPORTS["mtproxy_abridged"]

    name = config.TRANSPORT
    if name not in TRANSPORTS:
        raise ValueError(
            f"Неизвестный TRANSPORT: {name}. Доступно: {', '.join(TRANSPORTS)}"
        )
    return TRANSPORTS[name]

"""Точка входа: запуск юзербота и веб-сервера для бесплатного хостинга."""

from __future__ import annotations

import asyncio
import logging
import sys

from aiohttp import web
from telethon import TelegramClient, events
from telethon.sessions import StringSession

from userbot import config, core, db, get_proxy, loader, storage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("userbot.main")


async def _health(request: web.Request) -> web.Response:
    return web.Response(text="userbot is running")


async def _start_web() -> None:
    """Render/Koyeb требуют слушать порт, иначе сервис считается нерабочим."""
    if not config.PORT:
        return
    app = web.Application()
    app.router.add_get("/", _health)
    app.router.add_get("/health", _health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", config.PORT)
    await site.start()
    log.info("Веб-сервер запущен на порту %s", config.PORT)


async def main() -> None:
    if not config.API_ID or not config.API_HASH:
        raise SystemExit("Не заданы API_ID / API_HASH (см. .env.example)")

    if not config.SESSION and not sys.stdin.isatty():
        raise SystemExit(
            "SESSION не задан, а интерактивный вход невозможен. "
            "Сгенерируй строку сессии через gen_session.py и положи в SESSION."
        )

    session = StringSession(config.SESSION) if config.SESSION else "userbot"
    proxy = get_proxy()
    if proxy:
        log.info("Используется прокси: %s:%s", proxy[1], proxy[2])
    client = TelegramClient(session, config.API_ID, config.API_HASH, proxy=proxy)
    client.add_event_handler(core.dispatcher, events.NewMessage())

    if storage.ENABLED:
        try:
            await storage.pull()
            db.load()
        except Exception:
            log.exception("Не удалось загрузить состояние из GitHub, работаю локально")

    loaded = loader.load_all(client)
    log.info("Загружено плагинов: %s (%s)", len(loaded), ", ".join(loaded))

    await client.start()
    me = await client.get_me()
    core.set_owner(config.OWNER_ID or me.id)
    log.info("Вход выполнен: %s (id=%s)", me.first_name, me.id)

    await _start_web()
    try:
        await client.run_until_disconnected()
    finally:
        await storage.flush()
        await storage.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Остановлено пользователем")

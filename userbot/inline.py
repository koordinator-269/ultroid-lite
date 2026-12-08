"""Инлайн-меню и кнопки через бота-помощника.

Кнопки под сообщениями юзербота может рисовать только бот, поэтому нужен
BOT_TOKEN (бот от @BotFather с включённым инлайн-режимом).

Схема работы:
1. Юзербот кладёт заготовку (текст, кнопки, фото) в `pending` под случайным
   токеном и делает инлайн-запрос к своему боту с этим токеном.
2. Бот отвечает на запрос одним результатом с кнопками.
3. Юзербот «нажимает» результат — сообщение уходит в чат от имени аккаунта.
4. Нажатия на кнопки приходят боту (CallbackQuery) и разбираются здесь же.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any, Callable

from telethon import Button, TelegramClient, events
from telethon.sessions import MemorySession

from . import config, get_connection, get_proxy

log = logging.getLogger("userbot.inline")

MAX_DATA = 64


def _short(text: str, limit: int = 20) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


class InlineManager:
    def __init__(self) -> None:
        self.bot: TelegramClient | None = None
        self.username: str | None = None
        self.owner_id: int = 0
        self.pending: dict[str, dict[str, Any]] = {}
        self.handlers: dict[str, Callable] = {}
        self.routes: dict[str, Callable] = {}

    # --- запуск ---

    @property
    def available(self) -> bool:
        return self.bot is not None and bool(self.username)

    async def start(self, token: str, owner_id: int) -> None:
        if not token:
            log.info("BOT_TOKEN не задан — кнопки отключены")
            return
        try:
            bot = TelegramClient(
                MemorySession(),
                config.API_ID,
                config.API_HASH,
                connection=get_connection(),
                proxy=get_proxy(),
            )
            await bot.start(bot_token=token)
            me = await bot.get_me()
            self.bot = bot
            self.username = me.username
            self.owner_id = owner_id
            bot.add_event_handler(self._on_inline, events.InlineQuery())
            bot.add_event_handler(self._on_callback, events.CallbackQuery())
            log.info("Инлайн-бот запущен: @%s", self.username)
        except Exception:
            log.exception("Не удалось запустить бота-помощника, кнопки отключены")
            self.bot = None
            self.username = None

    async def stop(self) -> None:
        if self.bot is not None:
            try:
                await self.bot.disconnect()
            except Exception:
                pass

    # --- кнопки ---

    def convert(self, buttons) -> list | None:
        """Список словарей -> кнопки Telethon."""
        if not buttons:
            return None
        rows = []
        for row in buttons:
            if isinstance(row, dict):
                row = [row]
            out = []
            for button in row:
                built = self._one(button)
                if built is not None:
                    out.append(built)
            if out:
                rows.append(out)
        return rows or None

    def _one(self, button):
        if hasattr(button, "button"):  # уже готовая кнопка Telethon
            return button
        if not isinstance(button, dict):
            return None

        text = str(button.get("text", " ")) or " "
        if button.get("url"):
            return Button.url(text, str(button["url"]))
        if button.get("input") is not None:
            return Button.switch_inline(text, str(button["input"]))
        if button.get("data") is not None:
            data = button["data"]
            data = data.encode() if isinstance(data, str) else bytes(data)
            if len(data) > MAX_DATA:
                log.warning("Слишком длинные данные кнопки: %s", data[:80])
                return None
            try:
                return Button.inline(text, data, style=button.get("style"))
            except TypeError:
                return Button.inline(text, data)
        return None

    # --- отправка формы ---

    async def form(
        self,
        client,
        chat_id,
        text: str,
        buttons=None,
        photo: str | None = None,
        reply_to: int | None = None,
        parse_mode: str = "html",
        title: str = "Heroku",
    ):
        """Отправить сообщение с кнопками от имени аккаунта."""
        if not self.available:
            return None

        token = uuid.uuid4().hex[:16]
        self.pending[token] = {
            "text": text or "",
            "buttons": buttons,
            "photo": photo,
            "parse_mode": parse_mode,
            "title": title,
        }
        asyncio.get_running_loop().create_task(self._expire(token))

        try:
            results = await client.inline_query(self.username, token, entity=chat_id)
            if not results:
                return None
            return await results[0].click(chat_id, reply_to=reply_to)
        except Exception:
            log.exception("Не удалось отправить инлайн-форму")
            return None

    async def _expire(self, token: str, delay: float = 60.0) -> None:
        await asyncio.sleep(delay)
        self.pending.pop(token, None)

    # --- обработчики бота ---

    async def _on_inline(self, event) -> None:
        token = (event.text or "").strip()
        data = self.pending.get(token)
        if not data:
            return await event.answer([], cache_time=0)

        builder = event.builder
        buttons = self.convert(data.get("buttons"))
        text = data.get("text") or ""
        parse_mode = data.get("parse_mode") or "html"
        photo = data.get("photo")

        try:
            if photo:
                result = await builder.photo(
                    photo,
                    text=text,
                    parse_mode=parse_mode,
                    buttons=buttons,
                    link_preview=False,
                )
            else:
                result = await builder.article(
                    title=data.get("title") or "Heroku",
                    description=_short(text.replace("\n", " "), 40),
                    text=text,
                    parse_mode=parse_mode,
                    buttons=buttons,
                    link_preview=False,
                )
        except Exception:
            log.exception("Не удалось собрать инлайн-результат")
            return await event.answer([], cache_time=0)

        await event.answer([result], cache_time=0, private=True)

    async def _on_callback(self, event) -> None:
        data = event.data
        raw = data.decode("utf-8", "ignore") if isinstance(data, bytes) else str(data)
        if not raw.startswith("ub"):
            return

        if self.owner_id and event.sender_id != self.owner_id:
            return await event.answer("Это меню не твоё 👀", alert=True)

        try:
            if raw.startswith("ub:"):
                name, _, arg = raw[3:].partition(":")
                handler = self.routes.get(name)
                if handler is None:
                    return await event.answer("Кнопка устарела, открой меню заново")
                await handler(event, arg)
            else:
                handler = self.handlers.get(raw)
                if handler is None:
                    return await event.answer("Кнопка устарела, открой меню заново")
                await handler(event)
        except Exception as exc:  # noqa: BLE001
            log.exception("Ошибка обработки кнопки %s", raw)
            try:
                await event.answer(str(exc)[:180], alert=True)
            except Exception:
                pass

    # --- регистрация ---

    def register(self, key: str, handler: Callable) -> str:
        """Зарегистрировать обработчик кнопки, вернуть данные для кнопки."""
        self.handlers[key] = handler
        return key

    def route(self, name: str, handler: Callable) -> None:
        """Постоянный маршрут вида ub:<name>:<аргумент>."""
        self.routes[name] = handler

    def token(self, handler: Callable) -> str:
        """Короткий токен для кнопки с произвольным обработчиком."""
        key = "ub" + uuid.uuid4().hex[:10]
        if len(self.handlers) > 500:
            self.handlers.clear()
        self.handlers[key] = handler
        return key


manager = InlineManager()

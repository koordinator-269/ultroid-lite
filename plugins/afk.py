"""Режим AFK: автоответ в личных сообщениях."""

from __future__ import annotations

import time

from telethon import events

from userbot import command, db, get_role, respond

NOTIFIED: dict[int, float] = {}
COOLDOWN = 300  # секунд между ответами одному чату


@command("afk", role="sudo")
async def afk(event, args):
    """Включить AFK: .afk причина"""
    db.set("afk", {"reason": args, "since": time.time()})
    await respond(event, f"💤 AFK: {args or 'без причины'}")


@command("unafk", role="sudo")
async def unafk(event, args):
    """Выключить AFK"""
    db.delete("afk")
    NOTIFIED.clear()
    await respond(event, "✅ AFK выключен.")


async def _afk_handler(event) -> None:
    if not event.is_private or event.out:
        return
    state = db.get("afk")
    if not state:
        return
    if get_role(event.sender_id) != "none":
        return

    now = time.time()
    if now - NOTIFIED.get(event.chat_id, 0) < COOLDOWN:
        return
    NOTIFIED[event.chat_id] = now

    reason = state.get("reason") or "без причины"
    await event.reply(f"💤 Я сейчас AFK.\nПричина: {reason}")


def register(client):
    """Вызывается загрузчиком: вешаем обработчик личных сообщений."""
    if client is None:
        return []
    event = events.NewMessage(incoming=True)
    client.add_event_handler(_afk_handler, event)
    return [(client, _afk_handler, event)]

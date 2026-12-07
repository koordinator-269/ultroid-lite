"""Вспомогательные функции для плагинов."""

from __future__ import annotations

import html


async def get_target(event, args: str = ""):
    """Определить пользователя из реплая или аргументов.

    Возвращает кортеж (user_id, entity | None, оставшиеся аргументы).
    """
    reply = await event.get_reply_message()
    if reply is not None:
        try:
            entity = await reply.get_sender()
        except Exception:
            entity = None
        return reply.sender_id, entity, args

    tokens = args.split()
    if not tokens:
        return None, None, ""

    first, rest = tokens[0], " ".join(tokens[1:])
    if first.lstrip("-").isdigit():
        uid = int(first)
        try:
            entity = await event.client.get_entity(uid)
        except Exception:
            entity = None
        return uid, entity, rest

    try:
        entity = await event.client.get_entity(first)
        return entity.id, entity, rest
    except Exception:
        return None, None, args


def mention(entity) -> str:
    """HTML-упоминание пользователя или чата."""
    if entity is None:
        return "unknown"
    name = (
        getattr(entity, "first_name", None)
        or getattr(entity, "title", None)
        or "user"
    )
    uid = getattr(entity, "id", 0)
    return f'<a href="tg://user?id={uid}">{html.escape(str(name))}</a>'

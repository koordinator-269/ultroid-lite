"""Ядро: реестр команд, роли, диспетчер входящих сообщений."""

from __future__ import annotations

import html
import logging
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from . import config
from .database import db

log = logging.getLogger("userbot.core")

# Ответы с баннером: (chat_id, id исходной команды) -> id отправленного сообщения
_SENT: "OrderedDict[tuple[int, int], int]" = OrderedDict()
_SENT_LIMIT = 300


def _remember(event, message_id: int) -> None:
    if not message_id:
        return
    key = (event.chat_id, event.id)
    _SENT[key] = message_id
    _SENT.move_to_end(key)
    while len(_SENT) > _SENT_LIMIT:
        _SENT.popitem(last=False)


def _sent(event) -> int | None:
    return _SENT.get((event.chat_id, event.id))

# owner > sudo > user > none
ROLES = {"none": 0, "user": 1, "sudo": 2, "owner": 3}

REGISTRY: dict[str, "Command"] = {}

_owner_id = config.OWNER_ID


def set_owner(user_id: int) -> None:
    global _owner_id
    _owner_id = user_id
    db.set("owner_id", user_id)


def owner_id() -> int:
    return _owner_id


def prefix() -> str:
    return db.get("prefix", config.PREFIX) or "."


@dataclass
class Command:
    name: str
    func: Callable[..., Awaitable[Any]]
    module: str
    aliases: tuple[str, ...] = ()
    role: str = "sudo"
    help: str = ""
    usage: str = ""


def command(
    name: str,
    aliases: tuple[str, ...] = (),
    role: str = "sudo",
    help: str | None = None,
    usage: str | None = None,
):
    """Декоратор регистрации команды.

    role — минимальная роль для запуска: "owner", "sudo" или "user".
    """
    if role not in ROLES:
        raise ValueError(f"Неизвестная роль: {role}")

    def decorator(func):
        func._ub_command = {
            "name": name.lower(),
            "aliases": tuple(a.lower() for a in aliases),
            "role": role,
            "help": (help or func.__doc__ or "").strip(),
            "usage": usage or "",
        }
        return func

    return decorator


def get_role(user_id: int | None) -> str:
    if not user_id:
        return "none"
    if user_id == _owner_id:
        return "owner"
    if user_id in config.SUDO_USERS:
        return "sudo"
    role = db.get("roles", {}).get(str(user_id))
    return role if role in ROLES else "none"


async def respond(event, text, **kwargs):
    """Ответить на команду.

    - Если переданы `buttons` и запущен бот-помощник — ответ уходит инлайн-формой
      (текст + кнопки + баннер).
    - Если задан баннер и текст помещается в подпись — вместо текста уходит
      фото с подписью (как в Heroku).
    - Иначе обычное редактирование/реплай.
    """
    from . import banner as banner_module
    from .inline import manager

    parse_mode = kwargs.pop("parse_mode", "html")
    buttons = kwargs.pop("buttons", None)
    file = kwargs.pop("file", None)
    use_banner = kwargs.pop("banner", True)
    kwargs["parse_mode"] = parse_mode

    text = text or ""
    client = event.client
    sent_id = _sent(event)

    if buttons:
        photo = file if isinstance(file, str) else None
        if photo is None and use_banner:
            photo = banner_module.photo_path()
        message = await manager.form(
            client,
            event.chat_id,
            text,
            buttons=buttons,
            photo=photo,
            reply_to=event.reply_to_msg_id,
            parse_mode=parse_mode,
        )
        if message is not None:
            if sent_id:
                try:
                    await client.delete_messages(event.chat_id, sent_id)
                except Exception:
                    pass
            _remember(event, getattr(message, "id", 0))
            return message

    media = file if file is not None else (banner_module.path() if use_banner else None)
    if media is not None and len(text) <= banner_module.CAPTION_LIMIT:
        if sent_id:
            try:
                return await client.edit_message(
                    event.chat_id, sent_id, text, parse_mode=parse_mode
                )
            except Exception:
                pass

        if not getattr(event, "out", False):
            message = await event.reply(text, file=media, parse_mode=parse_mode)
            _remember(event, message.id)
            return message

        reply_to = event.reply_to_msg_id
        try:
            await event.delete()
        except Exception:
            pass
        message = await client.send_file(
            event.chat_id, media, caption=text, parse_mode=parse_mode, reply_to=reply_to
        )
        _remember(event, message.id)
        return message

    if sent_id:
        try:
            return await client.edit_message(event.chat_id, sent_id, text, **kwargs)
        except Exception:
            pass

    if getattr(event, "out", False):
        try:
            return await event.edit(text, **kwargs)
        except Exception:
            return await event.reply(text, **kwargs)
    return await event.reply(text, **kwargs)


async def dispatcher(event) -> None:
    """Единый обработчик всех новых сообщений."""
    text = (event.text or "").strip()
    pfx = prefix()
    if not text or not text.startswith(pfx):
        return

    body = text[len(pfx) :].strip()
    if not body:
        return

    head, _, args = body.partition(" ")
    name = head.split("@")[0].lower()
    cmd = REGISTRY.get(name)
    if cmd is None:
        return

    role = get_role(event.sender_id)
    if ROLES[role] < ROLES[cmd.role]:
        if role != "none":
            await respond(event, "⛔ Недостаточно прав.")
        return

    try:
        await cmd.func(event, args.strip())
    except Exception as exc:
        log.exception("Ошибка в команде %s", name)
        await respond(event, f"⚠️ <b>{name}</b>\n<code>{html.escape(str(exc))}</code>")

"""Ядро: реестр команд, роли, диспетчер входящих сообщений."""

from __future__ import annotations

import html
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from . import config
from .database import db

log = logging.getLogger("userbot.core")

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


async def respond(event, text: str, **kwargs):
    """Ответить: своим сообщением — редактированием, чужим — реплаем."""
    kwargs.setdefault("parse_mode", "html")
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

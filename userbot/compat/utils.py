"""Шим `utils` для модулей Hikka / Heroku."""

from __future__ import annotations

import asyncio
import functools
import html as _html
import re
from typing import Any, Iterable, Iterator

from telethon import utils as _tl_utils

_TAG_RE = re.compile(r"<[^>]+>")


def escape_html(text: Any) -> str:
    return _html.escape(str(text), quote=False)


def unescape_html(text: Any) -> str:
    return _html.unescape(str(text))


def remove_html(text: Any, tags: Iterable[str] | None = None, content: Iterable[str] | None = None) -> str:
    text = str(text)
    if tags:
        for tag in tags:
            text = re.sub(rf"</?{re.escape(tag)}(?:\s[^>]*)?>", "", text)
    if content:
        for tag in content:
            text = re.sub(rf"<{re.escape(tag)}[^>]*>.*?</{re.escape(tag)}>", "", text, flags=re.S)
    return _TAG_RE.sub("", text)


def chunks(items: Iterable, size: int) -> Iterator[list]:
    bucket: list = []
    for item in items:
        bucket.append(item)
        if len(bucket) == size:
            yield bucket
            bucket = []
    if bucket:
        yield bucket


def atleast_one(items: Iterable) -> bool:
    return any(items)


async def run_sync(func, *args, **kwargs):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, functools.partial(func, *args, **kwargs))


# --- аргументы команды ---


def _args_raw(message) -> str:
    args = getattr(message, "_ub_args", None)
    if args is not None:
        return args
    text = (getattr(message, "text", "") or "").strip()
    parts = text.split(maxsplit=1)
    return parts[1] if len(parts) > 1 else ""


def get_args_raw(message) -> str:
    return _args_raw(message).strip()


def get_args(message) -> list[str]:
    return [arg for arg in _args_raw(message).split(" ") if arg]


def get_args_split_by(message, separator: str) -> list[str]:
    return [arg for arg in _args_raw(message).split(separator) if arg]


def get_args_html(message) -> str:
    return _args_raw(message)


# --- ответы ---


async def answer(message, response: Any = None, *, reply_markup=None, file=None, caption=None, parse_mode: str = "html", banner: bool = True, **kwargs):
    from ..core import respond

    text = response if response is not None else (caption or "")
    return await respond(
        message,
        text,
        buttons=reply_markup,
        file=file,
        banner=banner,
        parse_mode=parse_mode,
        **kwargs,
    )


async def answer_file(message, file, caption: str = "", *, reply_markup=None, **kwargs):
    return await answer(message, caption, file=file, reply_markup=reply_markup, **kwargs)


# --- сущности ---


def get_chat_id(message) -> int | None:
    chat_id = getattr(message, "chat_id", None)
    if chat_id is not None:
        return chat_id
    peer = getattr(message, "peer_id", None)
    return _tl_utils.get_peer_id(peer) if peer is not None else None


def get_entity_id(entity) -> int | None:
    try:
        return _tl_utils.get_peer_id(entity)
    except Exception:
        return getattr(entity, "id", None)


def get_display_name(entity) -> str:
    if entity is None:
        return ""
    name = getattr(entity, "title", None)
    if name:
        return str(name)
    first = getattr(entity, "first_name", "") or ""
    last = getattr(entity, "last_name", "") or ""
    return (f"{first} {last}").strip() or str(getattr(entity, "id", ""))


async def get_target_id(message, arg: str | None = None) -> int | None:
    reply = await message.get_reply_message()
    if reply is not None:
        return reply.sender_id

    raw = arg if arg is not None else get_args_raw(message)
    tokens = raw.split()
    if not tokens:
        return None

    first = tokens[0]
    if first.lstrip("-").isdigit():
        return int(first)
    try:
        entity = await message.client.get_entity(first)
    except Exception:
        return None
    return get_entity_id(entity)


async def get_message_link(message, chat=None) -> str:
    chat = chat or await message.get_chat()
    chat_id = get_chat_id(message)
    username = getattr(chat, "username", None)
    if username:
        return f"https://t.me/{username}/{message.id}"
    if getattr(message, "is_private", False):
        return f"tg://openmessage?user_id={chat_id}&message_id={message.id}"
    return f"https://t.me/c/{abs(chat_id)}/{message.id}"

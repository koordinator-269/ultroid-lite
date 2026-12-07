"""Базовые команды: ping, alive, help, id, info, uptime, restart, eval, exec."""

from __future__ import annotations

import asyncio
import html
import os
import platform
import sys
import time

import telethon

from userbot import REGISTRY, command, get_target, mention, prefix, respond

START = time.time()


def _uptime() -> str:
    seconds = int(time.time() - START)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    parts = []
    if days:
        parts.append(f"{days} дн.")
    if hours:
        parts.append(f"{hours} ч.")
    parts.append(f"{minutes} мин.")
    parts.append(f"{seconds} сек.")
    return " ".join(parts)


@command("ping", role="user")
async def ping(event, args):
    """Задержка ответа"""
    start = time.perf_counter()
    await respond(event, "🏓 ...")
    ms = (time.perf_counter() - start) * 1000
    await respond(event, f"🏓 <b>{ms:.0f} мс</b>")


@command("alive", role="user")
async def alive(event, args):
    """Проверка, что юзербот работает"""
    me = await event.client.get_me()
    text = (
        "<b>Юзербот работает</b>\n"
        f"Аккаунт: {mention(me)}\n"
        f"Telethon: <code>{telethon.__version__}</code>\n"
        f"Python: <code>{platform.python_version()}</code>\n"
        f"Аптайм: <code>{_uptime()}</code>\n"
        f"Команд: <code>{len({c.name for c in REGISTRY.values()})}</code>"
    )
    await respond(event, text)


@command("help", aliases=("h", "помощь"), role="user")
async def help_cmd(event, args):
    """Список команд или справка: .help <команда>"""
    pfx = prefix()
    if args:
        cmd = REGISTRY.get(args.split()[0].lower().lstrip(pfx))
        if cmd is None:
            return await respond(event, "Команда не найдена.")
        text = f"<b>{html.escape(pfx)}{cmd.name}</b>"
        if cmd.aliases:
            text += f"\nАлиасы: <code>{', '.join(cmd.aliases)}</code>"
        text += f"\nРоль: <code>{cmd.role}</code>"
        if cmd.usage:
            text += f"\nИспользование: <code>{html.escape(cmd.usage)}</code>"
        if cmd.help:
            text += f"\n\n{html.escape(cmd.help)}"
        return await respond(event, text)

    modules: dict[str, set[str]] = {}
    for cmd in REGISTRY.values():
        modules.setdefault(cmd.module, set()).add(cmd.name)

    lines = [f"<b>Команды</b> (префикс <code>{html.escape(pfx)}</code>)"]
    for module in sorted(modules):
        lines.append(f"\n<b>{module}</b>\n<code>{', '.join(sorted(modules[module]))}</code>")
    lines.append(f"\nПодробнее: <code>{html.escape(pfx)}help команда</code>")
    await respond(event, "\n".join(lines))


@command("id", role="user")
async def id_cmd(event, args):
    """ID чата, отправителя и сообщения в реплае"""
    reply = await event.get_reply_message()
    text = (
        f"Чат: <code>{event.chat_id}</code>\n"
        f"Отправитель: <code>{event.sender_id}</code>"
    )
    if reply is not None:
        text += f"\nСообщение: <code>{reply.id}</code>"
        text += f"\nАвтор реплая: <code>{reply.sender_id}</code>"
    await respond(event, text)


@command("info", role="user")
async def info(event, args):
    """Инфо о пользователе: .info <@username | id | реплай>"""
    uid, entity, _ = await get_target(event, args)
    if not uid or entity is None:
        return await respond(event, "Пользователь не найден.")
    text = (
        f"Имя: {mention(entity)}\n"
        f"ID: <code>{entity.id}</code>\n"
        f"Username: @{entity.username or '—'}\n"
        f"Бот: {'да' if getattr(entity, 'bot', False) else 'нет'}"
    )
    phone = getattr(entity, "phone", None)
    if phone:
        text += f"\nТелефон: <code>{phone}</code>"
    await respond(event, text)


@command("uptime", role="user")
async def uptime(event, args):
    """Время работы юзербота"""
    await respond(event, f"⏱ Аптайм: <code>{_uptime()}</code>")


@command("restart", role="owner")
async def restart(event, args):
    """Перезапуск юзербота"""
    await respond(event, "♻️ Перезапуск...")
    os.execv(sys.executable, [sys.executable, *sys.argv])


@command("eval", role="owner")
async def eval_cmd(event, args):
    """Выполнить Python-код (только владелец): .eval 1 + 1"""
    if not args:
        return await respond(event, "Код не указан.")
    source = "async def __fn(event, client):\n" + "\n".join(
        "    " + line for line in args.splitlines()
    )
    env = {"event": event, "client": event.client, "asyncio": asyncio}
    exec(compile(source, "<eval>", "exec"), env)
    result = await env["__fn"](event, event.client)
    await respond(event, f"<code>{html.escape(str(result))}</code>")


@command("exec", aliases=("sh",), role="owner")
async def exec_cmd(event, args):
    """Выполнить команду в shell (только владелец)"""
    if not args:
        return await respond(event, "Команда не указана.")
    proc = await asyncio.create_subprocess_shell(
        args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    text = out.decode("utf-8", "replace").strip() or "(нет вывода)"
    await respond(event, f"<code>{html.escape(text[:3500])}</code>")

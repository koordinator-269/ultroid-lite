"""Меню `.help` в стиле Heroku: баннер, список модулей и кнопки."""

from __future__ import annotations

import html
import logging
import platform
import time

from .core import REGISTRY, prefix

log = logging.getLogger("userbot.menu")

START = time.time()
VERSION = "1.0"
PAGE_SIZE = 9


def uptime() -> str:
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


def modules_list() -> list[tuple[str, str]]:
    """[(имя файла, отображаемое имя)] — плагины и модули Hikka."""
    from . import loader, modules

    names = set(loader.list_modules()) | set(modules.list_modules())
    return [(name, modules.DISPLAY.get(name, name)) for name in sorted(names)]


def commands_of(module: str) -> list:
    unique = {}
    for command in REGISTRY.values():
        if command.module == module:
            unique.setdefault(command.name, command)
    return sorted(unique.values(), key=lambda item: item.name)


def main_text() -> str:
    mods = modules_list()
    total = len({command.name for command in REGISTRY.values()})
    return (
        f"<b>🌘 Heroku</b> <code>v{VERSION}</code>\n"
        f"<b>Модулей:</b> <code>{len(mods)}</code> · "
        f"<b>Команд:</b> <code>{total}</code>\n"
        f"<b>Префикс:</b> <code>{html.escape(prefix())}</code>\n"
        f"<b>Аптайм:</b> <code>{uptime()}</code>\n"
        f"<b>Python:</b> <code>{platform.python_version()}</code>\n\n"
        "<i>Выбери модуль, чтобы посмотреть его команды</i>"
    )


def module_text(name: str) -> str:
    from . import modules

    display = modules.DISPLAY.get(name, name)
    commands = commands_of(name)
    if not commands:
        return f"<b>📦 {html.escape(display)}</b>\n\n<i>Команд нет</i>"

    pfx = prefix()
    lines = [f"<b>📦 {html.escape(display)}</b>\n"]
    for command in commands:
        line = f"<code>{html.escape(pfx)}{command.name}</code>"
        if command.aliases:
            line += f" <code>({', '.join(command.aliases)})</code>"
        if command.help:
            line += f" — {html.escape(command.help.splitlines()[0])}"
        lines.append(line)
    return "\n".join(lines)


def main_buttons(page: int = 0) -> list[list[dict]]:
    mods = modules_list()
    pages = max(1, -(-len(mods) // PAGE_SIZE))
    page = max(0, min(page, pages - 1))
    chunk = mods[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    rows: list[list[dict]] = []
    for index in range(0, len(chunk), 3):
        rows.append(
            [
                {"text": display, "data": f"ub:mod:{name}"}
                for name, display in chunk[index : index + 3]
            ]
        )

    nav: list[dict] = []
    if pages > 1:
        nav.append({"text": "◀️", "data": f"ub:help:{page - 1}"})
        nav.append({"text": f"{page + 1}/{pages}", "data": f"ub:help:{page}"})
        nav.append({"text": "▶️", "data": f"ub:help:{page + 1}"})
    nav.append({"text": "❌", "data": "ub:close"})
    rows.append(nav)
    return rows


def module_buttons() -> list[list[dict]]:
    return [
        [
            {"text": "◀️ Назад", "data": "ub:help:0"},
            {"text": "❌", "data": "ub:close"},
        ]
    ]


def fallback_text() -> str:
    """Текстовое меню, если бот-помощник не запущен."""
    pfx = prefix()
    lines = [main_text(), ""]
    for name, display in modules_list():
        commands = commands_of(name)
        names = ", ".join(f"{pfx}{command.name}" for command in commands)
        lines.append(f"<b>{html.escape(display)}</b>\n<code>{names or '—'}</code>")
    return "\n".join(lines)


async def _edit(event, text: str, buttons) -> None:
    from . import banner
    from .inline import manager

    markup = manager.convert(buttons)
    try:
        await event.edit(
            text, parse_mode="html", buttons=markup, file=banner.photo_path()
        )
        return
    except Exception:
        pass
    try:
        await event.edit(text, parse_mode="html", buttons=markup)
    except Exception:
        log.debug("Не удалось обновить меню", exc_info=True)
        try:
            await event.answer()
        except Exception:
            pass


def register(manager) -> None:
    """Маршруты кнопок: ub:help:<страница>, ub:mod:<имя>, ub:close."""

    async def on_help(event, arg: str) -> None:
        page = int(arg) if arg.lstrip("-").isdigit() else 0
        await _edit(event, main_text(), main_buttons(page))

    async def on_module(event, arg: str) -> None:
        await _edit(event, module_text(arg), module_buttons())

    async def on_close(event, arg: str) -> None:
        try:
            await event.delete()
        except Exception:
            await event.answer()

    manager.route("help", on_help)
    manager.route("mod", on_module)
    manager.route("close", on_close)

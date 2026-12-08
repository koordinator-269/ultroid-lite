"""Управление модулями в стиле Hikka / Heroku.

.loadmod  — загрузить модуль (ответом на .py или на код)
.dlmod    — скачать модуль по ссылке
.unloadmod — выгрузить, .delmod — удалить файл
.mods     — список модулей, .reload — перезагрузить всё
"""

from __future__ import annotations

import asyncio
import html
import re
import urllib.request

from userbot import REGISTRY, command, config, loader, modules, respond, storage

NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,40}$")
FENCE_RE = re.compile(r"^```[a-zA-Z0-9_+-]*\r?\n(.*)\r?\n```$", re.S)
CLASS_RE = re.compile(r"class\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*loader\.Module")
NAME_STRING_RE = re.compile(r'["\']name["\']\s*:\s*["\']([^"\']+)["\']')


def _clean_code(code: str) -> str:
    code = code.strip()
    match = FENCE_RE.match(code)
    return match.group(1) if match else code


def _is_hikka(code: str) -> bool:
    return (
        "loader.Module" in code
        or "from .. import loader" in code
        or "from hikka import loader" in code
        or "from heroku import loader" in code
    )


def _guess_name(code: str, hint: str = "") -> str:
    if hint:
        base = hint.rsplit("/", 1)[-1]
        if base.endswith(".py"):
            base = base[:-3]
        if NAME_RE.match(base):
            return base

    match = CLASS_RE.search(code)
    if match:
        name = match.group(1)
        if name.lower().endswith("mod"):
            name = name[:-3]
        if NAME_RE.match(name):
            return name

    match = NAME_STRING_RE.search(code)
    if match:
        name = re.sub(r"[^A-Za-z0-9_]", "", match.group(1).replace(" ", "_"))
        if NAME_RE.match(name):
            return name

    return ""


async def _code_from(event, inline: str) -> tuple[str | None, str]:
    """Вернуть (код, подсказка имени файла)."""
    if inline.strip():
        return _clean_code(inline), ""

    reply = await event.get_reply_message()
    if reply is None:
        return None, ""

    if reply.document is not None:
        filename = (getattr(reply.file, "name", "") or "").lower()
        if filename.endswith(".py"):
            data = await reply.download_media(bytes)
            if data:
                return data.decode("utf-8", "replace"), filename
        return None, filename

    if reply.text:
        return _clean_code(reply.text), ""
    return None, ""


async def _save_and_load(event, name: str, code: str) -> None:
    if _is_hikka(code):
        config.MODULES_DIR.mkdir(parents=True, exist_ok=True)
        (config.MODULES_DIR / f"{name}.py").write_text(code, encoding="utf-8")
        await storage.push_module(name)
        try:
            commands = await modules.load_module(name, event.client)
        except Exception as exc:
            return await respond(
                event,
                f"❌ Модуль <b>{html.escape(name)}</b> сохранён, но не загрузился:\n"
                f"<code>{html.escape(str(exc))}</code>",
            )
        display = modules.DISPLAY.get(name, name)
        return await respond(
            event,
            f"✅ Модуль <b>{html.escape(display)}</b> загружен.\n"
            f"Команды: <code>{', '.join(commands) or '—'}</code>",
        )

    config.PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
    (config.PLUGINS_DIR / f"{name}.py").write_text(code, encoding="utf-8")
    await storage.push_plugin(name)
    try:
        commands = loader.load_module(name, event.client)
    except Exception as exc:
        return await respond(
            event,
            f"❌ Плагин <b>{html.escape(name)}</b> сохранён, но не загрузился:\n"
            f"<code>{html.escape(str(exc))}</code>",
        )
    await respond(
        event,
        f"✅ Плагин <b>{html.escape(name)}</b> загружен.\n"
        f"Команды: <code>{', '.join(commands) or '—'}</code>",
    )


@command("loadmod", aliases=("addmod", "lm", "addplugin"), role="owner")
async def loadmod(event, args):
    """Загрузить модуль: ответь на .py-файл или на код. .loadmod [имя]"""
    first, _, rest = args.partition("\n")
    first = first.strip()
    name = first if NAME_RE.match(first) else ""
    inline = rest if name else args

    code, hint = await _code_from(event, inline)
    if not code:
        return await respond(
            event,
            "Код не найден. Ответь на сообщение с кодом или на <code>.py</code>-файл.",
        )

    if not name:
        name = _guess_name(code, hint)
    if not NAME_RE.match(name):
        return await respond(event, "Укажи имя: <code>.loadmod имя</code> (латиница, цифры, _).")

    await _save_and_load(event, name, code)


@command("dlmod", aliases=("install", "dl"), role="owner")
async def dlmod(event, args):
    """Скачать модуль по ссылке: .dlmod <url на .py>"""
    url = args.strip().split()[0] if args.strip() else ""
    if not url.startswith(("http://", "https://")):
        return await respond(event, "Нужна ссылка на <code>.py</code>-файл.")

    name = url.rstrip("/").split("/")[-1]
    if name.endswith(".py"):
        name = name[:-3]

    try:
        code = await asyncio.get_running_loop().run_in_executor(None, _fetch, url)
    except Exception as exc:
        return await respond(event, f"❌ Не удалось скачать:\n<code>{html.escape(str(exc))}</code>")

    if not NAME_RE.match(name):
        name = _guess_name(code, "")
    if not NAME_RE.match(name):
        return await respond(event, "Не удалось определить имя модуля.")

    await _save_and_load(event, name, code)


def _fetch(url: str) -> str:
    if "github.com" in url and "/blob/" in url:
        url = url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    request = urllib.request.Request(url, headers={"User-Agent": "userbot"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


@command("unloadmod", aliases=("unloadplugin",), role="owner")
async def unloadmod(event, args):
    """Выгрузить модуль, не удаляя файл: .unloadmod имя"""
    name = args.strip()
    if not NAME_RE.match(name):
        return await respond(event, "Укажи имя модуля.")

    if await modules.unload_module(name):
        return await respond(event, f"⏸ Модуль <b>{html.escape(name)}</b> выгружен.")
    if loader.unload_module(name):
        return await respond(event, f"⏸ Плагин <b>{html.escape(name)}</b> выгружен.")
    await respond(event, "Модуль не был загружен.")


@command("delmod", aliases=("delplugin", "rmmod"), role="owner")
async def delmod(event, args):
    """Удалить модуль с диска: .delmod имя"""
    name = args.strip()
    if not NAME_RE.match(name):
        return await respond(event, "Укажи имя модуля.")

    module_path = config.MODULES_DIR / f"{name}.py"
    plugin_path = config.PLUGINS_DIR / f"{name}.py"

    if module_path.exists():
        await modules.unload_module(name)
        module_path.unlink()
        await storage.delete_module(name)
        return await respond(event, f"🗑 Модуль <b>{html.escape(name)}</b> удалён.")

    if plugin_path.exists():
        loader.unload_module(name)
        plugin_path.unlink()
        await storage.delete_plugin(name)
        return await respond(event, f"🗑 Плагин <b>{html.escape(name)}</b> удалён.")

    await respond(event, "Модуль не найден.")


@command("mods", aliases=("listmods", "plugins", "listplugins"), role="owner")
async def mods(event, args):
    """Список загруженных модулей и плагинов"""
    lines = ["<b>🌘 Модули</b>"]
    hikka = modules.list_modules()
    if hikka:
        lines.append("")
        for name in hikka:
            display = modules.DISPLAY.get(name, name)
            commands = modules.COMMANDS.get(name, [])
            lines.append(
                f"<b>{html.escape(display)}</b> — <code>{', '.join(commands) or '—'}</code>"
            )

    plugins = loader.list_modules()
    if plugins:
        lines.append("\n<b>Плагины</b>")
        for name in plugins:
            names = sorted(
                {cmd.name for cmd in REGISTRY.values() if cmd.module == name}
            )
            lines.append(f"<b>{html.escape(name)}</b> — <code>{', '.join(names) or '—'}</code>")

    if len(lines) == 1:
        return await respond(event, "Модулей нет.")
    await respond(event, "\n".join(lines))


@command("reload", aliases=("reloadmods", "reloadall"), role="owner")
async def reload(event, args):
    """Перезагрузить все модули и плагины"""
    for name in loader.list_modules():
        loader.unload_module(name)
    for name in modules.list_modules():
        await modules.unload_module(name)

    loaded_plugins = loader.load_all(event.client)
    loaded_modules = await modules.load_all(event.client)
    await respond(
        event,
        f"♻️ Перезагружено: модулей <b>{len(loaded_modules)}</b>, "
        f"плагинов <b>{len(loaded_plugins)}</b>",
    )

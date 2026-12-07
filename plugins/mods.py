"""Управление плагинами: добавить, удалить, перезагрузить, установить по ссылке."""

from __future__ import annotations

import asyncio
import re
import urllib.request

from userbot import command, config, loader, respond, storage

NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,40}$")
FENCE_RE = re.compile(r"^```[a-zA-Z0-9_+-]*\r?\n(.*)\r?\n```$", re.S)


def _clean_code(code: str) -> str:
    code = code.strip()
    match = FENCE_RE.match(code)
    return match.group(1) if match else code


async def _code_from(event, inline: str) -> str | None:
    if inline.strip():
        return _clean_code(inline)

    reply = await event.get_reply_message()
    if reply is None:
        return None
    if reply.document is not None:
        filename = (getattr(reply.file, "name", "") or "").lower()
        if filename.endswith(".py"):
            data = await reply.download_media(bytes)
            if data:
                return data.decode("utf-8", "replace")
    if reply.text:
        return _clean_code(reply.text)
    return None


async def _save_and_load(event, name: str, code: str) -> None:
    config.PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
    (config.PLUGINS_DIR / f"{name}.py").write_text(code, encoding="utf-8")
    await storage.push_plugin(name)
    try:
        commands = loader.load_module(name, event.client)
    except Exception as exc:
        return await respond(
            event,
            f"❌ Плагин <b>{name}</b> сохранён, но не загрузился:\n<code>{exc}</code>",
        )
    await respond(
        event,
        f"✅ Плагин <b>{name}</b> загружен.\nКоманды: <code>{', '.join(commands) or '—'}</code>",
    )


@command("addplugin", aliases=("addmod",), role="owner")
async def addplugin(event, args):
    """Добавить плагин: .addplugin имя + код в реплае, в том же сообщении или .py-файлом"""
    name, _, inline = args.partition("\n")
    name = name.strip()
    if not NAME_RE.match(name):
        return await respond(event, "Имя плагина: латиница, цифры и _, до 40 символов.")

    code = await _code_from(event, inline)
    if not code:
        return await respond(
            event,
            "Код не найден. Ответь на сообщение с кодом или на <code>.py</code>-файл.",
        )
    await _save_and_load(event, name, code)


@command("delplugin", aliases=("delmod",), role="owner")
async def delplugin(event, args):
    """Удалить плагин: .delplugin имя"""
    name = args.strip()
    path = config.PLUGINS_DIR / f"{name}.py"
    if not NAME_RE.match(name) or not path.exists():
        return await respond(event, "Плагин не найден.")
    loader.unload_module(name)
    path.unlink()
    await storage.delete_plugin(name)
    await respond(event, f"🗑 Плагин <b>{name}</b> удалён.")


@command("loadplugin", aliases=("loadmod",), role="owner")
async def loadplugin(event, args):
    """Загрузить плагин с диска: .loadplugin имя"""
    name = args.strip()
    try:
        commands = loader.load_module(name, event.client)
    except Exception as exc:
        return await respond(event, f"❌ <code>{exc}</code>")
    await respond(event, f"✅ <b>{name}</b>: <code>{', '.join(commands) or '—'}</code>")


@command("unloadplugin", aliases=("unloadmod",), role="owner")
async def unloadplugin(event, args):
    """Выгрузить плагин, не удаляя файл: .unloadplugin имя"""
    name = args.strip()
    if loader.unload_module(name):
        return await respond(event, f"⏸ Плагин <b>{name}</b> выгружен.")
    await respond(event, "Плагин не был загружен.")


@command("listplugins", aliases=("plugins", "mods"), role="owner")
async def listplugins(event, args):
    """Список плагинов"""
    modules = loader.list_modules()
    if not modules:
        return await respond(event, "Плагинов нет.")
    await respond(event, "<b>Плагины:</b>\n<code>" + ", ".join(modules) + "</code>")


@command("reload", role="owner")
async def reload(event, args):
    """Перезагрузить все плагины"""
    for name in loader.list_modules():
        loader.unload_module(name)
    loaded = loader.load_all(event.client)
    await respond(event, f"♻️ Перезагружено плагинов: <b>{len(loaded)}</b>")


def _fetch(url: str) -> str:
    if "github.com" in url and "/blob/" in url:
        url = url.replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
    request = urllib.request.Request(url, headers={"User-Agent": "userbot"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


@command("install", role="owner")
async def install(event, args):
    """Установить плагин по ссылке: .install <url на .py>"""
    url = args.strip()
    if not url.startswith(("http://", "https://")):
        return await respond(event, "Нужна ссылка на <code>.py</code>-файл.")

    name = url.rstrip("/").split("/")[-1]
    if name.endswith(".py"):
        name = name[:-3]
    if not NAME_RE.match(name):
        return await respond(event, "Не удалось определить имя плагина.")

    try:
        code = await asyncio.get_running_loop().run_in_executor(None, _fetch, url)
    except Exception as exc:
        return await respond(event, f"❌ Не удалось скачать:\n<code>{exc}</code>")
    await _save_and_load(event, name, code)

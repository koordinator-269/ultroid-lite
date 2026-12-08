"""Загрузка модулей в стиле Hikka / Heroku из папки modules/.

Модуль — это .py-файл с классом `loader.Module`, методами `*cmd`,
`watcher` и `client_ready`. Команды попадают в общий реестр, так что
работают вместе с нативными плагинами из plugins/.
"""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import json
import logging
import sys
from typing import Any

from telethon import events

from . import compat, config
from .compat import loader as hikka_loader
from .core import REGISTRY, Command, owner_id
from .database import db

log = logging.getLogger("userbot.modules")

INSTANCES: dict[str, Any] = {}
DISPLAY: dict[str, str] = {}
COMMANDS: dict[str, list[str]] = {}
WATCHERS: dict[str, list[tuple]] = {}
LOOPS: dict[str, list[asyncio.Task]] = {}
FULLNAMES: dict[str, str] = {}


class DBProxy:
    """База в формате Hikka: db.get / db.set / db.delete."""

    def get(self, key: str, default: Any = None) -> Any:
        return db.get(key, default)

    def set(self, key: str, value: Any) -> None:
        try:
            json.dumps(value)
        except TypeError:
            value = str(value)
        db.set(key, value)

    def delete(self, key: str) -> bool:
        return db.delete(key)

    def keys(self) -> list[str]:
        return db.keys()

    def __getitem__(self, key: str) -> Any:
        return db.get(key)

    def __setitem__(self, key: str, value: Any) -> None:
        self.set(key, value)


db_proxy = DBProxy()


def _path(name: str):
    return config.MODULES_DIR / f"{name}.py"


def list_modules() -> list[str]:
    if not config.MODULES_DIR.exists():
        return []
    return sorted(
        path.stem
        for path in config.MODULES_DIR.glob("*.py")
        if not path.name.startswith("_")
    )


def _package(source: str) -> str:
    low = source.lower()
    if "herokutl" in low or "from heroku" in low or "heroku." in low:
        return "heroku"
    return "hikka"


def _merge_strings(cls) -> dict:
    strings = dict(getattr(cls, "strings", {}) or {})
    base = {key: value for key, value in strings.items() if not isinstance(value, dict)}
    extra = strings.get("ru") or strings.get("en") or {}
    if isinstance(extra, dict):
        base.update(extra)
    base["name"] = strings.get("name") or cls.__name__
    return base


def _runner(bound):
    async def runner(event, args):
        try:
            event._ub_args = args
        except Exception:
            pass
        return await bound(event)

    return runner


def _register_commands(name: str, instance) -> list[str]:
    registered: list[str] = []
    for attr in dir(type(instance)):
        if attr.startswith("_"):
            continue
        try:
            func = getattr(type(instance), attr)
        except Exception:
            continue
        if not callable(func):
            continue

        meta = getattr(func, "_ub_hikka_command", None)
        if meta is None and not attr.endswith("cmd"):
            continue

        cmd_name = attr[:-3] if attr.endswith("cmd") else attr
        if not cmd_name:
            continue

        meta = meta or {}
        aliases = tuple(str(alias).lower() for alias in (meta.get("aliases") or ()))
        doc = (
            meta.get("ru_doc")
            or meta.get("doc")
            or meta.get("en_doc")
            or func.__doc__
            or ""
        ).strip()

        command = Command(
            name=cmd_name.lower(),
            func=_runner(getattr(instance, attr)),
            module=name,
            aliases=aliases,
            role=meta.get("role", "sudo"),
            help=doc,
            usage=meta.get("usage", "") or "",
        )
        REGISTRY[command.name] = command
        registered.append(command.name)
        for alias in aliases:
            REGISTRY[alias] = command
            registered.append(alias)

    COMMANDS[name] = registered
    return registered


def _register_watchers(name: str, instance, client) -> None:
    items: list[tuple] = []
    if client is None:
        WATCHERS[name] = items
        return

    for attr in dir(type(instance)):
        if attr.startswith("__"):
            continue
        try:
            func = getattr(type(instance), attr)
        except Exception:
            continue
        meta = getattr(func, "_ub_hikka_watcher", None)
        if meta is None:
            continue

        kwargs: dict[str, Any] = {}
        if meta.get("only_outgoing") or meta.get("out"):
            kwargs["outgoing"] = True
        if meta.get("only_incoming") or meta.get("in"):
            kwargs["incoming"] = True
        if meta.get("chats"):
            kwargs["chats"] = meta["chats"]
        if meta.get("blacklist_chats"):
            kwargs["blacklist_chats"] = True

        builder = events.NewMessage(**kwargs)
        bound = getattr(instance, attr)
        try:
            client.add_event_handler(bound, builder)
            items.append((client, bound, builder))
        except Exception:
            log.exception("Не удалось зарегистрировать watcher модуля %s", name)

    WATCHERS[name] = items


async def _loop_runner(func, interval: float, name: str) -> None:
    while True:
        await asyncio.sleep(interval)
        try:
            await func()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Ошибка в цикле модуля %s", name)


def _start_loops(name: str, instance) -> None:
    tasks: list[asyncio.Task] = []
    for attr in dir(type(instance)):
        if attr.startswith("__"):
            continue
        try:
            func = getattr(type(instance), attr)
        except Exception:
            continue
        meta = getattr(func, "_ub_hikka_loop", None)
        if not meta or not meta.get("autostart", True):
            continue
        interval = meta.get("interval") or 60
        bound = getattr(instance, attr)
        tasks.append(
            asyncio.get_running_loop().create_task(_loop_runner(bound, interval, name))
        )
    LOOPS[name] = tasks


async def load_module(name: str, client=None) -> list[str]:
    """Загрузить модуль и вернуть список его команд."""
    path = _path(name)
    if not path.exists():
        raise FileNotFoundError(f"Файл {path} не найден")

    await unload_module(name)
    compat.install()

    source = path.read_text(encoding="utf-8", errors="replace")
    package = _package(source)
    full = f"{package}.modules.{name}"

    spec = importlib.util.spec_from_file_location(full, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Не удалось прочитать {path}")

    module = importlib.util.module_from_spec(spec)
    module.__package__ = f"{package}.modules"
    sys.modules[full] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(full, None)
        raise

    classes = [
        obj
        for obj in vars(module).values()
        if inspect.isclass(obj)
        and issubclass(obj, hikka_loader.Module)
        and obj is not hikka_loader.Module
        and obj.__module__ == full
    ]
    if not classes:
        sys.modules.pop(full, None)
        raise ImportError("В модуле нет класса loader.Module")

    cls = classes[0]
    instance = cls()
    strings = _merge_strings(cls)
    instance.strings = strings
    instance.name = strings.get("name", name)
    instance._client = client
    instance.client = client
    instance._db = db_proxy
    instance.db = db_proxy
    instance.tg_id = owner_id()

    from .inline import manager

    instance.inline = manager
    instance.inline_bot = manager.username
    instance.allmodules = INSTANCES
    instance._modules = INSTANCES

    config_object = getattr(instance, "config", None)
    if isinstance(config_object, hikka_loader.ModuleConfig):
        config_object._bind(name, db_proxy)

    registered = _register_commands(name, instance)
    _register_watchers(name, instance, client)
    _start_loops(name, instance)

    INSTANCES[name] = instance
    DISPLAY[name] = instance.name
    FULLNAMES[name] = full

    ready = getattr(instance, "client_ready", None)
    if callable(ready):
        try:
            result = ready(client, db_proxy)
            if inspect.isawaitable(result):
                await result
        except Exception:
            log.exception("Ошибка в client_ready модуля %s", name)

    log.info("Модуль %s загружен (%s команд)", name, len(registered))
    return registered


async def unload_module(name: str) -> bool:
    """Выгрузить модуль: снять команды, watcher'ы и циклы."""
    instance = INSTANCES.pop(name, None)

    for client, handler, builder in WATCHERS.pop(name, []):
        try:
            client.remove_event_handler(handler, builder)
        except Exception:
            log.warning("Не удалось снять watcher модуля %s", name, exc_info=True)

    for task in LOOPS.pop(name, []):
        task.cancel()

    removed = [
        key
        for key, command in REGISTRY.items()
        if command.module == name and key in COMMANDS.get(name, [])
    ]
    for key in removed:
        REGISTRY.pop(key, None)

    COMMANDS.pop(name, None)
    DISPLAY.pop(name, None)
    sys.modules.pop(FULLNAMES.pop(name, f"hikka.modules.{name}"), None)

    if instance is not None:
        handler = getattr(instance, "on_unload", None)
        if callable(handler):
            try:
                result = handler()
                if inspect.isawaitable(result):
                    await result
            except Exception:
                log.exception("Ошибка в on_unload модуля %s", name)

    return bool(removed)


async def load_all(client=None) -> list[str]:
    config.MODULES_DIR.mkdir(parents=True, exist_ok=True)
    loaded: list[str] = []
    for name in list_modules():
        try:
            await load_module(name, client)
            loaded.append(name)
        except Exception:
            log.exception("Не удалось загрузить модуль %s", name)
    return loaded

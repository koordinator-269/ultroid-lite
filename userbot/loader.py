"""Загрузка, перезагрузка и выгрузка плагинов из папки plugins/."""

from __future__ import annotations

import importlib.util
import logging
import sys

from . import config
from .core import REGISTRY, Command

log = logging.getLogger("userbot.loader")

# имя плагина -> [(client, handler, event), ...]
HANDLERS: dict[str, list] = {}

_PACKAGE = "userbot_plugins"


def _full(name: str) -> str:
    return f"{_PACKAGE}.{name}"


def _path(name: str):
    return config.PLUGINS_DIR / f"{name}.py"


def list_modules() -> list[str]:
    if not config.PLUGINS_DIR.exists():
        return []
    return sorted(
        p.stem for p in config.PLUGINS_DIR.glob("*.py") if not p.name.startswith("_")
    )


def load_all(client=None) -> list[str]:
    config.PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
    loaded = []
    for name in list_modules():
        try:
            load_module(name, client)
            loaded.append(name)
        except Exception:
            log.exception("Не удалось загрузить плагин %s", name)
    return loaded


def load_module(name: str, client=None) -> list[str]:
    """Загрузить плагин и вернуть список зарегистрированных имён команд."""
    path = _path(name)
    if not path.exists():
        raise FileNotFoundError(f"Файл {path} не найден")

    unload_module(name)

    full = _full(name)
    spec = importlib.util.spec_from_file_location(full, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Не удалось прочитать {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[full] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(full, None)
        raise

    registered: list[str] = []
    for obj in vars(module).values():
        meta = getattr(obj, "_ub_command", None)
        if not meta:
            continue
        cmd = Command(module=name, func=obj, **meta)
        REGISTRY[cmd.name] = cmd
        registered.append(cmd.name)
        for alias in cmd.aliases:
            REGISTRY[alias] = cmd
            registered.append(alias)

    # Плагин может добавить свои обработчики событий через register(client)
    register = getattr(module, "register", None)
    if callable(register):
        result = register(client)
        if result:
            HANDLERS[name] = list(result)

    log.info("Плагин %s загружен (%s команд)", name, len(registered))
    return registered


def unload_module(name: str) -> bool:
    """Снять команды и обработчики плагина. Файл не трогаем."""
    for client, handler, event in HANDLERS.pop(name, []):
        try:
            client.remove_event_handler(handler, event)
        except Exception:
            log.warning("Не удалось снять обработчик %s", name, exc_info=True)

    removed = [key for key, cmd in REGISTRY.items() if cmd.module == name]
    for key in removed:
        REGISTRY.pop(key, None)
    sys.modules.pop(_full(name), None)
    return bool(removed)

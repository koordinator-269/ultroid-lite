"""Совместимость с модулями Hikka / Heroku.

Модули этих юзерботов импортируют `hikkatl` / `herokutl` (форк Telethon) и
`loader`, `utils` из пакета самого юзербота. Здесь мы подменяем эти имена
своими реализациями, чтобы чужие модули запускались без правок.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys
import types

import telethon
from telethon.events import CallbackQuery, InlineQuery, NewMessage

from . import loader as loader_shim
from . import utils as utils_shim

PREFIXES = ("hikkatl", "herokutl")
Message = NewMessage.Event
InlineQueryEvent = InlineQuery.Event
CallbackQueryEvent = CallbackQuery.Event


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, real: str) -> None:
        self.real = real

    def create_module(self, spec):
        return importlib.import_module(self.real)

    def exec_module(self, module) -> None:  # модуль уже готов
        return None


class _AliasFinder(importlib.abc.MetaPathFinder):
    """Любой hikkatl.X / herokutl.X -> telethon.X."""

    def find_spec(self, fullname, path=None, target=None):
        for prefix in PREFIXES:
            if fullname == prefix or fullname.startswith(prefix + "."):
                real = "telethon" + fullname[len(prefix) :]
                try:
                    importlib.import_module(real)
                except ImportError:
                    return None
                return importlib.util.spec_from_loader(
                    fullname, _AliasLoader(real), is_package=True
                )
        return None


def _types_module(name: str):
    """hikkatl.types / herokutl.types с добавленным Message."""
    import telethon.types as tl_types

    module = types.ModuleType(name)
    module.__dict__.update(
        {key: value for key, value in vars(tl_types).items() if not key.startswith("__")}
    )
    module.Message = Message
    module.InlineQuery = InlineQueryEvent
    module.CallbackQuery = CallbackQueryEvent
    return module


def _stub_package(name: str, **attrs):
    module = types.ModuleType(name)
    module.__path__ = []  # noqa: PLW0101 — пакет
    for key, value in attrs.items():
        setattr(module, key, value)

    def __getattr__(attr: str, _name: str = name):  # noqa: N807
        stub = types.ModuleType(f"{_name}.{attr}")
        stub.__path__ = []
        sys.modules[f"{_name}.{attr}"] = stub
        return stub

    module.__getattr__ = __getattr__
    sys.modules[name] = module
    return module


def _inline_stubs(root: str) -> None:
    inline = _stub_package(f"{root}.inline")
    types_module = types.ModuleType(f"{root}.inline.types")
    for name in ("InlineCall", "InlineQuery", "InlineMessage", "BotInlineCall", "InlineUnit"):
        setattr(types_module, name, type(name, (), {}))
    sys.modules[f"{root}.inline.types"] = types_module
    inline.types = types_module


def install() -> None:
    """Зарегистрировать подмены. Повторный вызов безопасен."""
    if getattr(install, "_done", False):
        return

    for root in ("hikka", "heroku"):
        _stub_package(root, loader=loader_shim, utils=utils_shim)
        _stub_package(f"{root}.modules")
        _inline_stubs(root)

    for prefix in PREFIXES:
        sys.modules[prefix] = telethon
        sys.modules[f"{prefix}.types"] = _types_module(f"{prefix}.types")

    if not any(isinstance(finder, _AliasFinder) for finder in sys.meta_path):
        sys.meta_path.insert(0, _AliasFinder())

    install._done = True  # type: ignore[attr-defined]


__all__ = ["install", "loader_shim", "utils_shim", "Message"]

"""Шим `loader` для модулей Hikka / Heroku.

Позволяет ставить чужие модули без правок: они используют
`loader.Module`, `@loader.command`, `@loader.watcher`, `loader.ConfigValue`,
`loader.validators` — всё это реализовано здесь поверх нашей базы.
"""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger("userbot.compat.loader")


# --- валидаторы конфига ---


class ValidationError(ValueError):
    pass


class Validator:
    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs

    def validate(self, value: Any) -> Any:
        return value

    def __call__(self, value: Any) -> Any:
        return self.validate(value)

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"


class Integer(Validator):
    def __init__(self, minimum=None, maximum=None, min=None, max=None, **kwargs):
        super().__init__(**kwargs)
        self.minimum = minimum if minimum is not None else min
        self.maximum = maximum if maximum is not None else max

    def validate(self, value):
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise ValidationError("Ожидается целое число") from None
        if self.minimum is not None and value < self.minimum:
            raise ValidationError(f"Минимум: {self.minimum}")
        if self.maximum is not None and value > self.maximum:
            raise ValidationError(f"Максимум: {self.maximum}")
        return value


class Float(Validator):
    def __init__(self, minimum=None, maximum=None, min=None, max=None, **kwargs):
        super().__init__(**kwargs)
        self.minimum = minimum if minimum is not None else min
        self.maximum = maximum if maximum is not None else max

    def validate(self, value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValidationError("Ожидается число") from None
        if self.minimum is not None and value < self.minimum:
            raise ValidationError(f"Минимум: {self.minimum}")
        if self.maximum is not None and value > self.maximum:
            raise ValidationError(f"Максимум: {self.maximum}")
        return value


class String(Validator):
    def __init__(self, min_len=None, max_len=None, min=None, max=None, **kwargs):
        super().__init__(**kwargs)
        self.min_len = min_len if min_len is not None else min
        self.max_len = max_len if max_len is not None else max

    def validate(self, value):
        value = str(value)
        if self.min_len is not None and len(value) < self.min_len:
            raise ValidationError(f"Минимум символов: {self.min_len}")
        if self.max_len is not None and len(value) > self.max_len:
            raise ValidationError(f"Максимум символов: {self.max_len}")
        return value


class Boolean(Validator):
    def validate(self, value):
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in {"1", "true", "yes", "on", "да", "вкл"}:
            return True
        if text in {"0", "false", "no", "off", "нет", "выкл"}:
            return False
        raise ValidationError("Ожидается да/нет")


class Hidden(Validator):
    def validate(self, value):
        return str(value)


class Choice(Validator):
    def __init__(self, *choices, **kwargs):
        super().__init__(**kwargs)
        self.choices = choices

    def validate(self, value):
        if value not in self.choices:
            raise ValidationError(f"Допустимо: {', '.join(map(str, self.choices))}")
        return value


class Series(Validator):
    def __init__(self, validator=None, *args, **kwargs):
        super().__init__(**kwargs)
        self.validator = validator

    def validate(self, value):
        if not isinstance(value, (list, tuple)):
            raise ValidationError("Ожидается список")
        if self.validator is None:
            return list(value)
        return [self.validator.validate(item) for item in value]


class _Validators:
    Integer = Integer
    Float = Float
    String = String
    Boolean = Boolean
    Hidden = Hidden
    Choice = Choice
    Series = Series
    ValidationError = ValidationError
    Validator = Validator


validators = _Validators()


# --- конфиг модуля ---


class ConfigValue:
    def __init__(self, option: str, default: Any = None, doc: str = "", validator=None, *args, **kwargs):
        self.option = option
        self.default = default
        self.doc = doc
        self.validator = validator
        self.args = args
        self.kwargs = kwargs

    def __repr__(self) -> str:
        return f"<ConfigValue {self.option}={self.default!r}>"


class ModuleConfig(list):
    """Список ConfigValue с доступом по имени: self.config["key"]."""

    def __init__(self, *values, module: str = "", db=None):
        super().__init__(values)
        self._module = module
        self._db = db

    def _bind(self, module: str, db) -> None:
        self._module = module
        self._db = db

    def _find(self, key):
        for item in self:
            if isinstance(item, ConfigValue) and item.option == key:
                return item
        return None

    def _key(self, option: str) -> str:
        return f"{self._module}.{option}" if self._module else option

    def __getitem__(self, key):
        if isinstance(key, int):
            return list.__getitem__(self, key)
        item = self._find(key)
        if item is None:
            raise KeyError(key)
        if self._db is None:
            return item.default
        value = self._db.get(self._key(item.option), item.default)
        if item.validator is not None:
            try:
                value = item.validator.validate(value)
            except ValidationError:
                value = item.default
        return value

    def __setitem__(self, key, value):
        if isinstance(key, int):
            return list.__setitem__(self, key, value)
        item = self._find(key)
        if item is None:
            raise KeyError(key)
        if item.validator is not None:
            value = item.validator.validate(value)
        if self._db is None:
            item.default = value
        else:
            self._db.set(self._key(item.option), value)

    def __contains__(self, key):
        if isinstance(key, str):
            return self._find(key) is not None
        return list.__contains__(self, key)

    def get(self, key, default=None):
        try:
            return self[key]
        except (KeyError, ValidationError):
            return default

    def keys(self):
        return [item.option for item in self if isinstance(item, ConfigValue)]

    def values(self):
        return [self[key] for key in self.keys()]


# --- базовый класс модуля ---


class Module:
    strings: dict = {}

    def __init__(self) -> None:
        self.name = type(self).__name__
        self._client = None
        self.client = None
        self._db = None
        self.db = None
        self.tg_id = 0
        self.inline = None
        self.inline_bot = None
        self.allmodules = None
        self._modules = None
        self.config = ModuleConfig()

    def get_string(self, key: str, default: str | None = None) -> str:
        value = self.strings.get(key)
        return value if value is not None else (default if default is not None else key)

    def _(self, key: str, *args, **kwargs) -> str:
        return self.get_string(key).format(*args, **kwargs)

    async def client_ready(self, client, db) -> None:  # noqa: D401
        """Вызывается после загрузки модуля."""

    async def on_unload(self) -> None:
        """Вызывается при выгрузке модуля."""


# --- декораторы ---


def _mark(func, attr: str, meta: dict):
    setattr(func, attr, meta)
    return func


def command(doc=None, **kwargs):
    """@loader.command(ru_doc=..., aliases=[...])"""
    if callable(doc) and not kwargs:
        return _mark(doc, "_ub_hikka_command", {})

    def decorator(func):
        return _mark(
            func,
            "_ub_hikka_command",
            {
                "doc": doc,
                "aliases": tuple(kwargs.get("aliases") or ()),
                "ru_doc": kwargs.get("ru_doc"),
                "en_doc": kwargs.get("en_doc"),
                "usage": kwargs.get("usage", ""),
                "role": kwargs.get("role", "sudo"),
            },
        )

    return decorator


def watcher(*args, **kwargs):
    """@loader.watcher(only_outgoing=True, chats=[...])"""
    if args and callable(args[0]) and not kwargs:
        return _mark(args[0], "_ub_hikka_watcher", {})

    def decorator(func):
        return _mark(func, "_ub_hikka_watcher", dict(kwargs))

    return decorator


def loop(interval=60, autostart=True, **kwargs):
    """@loader.loop(interval=60, autostart=True)"""
    if callable(interval):
        return _mark(interval, "_ub_hikka_loop", {"interval": 60, "autostart": True})

    def decorator(func):
        return _mark(
            func, "_ub_hikka_loop", {"interval": interval, "autostart": autostart}
        )

    return decorator


def _passthrough(*args, **kwargs):
    if args and callable(args[0]) and not kwargs:
        return args[0]

    def decorator(func):
        return func

    return decorator


bot_command = _passthrough
inline_handler = _passthrough
inline_everyone = _passthrough
tag = _passthrough
tds = _passthrough
channel = _passthrough
Library = _passthrough

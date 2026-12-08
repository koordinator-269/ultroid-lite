"""Мини-фреймворк юзербота (Telethon)."""

from . import config
from .core import (
    REGISTRY,
    ROLES,
    Command,
    command,
    dispatcher,
    get_role,
    owner_id,
    prefix,
    respond,
    set_owner,
)
from .database import db
from .proxy import get_connection, get_proxy
from .utils import get_target, mention

__all__ = [
    "REGISTRY",
    "ROLES",
    "Command",
    "command",
    "config",
    "db",
    "dispatcher",
    "get_role",
    "get_target",
    "get_connection",
    "get_proxy",
    "mention",
    "owner_id",
    "prefix",
    "respond",
    "set_owner",
]

"""Конфигурация юзербота: значения берутся из переменных окружения или файла .env."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _int(name: str, default: int = 0) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _ids(name: str) -> set[int]:
    """Список ID через запятую: '1, 2,3' -> {1, 2, 3}."""
    result = set()
    for part in os.environ.get(name, "").replace(";", ",").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            result.add(int(part))
    return result


API_ID = _int("API_ID")
API_HASH = os.environ.get("API_HASH", "").strip()
SESSION = os.environ.get("SESSION", "").strip()
PHONE = os.environ.get("PHONE", "").strip()
PROXY = os.environ.get("PROXY", "").strip()
TRANSPORT = os.environ.get("TRANSPORT", "obfuscated").strip().lower() or "obfuscated"
LOGIN_SECRET = os.environ.get("LOGIN_SECRET", "").strip()
OWNER_ID = _int("OWNER_ID")
SUDO_USERS = _ids("SUDO_USERS")
PREFIX = os.environ.get("PREFIX", ".").strip() or "."
PORT = _int("PORT", 0)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()

DB_PATH = Path(os.environ.get("DB_PATH", "").strip() or ROOT / "db.json")
PLUGINS_DIR = Path(os.environ.get("PLUGINS_DIR", "").strip() or ROOT / "plugins")
MODULES_DIR = Path(os.environ.get("MODULES_DIR", "").strip() or ROOT / "modules")
ASSETS_DIR = Path(os.environ.get("ASSETS_DIR", "").strip() or ROOT / "assets")
BANNER_PATH = ASSETS_DIR / "banner.jpg"
BANNER_GIF = ASSETS_DIR / "banner.gif"

"""Простое хранилище настроек в JSON-файле."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from . import config, storage

_lock = threading.RLock()


class Database:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.data: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.data = {}
            return
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.data = {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, self.path)
        storage.request_db_sync()

    def get(self, key: str, default: Any = None) -> Any:
        with _lock:
            return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        with _lock:
            self.data[key] = value
            self.save()

    def delete(self, key: str) -> bool:
        with _lock:
            existed = key in self.data
            self.data.pop(key, None)
            if existed:
                self.save()
            return existed

    def keys(self) -> list[str]:
        with _lock:
            return list(self.data)


db = Database(config.DB_PATH)

"""Синхронизация db.json и плагинов с GitHub-репозиторием.

Нужна на хостингах с временным диском (Render, Koyeb): при каждом деплое,
перезапуске и пробуждении файлы пропадают, а вместе с ними роли, настройки
и добавлённые через .addplugin плагины.

Включается переменными GITHUB_TOKEN и GITHUB_REPO. Без них бот работает
только с локальными файлами.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os

import aiohttp

from . import config

log = logging.getLogger("userbot.storage")

TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
REPO = os.environ.get("GITHUB_REPO", "").strip()  # "user/repo"
BRANCH = os.environ.get("GITHUB_BRANCH", "main").strip() or "main"
API = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
DB_FILE = os.environ.get("GITHUB_DB_PATH", "db.json").strip()
PLUGINS_PATH = os.environ.get("GITHUB_PLUGINS_PATH", "plugins").strip()

ENABLED = bool(TOKEN and REPO)
PUSH_DELAY = 10  # секунд между отправками db.json

_db_sha: str | None = None
_dirty = False
_push_task: asyncio.Task | None = None
_session: aiohttp.ClientSession | None = None


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ultroid-lite",
    }


async def _get_session() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(
            headers=_headers(), timeout=aiohttp.ClientTimeout(total=30)
        )
    return _session


async def _request(method: str, path: str, **kwargs):
    session = await _get_session()
    url = f"{API}/repos/{REPO}/contents/{path}"
    params = kwargs.pop("params", {})
    params.setdefault("ref", BRANCH)
    async with session.request(method, url, params=params, **kwargs) as response:
        text = await response.text()
        if response.status >= 400:
            raise RuntimeError(f"GitHub {method} {path}: {response.status} {text[:200]}")
        return json.loads(text) if text else None


async def get_file(path: str) -> tuple[bytes, str] | None:
    """Вернуть (содержимое, sha) или None, если файла нет."""
    try:
        data = await _request("GET", path)
    except RuntimeError as exc:
        if " 404 " in str(exc):
            return None
        raise
    return base64.b64decode(data["content"]), data["sha"]


async def put_file(path: str, content: bytes, message: str) -> None:
    global _db_sha
    body = {
        "message": message,
        "content": base64.b64encode(content).decode(),
        "branch": BRANCH,
    }
    if path == DB_FILE and _db_sha:
        body["sha"] = _db_sha

    try:
        data = await _request("PUT", path, json=body)
    except RuntimeError as exc:
        if " 409 " not in str(exc) and " 422 " not in str(exc):
            raise
        current = await get_file(path)  # файл успели изменить — берём свежий sha
        body.pop("sha", None)
        if current:
            body["sha"] = current[1]
        data = await _request("PUT", path, json=body)

    if path == DB_FILE:
        _db_sha = data["content"]["sha"]


async def delete_file(path: str, message: str) -> None:
    current = await get_file(path)
    if current is None:
        return
    await _request(
        "DELETE", path, json={"message": message, "sha": current[1], "branch": BRANCH}
    )


async def pull() -> None:
    """Скачать db.json и плагины из репозитория в локальные файлы."""
    global _db_sha
    if not ENABLED:
        return

    result = await get_file(DB_FILE)
    if result:
        content, sha = result
        config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        config.DB_PATH.write_bytes(content)
        _db_sha = sha
        log.info("db.json загружен из %s", REPO)

    try:
        entries = await _request("GET", PLUGINS_PATH)
    except RuntimeError as exc:
        if " 404 " not in str(exc):
            raise
        entries = []
    if not isinstance(entries, list):
        entries = []

    config.PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
    count = 0
    for entry in entries:
        name = entry.get("name", "")
        if entry.get("type") != "file" or not name.endswith(".py"):
            continue
        file = await get_file(entry["path"])
        if file is None:
            continue
        (config.PLUGINS_DIR / name).write_bytes(file[0])
        count += 1
    log.info("Плагинов загружено из %s: %s", REPO, count)


async def push_plugin(name: str) -> None:
    if not ENABLED:
        return
    path = f"{PLUGINS_PATH}/{name}.py"
    content = (config.PLUGINS_DIR / f"{name}.py").read_bytes()
    try:
        await put_file(path, content, f"userbot: plugin {name}")
    except Exception:
        log.exception("Не удалось сохранить плагин %s в GitHub", name)


async def delete_plugin(name: str) -> None:
    if not ENABLED:
        return
    try:
        await delete_file(f"{PLUGINS_PATH}/{name}.py", f"userbot: remove plugin {name}")
    except Exception:
        log.exception("Не удалось удалить плагин %s из GitHub", name)


def request_db_sync() -> None:
    """Вызывается при каждом сохранении db.json — отправка с задержкой."""
    global _dirty, _push_task
    if not ENABLED:
        return
    _dirty = True
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    if _push_task is None or _push_task.done():
        _push_task = loop.create_task(_push_loop())


async def _push_db() -> None:
    if not config.DB_PATH.exists():
        return
    await put_file(
        DB_FILE, config.DB_PATH.read_bytes(), "userbot: update db.json"
    )


async def _push_loop() -> None:
    global _dirty
    while _dirty:
        await asyncio.sleep(PUSH_DELAY)
        _dirty = False
        try:
            await _push_db()
        except Exception:
            log.exception("Не удалось сохранить db.json в GitHub")


async def flush() -> None:
    """Отправить несохранённые изменения (при остановке бота)."""
    global _dirty
    if not ENABLED or not _dirty:
        return
    _dirty = False
    try:
        await _push_db()
    except Exception:
        log.exception("Не удалось сохранить db.json в GitHub")


async def close() -> None:
    global _session
    if _session is not None and not _session.closed:
        await _session.close()

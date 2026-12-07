"""Вход в аккаунт и запись строки сессии в .env.

Запуск: python gen_session.py  (или двойной клик по get_session.bat)
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from telethon import TelegramClient
from telethon.sessions import StringSession

from userbot import config

ENV_FILE = Path(__file__).resolve().parent / ".env"


def write_env(session: str) -> None:
    """Записать SESSION в .env, не трогая остальные строки."""
    if ENV_FILE.exists():
        lines = ENV_FILE.read_text(encoding="utf-8").splitlines()
    else:
        lines = []

    for index, line in enumerate(lines):
        if line.startswith("SESSION="):
            lines[index] = f"SESSION={session}"
            break
    else:
        lines.append(f"SESSION={session}")

    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def main() -> None:
    api_id = config.API_ID or int(input("API_ID: ").strip())
    api_hash = config.API_HASH or input("API_HASH: ").strip()

    phone = config.PHONE or input("Номер телефона (+79...): ").strip()
    if config.PHONE:
        print(f"Номер: {phone} (из .env)")

    client = TelegramClient(StringSession(), api_id, api_hash)
    print("Подключение к Telegram...")
    await client.start(phone=phone)

    me = await client.get_me()
    session = client.session.save()
    write_env(session)

    print(f"\nГотово. Вход выполнен: {me.first_name} (id {me.id})")
    print("Строка сессии записана в .env (SESSION).")
    print("\nОна же понадобится для Render — скопируй её отсюда:")
    print(session)
    print("\nНикому её не показывай: это полный доступ к аккаунту.")

    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())

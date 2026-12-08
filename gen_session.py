"""Вход в аккаунт и запись строки сессии в .env.

Запуск: python gen_session.py  (или двойной клик по get_session.bat)
"""

from __future__ import annotations

import asyncio
import getpass
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession

from userbot import config, get_connection, get_proxy

ENV_FILE = Path(__file__).resolve().parent / ".env"


def write_env(session: str) -> None:
    """Записать SESSION в .env, не трогая остальные строки."""
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    for index, line in enumerate(lines):
        if line.startswith("SESSION="):
            lines[index] = f"SESSION={session}"
            break
    else:
        lines.append(f"SESSION={session}")
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def print_qr(url: str) -> None:
    import qrcode

    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)


async def main() -> None:
    api_id = config.API_ID or int(input("API_ID: ").strip())
    api_hash = config.API_HASH or input("API_HASH: ").strip()
    phone = config.PHONE or input("Номер телефона (+79...): ").strip()

    print(f"Номер: {phone}")
    proxy = get_proxy()
    if proxy:
        print(f"Прокси: {proxy[1]}:{proxy[2]}")
    client = TelegramClient(
        StringSession(), api_id, api_hash, connection=get_connection(), proxy=proxy
    )

    print("Подключение к Telegram...")
    try:
        await client.connect()
    except Exception as exc:
        print(f"\nНе удалось подключиться: {exc}")
        print("Скорее всего, доступ к Telegram заблокирован. Включи VPN и запусти снова.")
        return

    print("\nВыбери способ входа:")
    print("  1 — код в приложение Telegram (приходит в чат «Telegram», не в СМС)")
    print("  2 — код по СМС")
    print("  3 — QR-код: отсканировать телефоном")
    choice = input("Способ [1]: ").strip() or "1"

    try:
        if choice == "3":
            qr = await client.qr_login()
            print("\nОтсканируй этот QR-код телефоном:")
            print("Telegram → Настройки → Устройства → Подключить устройство\n")
            print_qr(qr.url)
            await qr.wait()
        else:
            sent = await client.send_code_request(phone, force_sms=(choice == "2"))
            print(f"\nКод отправлен ({type(sent.type).__name__}).")
            print("Ищи его в чате «Telegram» в приложении или в СМС.")
            code = input("Введи код: ").strip()
            await client.sign_in(
                phone=phone, code=code, phone_code_hash=sent.phone_code_hash
            )
    except SessionPasswordNeededError:
        password = getpass.getpass("Облачный пароль (двухэтапная аутентификация): ")
        await client.sign_in(password=password)
    except PhoneCodeInvalidError:
        print("Неверный код. Запусти скрипт заново.")
        return
    except PhoneCodeExpiredError:
        print("Код истёк. Запусти скрипт заново.")
        return
    except FloodWaitError as exc:
        print(f"Слишком много попыток. Подожди {exc.seconds} сек. и запусти заново.")
        return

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

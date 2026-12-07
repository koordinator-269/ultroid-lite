"""Генератор строки сессии. Запускается локально: python gen_session.py"""

from telethon import TelegramClient
from telethon.sessions import StringSession

api_id = int(input("API_ID: ").strip())
api_hash = input("API_HASH: ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\nТвоя строка сессии (никому не показывай):\n")
    print(client.session.save())
    print("\nСкопируй её в переменную SESSION в .env или на хостинге.")

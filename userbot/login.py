"""Вход в аккаунт через браузер.

Нужен, когда с локальной машины доступ к Telegram закрыт, а на хостинге открыт:
бот поднимает страницу /login/<LOGIN_SECRET>, ты вводишь номер и код из Telegram,
сессия сохраняется и бот продолжает работу.

Страница включается только если SESSION пуст и задан LOGIN_SECRET.
"""

from __future__ import annotations

import asyncio
import html
import logging

from aiohttp import web
from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession

from . import config, db, get_connection, get_proxy

log = logging.getLogger("userbot.login")

PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><title>Вход в Telegram</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:380px;margin:48px auto;padding:0 16px}}
input,button{{width:100%;box-sizing:border-box;padding:12px;margin:8px 0;font-size:16px}}
button{{background:#2aabee;color:#fff;border:0;border-radius:8px;cursor:pointer}}
.err{{color:#c0392b}}
</style></head><body><h3>Вход в Telegram</h3>{body}</body></html>"""


def page(body: str, status: int = 200) -> web.Response:
    return web.Response(
        text=PAGE.format(body=body), content_type="text/html", status=status
    )


class Login:
    def __init__(self) -> None:
        self.client: TelegramClient | None = None
        self.phone = config.PHONE
        self.phone_code_hash = ""
        self.done: asyncio.Future = asyncio.get_running_loop().create_future()

    # --- служебное ---

    def _ok(self, request: web.Request) -> bool:
        secret = request.match_info.get("secret", "")
        return bool(config.LOGIN_SECRET) and secret == config.LOGIN_SECRET

    async def _client(self) -> TelegramClient:
        if self.client is None:
            self.client = TelegramClient(
                StringSession(),
                config.API_ID,
                config.API_HASH,
                connection=get_connection(),
                proxy=get_proxy(),
            )
            await self.client.connect()
        return self.client

    def _finish(self) -> None:
        session = self.client.session.save()
        db.set("session", session)
        log.info("Сессия получена через браузер и сохранена")
        if not self.done.done():
            self.done.set_result(session)

    # --- страницы ---

    async def index(self, request: web.Request) -> web.Response:
        if not self._ok(request):
            return web.Response(status=404)
        secret = config.LOGIN_SECRET
        body = (
            "<p>Введи номер телефона. Код придёт в приложение Telegram — "
            "в чат «Telegram», не в СМС.</p>"
            f'<form method="post" action="/login/{secret}/phone">'
            f'<input name="phone" value="{html.escape(self.phone)}" '
            'placeholder="+79991234567" required>'
            '<button type="submit">Получить код</button></form>'
        )
        return page(body)

    async def send_code(self, request: web.Request) -> web.Response:
        if not self._ok(request):
            return web.Response(status=404)
        form = await request.post()
        phone = (form.get("phone") or "").strip()
        if not phone:
            return page('<p class="err">Укажи номер телефона.</p>', 400)

        try:
            client = await self._client()
            sent = await client.send_code_request(phone)
        except FloodWaitError as exc:
            return page(
                f'<p class="err">Слишком много попыток. Подожди {exc.seconds} сек. '
                "и обнови страницу.</p>",
                429,
            )
        except Exception as exc:
            log.exception("Не удалось отправить код")
            return page(f'<p class="err">Ошибка: {html.escape(str(exc))}</p>', 500)

        self.phone = phone
        self.phone_code_hash = sent.phone_code_hash
        secret = config.LOGIN_SECRET
        body = (
            "<p>Код отправлен. Открой Telegram: чат «Telegram» — там сообщение "
            "с кодом.</p>"
            f'<form method="post" action="/login/{secret}/code">'
            '<input name="code" placeholder="12345" required autofocus>'
            '<button type="submit">Войти</button></form>'
        )
        return page(body)

    async def sign_in_code(self, request: web.Request) -> web.Response:
        if not self._ok(request):
            return web.Response(status=404)
        form = await request.post()
        code = (form.get("code") or "").strip()
        secret = config.LOGIN_SECRET

        try:
            client = await self._client()
            await client.sign_in(
                phone=self.phone, code=code, phone_code_hash=self.phone_code_hash
            )
        except SessionPasswordNeededError:
            body = (
                "<p>У тебя включена двухэтапная аутентификация. Введи облачный пароль.</p>"
                f'<form method="post" action="/login/{secret}/password">'
                '<input name="password" type="password" required autofocus>'
                '<button type="submit">Войти</button></form>'
            )
            return page(body)
        except PhoneCodeInvalidError:
            return page('<p class="err">Неверный код. Попробуй ещё раз.</p>', 400)
        except PhoneCodeExpiredError:
            return page(
                '<p class="err">Код истёк. Вернись назад и запроси новый.</p>', 400
            )
        except Exception as exc:
            log.exception("Ошибка входа по коду")
            return page(f'<p class="err">Ошибка: {html.escape(str(exc))}</p>', 500)

        self._finish()
        return page("<p>Готово. Бот запускается, окно можно закрыть.</p>")

    async def sign_in_password(self, request: web.Request) -> web.Response:
        if not self._ok(request):
            return web.Response(status=404)
        form = await request.post()
        password = form.get("password") or ""

        try:
            client = await self._client()
            await client.sign_in(password=password)
        except Exception as exc:
            log.exception("Ошибка входа по паролю")
            return page(f'<p class="err">Не удалось войти: {html.escape(str(exc))}</p>', 400)

        self._finish()
        return page("<p>Готово. Бот запускается, окно можно закрыть.</p>")


def build_app(login: Login) -> web.Application:
    app = web.Application()
    app.router.add_get("/login/{secret}", login.index)
    app.router.add_post("/login/{secret}/phone", login.send_code)
    app.router.add_post("/login/{secret}/code", login.sign_in_code)
    app.router.add_post("/login/{secret}/password", login.sign_in_password)
    return app


async def run_login(port: int) -> str:
    """Поднять страницу входа и ждать, пока пользователь войдёт."""
    login = Login()
    runner = web.AppRunner(build_app(login))
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("Страница входа доступна по адресу /login/<LOGIN_SECRET>")

    try:
        return await login.done
    finally:
        await runner.cleanup()
        if login.client is not None:
            await login.client.disconnect()
        await asyncio.sleep(0.5)  # освобождаем порт перед запуском основного сервера

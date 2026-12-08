"""Настройки: аватарка, имя, био, username, префикс, переменные."""

from __future__ import annotations

import html
import os
import tempfile

from telethon import types, utils
from telethon.tl.functions.account import UpdateProfileRequest, UpdateUsernameRequest
from telethon.tl.functions.channels import EditPhotoRequest
from telethon.tl.functions.messages import EditChatPhotoRequest
from telethon.tl.functions.photos import DeletePhotosRequest, UploadProfilePhotoRequest
from telethon.tl.types import InputChatUploadedPhoto

from userbot import banner, command, db, get_target, respond, storage

PROTECTED = {"prefix", "roles", "owner_id", "afk", "vars"}


async def _download_reply_media(event):
    """Скачать фото/видео из реплая во временный файл."""
    reply = await event.get_reply_message()
    if reply is None or not reply.media:
        return None, False
    data = await reply.download_media(bytes)
    if not data:
        return None, False
    mime = (getattr(reply.file, "mime_type", "") or "").lower()
    is_video = mime.startswith("video")
    with tempfile.NamedTemporaryFile(suffix=".mp4" if is_video else ".jpg", delete=False) as tmp:
        tmp.write(data)
        return tmp.name, is_video


@command("setpic", aliases=("setavatar",), role="sudo")
async def setpic(event, args):
    """Сменить аватарку аккаунта: ответь на фото или видео"""
    path, is_video = await _download_reply_media(event)
    if not path:
        return await respond(event, "Ответь на фото или видео.")
    try:
        uploaded = await event.client.upload_file(path)
        if is_video:
            await event.client(UploadProfilePhotoRequest(video=uploaded))
        else:
            await event.client(UploadProfilePhotoRequest(file=uploaded))
    finally:
        os.remove(path)
    await respond(event, "✅ Аватарка обновлена.")


@command("setgpic", role="sudo")
async def setgpic(event, args):
    """Сменить фото чата: ответь на фото"""
    path, _ = await _download_reply_media(event)
    if not path:
        return await respond(event, "Ответь на фото.")
    chat = await event.get_chat()
    try:
        uploaded = await event.client.upload_file(path)
        photo = InputChatUploadedPhoto(file=uploaded)
        peer = await event.client.get_input_entity(chat)
        if isinstance(peer, types.InputPeerChat):
            await event.client(EditChatPhotoRequest(chat_id=peer.chat_id, photo=photo))
        else:
            await event.client(EditPhotoRequest(channel=peer, photo=photo))
    finally:
        os.remove(path)
    await respond(event, "✅ Фото чата обновлено.")


@command("delpfp", aliases=("delpic",), role="sudo")
async def delpfp(event, args):
    """Удалить аватарки: .delpfp [n | all]"""
    arg = args.strip().lower()
    if arg == "all":
        limit = None
    elif arg.isdigit():
        limit = int(arg)
    else:
        limit = 1

    photos = await event.client.get_profile_photos("me", limit=limit)
    if not photos:
        return await respond(event, "Аватарок нет.")
    await event.client(
        DeletePhotosRequest([utils.get_input_photo(photo) for photo in photos])
    )
    await respond(event, f"🗑 Удалено аватарок: {len(photos)}")


@command("poto", role="user")
async def poto(event, args):
    """Аватарки пользователя: .poto [n] (реплай, @username или id)"""
    uid, _, rest = await get_target(event, args)
    if not uid:
        uid = event.sender_id
    limit = int(rest) if rest.strip().isdigit() else 1
    photos = await event.client.get_profile_photos(uid, limit=limit)
    if not photos:
        return await respond(event, "Аватарок нет.")
    files = [await event.client.download_media(photo) for photo in photos]
    await event.client.send_file(
        event.chat_id, files if len(files) > 1 else files[0], reply_to=event.id
    )


@command("setname", role="sudo")
async def setname(event, args):
    """Сменить имя: .setname Имя // Фамилия"""
    if not args:
        return await respond(event, "Укажи имя: <code>.setname Имя // Фамилия</code>")
    first, _, last = args.partition("//")
    await event.client(
        UpdateProfileRequest(first_name=first.strip(), last_name=last.strip())
    )
    await respond(event, "✅ Имя изменено.")


@command("setbio", role="sudo")
async def setbio(event, args):
    """Сменить био: .setbio текст (без текста — очистить)"""
    await event.client(UpdateProfileRequest(about=args))
    await respond(event, "✅ Био обновлено." if args else "✅ Био очищено.")


@command("setusername", role="owner")
async def setusername(event, args):
    """Сменить username: .setusername myname (без аргумента — удалить)"""
    username = args.strip().lstrip("@")
    await event.client(UpdateUsernameRequest(username=username))
    await respond(event, f"✅ Username: @{username}" if username else "✅ Username удалён.")


@command("setbanner", role="owner")
async def setbanner(event, args):
    """Сменить баннер: ответь на фото или .setbanner <ссылка на картинку>"""
    reply = await event.get_reply_message()
    if reply is not None and reply.media:
        if await banner.save_from_message(reply):
            await storage.push_banner()
            return await respond(event, "✅ Баннер обновлён.")

    url = args.strip().split()[0] if args.strip() else ""
    if url.startswith(("http://", "https://")):
        try:
            banner.save_from_url(url)
        except Exception as exc:
            return await respond(event, f"❌ Не удалось скачать:\n<code>{html.escape(str(exc))}</code>")
        await storage.push_banner()
        return await respond(event, "✅ Баннер обновлён.")

    await respond(event, "Ответь на фото или дай ссылку на картинку.")


@command("banner", aliases=("баннер",), role="owner")
async def banner_toggle(event, args):
    """Включить или выключить баннер: .banner on | off"""
    arg = args.strip().lower()
    if arg in {"on", "вкл", "1", "true", "да"}:
        banner.set_enabled(True)
        return await respond(event, "✅ Баннер включён.")
    if arg in {"off", "выкл", "0", "false", "нет"}:
        banner.set_enabled(False)
        return await respond(event, "✅ Баннер выключен.")
    state = "включён" if banner.is_enabled() else "выключен"
    await respond(event, f"Баннер {state}. Используй <code>.banner on</code> или <code>.banner off</code>")


@command("delbanner", role="owner")
async def delbanner(event, args):
    """Удалить баннер"""
    await respond(event, "🗑 Баннер удалён." if banner.clear() else "Баннера нет.")


@command("setbot", role="owner")
async def setbot(event, args):
    """Задать токен бота-помощника для кнопок: .setbot <токен>"""
    token = args.strip()
    if not token:
        return await respond(event, "Пришли токен от @BotFather.")
    db.set("bot_token", token)
    await respond(event, "✅ Токен сохранён. Перезапусти бота: <code>.restart</code>")


@command("setprefix", role="owner")
async def setprefix(event, args):
    """Сменить префикс команд: .setprefix !"""
    value = args.strip()
    if not value or len(value) > 3 or " " in value:
        return await respond(event, "Префикс — от 1 до 3 символов без пробелов.")
    db.set("prefix", value)
    await respond(event, f"✅ Префикс: <code>{html.escape(value)}</code>")


@command("setvar", role="owner")
async def setvar(event, args):
    """Задать переменную: .setvar ключ значение"""
    key, _, value = args.partition(" ")
    key = key.strip()
    if not key:
        return await respond(event, "Формат: <code>.setvar ключ значение</code>")
    if key in PROTECTED:
        return await respond(event, "Это служебный ключ.")
    variables = db.get("vars", {})
    variables[key] = value.strip()
    db.set("vars", variables)
    await respond(event, f"✅ <code>{html.escape(key)}</code> = <code>{html.escape(value.strip())}</code>")


@command("getvar", role="owner")
async def getvar(event, args):
    """Показать переменную: .getvar ключ"""
    key = args.strip()
    variables = db.get("vars", {})
    if key not in variables:
        return await respond(event, "Переменная не найдена.")
    await respond(event, f"<code>{html.escape(key)}</code> = <code>{html.escape(str(variables[key]))}</code>")


@command("delvar", role="owner")
async def delvar(event, args):
    """Удалить переменную: .delvar ключ"""
    key = args.strip()
    variables = db.get("vars", {})
    if key not in variables:
        return await respond(event, "Переменная не найдена.")
    variables.pop(key)
    db.set("vars", variables)
    await respond(event, "🗑 Переменная удалена.")


@command("vars", role="owner")
async def vars_cmd(event, args):
    """Список переменных"""
    variables = db.get("vars", {})
    if not variables:
        return await respond(event, "Переменных нет.")
    lines = [f"<code>{html.escape(k)}</code> = <code>{html.escape(str(v))}</code>" for k, v in variables.items()]
    await respond(event, "\n".join(lines))

"""Админ-команды для групп и каналов."""

from __future__ import annotations

import asyncio

from userbot import command, get_target, mention, respond


async def _resolve(event, args):
    """Вернуть (chat, target, rest, error)."""
    chat = await event.get_chat()
    uid, entity, rest = await get_target(event, args)
    if not uid:
        return None, None, "", "Укажи пользователя: реплай, ID или @username."
    return chat, entity if entity is not None else uid, rest, None


@command("ban", role="sudo")
async def ban(event, args):
    """Забанить: .ban <user>"""
    chat, target, _, err = await _resolve(event, args)
    if err:
        return await respond(event, err)
    await event.client.edit_permissions(chat, target, view_messages=False)
    await respond(event, f"🚫 {mention(target)} забанен.")


@command("unban", role="sudo")
async def unban(event, args):
    """Разбанить: .unban <user>"""
    chat, target, _, err = await _resolve(event, args)
    if err:
        return await respond(event, err)
    await event.client.edit_permissions(chat, target, view_messages=True)
    await respond(event, f"✅ {mention(target)} разбанен.")


@command("kick", role="sudo")
async def kick(event, args):
    """Выгнать из чата: .kick <user>"""
    chat, target, _, err = await _resolve(event, args)
    if err:
        return await respond(event, err)
    await event.client.edit_permissions(chat, target, view_messages=False)
    await event.client.edit_permissions(chat, target, view_messages=True)
    await respond(event, f"👢 {mention(target)} выгнан.")


@command("mute", role="sudo")
async def mute(event, args):
    """Замутить: .mute <user>"""
    chat, target, _, err = await _resolve(event, args)
    if err:
        return await respond(event, err)
    await event.client.edit_permissions(chat, target, send_messages=False)
    await respond(event, f"🔇 {mention(target)} замучен.")


@command("unmute", role="sudo")
async def unmute(event, args):
    """Размутить: .unmute <user>"""
    chat, target, _, err = await _resolve(event, args)
    if err:
        return await respond(event, err)
    await event.client.edit_permissions(chat, target, send_messages=True)
    await respond(event, f"🔊 {mention(target)} размучен.")


@command("promote", role="sudo")
async def promote(event, args):
    """Выдать админку: .promote <user> [титул]"""
    chat, target, rest, err = await _resolve(event, args)
    if err:
        return await respond(event, err)
    title = rest.strip() or "admin"
    await event.client.edit_admin(
        chat,
        target,
        is_admin=True,
        title=title,
        change_info=True,
        delete_messages=True,
        ban_users=True,
        invite_users=True,
        pin_messages=True,
        manage_call=True,
    )
    await respond(event, f"⭐ {mention(target)} — админ ({title}).")


@command("demote", role="sudo")
async def demote(event, args):
    """Снять админку: .demote <user>"""
    chat, target, _, err = await _resolve(event, args)
    if err:
        return await respond(event, err)
    await event.client.edit_admin(chat, target, is_admin=False)
    await respond(event, f"➖ {mention(target)} больше не админ.")


@command("del", role="sudo")
async def del_cmd(event, args):
    """Удалить сообщение в реплае"""
    reply = await event.get_reply_message()
    if reply is None:
        return await respond(event, "Ответь на сообщение.")
    ids = [reply.id]
    if event.out:
        ids.append(event.id)
    await event.client.delete_messages(event.chat_id, ids, revoke=True)


@command("purge", role="sudo")
async def purge(event, args):
    """Удалить сообщения от реплая до текущего"""
    reply = await event.get_reply_message()
    if reply is None:
        return await respond(event, "Ответь на сообщение, с которого начать.")

    ids = [
        message.id
        async for message in event.client.iter_messages(
            event.chat_id, min_id=reply.id - 1, max_id=event.id + 1
        )
    ]
    if not ids:
        return await respond(event, "Нечего удалять.")

    for start in range(0, len(ids), 100):
        chunk = ids[start : start + 100]
        await event.client.delete_messages(event.chat_id, chunk, revoke=True)

    note = await event.client.send_message(
        event.chat_id, f"🗑 Удалено сообщений: {len(ids)}"
    )
    await asyncio.sleep(3)
    await event.client.delete_messages(event.chat_id, [note.id], revoke=True)

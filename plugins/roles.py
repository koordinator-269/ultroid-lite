"""Роли: owner (владелец), sudo, user."""

from __future__ import annotations

from userbot import command, db, get_target, mention, owner_id, respond

ASSIGNABLE = ("sudo", "user")


async def _apply(event, args, role: str | None = None) -> None:
    uid, entity, rest = await get_target(event, args)
    if not uid:
        return await respond(event, "Укажи пользователя: реплай, ID или @username.")

    if role is None:
        tokens = rest.split()
        role = tokens[0].lower() if tokens else "sudo"
    if role not in ASSIGNABLE:
        return await respond(event, "Роль может быть <code>sudo</code> или <code>user</code>.")

    roles = db.get("roles", {})
    roles[str(uid)] = role
    db.set("roles", roles)
    who = mention(entity) if entity is not None else f"<code>{uid}</code>"
    await respond(event, f"✅ {who} → <b>{role}</b>")


@command("addrole", role="owner")
async def addrole(event, args):
    """Выдать роль: .addrole <user> [sudo|user]"""
    await _apply(event, args)


@command("addsudo", role="owner")
async def addsudo(event, args):
    """Выдать sudo: .addsudo <user>"""
    await _apply(event, args, "sudo")


@command("delrole", aliases=("delsudo",), role="owner")
async def delrole(event, args):
    """Снять роль: .delrole <user>"""
    uid, entity, _ = await get_target(event, args)
    if not uid:
        return await respond(event, "Укажи пользователя: реплай, ID или @username.")
    roles = db.get("roles", {})
    if roles.pop(str(uid), None) is None:
        return await respond(event, "У пользователя нет роли.")
    db.set("roles", roles)
    who = mention(entity) if entity is not None else f"<code>{uid}</code>"
    await respond(event, f"🗑 Роль снята: {who}")


@command("roles", aliases=("listsudo", "sudolist"), role="sudo")
async def roles_list(event, args):
    """Список ролей"""
    roles = db.get("roles", {})
    lines = [f"👑 Владелец: <code>{owner_id()}</code>"]
    for uid, role in roles.items():
        try:
            entity = await event.client.get_entity(int(uid))
            who = mention(entity)
        except Exception:
            who = f"<code>{uid}</code>"
        lines.append(f"• {who} — <b>{role}</b>")
    await respond(event, "\n".join(lines))

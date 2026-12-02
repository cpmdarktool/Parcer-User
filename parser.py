import asyncio
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.functions.payments import GetSavedStarGiftsRequest
from telethon.tl.functions.users import GetFullUserRequest
from telethon.errors import FloodWaitError

import config
import db


async def get_user_level(client, user):
    try:
        full = await client(GetFullUserRequest(user.id))
        rating = getattr(full.full_user, "stars_rating", None)
        return getattr(rating, "level", 0) if rating else 0
    except FloodWaitError as e:
        await asyncio.sleep(e.seconds)
        return await get_user_level(client, user)
    except Exception:
        return None


async def check_nft(client, user):
    try:
        res = await client(GetSavedStarGiftsRequest(
            peer=user, limit=20,
            exclude_unique=False, exclude_unsaved=True,
        ))
        for gift in res.gifts:
            g = getattr(gift, "gift", None)
            if g and hasattr(g, "slug") and g.slug:
                return g.slug
    except FloodWaitError as e:
        await asyncio.sleep(e.seconds)
        return await check_nft(client, user)
    except Exception:
        return None
    return None


async def scan_chat(tg_user_id, phone, session_string, chat_link):
    client = TelegramClient(StringSession(session_string), config.API_ID, config.API_HASH)
    await client.connect()
    try:
        chat = await client.get_entity(chat_link)
    except Exception as e:
        await client.disconnect()
        return f"❌ Чат не найден: {e}"

    chat_name = getattr(chat, "title", str(chat.id))
    checked = saved = 0

    async for member in client.iter_participants(chat, aggressive=True):
        if getattr(member, "bot", False) or getattr(member, "deleted", False):
            continue
        checked += 1

        level = None
        if config.USE_LEVEL_FILTER:
            level = await get_user_level(client, member)
            if level is None or not (config.MIN_LEVEL <= level <= config.MAX_LEVEL):
                await asyncio.sleep(config.DELAY_BETWEEN_USERS)
                continue
            await asyncio.sleep(0.5)

        slug = await check_nft(client, member)
        if slug:
            db.save_owner(
                tg_user_id, phone, member.id,
                getattr(member, "username", None),
                getattr(member, "first_name", ""),
                chat_name, slug, level
            )
            saved += 1

        await asyncio.sleep(config.DELAY_BETWEEN_USERS)

    await client.disconnect()
    return f"📊 {chat_name}: проверено {checked}, найдено {saved}"


async def send_code(phone):
    client = TelegramClient(StringSession(), config.API_ID, config.API_HASH)
    await client.connect()
    sent = await client.send_code_request(phone)
    return client, sent.phone_code_hash


async def sign_in(client, phone, code, code_hash):
    from telethon.errors import SessionPasswordNeededError
    try:
        await client.sign_in(phone=phone, code=code, phone_code_hash=code_hash)
    except SessionPasswordNeededError:
        return "NEED_2FA"
    return None


async def sign_in_2fa(client, password):
    await client.sign_in(password=password)

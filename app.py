import asyncio
import os
import sqlite3
from threading import Thread

import aiohttp
from flask import Flask

from telethon import TelegramClient, events
from telethon.sessions import StringSession
from telethon.tl.functions.payments import GetSavedStarGiftsRequest
from telethon.tl.functions.users import GetFullUserRequest
from telethon.errors import FloodWaitError

import config

# ---------- Flask для health-check ----------
app = Flask(__name__)

@app.route("/")
@app.route("/health")
def health():
    return "OK", 200


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


# ---------- Self-ping, чтобы Render не усыплял ----------
async def keep_alive():
    if not config.RENDER_URL:
        print("⚠️ RENDER_URL не задан — self-ping отключён")
        return
    await asyncio.sleep(30)  # даём сервису подняться
    print(f"🔁 Self-ping запущен: {config.RENDER_URL}/health")
    while True:
        try:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=10)
            ) as session:
                async with session.get(f"{config.RENDER_URL}/health") as r:
                    _ = r.status
        except Exception as e:
            print(f"⚠️ self-ping: {e}")
        await asyncio.sleep(300)  # каждые 5 минут


# ---------- База ----------
conn = sqlite3.connect("nft_owners.db", check_same_thread=False)
cur = conn.cursor()
cur.execute("""
CREATE TABLE IF NOT EXISTS owners (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    first_name TEXT,
    chat_name TEXT,
    gift_slug TEXT,
    tg_level INTEGER,
    collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, chat_name)
)
""")
conn.commit()


# ---------- Клиент ----------
client = TelegramClient(StringSession(config.SESSION_STRING), config.API_ID, config.API_HASH)


async def get_user_level(user):
    """Достаёт level из stars_rating через GetFullUserRequest."""
    try:
        full = await client(GetFullUserRequest(user.id))
        rating = getattr(full.full_user, "stars_rating", None)
        return getattr(rating, "level", 0) if rating else 0
    except FloodWaitError as e:
        print(f"⏳ FloodWait {e.seconds}s (level)")
        await asyncio.sleep(e.seconds)
        return await get_user_level(user)
    except Exception:
        return None


async def check_nft_gifts(user):
    """Возвращает slug первого unique-подарка или None."""
    try:
        res = await client(GetSavedStarGiftsRequest(
            peer=user, limit=20,
            exclude_unique=False, exclude_unsaved=True,
        ))
        for gift in res.gifts:
            g = getattr(gift, "gift", None)
            if g and hasattr(g, "slug") and g.slug:
                return g.slug
        return None
    except FloodWaitError as e:
        print(f"⏳ FloodWait {e.seconds}s (gifts)")
        await asyncio.sleep(e.seconds)
        return await check_nft_gifts(user)
    except Exception:
        return None


async def scan_chat(chat_link):
    try:
        chat = await client.get_entity(chat_link)
    except Exception as e:
        print(f"❌ Чат не найден: {e}")
        return

    chat_name = getattr(chat, "title", str(chat.id))
    print(f"🔍 Сканирую: {chat_name}")

    checked = saved = 0

    async for member in client.iter_participants(chat, aggressive=True):
        if getattr(member, "bot", False) or getattr(member, "deleted", False):
            continue

        checked += 1

        level = None
        if config.USE_LEVEL_FILTER:
            level = await get_user_level(member)
            if level is None or not (config.MIN_LEVEL <= level <= config.MAX_LEVEL):
                await asyncio.sleep(config.DELAY_BETWEEN_USERS)
                continue
            await asyncio.sleep(0.5)

        slug = await check_nft_gifts(member)
        if slug:
            cur.execute(
                "INSERT OR IGNORE INTO owners "
                "(user_id, username, first_name, chat_name, gift_slug, tg_level) "
                "VALUES (?,?,?,?,?,?)",
                (member.id, getattr(member, "username", None),
                 getattr(member, "first_name", ""), chat_name, slug, level)
            )
            conn.commit()
            saved += 1
            print(f"  ✅ {member.username or member.id} | NFT: {slug}")

        await asyncio.sleep(config.DELAY_BETWEEN_USERS)

        if checked % 50 == 0:
            print(f"  ... {checked} проверено, {saved} сохранено")

    print(f"📊 Готово: {chat_name} | проверено {checked} | сохранено {saved}")


@client.on(events.NewMessage(pattern=r"^/scan (\S+)$"))
async def cmd_scan(event):
    await event.reply("🔄 Сканирую...")
    await scan_chat(event.pattern_match.group(1))
    await event.reply("✅ Готово.")


@client.on(events.NewMessage(pattern=r"^/setlevel (\d+) (\d+)$"))
async def cmd_setlevel(event):
    config.MIN_LEVEL = int(event.pattern_match.group(1))
    config.MAX_LEVEL = int(event.pattern_match.group(2))
    config.USE_LEVEL_FILTER = True
    await event.reply(f"✅ Уровень: {config.MIN_LEVEL}–{config.MAX_LEVEL}")


@client.on(events.NewMessage(pattern=r"^/export$"))
async def cmd_export(event):
    try:
        with open("nft_owners.db", "rb") as f:
            await event.reply(file=f, message="📦 База")
    except Exception as e:
        await event.reply(f"❌ {e}")


# ---------- Запуск ----------
async def run_bot():
    await client.start()
    asyncio.create_task(keep_alive())   # ← self-ping
    print("🤖 Бот запущен. /scan @chat | /setlevel 0 3 | /export")
    await client.run_until_disconnected()


if __name__ == "__main__":
    Thread(target=run_flask, daemon=True).start()
    asyncio.run(run_bot())


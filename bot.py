import asyncio
import os
from threading import Thread

import aiohttp
from flask import Flask
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    BufferedInputFile
)

import config
import db
import parser

# ================= Flask + self-ping =================
app = Flask(__name__)

@app.route("/")
@app.route("/health")
def health():
    return "OK", 200

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


async def keep_alive():
    if not config.RENDER_URL:
        return
    await asyncio.sleep(30)
    while True:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.get(f"{config.RENDER_URL}/health"):
                    pass
        except Exception:
            pass
        await asyncio.sleep(300)

# ================= Bot =================
bot = Bot(token=config.BOT_TOKEN)
dp = Dispatcher()

# Временные состояния (в памяти — для продакшена лучше Redis)
pending = {}  # tg_user_id -> {"client": TelegramClient, "phone":..., "code_hash":...}

class Login(StatesGroup):
    phone = State()
    code = State()
    password = State()

class ScanState(StatesGroup):
    waiting_chat = State()


def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить аккаунт", callback_data="add_acc")],
        [InlineKeyboardButton(text="👤 Мои аккаунты", callback_data="list_acc")],
        [InlineKeyboardButton(text="🔍 Сканировать чат", callback_data="scan_chat")],
        [InlineKeyboardButton(text="📥 Экспорт базы", callback_data="export")],
    ])


@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "🤖 <b>NFT Gift Parser</b>\n\n"
        "1. Добавь аккаунт (номер + код из Telegram)\n"
        "2. Сканируй чаты\n"
        "3. Выгружай базу\n\n"
        "Выбери действие:",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "add_acc")
async def cb_add(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "Введи номер телефона в формате <code>+79991234567</code>:"
    )
    await state.set_state(Login.phone)
    await callback.answer()


@dp.message(Login.phone)
async def login_phone(message: types.Message, state: FSMContext):
    phone = message.text.strip()
    if not phone.startswith("+") or not phone[1:].isdigit():
        await message.answer("❌ Неверный формат. Пример: <code>+79991234567</code>")
        return
    try:
        client, code_hash = await parser.send_code(phone)
    except Exception as e:
        await message.answer(f"❌ Ошибка отправки кода: {e}")
        await state.clear()
        return

    pending[message.from_user.id] = {
        "client": client, "phone": phone, "code_hash": code_hash
    }
    await state.set_state(Login.code)
    await message.answer(
        f"📱 Код отправлен в Telegram на номер <code>{phone}</code>.\n"
        f"Введи код сюда:"
    )


@dp.message(Login.code)
async def login_code(message: types.Message, state: FSMContext):
    uid = message.from_user.id
    data = pending.get(uid)
    if not data:
        await message.answer("❌ Сессия истекла. Начни заново /start")
        await state.clear()
        return

    result = await parser.sign_in(
        data["client"], data["phone"], message.text.strip(), data["code_hash"]
    )
    if result == "NEED_2FA":
        await state.set_state(Login.password)
        await message.answer("🔐 Включена двухэтапная аутентификация. Введи пароль:")
        return

    session_str = data["client"].session.save()
    me = await data["client"].get_me()
    username = getattr(me, "username", None)
    db.add_account(uid, data["phone"], session_str, username)
    pending.pop(uid, None)
    await state.clear()
    await message.answer(
        f"✅ Аккаунт <code>{data['phone']}</code> добавлен (@{username or '—'})",
        reply_markup=main_menu()
    )


@dp.message(Login.password)
async def login_password(message: types.Message, state: FSMContext):
    uid = message.from_user.id
    data = pending.get(uid)
    if not data:
        await message.answer("❌ Сессия истекла.")
        await state.clear()
        return
    try:
        await parser.sign_in_2fa(data["client"], message.text.strip())
    except Exception as e:
        await message.answer(f"❌ Неверный пароль: {e}")
        return

    session_str = data["client"].session.save()
    me = await data["client"].get_me()
    username = getattr(me, "username", None)
    db.add_account(uid, data["phone"], session_str, username)
    pending.pop(uid, None)
    await state.clear()
    await message.answer(
        f"✅ Аккаунт <code>{data['phone']}</code> добавлен (@{username or '—'})",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "list_acc")
async def cb_list(callback: types.CallbackQuery):
    accs = db.get_accounts(callback.from_user.id)
    if not accs:
        text = "Нет аккаунтов."
    else:
        text = "<b>Мои аккаунты:</b>\n" + "\n".join(f"• <code>{p}</code> — @{u or '—'}" for p, u in accs)
    await callback.message.edit_text(text, reply_markup=main_menu())
    await callback.answer()


@dp.callback_query(F.data == "scan_chat")
async def cb_scan(callback: types.CallbackQuery, state: FSMContext):
    accs = db.get_accounts(callback.from_user.id)
    if not accs:
        await callback.answer("Сначала добавь аккаунт!", show_alert=True)
        return
    await callback.message.edit_text("Отправь ссылку на чат (@username или https://t.me/...):")
    await state.set_state(ScanState.waiting_chat)
    await callback.answer()


@dp.message(ScanState.waiting_chat)
async def scan_start(message: types.Message, state: FSMContext):
    uid = message.from_user.id
    link = message.text.strip()
    accs = db.get_accounts(uid)
    if not accs:
        await message.answer("Нет аккаунтов.")
        await state.clear()
        return
    phone = accs[0][0]
    session = db.get_session(uid, phone)
    if not session:
        await message.answer("Сессия не найдена.")
        await state.clear()
        return

    await state.clear()
    msg = await message.answer(f"🔄 Сканирую <code>{link}</code> через <code>{phone}</code>...")
    try:
        result = await parser.scan_chat(uid, phone, session, link)
    except Exception as e:
        result = f"❌ Ошибка: {e}"
    await msg.edit_text(result, reply_markup=main_menu())


@dp.callback_query(F.data == "export")
async def cb_export(callback: types.CallbackQuery):
    rows = db.export_rows(callback.from_user.id)
    if not rows:
        await callback.answer("База пуста.", show_alert=True)
        return
    csv = "account_phone,user_id,username,first_name,chat_name,gift_slug,tg_level,collected_at\n"
    for r in rows:
        csv += ",".join('"' + str(x).replace('"', '""') + '"' for x in r) + "\n"
    await callback.message.answer_document(
        BufferedInputFile(csv.encode(), filename="owners.csv"),
        caption=f"📦 {len(rows)} записей"
    )
    await callback.answer()


# ================= Запуск =================
async def run_bot():
    asyncio.create_task(keep_alive())
    print("🤖 Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    Thread(target=run_flask, daemon=True).start()
    asyncio.run(run_bot())

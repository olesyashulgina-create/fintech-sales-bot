import html
import os
import sqlite3
from pathlib import Path

from aiogram import Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, FSInputFile, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from texts import COURSE_BODY, COURSE_LEAD, M1_ABOUT, M1_DESCRIPTION, M2_ABOUT, M2_DESCRIPTION

DB_PATH = os.getenv("DB_PATH", "purchases.sqlite3")
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "").strip().lstrip("@")
TERMS_URL = os.getenv("TERMS_URL", "").strip()
STARS = int(os.getenv("MODULE_STARS", "550"))

MODULES = {
    "module1": {
        "title": "Модуль 1 · Основы FinTech",
        "short": "Модуль 1 · Основы FinTech",
        "description": M1_DESCRIPTION,
        "about": M1_ABOUT,
        "file": Path("module1.pdf"),
        "stars": int(os.getenv("MODULE_1_STARS", str(STARS))),
    },
    "module2": {
        "title": "Модуль 2 · Движение денег",
        "short": "Модуль 2 · Движение денег",
        "description": M2_DESCRIPTION,
        "about": M2_ABOUT,
        "file": Path("module2.pdf"),
        "stars": int(os.getenv("MODULE_2_STARS", str(STARS))),
    },
}

IMAGES = {
    "welcome": Path("welcome.jpg"),
    "payment": Path("payment.jpg"),
    "success": Path("success.jpg"),
    "error": Path("error.jpg"),
    "support": Path("support.jpg"),
    "profile": Path("profile.jpg"),
}

dp = Dispatcher()


def tg_html(text: str) -> str:
    amp = chr(38)
    return text.replace(amp + "amp;", amp).replace(amp, amp + "amp;")


def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""
        CREATE TABLE IF NOT EXISTS purchases (
            telegram_user_id INTEGER NOT NULL,
            module_id TEXT NOT NULL,
            charge_id TEXT NOT NULL UNIQUE,
            paid_stars INTEGER NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (telegram_user_id, module_id)
        )
    """)
    return con


def main_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="Программа курса", callback_data="modules")
    kb.button(text="Купить модуль", callback_data="catalog")
    kb.button(text="Мои покупки", callback_data="my_purchases")
    kb.button(text="Поддержка", callback_data="support")
    kb.adjust(1)
    return kb.as_markup()


def catalog_keyboard():
    kb = InlineKeyboardBuilder()
    for mid, item in MODULES.items():
        price = f'{item["stars"]} ⭐' if item["stars"] > 0 else "скоро"
        kb.button(text=f'{item["short"]} · {price}', callback_data=f"buy:{mid}")
    kb.button(text="В меню", callback_data="home")
    kb.adjust(1)
    return kb.as_markup()


def pay_keyboard(mid: str, item: dict):
    kb = InlineKeyboardBuilder()
    if item["stars"] > 0:
        kb.button(text=f'Оплатить {item["stars"]} ⭐', callback_data=f"pay:{mid}")
    kb.button(text="В меню", callback_data="home")
    kb.adjust(1)
    return kb.as_markup()


async def send_photo_or_text(message: Message, image_key: str, text: str, reply_markup=None):
    text = tg_html(text)
    img = IMAGES.get(image_key)
    if img and img.exists() and len(text) <= 1000:
        await message.answer_photo(
            FSInputFile(img),
            caption=text,
            reply_markup=reply_markup,
            parse_mode="HTML",
        )
        return
    await message.answer(text, reply_markup=reply_markup, parse_mode="HTML")


async def send_program(message: Message):
    await send_photo_or_text(message, "welcome", COURSE_LEAD)
    await message.answer(tg_html(COURSE_BODY), parse_mode="HTML", reply_markup=catalog_keyboard())


async def send_module_about(message: Message, mid: str):
    item = MODULES[mid]
    text = item["about"]
    markup = pay_keyboard(mid, item)
    if len(text) <= 1000:
        await send_photo_or_text(message, "payment", text, reply_markup=markup)
        return
    cut = text.rfind("\n\n", 0, 1000)
    if cut < 1:
        cut = 1000
    await send_photo_or_text(message, "payment", text[:cut])
    await message.answer(tg_html(text[cut:].lstrip()), parse_mode="HTML", reply_markup=markup)


@dp.message(CommandStart())
async def start(message: Message):
    await send_photo_or_text(
        message,
        "welcome",
        "<b>Привет!</b>\nРад тебя видеть в Fintech School.\n\n"
        "Это Fintech Core: как устроена платёжная индустрия и как применять это в работе "
        "с клиентами. Программа — в меню. Тетради покупаются отдельно.",
        reply_markup=main_menu(),
    )


@dp.message(Command("course"))
@dp.message(Command("modules"))
async def course(message: Message):
    await send_program(message)


@dp.message(Command("buy"))
async def buy(message: Message):
    await send_photo_or_text(
        message,
        "payment",
        "<b>Выбор курса</b>\nВыбери курс, который тебя интересует.",
        reply_markup=catalog_keyboard(),
    )


@dp.message(Command("my_purchases"))
async def my_purchases(message: Message):
    await show_purchases(message, message.from_user.id)


@dp.message(Command("help"))
@dp.message(Command("paysupport"))
async def help_cmd(message: Message):
    if SUPPORT_USERNAME:
        text = f"<b>Поддержка</b>\nНапиши нам, если нужна помощь: @{html.escape(SUPPORT_USERNAME)}"
    else:
        text = "<b>Поддержка</b>\nНапиши нам, если нужна помощь — просто отправь сообщение в этот чат."
    await send_photo_or_text(message, "support", text, reply_markup=main_menu())


@dp.message(Command("terms"))
async def terms(message: Message):
    extra = f"\nПодробности: {TERMS_URL}" if TERMS_URL else ""
    await message.answer(
        tg_html(
            "<b>Условия</b>\n"
            "Цифровые тетради Fintech Core продаются по отдельности.\n"
            "Оплата в боте — Telegram Stars. PDF приходит сразу после подтверждения платежа "
            "и доступен повторно в «Мои покупки».\n"
            "Если файл не открылся — напиши в поддержку, отправим ещё раз. "
            "Возврат Stars возможен, если материал не был доставлен."
            + extra
        ),
        parse_mode="HTML",
        reply_markup=main_menu(),
    )


async def show_purchases(message: Message, user_id: int):
    with db() as con:
        rows = con.execute(
            "SELECT module_id FROM purchases WHERE telegram_user_id=? ORDER BY created_at",
            (user_id,),
        ).fetchall()
    if not rows:
        await send_photo_or_text(
            message,
            "profile",
            "<b>Профиль</b>\nПока нет покупок. Выбери курс в каталоге.",
            reply_markup=catalog_keyboard(),
        )
        return
    kb = InlineKeyboardBuilder()
    for (mid,) in rows:
        if mid in MODULES:
            kb.button(text=f'Получить {MODULES[mid]["short"]}', callback_data=f"download:{mid}")
    kb.button(text="В меню", callback_data="home")
    kb.adjust(1)
    await send_photo_or_text(
        message,
        "profile",
        "<b>Профиль</b>\nТвои покупки. Нажми, чтобы получить PDF ещё раз.",
        reply_markup=kb.as_markup(),
    )


@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    if call.message:
        await send_photo_or_text(
            call.message,
            "welcome",
            "<b>Привет!</b>\nРад тебя видеть в Fintech School.",
            reply_markup=main_menu(),
        )
    await call.answer()


@dp.callback_query(F.data == "modules")
async def program(call: CallbackQuery):
    if call.message:
        await send_program(call.message)
    await call.answer()


@dp.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    if call.message:
        await send_photo_or_text(
            call.message,
            "payment",
            "<b>Выбор курса</b>\nВыбери курс, который тебя интересует.",
            reply_markup=catalog_keyboard(),
        )
    await call.answer()


@dp.callback_query(F.data == "my_purchases")
async def my_purchases_cb(call: CallbackQuery):
    if call.message and call.from_user:
        await show_purchases(call.message, call.from_user.id)
    await call.answer()


@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    if not call.message:
        await call.answer()
        return
    if SUPPORT_USERNAME:
        text = f"<b>Поддержка</b>\nНапиши нам, если нужна помощь: @{html.escape(SUPPORT_USERNAME)}"
    else:
        text = "<b>Поддержка</b>\nНапиши нам, если нужна помощь — просто отправь сообщение в этот чат."
    await send_photo_or_text(call.message, "support", text, reply_markup=main_menu())
    await call.answer()

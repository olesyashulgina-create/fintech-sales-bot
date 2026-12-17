import asyncio
import logging
import os
import sqlite3
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery, LabeledPrice, PreCheckoutQuery,
    InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("fintech-sales-blueprint")

TOKEN = os.getenv("BOT_TOKEN", "").strip()
DB_PATH = os.getenv("DB_PATH", "purchases.sqlite3")
SUPPORT_USERNAME = os.getenv("SUPPORT_USERNAME", "").strip().lstrip("@")
TERMS_URL = os.getenv("TERMS_URL", "").strip()
MODULES = {
    "module1": {
        "title": "Module 1 — FinTech Sales Landscape",
        "description": (
            "Основы FinTech-индустрии, платёжных продуктов и бизнес-моделей. "
            "Типы клиентов, участники принятия решений, discovery, коммерческая ценность, "
            "практический кейс, тест и ключи."
        ),
        "file": Path("module1.pdf"),
        "stars": int(os.getenv("MODULE_1_STARS", "0")),
    },
    "module2": {
        "title": "Module 2 — Payment Infrastructure & Money Flow",
        "description": (
            "Как движутся деньги: Card Payment Lifecycle, Payment Rails, Cross-border Payments, "
            "FX, Liquidity, Reconciliation. Диаграммы, упражнения, кейс, тест и ответы."
        ),
        "file": Path("module2.pdf"),
        "stars": int(os.getenv("MODULE_2_STARS", "0")),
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
    kb.button(text="📚 Программа курса", callback_data="modules")
    kb.button(text="🛒 Купить модуль", callback_data="catalog")
    kb.button(text="🎓 Мои покупки", callback_data="my_purchases")
    kb.button(text="💬 Поддержка", callback_data="support")
    kb.adjust(1)
    return kb.as_markup()

def catalog_keyboard():
    kb = InlineKeyboardBuilder()
    for mid, item in MODULES.items():
        price = f'{item["stars"]} ⭐' if item["stars"] > 0 else "цена настраивается"
        kb.button(text=f'{item["title"]} · {price}', callback_data=f"buy:{mid}")
    kb.button(text="↩️ В меню", callback_data="home")
    kb.adjust(1)
    return kb.as_markup()

async def send_photo_or_text(message: Message, image_key: str, text: str, reply_markup=None, parse_mode="HTML"):
    img = IMAGES.get(image_key)
    if img and img.exists():
        await message.answer_photo(
            FSInputFile(img),
            caption=text,
            reply_markup=reply_markup,
            parse_mode=parse_mode
        )
    else:
        await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode)

async def show_module(message: Message, mid: str):
    item = MODULES[mid]
    price = f'{item["stars"]} ⭐ Telegram Stars' if item["stars"] > 0 else "990 ₽ ориентир; сумма в Stars ещё настраивается"
    await message.answer(
        f'<b>{item["title"]}</b>\n\n{item["description"]}\n\n'
        f'<b>Стоимость:</b> {price}\n\n'
        'После подтверждения оплаты бот автоматически пришлёт PDF.',
        reply_markup=catalog_keyboard(),
        parse_mode="HTML"
    )

async def issue_invoice(chat_id: int, mid: str, bot: Bot):
    item = MODULES[mid]
    if item["stars"] <= 0:
        await bot.send_message(
            chat_id,
            "Покупка пока не активирована: нужно задать количество Telegram Stars "
            "для этого модуля в настройках хостинга. Это отдельная сумма в ⭐, "
            "она не равна автоматически 990 ₽."
        )
        return
    await bot.send_invoice(
        chat_id=chat_id,
        title=item["title"],
        description="Цифровая рабочая тетрадь FinTech Sales Blueprint (PDF).",
        payload=f"fintech_blueprint:{mid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=item["title"], amount=item["stars"])],
        start_parameter=f"buy_{mid}",
    )

async def deliver_module(chat_id: int, mid: str, bot: Bot):
    path = MODULES[mid]["file"]
    if not path.exists():
        await bot.send_message(chat_id, f"Файл {path.name} пока не найден. Напишите в поддержку.")
        log.error("Missing module file: %s", path)
        return
    await bot.send_document(
        chat_id,
        FSInputFile(path),
        caption=f'🎓 {MODULES[mid]["title"]}\nСпасибо за покупку! Сохраните файл.'
    )

@dp.message(CommandStart())
async def start(message: Message):
    await send_photo_or_text(
        message,
        "welcome",
        "Привет! Это <b>FinTech Sales Blueprint</b> — практический курс "
        "по международным B2B-продажам в FinTech и Payments.\n\n"
        "Выбери, что хочешь сделать:",
        reply_markup=main_menu()
    )

@dp.message(Command("course"))
async def course(message: Message):
    await message.answer(
        "<b>FinTech Sales Blueprint</b>\n"
        "Практические рабочие тетради для BDM, Sales Managers и специалистов PSP / Payments.\n\n"
        "Модуль 1: FinTech Sales Landscape.\n"
        "Модуль 2: Payment Infrastructure & Money Flow.\n\n"
        "Каждый модуль приобретается отдельно.",
        reply_markup=main_menu(),
        parse_mode="HTML"
    )

@dp.message(Command("modules"))
async def modules(message: Message):
    await message.answer("Выбери модуль:", reply_markup=catalog_keyboard())

@dp.message(Command("buy"))
async def buy(message: Message):
    await send_photo_or_text(
        message,
        "payment",
        "Выбери модуль для покупки:",
        reply_markup=catalog_keyboard()
    )

@dp.message(Command("my_purchases"))
async def my_purchases(message: Message):
    with db() as con:
        rows = con.execute(
            "SELECT module_id FROM purchases WHERE telegram_user_id=? ORDER BY created_at",
            (message.from_user.id,)
        ).fetchall()
    if not rows:
        await message.answer("Пока нет покупок. Выбери модуль в каталоге.", reply_markup=catalog_keyboard())
        return
    kb = InlineKeyboardBuilder()
    for (mid,) in rows:
        kb.button(text=f'📄 Получить {MODULES[mid]["title"]}', callback_data=f"download:{mid}")
    kb.adjust(1)
    await message.answer("Твои покупки. Нажми, чтобы получить PDF повторно:", reply_markup=kb.as_markup())

@dp.message(Command("help"))
async def help_cmd(message: Message):
    await send_photo_or_text(
        message,
        "support",
        "По вопросам курса и доступа к материалам напиши в поддержку через кнопку ниже.",
        reply_markup=main_menu()
    )

@dp.message(Command("terms"))
async def terms(message: Message):
    if TERMS_URL:
        await message.answer(f"Условия покупки и возврата: {TERMS_URL}")
    else:
        await message.answer("Условия покупки и возврата будут опубликованы здесь до запуска продаж.")

@dp.message(Command("paysupport"))
async def paysupport(message: Message):
    if SUPPORT_USERNAME:
        await message.answer(f"По вопросам оплаты напиши @{SUPPORT_USERNAME}.")
    else:
        await message.answer("Напиши автору курса через кнопку «Поддержка» в меню.")

@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await send_photo_or_text(
        call.message,
        "welcome",
        "Главное меню:",
        reply_markup=main_menu()
    )
    await call.answer()

@dp.callback_query(F.data.in_({"modules", "catalog"}))
async def catalog(call: CallbackQuery):
    await send_photo_or_text(
        call.message,
        "payment",
        "Выбери модуль:",
        reply_markup=catalog_keyboard()
    )
    await call.answer()

@dp.callback_query(F.data == "my_purchases")
async def my_purchases_cb(call: CallbackQuery):
    with db() as con:
        rows = con.execute(
            "SELECT module_id FROM purchases WHERE telegram_user_id=? ORDER BY created_at",
            (call.from_user.id,)
        ).fetchall()
    if not rows:
        await call.message.answer("Пока нет покупок. Выбери модуль:", reply_markup=catalog_keyboard())
    else:
        kb = InlineKeyboardBuilder()
        for (mid,) in rows:
            kb.button(text=f'📄 Получить {MODULES[mid]["title"]}', callback_data=f"download:{mid}")
        kb.adjust(1)
        await call.message.answer("Твои покупки:", reply_markup=kb.as_markup())
    await call.answer()

@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    text = f"Поддержка по курсу: @{SUPPORT_USERNAME}" if SUPPORT_USERNAME else "Добавь SUPPORT_USERNAME в настройки бота, чтобы здесь появилась ссылка на поддержку."
    await send_photo_or_text(call.message, "support", text)
    await call.answer()

@dp.callback_query(F.data.startswith("buy:"))
async def buy_cb(call: CallbackQuery, bot: Bot):
    mid = call.data.split(":", 1)[1]
    if mid not in MODULES:
        await call.answer("Неизвестный модуль.", show_alert=True)
        return
    with db() as con:
        already = con.execute(
            "SELECT 1 FROM purchases WHERE telegram_user_id=? AND module_id=?",
            (call.from_user.id, mid)
        ).fetchone()
    if already:
        await call.message.answer("Этот модуль уже куплен. Его можно получить через /my_purchases.")
        await call.answer()
        return
    await issue_invoice(call.message.chat.id, mid, bot)
    await call.answer()

@dp.callback_query(F.data.startswith("download:"))
async def download_cb(call: CallbackQuery, bot: Bot):
    mid = call.data.split(":", 1)[1]
    with db() as con:
        owned = con.execute(
            "SELECT 1 FROM purchases WHERE telegram_user_id=? AND module_id=?",
            (call.from_user.id, mid)
        ).fetchone()
    if owned and mid in MODULES:
        await deliver_module(call.message.chat.id, mid, bot)
        await call.answer()
    else:
        await call.answer("Покупка не найдена.", show_alert=True)

@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    payload = query.invoice_payload
    if not payload.startswith("fintech_blueprint:"):
        await query.answer(ok=False, error_message="Не удалось распознать заказ. Напишите в поддержку.")
        return
    mid = payload.split(":", 1)[1]
    if mid not in MODULES:
        await query.answer(ok=False, error_message="Неизвестный модуль.")
        return
    await query.answer(ok=True)

@dp.message(F.successful_payment)
async def successful_payment(message: Message, bot: Bot):
    payment = message.successful_payment
    payload = payment.invoice_payload
    if not payload.startswith("fintech_blueprint:"):
        await send_photo_or_text(message, "error", "Платёж получен, но заказ не распознан. Напиши в поддержку.")
        return
    mid = payload.split(":", 1)[1]
    if mid not in MODULES:
        await send_photo_or_text(message, "error", "Платёж получен. Свяжись с поддержкой для получения заказа.")
        return
    with db() as con:
        con.execute(
            "INSERT OR IGNORE INTO purchases (telegram_user_id, module_id, charge_id, paid_stars) "
            "VALUES (?, ?, ?, ?)",
            (message.from_user.id, mid, payment.telegram_payment_charge_id, payment.total_amount)
        )
    await send_photo_or_text(message, "success", "✅ Оплата подтверждена! Отправляю твою рабочую тетрадь.")
    await deliver_module(message.chat.id, mid, bot)

async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing. Set it in environment variables.")
    for mid, item in MODULES.items():
        if not item["file"].exists():
            raise RuntimeError(f"Missing PDF file: {item['file']}")
    bot = Bot(TOKEN)
    await bot.delete_webhook(drop_pending_updates=False)
    log.info("FinTech Sales Blueprint bot is starting")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())

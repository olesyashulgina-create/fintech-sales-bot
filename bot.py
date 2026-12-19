import asyncio
import html
import logging
import os

from aiogram import Bot, F
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    FSInputFile,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from dotenv import load_dotenv

from ui import MODULES, db, dp, send_module_about, send_photo_or_text

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("fintech-core")

TOKEN = os.getenv("BOT_TOKEN", "").strip()


async def issue_invoice(chat_id: int, mid: str, bot: Bot):
    item = MODULES[mid]
    if item["stars"] <= 0:
        await bot.send_message(
            chat_id,
            "Покупка в Stars пока не активирована. Задай MODULE_1_STARS и MODULE_2_STARS.",
        )
        return
    await bot.send_invoice(
        chat_id=chat_id,
        title=item["title"][:32],
        description=item["description"][:255],
        payload=f"fintech_blueprint:{mid}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=item["short"][:32], amount=item["stars"])],
        start_parameter=f"buy_{mid}",
    )


async def deliver_module(chat_id: int, mid: str, bot: Bot):
    path = MODULES[mid]["file"]
    if not path.exists():
        await bot.send_message(chat_id, f"Файл {path.name} пока не найден. Напиши в поддержку.")
        log.error("Missing module file: %s", path)
        return
    await bot.send_document(
        chat_id,
        FSInputFile(path),
        caption=f'Fintech Core · {MODULES[mid]["title"]}\nСпасибо за покупку. Сохрани файл — его можно запросить снова.',
    )


@dp.callback_query(F.data.startswith("buy:"))
async def buy_cb(call: CallbackQuery):
    mid = (call.data or "").split(":", 1)[1]
    if mid not in MODULES or not call.from_user or not call.message:
        await call.answer("Неизвестный модуль.", show_alert=True)
        return
    with db() as con:
        already = con.execute(
            "SELECT 1 FROM purchases WHERE telegram_user_id=? AND module_id=?",
            (call.from_user.id, mid),
        ).fetchone()
    if already:
        await call.message.answer("Этот модуль уже куплен. Его можно получить через /my_purchases.")
        await call.answer()
        return
    await send_module_about(call.message, mid)
    await call.answer()


@dp.callback_query(F.data.startswith("pay:"))
async def pay_cb(call: CallbackQuery, bot: Bot):
    mid = (call.data or "").split(":", 1)[1]
    if mid not in MODULES or not call.from_user or not call.message:
        await call.answer("Неизвестный модуль.", show_alert=True)
        return
    with db() as con:
        already = con.execute(
            "SELECT 1 FROM purchases WHERE telegram_user_id=? AND module_id=?",
            (call.from_user.id, mid),
        ).fetchone()
    if already:
        await call.message.answer("Этот модуль уже куплен. Его можно получить через /my_purchases.")
        await call.answer()
        return
    item = MODULES[mid]
    await send_photo_or_text(
        call.message,
        "payment",
        f'<b>Оплата</b>\n{html.escape(item["title"])}\n\n'
        f"<b>Стоимость:</b> {item['stars']} ⭐ Telegram Stars\n\nСейчас откроется счёт Telegram Stars.",
    )
    await issue_invoice(call.message.chat.id, mid, bot)
    await call.answer()


@dp.callback_query(F.data.startswith("download:"))
async def download_cb(call: CallbackQuery, bot: Bot):
    mid = (call.data or "").split(":", 1)[1]
    if not call.from_user or not call.message:
        await call.answer()
        return
    with db() as con:
        owned = con.execute(
            "SELECT 1 FROM purchases WHERE telegram_user_id=? AND module_id=?",
            (call.from_user.id, mid),
        ).fetchone()
    if owned and mid in MODULES:
        await deliver_module(call.message.chat.id, mid, bot)
        await call.answer()
    else:
        await call.answer("Покупка не найдена.", show_alert=True)


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    payload = query.invoice_payload or ""
    if not payload.startswith("fintech_blueprint:"):
        await query.answer(ok=False, error_message="Не удалось распознать заказ. Напиши в поддержку.")
        return
    mid = payload.split(":", 1)[1]
    if mid not in MODULES:
        await query.answer(ok=False, error_message="Неизвестный модуль.")
        return
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def successful_payment(message: Message, bot: Bot):
    payment = message.successful_payment
    payload = payment.invoice_payload or ""
    if not payload.startswith("fintech_blueprint:"):
        await send_photo_or_text(message, "error", "<b>Ошибка оплаты</b>\nПлатёж получен, но заказ не распознан. Напиши в поддержку.")
        return
    mid = payload.split(":", 1)[1]
    if mid not in MODULES:
        await send_photo_or_text(message, "error", "<b>Ошибка оплаты</b>\nПлатёж получен. Напиши в поддержку, чтобы получить заказ.")
        return
    with db() as con:
        con.execute(
            "INSERT OR IGNORE INTO purchases (telegram_user_id, module_id, charge_id, paid_stars) "
            "VALUES (?, ?, ?, ?)",
            (message.from_user.id, mid, payment.telegram_payment_charge_id, payment.total_amount),
        )
    await send_photo_or_text(message, "success", "<b>Оплата прошла!</b>\nОтправляю рабочую тетрадь.")
    await deliver_module(message.chat.id, mid, bot)


async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing. Set it in environment variables.")
    for item in MODULES.values():
        if not item["file"].exists():
            raise RuntimeError(f"Missing PDF file: {item['file']}")
    bot = Bot(TOKEN)
    await bot.delete_webhook(drop_pending_updates=False)
    await bot.set_my_commands([
        BotCommand(command="start", description="Открыть главное меню"),
        BotCommand(command="course", description="Программа курса"),
        BotCommand(command="modules", description="Программа курса"),
        BotCommand(command="buy", description="Купить модуль"),
        BotCommand(command="my_purchases", description="Мои покупки"),
        BotCommand(command="help", description="Помощь"),
        BotCommand(command="terms", description="Условия покупки"),
        BotCommand(command="paysupport", description="Поддержка по оплате"),
    ])
    try:
        await bot.set_my_description(
            "Fintech Core: как устроена платёжная индустрия, какие продукты и бизнес-модели существуют, "
            "как движутся деньги и за счёт чего зарабатывают FinTech-компании. "
            "Знания для работы с клиентами, партнёрами и командами."
        )
        await bot.set_my_short_description("Fintech Core: платежи, продукты и продажи")
    except Exception:
        log.exception("Could not update bot description")
    log.info("Fintech Core bot is starting")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

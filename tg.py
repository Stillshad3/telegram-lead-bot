import asyncio
import html
import logging
import re
import sys
import time
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware, Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State

import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# HTML instead of Markdown: user input can't break formatting or smuggle
# links this way, as long as it's escaped before insertion (see below).
bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()  # MemoryStorage — restart loses all active conversations. Known limitation.

# Accepts things like "+380991234567", "099 123 45 67", "(099) 123-45-67".
PHONE_PATTERN = re.compile(r"^\+?[\d\s\-()]{7,20}$")

THROTTLE_SECONDS: float = 1.0


class OrderForm(StatesGroup):
    waiting_for_name = State()
    waiting_for_phone = State()
    waiting_for_service = State()


class ThrottlingMiddleware(BaseMiddleware):
    """Drops messages from a user that arrive faster than THROTTLE_SECONDS
    apart, so one person can't flood the admin with rapid-fire orders."""

    def __init__(self, rate_limit: float = 1.0) -> None:
        self.rate_limit: float = rate_limit
        self._last_call: Dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[types.Message, Dict[str, Any]], Awaitable[Any]],
        event: types.Message,
        data: Dict[str, Any],
    ) -> Any:
        user_id: int = event.from_user.id
        now: float = time.monotonic()
        last: float = self._last_call.get(user_id, 0.0)

        if now - last < self.rate_limit:
            return  # silently drop; too soon since this user's last message

        self._last_call[user_id] = now
        return await handler(event, data)


def is_valid_phone(phone: str) -> bool:
    phone = phone.strip()
    if not PHONE_PATTERN.match(phone):
        return False
    digits_only = re.sub(r"\D", "", phone)
    return 7 <= len(digits_only) <= 15


def user_display_name(user: types.User) -> str:
    """Clickable, HTML-safe reference to the user. Falls back to a
    tg://user?id= link when there's no @username, instead of '@скрыт'."""
    name: str = html.escape(user.full_name)
    if user.username:
        return f'<a href="https://t.me/{html.escape(user.username)}">{name}</a>'
    return f'<a href="tg://user?id={user.id}">{name}</a>'


@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext) -> None:
    await state.clear()

    if message.from_user.id == config.ADMIN_ID:
        await message.answer("🤖 Ви увійшли як адміністратор. Сюди приходитимуть заявки від клієнтів!")
        return

    await message.answer(
        "👋 Привіт! Я бот-помічник. Давайте оформимо вашу заявку.\n\n✍️ Як до вас можна звертатись? Введіть ваше ім'я:"
    )
    await state.set_state(OrderForm.waiting_for_name)


@dp.message(OrderForm.waiting_for_name, F.text)
async def process_name(message: types.Message, state: FSMContext) -> None:
    await state.update_data(client_name=message.text.strip())
    await message.answer("📞 Тепер введіть номер телефону для зв'язку:")
    await state.set_state(OrderForm.waiting_for_phone)


@dp.message(OrderForm.waiting_for_name)
async def process_name_invalid(message: types.Message) -> None:
    # Without this, a photo/sticker/voice here would leave message.text = None
    # and crash the next handler when it tries to .strip() it.
    await message.answer("⚠️ Будь ласка, надішліть ваше ім'я текстовим повідомленням.")


@dp.message(OrderForm.waiting_for_phone, F.text)
async def process_phone(message: types.Message, state: FSMContext) -> None:
    phone: str = message.text.strip()
    if not is_valid_phone(phone):
        await message.answer(
            "⚠️ Це не схоже на номер телефону. Введіть номер у форматі, "
            "наприклад: +380991234567"
        )
        return

    await state.update_data(client_phone=phone)
    await message.answer("💼 Яка послуга чи товар вас цікавить? Опишіть коротко ваш запит:")
    await state.set_state(OrderForm.waiting_for_service)


@dp.message(OrderForm.waiting_for_phone)
async def process_phone_invalid(message: types.Message) -> None:
    await message.answer("⚠️ Будь ласка, надішліть номер телефону текстовим повідомленням.")


@dp.message(OrderForm.waiting_for_service, F.text)
async def process_service(message: types.Message, state: FSMContext) -> None:
    user_data: Dict[str, Any] = await state.get_data()
    name: str = user_data.get("client_name")
    phone: str = user_data.get("client_phone")
    service: str = message.text.strip()

    order_text: str = (
        "🔥 <b>Нова заявка від клієнта!</b>\n\n"
        f"👤 <b>Ім'я</b>: {html.escape(name)}\n"
        f"📞 <b>Телефон</b>: {html.escape(phone)}\n"
        f"💬 <b>Що цікавить</b>: {html.escape(service)}\n\n"
        f"🔗 Клієнт: {user_display_name(message.from_user)}\n"
        f"🆔 ID користувача: <code>{message.from_user.id}</code>"
    )

    try:
        await bot.send_message(chat_id=config.ADMIN_ID, text=order_text)
    except Exception as e:
        logger.error(f"Не вдалося надіслати сповіщення адміну: {e}")
        await message.answer("⚠️ Виникла помилка під час відправки заявки. Спробуйте, будь ласка, ще раз.")
        # State is intentionally NOT cleared here: if delivery failed, the
        # user should be able to retry from this same step, not get stuck.
        return

    await message.answer("✅ Вашу заявку успішно прийнято. Менеджер зв'яжеться з вами найближчим часом.")
    await state.clear()


@dp.message(OrderForm.waiting_for_service)
async def process_service_invalid(message: types.Message) -> None:
    await message.answer("⚠️ Будь ласка, опишіть ваш запит текстовим повідомленням.")


async def main() -> None:
    dp.message.middleware(ThrottlingMiddleware(rate_limit=THROTTLE_SECONDS))
    logger.info("Бот-приймач заявок успішно запущений...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    if sys.platform.startswith("win"):
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())

from __future__ import annotations

import asyncio
import html
import logging
import re
import sys
import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

import config


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

bot = Bot(
    token=config.BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)

# FSM uses in-memory storage by default. Active forms are lost when the bot restarts.
# Persistent storage can be added later if the project needs it.
dp = Dispatcher()

MIN_NAME_LENGTH = 2
MAX_NAME_LENGTH = 60
MAX_PHONE_LENGTH = 30
MIN_SERVICE_LENGTH = 5
MAX_SERVICE_LENGTH = 800

THROTTLE_SECONDS = 1.0
THROTTLE_NOTICE_INTERVAL = 3.0
THROTTLE_CLEANUP_INTERVAL = 256
THROTTLE_EXPIRED_AFTER = 60.0

# Allows common formats such as +380 99 123 45 67 and (099) 123-45-67.
PHONE_PATTERN = re.compile(
    r"^\+?(?:\(\d+\)|\d+)(?:[ .-]?(?:\(\d+\)|\d+))*$"
)


class OrderForm(StatesGroup):
    waiting_for_name = State()
    waiting_for_phone = State()
    waiting_for_service = State()


class ThrottlingMiddleware(BaseMiddleware):
    """Limits rapid messages in private chats without silently dropping them."""

    def __init__(self, rate_limit: float = THROTTLE_SECONDS) -> None:
        if rate_limit <= 0:
            raise ValueError("rate_limit must be greater than zero")

        self.rate_limit = rate_limit
        self._last_call: dict[int, float] = {}
        self._last_notice: dict[int, float] = {}
        self._event_count = 0

    def _cleanup(self, now: float) -> None:
        expired_before = now - THROTTLE_EXPIRED_AFTER

        for user_id, timestamp in tuple(self._last_call.items()):
            if timestamp < expired_before:
                self._last_call.pop(user_id, None)

        for user_id, timestamp in tuple(self._last_notice.items()):
            if timestamp < expired_before:
                self._last_notice.pop(user_id, None)

    async def __call__(
        self,
        handler: Callable[[types.Message, dict[str, Any]], Awaitable[Any]],
        event: types.Message,
        data: dict[str, Any],
    ) -> Any:
        # Orders are accepted only in private chats. This also avoids processing
        # messages sent on behalf of channels, which may not have from_user.
        if event.chat.type != ChatType.PRIVATE or event.from_user is None:
            return None

        now = time.monotonic()
        self._event_count += 1
        if self._event_count % THROTTLE_CLEANUP_INTERVAL == 0:
            self._cleanup(now)

        user_id = event.from_user.id
        last_call = self._last_call.get(user_id)

        if last_call is not None and now - last_call < self.rate_limit:
            last_notice = self._last_notice.get(user_id)
            if last_notice is None or now - last_notice >= THROTTLE_NOTICE_INTERVAL:
                self._last_notice[user_id] = now
                try:
                    await event.answer(
                        "⏳ Будь ласка, зачекайте секунду перед наступним повідомленням."
                    )
                except TelegramAPIError:
                    logger.debug(
                        "Не вдалося надіслати повідомлення про обмеження частоти.",
                        exc_info=True,
                    )
            return None

        self._last_call[user_id] = now
        return await handler(event, data)


def normalize_name(value: str) -> str:
    """Collapse repeated whitespace and remove leading/trailing spaces."""
    return " ".join(value.split())


def is_valid_name(name: str) -> bool:
    name = normalize_name(name)

    if not MIN_NAME_LENGTH <= len(name) <= MAX_NAME_LENGTH:
        return False

    if not any(char.isalpha() for char in name):
        return False

    return all(
        char.isalpha() or char in " -'’ʼ"
        for char in name
    )


def is_valid_phone(phone: str) -> bool:
    phone = phone.strip()
    if not phone or len(phone) > MAX_PHONE_LENGTH:
        return False

    if not PHONE_PATTERN.fullmatch(phone):
        return False

    # Parentheses must be paired and the plus sign, when present, must be first.
    opening_parentheses = phone.count("(")
    closing_parentheses = phone.count(")")
    if opening_parentheses != closing_parentheses or opening_parentheses > 1:
        return False
    if opening_parentheses and phone.index("(") > phone.index(")"):
        return False

    digits_only = re.sub(r"\D", "", phone)
    return 7 <= len(digits_only) <= 15


def is_valid_service(service: str) -> bool:
    service = service.strip()

    if not MIN_SERVICE_LENGTH <= len(service) <= MAX_SERVICE_LENGTH:
        return False

    return any(char.isalnum() for char in service)


def user_display_name(user: types.User | None) -> str:
    """Return an HTML-safe clickable reference to a Telegram user."""
    if user is None:
        return "Невідомий користувач"

    name = html.escape(user.full_name, quote=True)
    if user.username:
        url = html.escape(f"https://t.me/{user.username}", quote=True)
    else:
        url = f"tg://user?id={user.id}"

    return f'<a href="{url}">{name}</a>'


@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext) -> None:
    await state.clear()

    user = message.from_user
    if user is None:
        return

    if user.id == config.ADMIN_ID:
        await message.answer(
            "🤖 Ви увійшли як адміністратор. Сюди приходитимуть заявки від клієнтів!"
        )
        return

    await message.answer(
        "👋 Привіт! Я бот-помічник. Давайте оформимо вашу заявку.\n\n"
        "✍️ Як до вас можна звертатись? Введіть ваше ім'я:"
    )
    await state.set_state(OrderForm.waiting_for_name)


@dp.message(Command("cancel"))
async def cancel_order(message: types.Message, state: FSMContext) -> None:
    if await state.get_state() is None:
        await message.answer(
            "Зараз у вас немає активної заявки. Щоб почати, надішліть /start."
        )
        return

    await state.clear()
    await message.answer(
        "❌ Оформлення заявки скасовано. Щоб почати знову, надішліть /start."
    )


@dp.message(OrderForm.waiting_for_name, F.text)
async def process_name(message: types.Message, state: FSMContext) -> None:
    name = normalize_name(message.text or "")

    if not is_valid_name(name):
        await message.answer(
            f"⚠️ Ім'я має містити від {MIN_NAME_LENGTH} до "
            f"{MAX_NAME_LENGTH} символів. Спробуйте ще раз:"
        )
        return

    await state.update_data(client_name=name)
    await message.answer("📞 Тепер введіть номер телефону для зв'язку:")
    await state.set_state(OrderForm.waiting_for_phone)


@dp.message(OrderForm.waiting_for_name)
async def process_name_invalid(message: types.Message) -> None:
    await message.answer("⚠️ Будь ласка, надішліть ім'я текстовим повідомленням.")


@dp.message(OrderForm.waiting_for_phone, F.text)
async def process_phone(message: types.Message, state: FSMContext) -> None:
    phone = " ".join((message.text or "").split())
    if not is_valid_phone(phone):
        await message.answer(
            "⚠️ Це не схоже на номер телефону. Введіть номер у форматі, "
            "наприклад: +380991234567"
        )
        return

    await state.update_data(client_phone=phone)
    await message.answer(
        f"💼 Яка послуга чи товар вас цікавить? Опишіть запит "
        f"(від {MIN_SERVICE_LENGTH} до {MAX_SERVICE_LENGTH} символів):"
    )
    await state.set_state(OrderForm.waiting_for_service)


@dp.message(OrderForm.waiting_for_phone)
async def process_phone_invalid(message: types.Message) -> None:
    await message.answer("⚠️ Будь ласка, надішліть номер телефону текстовим повідомленням.")


@dp.message(OrderForm.waiting_for_service, F.text)
async def process_service(message: types.Message, state: FSMContext) -> None:
    service = (message.text or "").strip()

    if not is_valid_service(service):
        await message.answer(
            f"⚠️ Опис має містити від {MIN_SERVICE_LENGTH} до "
            f"{MAX_SERVICE_LENGTH} символів та містити літери або цифри. "
            "Спробуйте ще раз:"
        )
        return

    user = message.from_user
    if user is None:
        logger.warning("Отримано заявку без відомостей про користувача.")
        await state.clear()
        await message.answer(
            "⚠️ Не вдалося визначити ваш Telegram-акаунт. "
            "Почніть оформлення з /start."
        )
        return

    user_data = await state.get_data()
    name = user_data.get("client_name")
    phone = user_data.get("client_phone")

    # Guard against incomplete or stale FSM data instead of failing during formatting.
    if not isinstance(name, str) or not isinstance(phone, str):
        logger.warning("Неповні дані заявки для Telegram user_id=%s.", user.id)
        await state.clear()
        await message.answer(
            "⚠️ Дані заявки втрачено. Будь ласка, "
            "почніть оформлення заново: /start."
        )
        return

    order_text = (
        "🔥 <b>Нова заявка від клієнта!</b>\n\n"
        f"👤 <b>Ім'я</b>: {html.escape(name, quote=True)}\n"
        f"📞 <b>Телефон</b>: {html.escape(phone, quote=True)}\n"
        f"💬 <b>Що цікавить</b>: {html.escape(service, quote=True)}\n\n"
        f"🔗 Клієнт: {user_display_name(user)}\n"
        f"🆔 ID користувача: <code>{user.id}</code>"
    )

    try:
        await bot.send_message(chat_id=config.ADMIN_ID, text=order_text)
    except TelegramAPIError:
        logger.exception(
            "Не вдалося надіслати заявку адміністратору. Telegram user_id=%s",
            user.id,
        )
        await message.answer(
            "⚠️ Не вдалося передати заявку адміністратору. Ваші дані поки збережені в діалозі. "
            "Спробуйте надіслати опис ще раз трохи пізніше."
        )
        return

    # Clear the form as soon as delivery succeeds, so a failed confirmation
    # message cannot cause the same order to be submitted again accidentally.
    await state.clear()

    try:
        await message.answer(
            "✅ Вашу заявку успішно прийнято. Менеджер зв'яжеться з вами найближчим часом."
        )
    except TelegramAPIError:
        logger.exception(
            "Заявку доставлено адміністратору, але не вдалося підтвердити її користувачу. "
            "Telegram user_id=%s",
            user.id,
        )


@dp.message(OrderForm.waiting_for_service)
async def process_service_invalid(message: types.Message) -> None:
    await message.answer("⚠️ Будь ласка, опишіть ваш запит текстовим повідомленням.")


async def main() -> None:
    dp.message.middleware(ThrottlingMiddleware(rate_limit=THROTTLE_SECONDS))
    logger.info("Бот-приймач заявок успішно запущений.")

    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    if sys.platform.startswith("win"):
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    asyncio.run(main())

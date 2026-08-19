# Telegram Order-Intake Bot

A Telegram bot that collects client orders through a step-by-step conversation (name → phone → request description) and automatically forwards each order to an administrator.

Built with **aiogram 3**, using an FSM (Finite State Machine) to drive the multi-step conversation. The bot-facing text is in Ukrainian, since it's meant for Ukrainian-speaking clients.

## Features

- Step-by-step order form: name, phone, service/product description
- Automatic admin notification for every new order
- Input validation at every step — phone numbers are checked with a regex, non-text messages (photos, stickers, voice) are rejected with a clear prompt instead of crashing the bot
- Rate limiting — protects the admin from being flooded with orders from a single account
- Safe message formatting (HTML + escaping) — client-submitted text can't break message formatting or inject arbitrary links
- Strict startup config validation — the bot fails immediately with a clear error if `.env` is missing or malformed, instead of failing later mid-conversation

## Stack

- Python 3.10+
- [aiogram 3](https://docs.aiogram.dev/) — async framework for the Telegram Bot API
- python-dotenv — loads configuration from `.env`

## Setup

```bash
git clone <repo-url>
cd telegram-order-bot
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```
BOT_TOKEN=your_token_from_BotFather
ADMIN_ID=your_telegram_id
```

Get `BOT_TOKEN` from [@BotFather](https://t.me/BotFather). Get your `ADMIN_ID` (a numeric Telegram ID) from a bot like [@userinfobot](https://t.me/userinfobot).

## Run

```bash
python tg.py
```

## Project structure

```
config.py   # loads and validates configuration from .env
tg.py       # bot logic: FSM states, handlers, rate limiter
```

## Known limitations

- FSM state is kept in-process (`MemoryStorage`) — restarting the bot resets any in-progress conversations. For production, swap in `RedisStorage`.
- If delivery to the admin fails (e.g. network issue), the order isn't persisted anywhere else — the client is asked to retry.
- Single admin (`ADMIN_ID`) — no way to route orders to multiple managers.

These are deliberate trade-offs for a small/learning project, not oversights.

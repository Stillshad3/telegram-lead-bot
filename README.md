# Telegram Lead Bot

A simple Telegram bot for collecting customer requests and sending them directly to an administrator.

The bot guides users through a short form: they enter their name, phone number and what they're interested in. Once completed, the request is forwarded to the admin in Telegram.

I built this project to practice Python, asynchronous programming and working with the Telegram Bot API.

## Features

- Step-by-step form using FSM (aiogram 3)
- Name, phone number and request validation
- Automatic notifications to the administrator
- `/start` to begin a new request
- `/cancel` to cancel the current request
- Rate limiting to prevent message spam
- Handles non-text messages without crashing
- HTML escaping for user-submitted data
- Configuration loaded from environment variables
- Logging and basic error handling

## Tech Stack

- Python 3.10+
- aiogram 3
- python-dotenv

## Project Structure

```text
telegram-lead-bot/
├── config.py
├── tg.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/Stillshad3/telegram-lead-bot.git
cd telegram-lead-bot
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

**Windows:**
```bash
.venv\Scripts\activate
```

**Linux / macOS:**
```bash
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
BOT_TOKEN=your_bot_token
ADMIN_ID=your_telegram_id
```

- `BOT_TOKEN` — get it from [@BotFather](https://t.me/BotFather).
- `ADMIN_ID` — your numeric Telegram user ID.

### 5. Run the bot

```bash
python tg.py
```

## How It Works

1. A user starts the bot with `/start`.
2. The bot asks for their name.
3. The user enters a phone number.
4. The user describes the service or product they need.
5. The bot sends the completed request to the administrator.

Users can cancel the process at any time with `/cancel`.

## Current Limitations

- Only one administrator is supported.
- FSM data is stored in memory, so active conversations are lost when the bot restarts.
- Requests are not stored in a database.
- The bot needs to be running to receive and process messages.

These limitations are acceptable for the current scope of the project. Persistent storage and request management could be added in future versions.

## License

This project is available for learning and personal use.

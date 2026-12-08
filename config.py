import os

from dotenv import load_dotenv


load_dotenv()


def _required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set. Check your .env file.")
    return value


BOT_TOKEN: str = _required_env("BOT_TOKEN")

_admin_id_raw = _required_env("ADMIN_ID")
if not _admin_id_raw.isdecimal():
    raise RuntimeError("ADMIN_ID must contain only decimal digits.")

ADMIN_ID: int = int(_admin_id_raw)
if ADMIN_ID <= 0:
    raise RuntimeError("ADMIN_ID must be a positive Telegram user ID.")

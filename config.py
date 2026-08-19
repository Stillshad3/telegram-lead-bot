import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is not set. Check your .env file.")

_admin_id_raw: str = os.getenv("ADMIN_ID", "").strip()
if not _admin_id_raw:
    raise RuntimeError("ADMIN_ID is not set. Check your .env file.")
try:
    ADMIN_ID: int = int(_admin_id_raw)
except ValueError:
    raise RuntimeError(f"ADMIN_ID must be an integer, got: {_admin_id_raw!r}")

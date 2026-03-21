import os
from pathlib import Path
from typing import List, Dict, Optional

# --- Основные настройки ---
TOKEN          = os.getenv("TELEGRAM_BOT_TOKEN", "8730124100:AAEB6XfBGMza6EvSfYwj2N5IW8qpm6Vh3dU")
TG_API_BASE    = f"https://api.telegram.org/bot{TOKEN}"
DB_PATH        = Path(os.getenv("DB_PATH", str(Path(__file__).parent.parent / "swagging_gift.db")))
MINI_APP_URL   = os.getenv("MINI_APP_URL", "https://swagginggift-production.up.railway.app/")

SPIN_COST      = int(os.getenv("SPIN_COST", "15"))
OWNER_ID       = int(os.getenv("OWNER_ID", "7969551121"))
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "fuckswagging")
CHANNEL_ID     = os.getenv("CHANNEL_ID", "@cheatdurov")
CHANNEL_URL    = os.getenv("CHANNEL_URL", "https://t.me/cheatdurov")

# --- Глобальное состояние ---
class GlobalState:
    DEMO_MODE: bool = False
    SEND_GIFTS: bool = False
    MAINTENANCE_MODE: bool = False
    OWNER_TEST_PAY: bool = False
    DB_READY: bool = False

global_state = GlobalState()

# --- Призы ---
PRIZES: List[Dict] = [
    {"key": "rose",    "name": "Роза",           "emoji": "🌹", "rarity": "Обычный",     "ri": "🟢", "weight": 25, "type": "gift",    "gift_id": None},
    {"key": "bouquet", "name": "Букет",          "emoji": "💐", "rarity": "Обычный",     "ri": "🟢", "weight": 18, "type": "gift",    "gift_id": None},
    {"key": "cake",    "name": "Торт",           "emoji": "🎂", "rarity": "Обычный",     "ri": "🟢", "weight": 20, "type": "gift",    "gift_id": None},
    {"key": "bear",    "name": "Плюшевый мишка", "emoji": "🧸", "rarity": "Редкий",      "ri": "🔵", "weight": 12, "type": "gift",    "gift_id": None},
    {"key": "heart",   "name": "Сердечко",       "emoji": "❤️", "rarity": "Редкий",      "ri": "🔵", "weight": 10, "type": "gift",    "gift_id": None},
    {"key": "trophy",  "name": "Трофей",         "emoji": "🏆", "rarity": "Эпический",   "ri": "🟣", "weight": 5,  "type": "gift",    "gift_id": None},
    {"key": "gem",     "name": "Кристалл",       "emoji": "💎", "rarity": "Легендарный", "ri": "🌟", "weight": 2,  "type": "gift",    "gift_id": None},
    {"key": "nothing", "name": "Пусто",          "emoji": "💀", "rarity": "—",           "ri": "⚫", "weight": 35, "type": "nothing", "gift_id": None},
]

TOTAL_WEIGHT = sum(p["weight"] for p in PRIZES)
NICE_EMOJIS  = [p["emoji"] for p in PRIZES if p["key"] != "nothing"]

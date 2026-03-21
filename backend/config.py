import os
from pathlib import Path

TOKEN          = os.getenv("TELEGRAM_BOT_TOKEN", "8706094547:AAHJSLk2YrdM75CyTYKzwgIzYaUz19cP-ZE")
TG_API_BASE    = f"https://api.telegram.org/bot{TOKEN}"

# Railway uses ephemeral filesystem - use volume mount or PostgreSQL
# For now keep SQLite but warn about data loss on redeploy
DB_PATH        = Path(os.getenv("DB_PATH", str(Path(__file__).parent.parent / "swagging_gift.db")))

SPIN_COST      = 15  # Can be changed via /setcost command
OWNER_ID       = 7969551121
OWNER_USERNAME = "fuckswagging"

# Использовать публичный HTTPS URL для Mini App на проде
MINI_APP_URL   = os.getenv("MINI_APP_URL", "https://swagginggift-production.up.railway.app/")

class GlobalState:
    DEMO_MODE: bool = False
    SEND_GIFTS: bool = False
    MAINTENANCE_MODE: bool = False
    OWNER_TEST_PAY: bool = False
    DB_READY: bool = False

global_state = GlobalState()

PRIZES = [
    {"key": "rose",    "name": "Роза",           "emoji": "🌹", "rarity": "Обычный",     "ri": "🟢", "weight": 25, "type": "gift",    "gift_id": None},
    {"key": "bouquet", "name": "Букет",          "emoji": "💐", "rarity": "Обычный",     "ri": "🟢", "weight": 18, "type": "gift",    "gift_id": None},
    {"key": "cake",    "name": "Торт",           "emoji": "🎂", "rarity": "Обычный",     "ri": "🟢", "weight": 20, "type": "gift",    "gift_id": None},
    {"key": "bear",    "name": "Плюшевый мишка", "emoji": "🧸", "rarity": "Редкий",      "ri": "🔵", "weight": 12, "type": "gift",    "gift_id": None},
    {"key": "heart",   "name": "Сердечко",       "emoji": "❤️", "rarity": "Редкий",      "ri": "🔵", "weight": 10, "type": "gift",    "gift_id": None},
    {"key": "trophy",  "name": "Трофей",         "emoji": "🏆", "rarity": "Эпический",   "ri": "🟣", "weight": 5,  "type": "gift",    "gift_id": None},
    {"key": "gem",     "name": "Кристалл",       "emoji": "💎", "rarity": "Легендарный", "ri": "🌟", "weight": 2,  "type": "gift",    "gift_id": None},
    {"key": "nothing", "name": "Пусто",          "emoji": "💀", "rarity": "—",           "ri": "⚫", "weight": 35, "type": "nothing", "gift_id": None},
]

# Кэш для спинов прошедших оплату, чтобы выдавать их Mini App
paid_spins = {}

import os
import asyncio
import json
import random
import aiosqlite
import logging
import aiohttp
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Optional
from dotenv import load_dotenv

load_dotenv()

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery, LabeledPrice, PreCheckoutQuery, Message,
    InlineKeyboardButton, WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramBadRequest

# ══════════════════════════════════════════════════════════════════
#  КОНФИГУРАЦИЯ
# ══════════════════════════════════════════════════════════════════
TOKEN          = os.getenv("BOT_TOKEN")
WEB_URL        = os.getenv("WEB_URL", "https://swagging-gift.vercel.app")
SPIN_COST      = int(os.getenv("SPIN_COST", 15))
OWNER_ID       = int(os.getenv("OWNER_ID", 0))
CHANNEL_ID     = os.getenv("CHANNEL_ID", "@cheatdurov")
CHANNEL_URL    = os.getenv("CHANNEL_URL", "https://t.me/cheatdurov")
DB_PATH        = Path(__file__).parent / "swagging_gift.db"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
log = logging.getLogger("swagging_gift")

# ══════════════════════════════════════════════════════════════════
#  ПРИЗЫ
# ══════════════════════════════════════════════════════════════════
PRIZES = [
    {"key": "rose",    "name": "Роза",           "emoji": "🌹", "rarity": "Обычный",     "weight": 25, "cls": "common"},
    {"key": "bouquet", "name": "Букет",          "emoji": "💐", "rarity": "Обычный",     "weight": 18, "cls": "common"},
    {"key": "cake",    "name": "Торт",           "emoji": "🎂", "rarity": "Обычный",     "weight": 20, "cls": "common"},
    {"key": "bear",    "name": "Плюшевый мишка", "emoji": "🧸", "rarity": "Редкий",      "weight": 12, "cls": "rare"},
    {"key": "heart",   "name": "Сердечко",       "emoji": "❤️", "rarity": "Редкий",      "weight": 10, "cls": "rare"},
    {"key": "trophy",  "name": "Трофей",         "emoji": "🏆", "rarity": "Эпический",   "weight": 5,  "cls": "epic"},
    {"key": "gem",     "name": "Кристалл",       "emoji": "💎", "rarity": "Легендарный", "weight": 2,  "cls": "legendary"},
    {"key": "nothing", "name": "Пусто",          "emoji": "💀", "rarity": "—",           "weight": 35, "cls": "nothing"},
]
TOTAL_WEIGHT = sum(p["weight"] for p in PRIZES)

# ══════════════════════════════════════════════════════════════════
#  БАЗА ДАННЫХ
# ══════════════════════════════════════════════════════════════════
class Database:
    def __init__(self, path: Path):
        self.path = str(path)

    async def setup(self):
        async with aiosqlite.connect(self.path) as db:
            await db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    spins INTEGER DEFAULT 0,
                    wins INTEGER DEFAULT 0,
                    stars_spent INTEGER DEFAULT 0,
                    free_used INTEGER DEFAULT 0,
                    joined_at TEXT
                );
                CREATE TABLE IF NOT EXISTS prizes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    prize_key TEXT,
                    prize_name TEXT,
                    rarity TEXT,
                    won_at TEXT
                );
                CREATE TABLE IF NOT EXISTS payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    charge_id TEXT UNIQUE,
                    amount INTEGER,
                    paid_at TEXT
                );
            """)
            await db.commit()
            log.info("Database synchronized.")

    async def ensure_user(self, uid: int, username: str, first_name: str):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO users (user_id, username, first_name, joined_at) VALUES (?,?,?,?)",
                (uid, username or "", first_name or "", datetime.now().isoformat())
            )
            await db.commit()

    async def get_user_stats(self, uid: int) -> Dict:
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM users WHERE user_id=?", (uid,)) as cur:
                row = await cur.fetchone()
                return dict(row) if row else {}

    async def has_used_free(self, uid: int) -> bool:
        async with aiosqlite.connect(self.path) as db:
            async with db.execute("SELECT free_used FROM users WHERE user_id=?", (uid,)) as cur:
                row = await cur.fetchone()
                return bool(row[0]) if row else False

    async def mark_free_used(self, uid: int):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("UPDATE users SET free_used=1 WHERE user_id=?", (uid,))
            await db.commit()

    async def record_spin(self, uid: int, prize: Dict, stars: int = 0, charge_id: str = ""):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE users SET spins = spins + 1, stars_spent = stars_spent + ? WHERE user_id = ?",
                (stars, uid)
            )
            if prize.get("key") != "nothing":
                await db.execute("UPDATE users SET wins = wins + 1 WHERE user_id = ?", (uid,))
                await db.execute(
                    "INSERT INTO prizes (user_id, prize_key, prize_name, rarity, won_at) VALUES (?,?,?,?,?)",
                    (uid, prize["key"], prize["name"], prize["rarity"], datetime.now().isoformat())
                )
            if charge_id:
                await db.execute(
                    "INSERT OR IGNORE INTO payments (user_id, charge_id, amount, paid_at) VALUES (?,?,?,?)",
                    (uid, charge_id, stars, datetime.now().isoformat())
                )
            await db.commit()

db_mgr = Database(DB_PATH)

# ══════════════════════════════════════════════════════════════════
#  БОТ И ДИСПЕТЧЕР
# ══════════════════════════════════════════════════════════════════
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

def get_webapp_url(param: str = "") -> str:
    return f"{WEB_URL}?tgWebAppStartParam={param}" if param else WEB_URL

# --- Handlers ---

@dp.message(Command("start"))
async def cmd_start(msg: Message):
    uid = msg.from_user.id
    await db_mgr.ensure_user(uid, msg.from_user.username, msg.from_user.first_name)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🎰 Открыть Swagging Gift", web_app=WebAppInfo(url=get_webapp_url())))
    kb.row(InlineKeyboardButton(text="📢 Наш Канал", url=CHANNEL_URL))
    
    await msg.answer(
        f"<b>Swagging Gift</b>\n\n"
        f"Крутите рулетку и выигрывайте реальные подарки в свой профиль Telegram!\n\n"
        f"💎 Стоимость спина: <b>{SPIN_COST} ⭐</b>\n"
        f"🎁 Один бесплатный спин за подписку на наш канал.",
        reply_markup=kb.as_markup()
    )

@dp.message(F.web_app_data)
async def handle_webapp_data(msg: Message):
    try:
        data = json.loads(msg.web_app_data.data)
    except: return
    
    action = data.get("action")
    uid = msg.from_user.id
    
    if action == "request_invoice":
        prize = random.choices(PRIZES, weights=[float(p["weight"]) for p in PRIZES], k=1)[0]
        await bot.send_invoice(
            chat_id=uid,
            title="Оплата спина",
            description=f"Шанс выиграть: {prize['name']} {prize['emoji']}",
            payload=f"sg_spin_{prize['key']}",
            provider_token="", # Пусто для Telegram Stars
            currency="XTR",
            prices=[LabeledPrice(label="Спин", amount=SPIN_COST)]
        )
        
    elif action == "check_subscription":
        if await db_mgr.has_used_free(uid):
            return await msg.answer("❌ Вы уже использовали бесплатный спин.")
            
        member = await bot.get_chat_member(CHANNEL_ID, uid)
        if member.status in ("member", "administrator", "creator"):
            await db_mgr.mark_free_used(uid)
            prize = random.choices(PRIZES, weights=[float(p["weight"]) for p in PRIZES], k=1)[0]
            await db_mgr.record_spin(uid, prize)
            
            kb = InlineKeyboardBuilder()
            kb.row(InlineKeyboardButton(text="🎰 Посмотреть результат", web_app=WebAppInfo(url=get_webapp_url(f"free_{prize['key']}"))))
            await msg.answer("✅ Подписка подтверждена! Жми кнопку:", reply_markup=kb.as_markup())
        else:
            await msg.answer(f"❌ Подпишитесь на {CHANNEL_ID} для активации спина!")

@dp.pre_checkout_query()
async def process_pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def process_successful_payment(msg: Message):
    uid = msg.from_user.id
    payload = msg.successful_payment.invoice_payload
    charge_id = msg.successful_payment.telegram_payment_charge_id
    stars = msg.successful_payment.total_amount
    
    prize_key = payload.replace("sg_spin_", "")
    prize = next((p for p in PRIZES if p["key"] == prize_key), PRIZES[-1])
    
    await db_mgr.record_spin(uid, prize, stars, charge_id)
    
    kb = InlineKeyboardBuilder()
    kb.row(InlineKeyboardButton(text="🎰 Увидеть результат", web_app=WebAppInfo(url=get_webapp_url(f"spin_{prize_key}_{charge_id}_{stars}"))))
    await msg.answer("🔥 Оплата принята! Удачи!", reply_markup=kb.as_markup())

# ══════════════════════════════════════════════════════════════════
#  STARTUP
# ══════════════════════════════════════════════════════════════════
async def main():
    await db_mgr.setup()
    log.info("Bot is polling...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass

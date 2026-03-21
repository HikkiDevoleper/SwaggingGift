import asyncio
import random
import logging
from datetime import datetime, timezone
from typing import List, Dict, Optional

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery, LabeledPrice, PreCheckoutQuery, Message,
    InlineKeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramBadRequest

from .config import (
    TOKEN, OWNER_ID, OWNER_USERNAME, global_state, SPIN_COST, PRIZES,
    CHANNEL_ID, CHANNEL_URL, NICE_EMOJIS, TOTAL_WEIGHT
)
from .db import Database
from .api import pick_prize, api_send_gift, api_refund_stars, populate_gift_ids

log = logging.getLogger("bot")
BOT_START_TIME = datetime.now(timezone.utc)

# ══════════════════════════════════════════════════════════════════
#  ПРОВЕРКА ПОДПИСКИ
# ══════════════════════════════════════════════════════════════════
async def check_subscribed(bot_instance: Bot, uid: int) -> bool:
    try:
        member = await bot_instance.get_chat_member(CHANNEL_ID, uid)
        return member.status in ("member", "administrator", "creator")
    except Exception as ex:
        log.error(f"check_subscribed uid={uid}: {ex}")
        return False

# ══════════════════════════════════════════════════════════════════
#  АНИМАЦИЯ РУЛЕТКИ
# ══════════════════════════════════════════════════════════════════
_FRAMES = [
    (0.08, False, "fast"), (0.08, False, "fast"), (0.10, False, "fast"),
    (0.14, False, "fast"), (0.20, False, "mid"), (0.28, False, "mid"),
    (0.38, False, "mid"), (0.52, True,  "stop"), (0.70, True,  "stop"),
    (0.90, True,  "stop"), (0.00, True,  "done"),
]
_LABELS = {"fast": "Разгон", "mid": "Крутится", "stop": "Замедление", "done": "Стоп"}
_BARS = {"fast": "##########", "mid": "#######---", "stop": "###-------", "done": "----------"}

def _make_row() -> List[str]:
    return random.choices(NICE_EMOJIS + ["💀"], k=5)

def _render_slots(row: List[str], center: int = 2, locked: bool = False) -> str:
    parts = []
    for i, em in enumerate(row):
        if i == center:
            parts.append(f"[{em}]" if locked else f" {em} ")
        else:
            parts.append(f" {em} ")
    return "|" + "|".join(parts) + "|"

async def animate_spin(msg: Message, winner: Dict) -> Message:
    WIN = 2
    anim = await msg.answer("<b>Swagging Gift</b> — рулетка\n\n<i>Запускаем барабан...</i>")
    prev = ""
    for delay, want_w, phase in _FRAMES:
        row = _make_row()
        if want_w: row[WIN] = winner["emoji"]
        locked = (phase == "done")
        slots = _render_slots(row, WIN, locked)
        bar, label = _BARS[phase], _LABELS[phase]
        if phase == "done":
            body = f"<b>Swagging Gift</b>\n\n<code>{slots}</code>\n\nБарабан остановился."
        else:
            body = f"<b>{label}...</b>\n\n<code>{slots}</code>\n\n<code>[{bar}]</code>"
        if body != prev:
            try: await anim.edit_text(body); prev = body
            except: pass
        if delay > 0: await asyncio.sleep(delay)
    return anim

async def typewriter(msg: Message, lines: List[str], kb=None, delay: float = 0.17) -> None:
    shown: List[str] = []
    for i, line in enumerate(lines):
        shown.append(line)
        is_last = i == len(lines) - 1
        if not is_last and line == "": continue
        text = "\n".join(shown) + ("" if is_last else "\n▌")
        try: await msg.edit_text(text, reply_markup=kb if is_last else None)
        except: pass
        if not is_last: await asyncio.sleep(delay)

# ══════════════════════════════════════════════════════════════════
#  ХЕЛПЕРЫ
# ══════════════════════════════════════════════════════════════════
def e(text: str) -> str: return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
def is_owner(uid: int) -> bool: return uid == OWNER_ID
def spin_is_free(uid: int) -> bool:
    if is_owner(uid) and global_state.OWNER_TEST_PAY: return False
    return is_owner(uid) or global_state.DEMO_MODE
def _uptime() -> str:
    d = datetime.now(timezone.utc) - BOT_START_TIME
    h, r = divmod(int(d.total_seconds()), 3600)
    m, s = divmod(r, 60)
    return f"{h}ч {m}м {s}с"
def _div(n: int = 22) -> str: return "━" * n

# ══════════════════════════════════════════════════════════════════
#  КЛАВИАТУРЫ
# ══════════════════════════════════════════════════════════════════
def kb_main(uid: int = 0) -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    from .config import MINI_APP_URL
    webapp = types.WebAppInfo(url=MINI_APP_URL)
    
    free = spin_is_free(uid)
    b.row(InlineKeyboardButton(text="🎰 Играть в Mini App", web_app=webapp))
    b.row(InlineKeyboardButton(text="Крутить в боте (бесплатно)" if free else f"Крутить в боте — {SPIN_COST} ⭐", callback_data="spin"))
    
    if not free: b.row(InlineKeyboardButton(text="Получить бесплатный спин", callback_data="free_spin"))
    b.row(InlineKeyboardButton(text="Мои призы", callback_data="inventory"), InlineKeyboardButton(text="Статистика", callback_data="stats"))
    b.row(InlineKeyboardButton(text="Топ игроков", callback_data="top"), InlineKeyboardButton(text="Призы и шансы", callback_data="about"))
    if is_owner(uid): b.row(InlineKeyboardButton(text="Панель управления", callback_data="owner_panel"))
    return b.as_markup()

def kb_back() -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="← Назад", callback_data="main_menu"))
    return b.as_markup()

def kb_after_spin(uid: int = 0) -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    free = spin_is_free(uid)
    b.row(InlineKeyboardButton(text="Крутить ещё (бесплатно)" if free else f"Крутить ещё — {SPIN_COST} ⭐", callback_data="spin"))
    b.row(InlineKeyboardButton(text="Мои призы", callback_data="inventory"), InlineKeyboardButton(text="← Меню", callback_data="main_menu"))
    return b.as_markup()

def kb_subscribe() -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text=f"Подписаться на {CHANNEL_ID}", url=CHANNEL_URL))
    b.row(InlineKeyboardButton(text="Проверить подписку", callback_data="free_spin_verify"))
    b.row(InlineKeyboardButton(text="← Назад", callback_data="main_menu"))
    return b.as_markup()

def kb_owner() -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="Демо: ВКЛ" if global_state.DEMO_MODE else "Демо: ВЫКЛ", callback_data="own_demo"),
          InlineKeyboardButton(text="Подарки: ВКЛ" if global_state.SEND_GIFTS else "Подарки: ВЫКЛ", callback_data="own_gifts"))
    b.row(InlineKeyboardButton(text="Тех-режим: ВКЛ" if global_state.MAINTENANCE_MODE else "Тех-режим: ВЫКЛ", callback_data="own_maint"),
          InlineKeyboardButton(text="Тест оплаты: ВКЛ" if global_state.OWNER_TEST_PAY else "Тест оплаты: ВЫКЛ", callback_data="own_testpay"))
    b.row(InlineKeyboardButton(text="Финансы", callback_data="own_stats"), InlineKeyboardButton(text="Игроки", callback_data="own_users_0"))
    b.row(InlineKeyboardButton(text="Платежи", callback_data="own_payments"), InlineKeyboardButton(text="Gift IDs", callback_data="own_gift_ids"))
    b.row(InlineKeyboardButton(text="← Меню", callback_data="main_menu"))
    return b.as_markup()

# ══════════════════════════════════════════════════════════════════
#  БОТ И ХЕНДЛЕРЫ
# ══════════════════════════════════════════════════════════════════
bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

@dp.update.outer_middleware()
async def guard(handler, event: types.Update, data: dict):
    if not global_state.DB_READY: return await handler(event, data)
    user = event.message.from_user if event.message else event.callback_query.from_user if event.callback_query else None
    if user and user.id != OWNER_ID:
        db = data.get("db")
        if db and await db.is_banned(user.id): return
        if global_state.MAINTENANCE_MODE:
            if event.message: await event.message.answer("<b>Swagging Gift временно недоступен</b>\n\nВедутся технические работы.")
            elif event.callback_query: await event.callback_query.answer("Технические работы, бот временно недоступен.", show_alert=True)
            return
    return await handler(event, data)

@dp.message(Command("start"))
async def cmd_start(msg: Message, db: Database) -> None:
    uid = msg.from_user.id
    await db.ensure_user(uid, msg.from_user.username or "", msg.from_user.first_name or "")
    free = spin_is_free(uid)
    status_line = "Владелец бота" if is_owner(uid) else "Демо-режим — спины бесплатны" if global_state.DEMO_MODE else "Спины бесплатны" if free else f"Стоимость спина: {SPIN_COST} ⭐"
    prizes_row = "  ".join(p["emoji"] for p in PRIZES if p["key"] != "nothing")
    div = _div()
    text = (f"<b>Swagging Gift</b>\n<code>{div}</code>\n\nКрутите барабан и выигрывайте подарки Telegram!\n\n"
            f"<b>Призы:</b>\n{prizes_row}\n\n<code>{div}</code>\n🟢 Обычный  🔵 Редкий  🟣 Эпик  🌟 Легендарный\n<code>{div}</code>\n\n"
            f"{status_line}\nЕсть бесплатный спин — подпишитесь на канал")
    await msg.answer(text, reply_markup=kb_main(uid))

@dp.callback_query(F.data == "main_menu")
async def cb_main_menu(cb: CallbackQuery, db: Database):
    try: await cb.message.delete()
    except: pass
    await cmd_start(cb.message, db=db)
    await cb.answer()

@dp.callback_query(F.data == "spin")
async def cb_spin(cb: CallbackQuery, db: Database):
    uid = cb.from_user.id
    if spin_is_free(uid):
        await cb.answer()
        try:
            await cb.message.delete()
        except:
            pass
        await _do_spin(cb.message.chat.id, uid, db, is_demo=True)
    else:
        await bot.send_invoice(chat_id=uid, title="Swagging Gift — спин", description="Шанс выиграть Telegram-подарок 🎁",
                               payload="sg_spin_v1", currency="XTR", prices=[LabeledPrice(label="Прокрутка", amount=SPIN_COST)])
        await cb.answer()

@dp.callback_query(F.data == "free_spin")
async def cb_free_spin(cb: CallbackQuery, db: Database):
    uid = cb.from_user.id
    if await db.has_used_free(uid):
        await cb.answer("Бесплатный спин уже использован.", show_alert=True); return
    text = (f"<b>Бесплатный спин</b>\n<code>{_div()}</code>\n\nПодпишитесь на канал {CHANNEL_ID} и получите один бесплатный спин.\n\n"
            f"После подписки нажмите кнопку «Проверить подписку».")
    try: await cb.message.edit_text(text, reply_markup=kb_subscribe())
    except: pass
    await cb.answer()

@dp.callback_query(F.data == "free_spin_verify")
async def cb_free_spin_verify(cb: CallbackQuery, db: Database):
    uid = cb.from_user.id
    if await db.has_used_free(uid):
        await cb.answer("Бесплатный спин уже был использован.", show_alert=True); return
    if not await check_subscribed(bot, uid):
        await cb.answer("❌ Вы не подписаны на канал.", show_alert=True); return
    await db.mark_free_used(uid)
    await cb.answer("✅ Подписка подтверждена! Запускаем спин!")
    try: await cb.message.delete()
    except: pass
    await _do_spin(cb.message.chat.id, uid, db, is_free=True)

@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery): await q.answer(ok=True)

@dp.message(F.successful_payment)
async def on_paid(msg: Message, db: Database):
    uid, charge_id, stars = msg.from_user.id, msg.successful_payment.telegram_payment_charge_id, msg.successful_payment.total_amount
    await db.ensure_user(uid, msg.from_user.username or "", msg.from_user.first_name or "")
    
    # Проверка источника через payload
    payload = msg.successful_payment.invoice_payload
    is_mini_app = payload.startswith("sg_spin_") and len(payload.split("_")) > 2
    
    winner = pick_prize()
    await db.record_spin(uid, winner, is_demo=False, is_free=False, stars=stars, charge_id=charge_id)
    
    # Real-time обновление для Mini App
    from .api import notify_user_update, notify_new_win
    asyncio.create_task(notify_user_update(uid, db))
    
    if is_mini_app:
        # Для Mini App уведомляем только через сокеты, чтобы запустить анимацию там
        if winner["type"] != "nothing":
            asyncio.create_task(notify_new_win(uid, winner))
    else:
        # Для прямой оплаты в боте показываем анимацию в боте
        if winner["type"] != "nothing":
            asyncio.create_task(notify_new_win(uid, winner))
        
        start_msg = await bot.send_message(uid, "🎰 <b>Swagging Gift</b>\n\n<i>Загружаем барабан...</i>")
        anim_msg = await animate_spin(start_msg, winner)
        
        won = winner["type"] != "nothing"
        gift_sent = False
        if won and global_state.SEND_GIFTS:
            if winner.get("gift_id"): gift_sent = await api_send_gift(uid, winner["gift_id"])
        
        div = _div()
        if won:
            rarity_map = {"Обычный": ("🟢", "###-------"), "Редкий": ("🔵", "######----"), "Эпический": ("🟣", "########--"), "Легендарный": ("🌟", "##########")}
            ri, bar = rarity_map.get(winner["rarity"], ("⚪", "#---------"))
            delivery = "Подарок отправлен!" if gift_sent else "Приз в инвентаре. Отправка отключена."
            lines = [f"<b>Выигрыш!</b>", f"<code>{div}</code>", f"<b>{e(winner['name'])}</b>  {winner['emoji']}", f"{ri} {winner['rarity']}  <code>[{bar}]</code>", f"<code>{div}</code>", "", delivery]
        else:
            lines = [f"<b>Не повезло</b>", f"<code>{div}</code>", "На этот раз барабан ничего не выдал.", "", "Попробуйте ещё раз."]
        await typewriter(anim_msg, lines, kb=kb_after_spin(uid))

# ══════════════════════════════════════════════════════════════════
#  ДОПОЛНИТЕЛЬНЫЕ CALLBACKS (Inventory, Stats, Top, About, Owner)
# ══════════════════════════════════════════════════════════════════
@dp.callback_query(F.data == "inventory")
async def show_inventory(cb: CallbackQuery, db: Database):
    uid = cb.from_user.id
    items = await db.get_prizes(uid)
    if not items: text = f"<b>Инвентарь пуст</b>\n<code>{_div()}</code>\n\nВы ещё ничего не выиграли."
    else:
        lines = [f"🎁 <b>{e(it['name'])}</b> ({it['rarity']}) — {it['date']}" for it in items]
        text = f"<b>Мои призы</b>\n<code>{_div()}</code>\n\n" + "\n".join(lines)
    try: await cb.message.edit_text(text, reply_markup=kb_back())
    except: pass
    await cb.answer()

@dp.callback_query(F.data == "stats")
async def cb_stats(cb: CallbackQuery, db: Database):
    user = await db.get_user(cb.from_user.id)
    if not user: await cb.answer("Сначала нажмите /start", show_alert=True); return
    spins, wins = user["spins"], user["wins"]
    rate = f"{wins/spins*100:.1f}%" if spins else "—"
    text = (f"<b>Статистика — {e(user['first_name'] or user['username'])}</b>\n<code>{_div()}</code>\n"
            f"Спинов: <b>{spins}</b>\nПобед: <b>{wins}</b>\nУдача: <b>{rate}</b>\nДонат: <b>{user['stars_spent']} ⭐</b>")
    try: await cb.message.edit_text(text, reply_markup=kb_back())
    except: pass
    await cb.answer()

@dp.callback_query(F.data == "top")
async def cb_top(cb: CallbackQuery, db: Database):
    rows = await db.leaderboard(10)
    lines = [f"▫️ <b>{e(r['first_name'] or r['username'])}</b>: {r['wins']} побед" for r in rows]
    text = f"<b>Топ игроков</b>\n<code>{_div()}</code>\n" + ("\n".join(lines) if lines else "Пока пусто")
    try: await cb.message.edit_text(text, reply_markup=kb_back())
    except: pass
    await cb.answer()

@dp.callback_query(F.data == "about")
async def cb_about(cb: CallbackQuery):
    lines = [f"{p['ri']} {p['emoji']} <b>{e(p['name'])}</b> ({round(p['weight']/TOTAL_WEIGHT*100, 1)}%)" for p in PRIZES if p['key'] != 'nothing']
    text = f"<b>Призы и шансы</b>\n<code>{_div()}</code>\n\n" + "\n".join(lines)
    try: await cb.message.edit_text(text, reply_markup=kb_back())
    except: pass
    await cb.answer()

# OWNER HANDLERS (Simplified for brevity, similar to reference)
@dp.callback_query(F.data == "owner_panel")
async def cb_owner_panel(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id): await cb.answer("⛔ Доступ запрещён", show_alert=True); return
    users, spins, stars = await db.total_users(), await db.total_spins(), await db.total_stars()
    text = (f"<b>Панель управления</b>\nАптайм: {_uptime()}\n<code>{_div()}</code>\n"
            f"Игроков: {users}\nСпинов: {spins}\nЗвёзд: {stars} ⭐\n<code>{_div()}</code>")
    try: await cb.message.edit_text(text, reply_markup=kb_owner())
    except: pass
    await cb.answer()

@dp.callback_query(F.data == "own_demo")
async def cb_own_demo(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id): return
    global_state.DEMO_MODE = not global_state.DEMO_MODE
    await cb.answer(f"Демо: {'ВКЛ' if global_state.DEMO_MODE else 'ВЫКЛ'}", show_alert=True)
    await cb_owner_panel(cb, db)

@dp.callback_query(F.data == "own_gifts")
async def cb_own_gifts(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id): return
    global_state.SEND_GIFTS = not global_state.SEND_GIFTS
    await cb.answer(f"Подарки: {'ВКЛ' if global_state.SEND_GIFTS else 'ВЫКЛ'}", show_alert=True)
    await cb_owner_panel(cb, db)

@dp.callback_query(F.data == "own_maint")
async def cb_own_maint(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id): return
    global_state.MAINTENANCE_MODE = not global_state.MAINTENANCE_MODE
    await cb.answer(f"Тех-режим: {'ВКЛ' if global_state.MAINTENANCE_MODE else 'ВЫКЛ'}", show_alert=True)
    await cb_owner_panel(cb, db)

@dp.callback_query(F.data == "own_testpay")
async def cb_own_testpay(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id): return
    global_state.OWNER_TEST_PAY = not global_state.OWNER_TEST_PAY
    await cb.answer(f"Тест оплаты: {'ВКЛ' if global_state.OWNER_TEST_PAY else 'ВЫКЛ'}", show_alert=True)
    await cb_owner_panel(cb, db)

@dp.callback_query(F.data == "own_reload_gifts")
async def cb_own_reload_gifts(cb: CallbackQuery):
    if not is_owner(cb.from_user.id): return
    for p in PRIZES: p["gift_id"] = None
    await populate_gift_ids()
    await cb.answer("✅ Gift IDs обновлены!", show_alert=True)

@dp.message(Command("broadcast"))
async def cmd_broadcast(msg: Message, db: Database):
    if not is_owner(msg.from_user.id): return
    parts = msg.text.split(maxsplit=1)
    if len(parts) < 2: await msg.answer("Текст рассылки?"); return
    ids = await db.all_user_ids()
    for uid in ids:
        try: await bot.send_message(uid, f"📢 <b>Рассылка:</b>\n\n{parts[1]}")
        except: pass
        await asyncio.sleep(0.05)
    await msg.answer("✅ Рассылка завершена")

@dp.message(Command("refund"))
async def cmd_refund(msg: Message, db: Database):
    if not is_owner(msg.from_user.id): return
    parts = msg.text.split(maxsplit=1)
    if len(parts) < 2: await msg.answer("charge_id?"); return
    charge_id = parts[1].strip()
    p = await db.get_payment(charge_id)
    if not p or p['refunded']: await msg.answer("❌ Ошибка"); return
    if await api_refund_stars(p['user_id'], charge_id):
        await db.mark_refunded(charge_id); await msg.answer("✅ Рефанд выполнен")
    else: await msg.answer("❌ Ошибка API")

def setup_dispatcher() -> Dispatcher: return dp

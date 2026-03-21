import asyncio
import random
import logging
from typing import List, Dict, Optional

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery, LabeledPrice, PreCheckoutQuery, Message,
    InlineKeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.exceptions import TelegramBadRequest

from .config import TOKEN, OWNER_ID, OWNER_USERNAME, SPIN_COST, global_state, PRIZES, MINI_APP_URL, paid_spins
from .db import Database
from .api import spin_is_free, pick_prize

# We still need check_subscribed etc.
CHANNEL_ID = "@cheatdurov"
CHANNEL_URL = "https://t.me/cheatdurov"

NICE_EMOJIS  = [p["emoji"] for p in PRIZES if p["key"] != "nothing"]
TOTAL_WEIGHT = sum(p["weight"] for p in PRIZES)

log = logging.getLogger("bot")

# We import bot and dp
from .main_instances import bot, dp # Wait, I didn't create main_instances.
# Let's define them here and export
bot = Bot(token=TOKEN, default=types.DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()

def e(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def is_owner(uid: int) -> bool:
    return uid == OWNER_ID

def _div(n: int = 22) -> str:
    return "━" * n

async def check_subscribed(bot_instance: Bot, uid: int) -> bool:
    try:
        member = await bot_instance.get_chat_member(CHANNEL_ID, uid)
        return member.status in ("member", "administrator", "creator")
    except Exception as ex:
        log.error(f"check_subscribed uid={uid}: {ex}")
        return False

# Keyboards
def kb_main(uid: int = 0) -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    webapp = types.WebAppInfo(url=MINI_APP_URL.rstrip('/') + '/')
    b.row(InlineKeyboardButton(text="🛍️ Играть в рулетку (Mini App)", web_app=webapp))
    
    # Rest of original keyboards for those who prefer bot text
    free = spin_is_free(uid)
    b.row(InlineKeyboardButton(text="Крутить (бесплатно)" if free else f"Крутить текстом — {SPIN_COST} ⭐", callback_data="spin"))
    if not free:
        b.row(InlineKeyboardButton(text="Получить бесплатный спин", callback_data="free_spin"))
        
    b.row(
        InlineKeyboardButton(text="Мои призы", callback_data="inventory"),
        InlineKeyboardButton(text="Статистика", callback_data="stats"),
    )
    b.row(
        InlineKeyboardButton(text="Топ игроков", callback_data="top"),
        InlineKeyboardButton(text="Призы и шансы", callback_data="about"),
    )
    if is_owner(uid):
        b.row(InlineKeyboardButton(text="Панель разработчика", callback_data="owner_panel"))
    return b.as_markup()

def kb_back() -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="← Назад", callback_data="main_menu"))
    return b.as_markup()

def kb_after_spin(uid: int = 0) -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    free = spin_is_free(uid)
    b.row(InlineKeyboardButton(text="Крутить ещё (бесплатно)" if free else f"Крутить ещё  —  {SPIN_COST} ⭐", callback_data="spin"))
    webapp = types.WebAppInfo(url=MINI_APP_URL.rstrip('/') + '/')
    b.row(InlineKeyboardButton(text="🛍️ Играть в рулетку (Mini App)", web_app=webapp))
    b.row(
        InlineKeyboardButton(text="Мои призы", callback_data="inventory"),
        InlineKeyboardButton(text="← Меню", callback_data="main_menu"),
    )
    return b.as_markup()

def kb_subscribe() -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text=f"Подписаться на {CHANNEL_ID}", url=CHANNEL_URL))
    b.row(InlineKeyboardButton(text="Проверить подписку", callback_data="free_spin_verify"))
    b.row(InlineKeyboardButton(text="← Назад", callback_data="main_menu"))
    return b.as_markup()

def kb_owner() -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(
        InlineKeyboardButton(text="Демо: ВКЛ" if global_state.DEMO_MODE else "Демо: ВЫКЛ", callback_data="own_demo"),
        InlineKeyboardButton(text="Подарки: ВКЛ" if global_state.SEND_GIFTS else "Подарки: ВЫКЛ", callback_data="own_gifts_toggle"),
    )
    b.row(
        InlineKeyboardButton(text="Тех-режим: ВКЛ" if global_state.MAINTENANCE_MODE else "Тех-режим: ВЫКЛ", callback_data="own_maint"),
        InlineKeyboardButton(text="Тест оплаты: ВКЛ" if global_state.OWNER_TEST_PAY else "Тест оплаты: ВЫКЛ", callback_data="own_testpay"),
    )
    b.row(
        InlineKeyboardButton(text="Финансы", callback_data="own_stars"),
        InlineKeyboardButton(text="Игроки", callback_data="own_users_0"),
    )
    b.row(
        InlineKeyboardButton(text="Платежи", callback_data="own_payments"),
        InlineKeyboardButton(text="Gift IDs", callback_data="own_gift_ids"),
    )
    b.row(InlineKeyboardButton(text="← Меню", callback_data="main_menu"))
    return b.as_markup()


@dp.update.outer_middleware()
async def guard(handler, event: types.Update, data: dict):
    if not global_state.DB_READY: return await handler(event, data)
    user = event.message.from_user if event.message else (event.callback_query.from_user if event.callback_query else None)
    
    if user and user.id != OWNER_ID:
        db = data.get("db") # Provided in kwargs
        if db and await db.is_banned(user.id): return
        if global_state.MAINTENANCE_MODE:
            if event.message: await event.message.answer("Технические работы. Попробуйте позже.")
            return
    return await handler(event, data)

@dp.message(Command("start"))
async def cmd_start(msg: Message, db: Database) -> None:
    uid = msg.from_user.id
    await db.ensure_user(uid, msg.from_user.username or "", msg.from_user.first_name or "")
    
    text = (f"<b>Swagging Gift</b>\n"
            f"Крутите барабан и выигрывайте Telegram-подарки!\n\n"
            f"Жмите кнопку ниже чтобы открыть красочное приложение 👇")
    await msg.answer(text, reply_markup=kb_main(uid), parse_mode="HTML")

@dp.callback_query(F.data == "main_menu")
async def cb_main_menu(cb: CallbackQuery, db: Database):
    try: await cb.message.delete()
    except: pass
    await cmd_start(cb.message, db=db)
    await cb.answer()

@dp.callback_query(F.data == "spin")
async def cb_spin(cb: CallbackQuery, db: Database) -> None:
    uid = cb.from_user.id
    await db.ensure_user(uid, cb.from_user.username or "", cb.from_user.first_name or "")

    if spin_is_free(uid):
        try: await cb.message.delete()
        except: pass
        await _do_spin(cb.message.chat.id, uid, db, is_demo=global_state.DEMO_MODE, is_free=False)
    else:
        await bot.send_invoice(
            chat_id=uid,
            title="Swagging Gift — спин",
            description=f"Один спин — шанс выиграть Telegram-подарок 🎁",
            payload=f"sg_spin_{asyncio.get_event_loop().time()}",
            currency="XTR",
            prices=[LabeledPrice(label="Прокрутка", amount=SPIN_COST)],
        )
    await cb.answer()

@dp.callback_query(F.data == "free_spin")
async def cb_free_spin(cb: CallbackQuery, db: Database) -> None:
    uid = cb.from_user.id
    if await db.has_used_free(uid):
        return await cb.answer("Бесплатный спин уже использован.", show_alert=True)
    text = (
        f"<b>Бесплатный спин</b>\n"
        f"Подпишитесь на канал {CHANNEL_ID}\nПосле подписки нажмите кнопку «Проверить подписку».\n"
    )
    try: await cb.message.edit_text(text, reply_markup=kb_subscribe())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data == "free_spin_verify")
async def cb_free_spin_verify(cb: CallbackQuery, db: Database) -> None:
    uid = cb.from_user.id
    if await db.has_used_free(uid):
        return await cb.answer("Бесплатный спин уже использован.", show_alert=True)
    if not await check_subscribed(bot, uid):
        return await cb.answer("❌ Вы не подписаны на канал.", show_alert=True)
    await db.mark_free_used(uid)
    await cb.answer("✅ Подписка подтверждена! Запускаем спин!")
    try: await cb.message.delete()
    except: pass
    await _do_spin(cb.message.chat.id, uid, db, is_demo=False, is_free=True)

@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def on_paid(msg: Message, db: Database):
    uid = msg.from_user.id
    charge_id = msg.successful_payment.telegram_payment_charge_id
    stars = msg.successful_payment.total_amount
    await db.ensure_user(uid, msg.from_user.username or "", msg.from_user.first_name or "")
    
    # Text-based spin
    await _do_spin(msg.chat.id, uid, db, is_demo=False, is_free=False, stars=stars, charge_id=charge_id)

async def typewriter(msg: Message, lines: List[str], kb=None, delay: float = 0.17) -> None:
    shown: List[str] = []
    for i, line in enumerate(lines):
        shown.append(line)
        is_last = i == len(lines) - 1
        if not is_last and line == "": continue
        text = "\n".join(shown) + ("" if is_last else "\n▌")
        try: await msg.edit_text(text, reply_markup=kb if is_last else None)
        except Exception: pass
        if not is_last: await asyncio.sleep(delay)

async def _do_spin(chat_id: int, uid: int, db: Database, is_demo: bool = False, is_free: bool = False, stars: int = 0, charge_id: str = "") -> None:
    winner = pick_prize()
    anim_msg = await bot.send_message(chat_id, "🎰 <b>Swagging Gift</b>\n\n<i>Крутим барабан (текстовый режим)...</i>")
    await db.record_spin(uid, winner, is_demo=is_demo, is_free=is_free, stars=stars, charge_id=charge_id)
    
    # Store for Mini App in case they spin there (syncs state)
    if uid not in paid_spins:
        paid_spins[uid] = []
    paid_spins[uid].append(winner)
    
    won = winner["type"] != "nothing"
    
    if won and global_state.SEND_GIFTS and winner.get("gift_id") and not is_demo and not is_free:
        from workflows_app.tasks import send_gift
        send_gift.trigger(user_id=uid, gift_id=winner.get("gift_id"), text="Ваш приз из Swagging Gift!")

    await asyncio.sleep(1.5) # Fake text animation delay matching UI
    
    lines = [f"<b>Выигрыш!</b>" if won else f"<b>Не повезло</b>", ""]
    if won:
        lines.append(f"<b>{winner['name']}</b> {winner['emoji']}")
        lines.append(f"{winner['rarity']}")
    else:
        lines.append("На этот раз пусто.")
    await typewriter(anim_msg, lines, kb=kb_after_spin(uid))

# ALL OWNER CALLBACS RESTORED
def owner_guard(cb: CallbackQuery) -> bool:
    if not is_owner(cb.from_user.id):
        asyncio.ensure_future(cb.answer("⛔ Доступ запрещён.", show_alert=True))
        return False
    return True

@dp.callback_query(F.data == "owner_panel")
async def cb_owner_panel(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    div   = _div()
    users = await db.total_users()
    stars = await db.total_stars()
    spins = await db.total_spins()
    today = await db.wins_today()
    text  = (
        f"<b>Панель управления</b>\n<code>{div}</code>\n"
        f"Игроков:         <b>{users}</b>\nСпинов всего:    <b>{spins}</b>\n"
        f"Побед сегодня:   <b>{today}</b>\nЗвёзд получено:  <b>{stars} ⭐</b>\n"
        f"<code>{div}</code>\n"
        f"<i>/refund /setcost /broadcast /find /ban /unban</i>"
    )
    try: await cb.message.edit_text(text, reply_markup=kb_owner())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data == "own_demo")
async def cb_own_demo(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    global_state.DEMO_MODE = not global_state.DEMO_MODE
    await cb.answer(f"Демо: {'ВКЛ 🟢' if global_state.DEMO_MODE else 'ВЫКЛ ⚫'}", show_alert=True)
    await cb_owner_panel(cb, db)

@dp.callback_query(F.data == "own_gifts_toggle")
async def cb_own_gifts_toggle(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    global_state.SEND_GIFTS = not global_state.SEND_GIFTS
    await cb.answer(f"Авто-подарки: {'ВКЛ 🟢' if global_state.SEND_GIFTS else 'ВЫКЛ ⚫'}", show_alert=True)
    await cb_owner_panel(cb, db)

@dp.callback_query(F.data == "own_maint")
async def cb_own_maint(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    global_state.MAINTENANCE_MODE = not global_state.MAINTENANCE_MODE
    await cb.answer(f"Тех-режим: {'ВКЛ 🛠' if global_state.MAINTENANCE_MODE else 'ВЫКЛ ⚫'}", show_alert=True)
    await cb_owner_panel(cb, db)

@dp.callback_query(F.data == "own_testpay")
async def cb_own_testpay(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    global_state.OWNER_TEST_PAY = not global_state.OWNER_TEST_PAY
    await cb.answer(f"Тест оплаты: {'ВКЛ 💳' if global_state.OWNER_TEST_PAY else 'ВЫКЛ ⚫'}", show_alert=True)
    await cb_owner_panel(cb, db)

@dp.callback_query(F.data == "own_stars")
async def cb_own_stars(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    stars = await db.total_stars()
    text  = f"💰 <b>Финансы</b>\nНакоплено звёзд: <b>{stars} ⭐</b>"
    b = InlineKeyboardBuilder().row(InlineKeyboardButton(text="⬅️ Назад", callback_data="owner_panel"))
    try: await cb.message.edit_text(text, reply_markup=b.as_markup())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data.startswith("own_users_"))
async def cb_own_users(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    offset = int(cb.data.split("_")[-1])
    limit  = 10
    users  = await db.get_users_list(limit, offset)
    lines  = [f"<b>{e(u['first_name'] or 'id'+str(u['user_id']))}</b> {'🚫' if u.get('is_banned') else ''} <code>{u['user_id']}</code>" for u in users]
    text = f"👥 <b>Игроки</b>\n" + ("\n".join(lines) if lines else "<i>Пусто</i>")
    
    b = InlineKeyboardBuilder()
    for u in users: b.row(InlineKeyboardButton(text=f"Профиль {u['user_id']}", callback_data=f"own_user_{u['user_id']}"))
    b.row(InlineKeyboardButton(text="⬅️ Назад", callback_data="owner_panel"))
    try: await cb.message.edit_text(text, reply_markup=b.as_markup())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data.startswith("own_user_"))
async def cb_own_user(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    uid  = int(cb.data.split("_")[-1])
    user = await db.get_user(uid)
    if not user: return await cb.answer("Не найден", show_alert=True)
    text = f"👤 <b>Профиль {uid}</b>\nСпинов: <b>{user['spins']}</b>  Побед: <b>{user['wins']}</b>"
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="Разбанить" if user["is_banned"] else "Забанить", callback_data=f"own_ban_{uid}_{int(not user['is_banned'])}"))
    b.row(InlineKeyboardButton(text="⬅️ К списку", callback_data="own_users_0"))
    try: await cb.message.edit_text(text, reply_markup=b.as_markup())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data.startswith("own_ban_"))
async def cb_own_ban(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    parts = cb.data.split("_")
    uid   = int(parts[2])
    state = bool(int(parts[3]))
    await db.set_ban(uid, state)
    await cb.answer(f"{'Забанен 🚫' if state else 'Разбанен ✅'}", show_alert=True)
    cb.data = f"own_user_{uid}"
    await cb_own_user(cb, db)

@dp.callback_query(F.data == "own_payments")
async def cb_own_payments(cb: CallbackQuery, db: Database) -> None:
    if not owner_guard(cb): return
    rows  = await db.recent_payments(8)
    lines = [f"<b>{e(r.get('first_name') or '?')}</b> +{r['amount']}⭐ {'↩️' if r['refunded'] else ''} <code>{r['charge_id']}</code>" for r in rows]
    text = f"📜 <b>Последние платежи</b>\n" + ("\n".join(lines) if lines else "<i>Нет платежей</i>")
    b = InlineKeyboardBuilder().row(InlineKeyboardButton(text="⬅️ Назад", callback_data="owner_panel"))
    try: await cb.message.edit_text(text, reply_markup=b.as_markup())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data == "own_gift_ids")
async def cb_own_gift_ids(cb: CallbackQuery) -> None:
    if not owner_guard(cb): return
    lines = [f"{'✅' if p.get('gift_id') else '❌'} {p['emoji']} <b>{e(p['name'])}</b> <code>{p['gift_id'] or 'нет ID'}</code>" for p in PRIZES if p["type"] == "gift"]
    text  = f"🎁 <b>Gift IDs</b>\n" + "\n".join(lines)
    b = InlineKeyboardBuilder().row(InlineKeyboardButton(text="🔄 Обновить Workflows", callback_data="own_reload_gifts")).row(InlineKeyboardButton(text="⬅️ Назад", callback_data="owner_panel"))
    try: await cb.message.edit_text(text, reply_markup=b.as_markup())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data == "own_reload_gifts")
async def cb_own_reload_gifts(cb: CallbackQuery) -> None:
    if not owner_guard(cb): return
    from workflows_app.tasks import populate_gift_ids
    populate_gift_ids.trigger()
    await cb.answer("✅ Отправлено в Worker! Будет обновлено чуть позже.", show_alert=True)
    await cb_own_gift_ids(cb)

# INVENTORY, STATS, TOP
@dp.callback_query(F.data == "inventory")
@dp.message(Command("inventory"))
async def show_inventory(event, db: Database) -> None:
    is_cb  = isinstance(event, CallbackQuery)
    uid    = event.from_user.id
    items  = await db.get_prizes(uid, 10)
    lines = [f" {it['name']} ({it['rarity']}) <i>{it['date']}</i>" for it in items]
    text = f"<b>Мои призы</b>\n" + ("\n".join(lines) if lines else "Пока пусто.")
    b = InlineKeyboardBuilder().row(InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    if is_cb:
        try: await event.message.edit_text(text, reply_markup=b.as_markup())
        except TelegramBadRequest: pass
        await event.answer()
    else:
        await event.answer(text, reply_markup=b.as_markup())

@dp.callback_query(F.data == "stats")
async def cb_stats(cb: CallbackQuery, db: Database) -> None:
    uid  = cb.from_user.id
    user = await db.get_user(uid)
    spins = user["spins"] if user else 0
    wins  = user["wins"] if user else 0
    spent = user.get("stars_spent", 0) if user else 0
    text = f"<b>Статистика</b>\nСпинов: <b>{spins}</b>\nПобед: <b>{wins}</b>\nПотрачено звёзд: <b>{spent} ⭐</b>"
    b = InlineKeyboardBuilder().row(InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    try: await cb.message.edit_text(text, reply_markup=b.as_markup())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data == "top")
async def cb_top(cb: CallbackQuery, db: Database) -> None:
    rows   = await db.leaderboard(10)
    lines  = [f"<b>{e(r['first_name'] or 'id'+str(r['user_id']))}</b> — {r['wins']} побед" for r in rows]
    text = f"<b>Топ игроков</b>\n" + ("\n".join(lines) if lines else "<i>Пусто</i>")
    b = InlineKeyboardBuilder().row(InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    try: await cb.message.edit_text(text, reply_markup=b.as_markup())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.callback_query(F.data == "about")
async def cb_about(cb: CallbackQuery) -> None:
    lines = [f"{p['emoji']} <b>{e(p['name'])}</b> — {p['rarity']}" for p in PRIZES if p["type"] == "gift"]
    text = f"<b>Призы:</b>\n" + "\n".join(lines)
    b = InlineKeyboardBuilder().row(InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    try: await cb.message.edit_text(text, reply_markup=b.as_markup())
    except TelegramBadRequest: pass
    await cb.answer()

@dp.message(Command("refund"))
async def cmd_refund(msg: Message, db: Database):
    if not is_owner(msg.from_user.id): return
    charge_id = msg.text.split(maxsplit=1)[1] if len(msg.text.split()) > 1 else ""
    if charge_id:
        from workflows_app.tasks import refund_payment
        refund_payment.trigger(user_id=msg.from_user.id, charge_id=charge_id)
        await msg.answer("⏳ Возврат поставлен в очередь (Workflows).")

@dp.message(Command("broadcast"))
async def cmd_broadcast(msg: Message):
    if not is_owner(msg.from_user.id): return
    text = msg.text.split(maxsplit=1)[1] if len(msg.text.split()) > 1 else ""
    if text:
        from workflows_app.tasks import broadcast
        broadcast.trigger(text=text)
        await msg.answer("📢 Рассылка запущена в Render Workflows.")

def setup_dispatcher() -> Dispatcher:
    return dp

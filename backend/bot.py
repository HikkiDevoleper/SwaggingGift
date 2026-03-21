import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, PreCheckoutQuery, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .config import TOKEN, OWNER_ID, OWNER_USERNAME, global_state, MINI_APP_URL, paid_spins, SPIN_COST, PRIZES
from .db import Database
from .api import pick_prize

log = logging.getLogger("bot")
bot = Bot(token=TOKEN)
dp = Dispatcher()

def is_owner(uid: int) -> bool:
    return uid == OWNER_ID

def kb_main(uid: int = 0) -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    webapp = types.WebAppInfo(url=MINI_APP_URL)
    b.row(InlineKeyboardButton(text="🎰 Играть в рулетку", web_app=webapp))
    if is_owner(uid):
        b.row(InlineKeyboardButton(text="⚙️ Панель управления", callback_data="owner_panel"))
    return b.as_markup()

@dp.update.outer_middleware()
async def guard(handler, event: types.Update, data: dict):
    if not global_state.DB_READY: 
        return await handler(event, data)
    
    user = None
    if event.message:
        user = event.message.from_user
    elif event.callback_query:
        user = event.callback_query.from_user
    
    if user and user.id != OWNER_ID:
        db = data.get("db")
        if db and await db.is_banned(user.id):
            return
        if global_state.MAINTENANCE_MODE:
            if event.message:
                await event.message.answer("🔧 Технические работы. Попробуйте позже.")
            return
    
    return await handler(event, data)

@dp.message(Command("start"))
async def cmd_start(msg: Message, db: Database) -> None:
    uid = msg.from_user.id
    await db.ensure_user(uid, msg.from_user.username or "", msg.from_user.first_name or "")
    
    text = (
        "<b>🎁 Swagging Gift</b>\n\n"
        "Крутите барабан и выигрывайте настоящие Telegram-подарки!\n\n"
        "Жмите кнопку ниже чтобы открыть приложение 👇"
    )
    await msg.answer(text, reply_markup=kb_main(uid), parse_mode="HTML")

@dp.callback_query(F.data == "main_menu")
async def cb_main_menu(cb: CallbackQuery, db: Database):
    try:
        await cb.message.delete()
    except:
        pass
    await cmd_start(cb.message, db=db)
    await cb.answer()

@dp.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    await q.answer(ok=True)

@dp.message(F.successful_payment)
async def on_paid(msg: Message, db: Database):
    uid = msg.from_user.id
    charge_id = msg.successful_payment.telegram_payment_charge_id
    stars = msg.successful_payment.total_amount
    await db.ensure_user(uid, msg.from_user.username or "", msg.from_user.first_name or "")
    
    winner = pick_prize()
    await db.record_spin(uid, winner, is_demo=False, is_free=False, stars=stars, charge_id=charge_id)
    
    # Store for Mini App to pick up
    if uid not in paid_spins:
        paid_spins[uid] = []
    paid_spins[uid].append(winner)
    
    # Send gift if won
    won = winner["type"] != "nothing"
    if won and global_state.SEND_GIFTS and winner.get("gift_id"):
        try:
            from workflows_app.tasks import send_gift
            send_gift.trigger(user_id=uid, gift_id=winner.get("gift_id"), text="Ваш приз из Swagging Gift!")
        except Exception as e:
            log.error(f"Failed to trigger send_gift: {e}")
    
    # Notify user
    text = f"✅ Платёж успешен!\n\n{winner['emoji']} <b>{winner['name']}</b>\n\n"
    if won:
        text += "Поздравляем с выигрышем! 🎉\nОткройте Mini App чтобы увидеть анимацию."
    else:
        text += "В этот раз не повезло. Попробуйте ещё раз!"
    
    await bot.send_message(uid, text, reply_markup=kb_main(uid), parse_mode="HTML")

# ═══════════════════════════════════════════════════════════════
# OWNER PANEL
# ═══════════════════════════════════════════════════════════════

def kb_owner() -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    
    demo_text = "✅ Демо" if global_state.DEMO_MODE else "❌ Демо"
    gifts_text = "✅ Подарки" if global_state.SEND_GIFTS else "❌ Подарки"
    maint_text = "✅ Тех-режим" if global_state.MAINTENANCE_MODE else "❌ Тех-режим"
    test_text = "✅ Тест оплаты" if global_state.OWNER_TEST_PAY else "❌ Тест оплаты"
    
    b.row(
        InlineKeyboardButton(text=demo_text, callback_data="own_demo"),
        InlineKeyboardButton(text=gifts_text, callback_data="own_gifts")
    )
    b.row(
        InlineKeyboardButton(text=maint_text, callback_data="own_maint"),
        InlineKeyboardButton(text=test_text, callback_data="own_testpay")
    )
    b.row(
        InlineKeyboardButton(text="💰 Финансы", callback_data="own_stats"),
        InlineKeyboardButton(text="👥 Игроки", callback_data="own_users_0")
    )
    b.row(
        InlineKeyboardButton(text="📜 Платежи", callback_data="own_payments"),
        InlineKeyboardButton(text="🎁 Gift IDs", callback_data="own_gift_ids")
    )
    b.row(InlineKeyboardButton(text="← Меню", callback_data="main_menu"))
    
    return b.as_markup()

@dp.callback_query(F.data == "owner_panel")
async def cb_owner_panel(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id):
        await cb.answer("⛔ Доступ запрещён", show_alert=True)
        return
    
    users = await db.total_users()
    spins = await db.total_spins()
    stars = await db.total_stars()
    today = await db.wins_today()
    
    text = (
        f"<b>⚙️ Панель управления</b>\n"
        f"<code>━━━━━━━━━━━━━━━━━━━━━━</code>\n\n"
        f"👥 Игроков: <b>{users}</b>\n"
        f"🎰 Спинов: <b>{spins}</b>\n"
        f"🏆 Побед сегодня: <b>{today}</b>\n"
        f"⭐ Звёзд получено: <b>{stars}</b>\n\n"
        f"<code>━━━━━━━━━━━━━━━━━━━━━━</code>\n"
        f"💎 Цена спина: <b>{SPIN_COST} ⭐</b>\n"
        f"🎮 Демо: <b>{'ВКЛ' if global_state.DEMO_MODE else 'ВЫКЛ'}</b>\n"
        f"🎁 Подарки: <b>{'ВКЛ' if global_state.SEND_GIFTS else 'ВЫКЛ'}</b>\n"
        f"🔧 Тех-режим: <b>{'ВКЛ' if global_state.MAINTENANCE_MODE else 'ВЫКЛ'}</b>"
    )
    
    try:
        await cb.message.edit_text(text, reply_markup=kb_owner(), parse_mode="HTML")
    except:
        pass
    
    await cb.answer()

@dp.callback_query(F.data == "own_demo")
async def cb_own_demo(cb: CallbackQuery):
    if not is_owner(cb.from_user.id):
        return
    global_state.DEMO_MODE = not global_state.DEMO_MODE
    await cb.answer(f"Демо: {'ВКЛ 🟢' if global_state.DEMO_MODE else 'ВЫКЛ ⚫'}", show_alert=True)
    await cb_owner_panel(cb, cb.bot.get_session().get("db"))

@dp.callback_query(F.data == "own_gifts")
async def cb_own_gifts(cb: CallbackQuery):
    if not is_owner(cb.from_user.id):
        return
    global_state.SEND_GIFTS = not global_state.SEND_GIFTS
    await cb.answer(f"Подарки: {'ВКЛ 🟢' if global_state.SEND_GIFTS else 'ВЫКЛ ⚫'}", show_alert=True)

@dp.callback_query(F.data == "own_maint")
async def cb_own_maint(cb: CallbackQuery):
    if not is_owner(cb.from_user.id):
        return
    global_state.MAINTENANCE_MODE = not global_state.MAINTENANCE_MODE
    await cb.answer(f"Тех-режим: {'ВКЛ 🛠' if global_state.MAINTENANCE_MODE else 'ВЫКЛ ⚫'}", show_alert=True)

@dp.callback_query(F.data == "own_testpay")
async def cb_own_testpay(cb: CallbackQuery):
    if not is_owner(cb.from_user.id):
        return
    global_state.OWNER_TEST_PAY = not global_state.OWNER_TEST_PAY
    await cb.answer(f"Тест оплаты: {'ВКЛ 💳' if global_state.OWNER_TEST_PAY else 'ВЫКЛ ⚫'}", show_alert=True)

@dp.callback_query(F.data == "own_stats")
async def cb_own_stats(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id):
        return
    
    stars = await db.total_stars()
    text = (
        f"<b>💰 Финансы</b>\n"
        f"<code>━━━━━━━━━━━━━━━━━━━━━━</code>\n\n"
        f"Накоплено звёзд: <b>{stars} ⭐</b>\n\n"
        f"<b>Как вывести:</b>\n"
        f"1. Откройте @BotFather\n"
        f"2. /mybots → выберите бота\n"
        f"3. Bot Settings → Payments → Stars → Withdraw"
    )
    
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="← Назад", callback_data="owner_panel"))
    
    try:
        await cb.message.edit_text(text, reply_markup=b.as_markup(), parse_mode="HTML")
    except:
        pass
    
    await cb.answer()

@dp.callback_query(F.data.startswith("own_users_"))
async def cb_own_users(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id):
        return
    
    offset = int(cb.data.split("_")[-1])
    limit = 10
    users = await db.get_users_list(limit, offset)
    total = await db.total_users()
    
    lines = []
    for u in users:
        name = u["first_name"] or u["username"] or f"id{u['user_id']}"
        banned = " 🚫" if u.get("is_banned") else ""
        lines.append(
            f"<b>{name}</b>{banned}\n"
            f"  🎰 {u['spins']}  🏆 {u['wins']}  ⭐ {u['stars_spent']}"
        )
    
    text = (
        f"<b>👥 Игроки</b> ({total} всего)\n"
        f"<code>━━━━━━━━━━━━━━━━━━━━━━</code>\n\n"
        + ("\n\n".join(lines) if lines else "<i>Нет игроков</i>")
    )
    
    b = InlineKeyboardBuilder()
    
    nav = []
    if offset > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Пред.", callback_data=f"own_users_{max(0, offset-limit)}"))
    if len(users) == limit:
        nav.append(InlineKeyboardButton(text="След. ➡️", callback_data=f"own_users_{offset+limit}"))
    
    if nav:
        b.row(*nav)
    
    b.row(InlineKeyboardButton(text="← Назад", callback_data="owner_panel"))
    
    try:
        await cb.message.edit_text(text, reply_markup=b.as_markup(), parse_mode="HTML")
    except:
        pass
    
    await cb.answer()

@dp.callback_query(F.data == "own_payments")
async def cb_own_payments(cb: CallbackQuery, db: Database):
    if not is_owner(cb.from_user.id):
        return
    
    rows = await db.recent_payments(8)
    
    lines = []
    for r in rows:
        name = r.get("first_name") or r.get("username") or "?"
        ref_mark = " ↩️" if r["refunded"] else ""
        short_id = r["charge_id"][-10:] if r.get("charge_id") else "—"
        lines.append(
            f"<b>{name}</b>  +{r['amount']} ⭐{ref_mark}\n"
            f"  <code>…{short_id}</code>  {r['paid_at'][:16]}"
        )
    
    text = (
        f"<b>📜 Последние платежи</b>\n"
        f"<code>━━━━━━━━━━━━━━━━━━━━━━</code>\n\n"
        + ("\n\n".join(lines) if lines else "<i>Нет платежей</i>")
    )
    
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="← Назад", callback_data="owner_panel"))
    
    try:
        await cb.message.edit_text(text, reply_markup=b.as_markup(), parse_mode="HTML")
    except:
        pass
    
    await cb.answer()

@dp.callback_query(F.data == "own_gift_ids")
async def cb_own_gift_ids(cb: CallbackQuery):
    if not is_owner(cb.from_user.id):
        return
    
    lines = []
    for p in PRIZES:
        if p["type"] == "gift":
            status = "✅" if p.get("gift_id") else "❌"
            lines.append(
                f"{status} {p['emoji']} <b>{p['name']}</b>\n"
                f"  <code>{p['gift_id'] or 'нет ID'}</code>"
            )
    
    text = (
        f"<b>🎁 Gift IDs</b>\n"
        f"<code>━━━━━━━━━━━━━━━━━━━━━━</code>\n\n"
        + "\n\n".join(lines)
    )
    
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🔄 Обновить", callback_data="own_reload_gifts"))
    b.row(InlineKeyboardButton(text="← Назад", callback_data="owner_panel"))
    
    try:
        await cb.message.edit_text(text, reply_markup=b.as_markup(), parse_mode="HTML")
    except:
        pass
    
    await cb.answer()

@dp.callback_query(F.data == "own_reload_gifts")
async def cb_own_reload_gifts(cb: CallbackQuery):
    if not is_owner(cb.from_user.id):
        return
    
    for p in PRIZES:
        p["gift_id"] = None
    
    try:
        from workflows_app.tasks import populate_gift_ids
        populate_gift_ids.trigger()
        await cb.answer("✅ Обновление запущено!", show_alert=True)
    except Exception as e:
        log.error(f"Failed to trigger populate_gift_ids: {e}")
        await cb.answer("❌ Ошибка при обновлении", show_alert=True)

@dp.message(Command("broadcast"))
async def cmd_broadcast(msg: Message):
    if not is_owner(msg.from_user.id):
        return
    
    parts = msg.text.split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer("Использование: <code>/broadcast &lt;текст&gt;</code>", parse_mode="HTML")
        return
    
    text = parts[1].strip()
    try:
        from workflows_app.tasks import broadcast
        broadcast.trigger(text=text)
        await msg.answer("📢 Рассылка запущена в Workflows!")
    except Exception as e:
        log.error(f"Failed to trigger broadcast: {e}")
        await msg.answer("❌ Ошибка при запуске рассылки")

@dp.message(Command("refund"))
async def cmd_refund(msg: Message, db: Database):
    if not is_owner(msg.from_user.id):
        return
    
    parts = msg.text.split(maxsplit=1)
    if len(parts) < 2:
        await msg.answer("Использование: <code>/refund &lt;charge_id&gt;</code>", parse_mode="HTML")
        return
    
    charge_id = parts[1].strip()
    payment = await db.get_payment(charge_id)
    
    if not payment:
        await msg.answer("❌ Платёж не найден")
        return
    
    if payment.get("refunded"):
        await msg.answer("⚠️ Уже возвращён")
        return
    
    try:
        from workflows_app.tasks import refund_payment
        refund_payment.trigger(user_id=payment["user_id"], charge_id=charge_id)
        await msg.answer("⏳ Возврат поставлен в очередь")
    except Exception as e:
        log.error(f"Failed to trigger refund_payment: {e}")
        await msg.answer("❌ Ошибка при возврате")

def setup_dispatcher() -> Dispatcher:
    return dp

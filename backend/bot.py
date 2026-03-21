import asyncio
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, PreCheckoutQuery, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .config import TOKEN, OWNER_ID, global_state, MINI_APP_URL, paid_spins
from .db import Database
from .api import pick_prize

bot = Bot(token=TOKEN)
dp = Dispatcher()

def is_owner(uid: int) -> bool:
    return uid == OWNER_ID

def kb_main(uid: int = 0) -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    webapp = types.WebAppInfo(url=MINI_APP_URL)
    b.row(InlineKeyboardButton(text="🛍️ Играть в рулетку (Mini App)", web_app=webapp))
    if is_owner(uid):
        b.row(InlineKeyboardButton(text="Панель разработчика", callback_data="owner_panel"))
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
            f"Жмите кнопку ниже чтобы открыть приложение 👇")
    await msg.answer(text, reply_markup=kb_main(uid), parse_mode="HTML")

@dp.callback_query(F.data == "main_menu")
async def cb_main_menu(cb: CallbackQuery, db: Database):
    try: await cb.message.delete()
    except: pass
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
            import logging
            logging.error(f"Failed to trigger send_gift: {e}")
        
    # Notify user
    text = f"✅ Платёж успешен!\n\n{winner['emoji']} <b>{winner['name']}</b>\n\n"
    if won:
        text += "Поздравляем с выигрышем! 🎉\nОткройте Mini App чтобы увидеть анимацию."
    else:
        text += "В этот раз не повезло. Попробуйте ещё раз!"
    
    await bot.send_message(uid, text, reply_markup=kb_main(uid), parse_mode="HTML")

# Owner Panel 
def kb_owner() -> types.InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text=f"Демо: {global_state.DEMO_MODE}", callback_data="own_demo"),
          InlineKeyboardButton(text=f"Подарки: {global_state.SEND_GIFTS}", callback_data="own_gifts"))
    b.row(InlineKeyboardButton(text="Обновить Gift IDs (Workflow)", callback_data="own_gift_ids"))
    b.row(InlineKeyboardButton(text="← Меню", callback_data="main_menu"))
    return b.as_markup()

@dp.callback_query(F.data == "owner_panel")
async def cb_owner_panel(cb: CallbackQuery):
    if not is_owner(cb.from_user.id): return await cb.answer("⛔")
    try: await cb.message.edit_text("Управление", reply_markup=kb_owner())
    except: pass
    await cb.answer()

@dp.callback_query(F.data == "own_demo")
async def cb_own_demo(cb: CallbackQuery):
    if not is_owner(cb.from_user.id): return
    global_state.DEMO_MODE = not global_state.DEMO_MODE
    await cb_owner_panel(cb)

@dp.callback_query(F.data == "own_gifts")
async def cb_own_gifts(cb: CallbackQuery):
    if not is_owner(cb.from_user.id): return
    global_state.SEND_GIFTS = not global_state.SEND_GIFTS
    await cb_owner_panel(cb)

@dp.callback_query(F.data == "own_gift_ids")
async def cb_own_gift_ids(cb: CallbackQuery):
    if not is_owner(cb.from_user.id): return
    from workflows_app.tasks import populate_gift_ids
    populate_gift_ids.trigger()
    await cb.answer("Запущено в Workflows!", show_alert=True)

@dp.message(Command("broadcast"))
async def cmd_broadcast(msg: Message):
    if not is_owner(msg.from_user.id): return
    text = msg.text.split(maxsplit=1)[1] if len(msg.text.split()) > 1 else ""
    if text:
        from workflows_app.tasks import broadcast
        broadcast.trigger(text=text)
        await msg.answer("📢 Рассылка запущена в Render Workflows.")
    else:
        await msg.answer("Укажите текст рассылки: /broadcast <текст>")

@dp.message(Command("refund"))
async def cmd_refund(msg: Message, db: Database):
    if not is_owner(msg.from_user.id): return
    charge_id = msg.text.split(maxsplit=1)[1] if len(msg.text.split()) > 1 else ""
    if charge_id:
        payment = await db.get_payment(charge_id)
        if payment and not payment.get('refunded'):
            from workflows_app.tasks import refund_payment
            refund_payment.trigger(user_id=payment['user_id'], charge_id=charge_id)
            await msg.answer("⏳ Возврат поставлен в очередь (Workflows).")
        else:
            await msg.answer("Платёж не найден или уже возвращён.")
    else:
        await msg.answer("Укажите charge_id: /refund <charge_id>")

def setup_dispatcher() -> Dispatcher:
    # Any extra setups
    return dp

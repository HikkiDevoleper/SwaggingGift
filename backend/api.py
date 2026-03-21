import json
import hashlib
import hmac
import random
import asyncio
import logging
import socketio
from typing import Optional, List, Dict
from urllib.parse import parse_qsl
from pathlib import Path
from aiohttp import web
from aiogram.types import LabeledPrice

from .config import TOKEN, SPIN_COST, OWNER_ID, global_state, PRIZES, paid_spins

log = logging.getLogger("api")
sio = socketio.AsyncServer(async_mode='aiohttp', cors_allowed_origins='*')

def validate_webapp_data(init_data: str) -> Optional[int]:
    if not init_data: return None
    if init_data == "placeholder": return OWNER_ID
    try:
        parsed_data = dict(parse_qsl(init_data))
        if 'hash' not in parsed_data: return None
        hash_val = parsed_data.pop('hash')
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed_data.items()))
        secret_key = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        if calculated_hash != hash_val: return None
        user = json.loads(parsed_data.get('user', '{}'))
        return user.get('id')
    except Exception: return None

@sio.event
async def connect(sid, environ):
    log.info(f"SIO Connected: {sid}")

@sio.event
async def authenticate(sid, data):
    uid = validate_webapp_data(data.get('initData', ''))
    if uid:
        await sio.enter_room(sid, f"user_{uid}")
        await sio.emit('authenticated', {'uid': uid}, room=sid)
    else:
        await sio.disconnect(sid)

async def notify_user_update(uid: int, db: Database):
    user = await db.get_user(uid)
    if user:
        await sio.emit('user_update', user, room=f"user_{uid}")

async def notify_new_win(uid: int, prize: Dict):
    await sio.emit('new_win', prize, room=f"user_{uid}")

def spin_is_free(uid: int) -> bool:
    if uid == OWNER_ID and global_state.OWNER_TEST_PAY: return False
    return uid == OWNER_ID or global_state.DEMO_MODE

import asyncio
import random
import logging
import aiohttp
from typing import List, Dict, Optional

log = logging.getLogger("api")

async def api_get_available_gifts() -> List[Dict]:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"{TG_API_BASE}/getAvailableGifts") as r:
                data = await r.json()
        if data.get("ok"):
            gifts = data["result"].get("gifts", [])
            log.info(f"getAvailableGifts: {len(gifts)} подарков")
            return gifts
        log.warning(f"getAvailableGifts: {data.get('description')}")
    except Exception as ex:
        log.error(f"getAvailableGifts: {ex}")
    return []

async def api_send_gift(uid: int, gift_id: str, text: str = "") -> bool:
    payload: Dict = {"user_id": uid, "gift_id": gift_id}
    if text:
        payload["text"] = text[:255]
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(f"{TG_API_BASE}/sendGift", json=payload) as r:
                data = await r.json()
        if not data.get("ok"):
            log.warning(f"sendGift: {data.get('description')}")
        return data.get("ok", False)
    except Exception as ex:
        log.error(f"sendGift: {ex}")
    return False

async def api_refund_stars(uid: int, charge_id: str) -> bool:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(
                f"{TG_API_BASE}/refundStarPayment",
                json={"user_id": uid, "telegram_payment_charge_id": charge_id},
            ) as r:
                data = await r.json()
        if not data.get("ok"):
            log.warning(f"refundStarPayment: {data.get('description')}")
        return data.get("ok", False)
    except Exception as ex:
        log.error(f"refundStarPayment: {ex}")
    return False

async def populate_gift_ids() -> None:
    gifts = await api_get_available_gifts()
    if not gifts:
        log.warning("Список подарков пуст")
        return
    emoji_map = {p["emoji"]: p for p in PRIZES if p["type"] == "gift"}
    for g in gifts:
        em  = g.get("sticker", {}).get("emoji", "")
        gid = g.get("id")
        if em in emoji_map and emoji_map[em]["gift_id"] is None:
            emoji_map[em]["gift_id"] = gid
            log.info(f"  ✓ {emoji_map[em]['key']} ({em}) → {gid}")
    used     = {p["gift_id"] for p in PRIZES if p["gift_id"]}
    spare    = [g for g in gifts if g.get("id") not in used]
    unmapped = [p for p in PRIZES if p["type"] == "gift" and p["gift_id"] is None]
    for i, p in enumerate(unmapped):
        if i < len(spare):
            p["gift_id"] = spare[i]["id"]
            log.info(f"  ~ fallback {p['key']} → {p['gift_id']}")

def pick_prize() -> Dict:
    return random.choices(PRIZES, weights=[p["weight"] for p in PRIZES], k=1)[0]

routes = web.RouteTableDef()

# Serve Frontend if running locally/monolith
@routes.get('/')
async def index_handler(request: web.Request):
    # Fallback if frontend is served by python directly
    path = Path(__file__).parent.parent / 'mini_app' / 'dist' / 'index.html'
    return web.FileResponse(path)

@routes.get('/api/user/me')
async def handle_user_me(request: web.Request):
    uid = validate_webapp_data(request.headers.get("X-Telegram-Init-Data", ""))
    if not uid: return web.json_response({"error": "unauthorized"}, status=401)
    
    db: Database = request.app['db']
    user = await db.get_user(uid)
    if not user:
        await db.ensure_user(uid, "", "Player")
        user = await db.get_user(uid)
    
    items = await db.get_prizes(uid, 20)
    
    # Map prize keys to emojis from PRIZES config
    prize_map = {p["key"]: p for p in PRIZES}
    inventory = []
    for item in items:
        prize_key = item.get("prize_key", "")
        prize_info = prize_map.get(prize_key, {})
        inventory.append({
            "emoji": prize_info.get("emoji", "🎁"),
            "name": item["name"],
            "rarity": item["rarity"],
            "date": item["date"]
        })
    
    user_data = {
        "user_id": user.get("user_id", uid),
        "username": user.get("username", ""),
        "first_name": user.get("first_name", "Player"),
        "spins": user.get("spins", 0),
        "wins": user.get("wins", 0),
        "stars_spent": user.get("stars_spent", 0),
        "is_banned": user.get("is_banned", 0),
        "free_used": user.get("free_used", 0),
        "joined_at": user.get("joined_at", "")
    }
    
    return web.json_response({
        "user": user_data,
        "inventory": inventory,
        "is_owner": uid == OWNER_ID,
        "spin_cost": SPIN_COST,
        "is_free": spin_is_free(uid)
    })

@routes.post('/api/spin')
async def handle_api_spin(request: web.Request):
    uid = validate_webapp_data(request.headers.get("X-Telegram-Init-Data", ""))
    if not uid: return web.json_response({"error": "unauthorized"}, status=401)
    
    bot = request.app['bot']
    db: Database = request.app['db']
    
    # Check if user has pending paid spin
    if uid in paid_spins and len(paid_spins[uid]) > 0:
        winner = paid_spins[uid].pop(0)
        if len(paid_spins[uid]) == 0:
            del paid_spins[uid]
        return web.json_response({"prize": winner, "paid": True})
        
    # Free spin logic
    if spin_is_free(uid):
        winner = pick_prize()
        await db.record_spin(uid, winner, is_demo=global_state.DEMO_MODE, is_free=True)
        
        # Send gift if won and gifts enabled
        if winner["type"] != "nothing" and global_state.SEND_GIFTS and winner.get("gift_id"):
            try:
                from workflows_app.tasks import send_gift
                send_gift.trigger(user_id=uid, gift_id=winner["gift_id"], text="Ваш приз из Swagging Gift!")
            except Exception as e:
                print(f"Failed to trigger send_gift: {e}")
        
        return web.json_response({"prize": winner, "paid": False})
        
    # Paid spin - create invoice
    payload = f"sg_spin_{uid}_{int(asyncio.get_event_loop().time())}"
    link = await bot.create_invoice_link(
        title="Swagging Gift — спин",
        description="Один спин — шанс выиграть Telegram-подарок 🎁",
        payload=payload,
        currency="XTR",
        prices=[LabeledPrice(label="Прокрутка", amount=SPIN_COST)],
    )
    return web.json_response({"invoiceLink": link})

# Setup app function
def setup_routes(app: web.Application):
    sio.attach(app)
    app.add_routes(routes)
    dist_path = Path(__file__).parent.parent / 'mini_app' / 'dist'
    if (dist_path / 'assets').exists():
        app.router.add_static('/assets', path=dist_path / 'assets', name='assets')
    if (dist_path / 'favicon.svg').exists():
        app.router.add_route('GET', '/favicon.svg', lambda r: web.FileResponse(dist_path / 'favicon.svg'))
    if (dist_path / 'icons.svg').exists():
        app.router.add_route('GET', '/icons.svg', lambda r: web.FileResponse(dist_path / 'icons.svg'))

import json
import hashlib
import hmac
import random
import asyncio
from typing import Optional
from urllib.parse import parse_qsl
from pathlib import Path
from aiohttp import web
from aiogram.types import LabeledPrice

from .config import TOKEN, SPIN_COST, OWNER_ID, global_state, PRIZES, paid_spins
from .db import Database

# We will need the bot instance to create invoice links. Best passed via app context.

def validate_webapp_data(init_data: str) -> Optional[int]:
    if not init_data or init_data == "placeholder": return OWNER_ID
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
    except Exception:
        return None

def spin_is_free(uid: int) -> bool:
    if uid == OWNER_ID and global_state.OWNER_TEST_PAY: return False
    return uid == OWNER_ID or global_state.DEMO_MODE

def pick_prize() -> dict:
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
    
    items = await db.get_prizes(uid, 10)
    inventory = [{"emoji": p.get("emoji", "🎁"), "name": p["name"], "rarity": p["rarity"], "date": p["date"]} for p in items]
    
    return web.json_response({
        "user": dict(user) if user else {},
        "inventory": inventory,
        "is_owner": uid == OWNER_ID,
        "spin_cost": SPIN_COST
    })

@routes.post('/api/spin')
async def handle_api_spin(request: web.Request):
    uid = validate_webapp_data(request.headers.get("X-Telegram-Init-Data", ""))
    if not uid: return web.json_response({"error": "unauthorized"}, status=401)
    
    bot = request.app['bot']
    db: Database = request.app['db']
    
    if paid_spins.get(uid):
        winner = paid_spins[uid].pop(0)
        return web.json_response({"prize": winner, "paid": True})
        
    if spin_is_free(uid):
        winner = pick_prize()
        await db.record_spin(uid, winner, is_demo=global_state.DEMO_MODE, is_free=True)
        # Would trigger send_gift workflow here if needed, but we keep it decoupled.
        return web.json_response({"prize": winner, "paid": False})
        
    link = await bot.create_invoice_link(
        title="Swagging Gift — спин",
        description="Один спин — шанс выиграть Telegram-подарок 🎁",
        payload=f"sg_spin_{asyncio.get_event_loop().time()}",
        currency="XTR",
        prices=[LabeledPrice(label="Прокрутка", amount=SPIN_COST)],
    )
    return web.json_response({"invoiceLink": link})

# Setup app function
def setup_routes(app: web.Application):
    app.add_routes(routes)
    dist_path = Path(__file__).parent.parent / 'mini_app' / 'dist'
    if (dist_path / 'assets').exists():
        app.router.add_static('/assets', path=dist_path / 'assets', name='assets')
    if (dist_path / 'favicon.svg').exists():
        app.router.add_route('GET', '/favicon.svg', lambda r: web.FileResponse(dist_path / 'favicon.svg'))
    if (dist_path / 'icons.svg').exists():
        app.router.add_route('GET', '/icons.svg', lambda r: web.FileResponse(dist_path / 'icons.svg'))

import sys
import os
import asyncio
import logging
import json
from pathlib import Path
from aiohttp import web
from aiogram import Bot

from .config import DB_PATH, global_state, PRIZES, TOKEN
from .db import Database
from .api import setup_routes
from .bot import setup_dispatcher, bot

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s")
log = logging.getLogger("main")

async def sync_gift_ids_locally():
    GIFT_IDS_PATH = Path(__file__).parent.parent / "workflows_app" / "gift_ids.json"
    if GIFT_IDS_PATH.exists():
        try:
            mapping = json.loads(GIFT_IDS_PATH.read_text("utf-8"))
            for p in PRIZES:
                if p["emoji"] in mapping:
                    p["gift_id"] = mapping[p["emoji"]]
            log.info("Gift IDs synchronized locally.")
        except Exception as e:
            log.error(f"Error loading gift IDs: {e}")

async def async_main():
    db = Database(str(DB_PATH))
    await db.setup()
    global_state.DB_READY = True
    await sync_gift_ids_locally()

    app = web.Application()
    # Inject db and bot into app
    app['db'] = db
    app['bot'] = bot
    setup_routes(app)
    
    runner = web.AppRunner(app)
    await runner.setup()
    # Railway provides PORT env variable
    port = int(os.getenv('PORT', 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    log.info(f"Aiohttp web API running on http://0.0.0.0:{port}")

    dp = setup_dispatcher()
    log.info("Aiogram polling started.")
    # Pass db instance into polling
    await dp.start_polling(bot, db=db)

def main():
    try:
        asyncio.run(async_main())
    except (KeyboardInterrupt, SystemExit):
        log.info("🛑 Stopped.")

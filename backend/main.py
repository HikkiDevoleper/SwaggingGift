import sys
import os
import asyncio
import logging
import json
from pathlib import Path
from aiohttp import web
import aiohttp_cors
from aiogram import Bot

from .config import DB_PATH, global_state, PRIZES, TOKEN
from .db import Database
from .api import setup_routes, populate_gift_ids
from .bot import setup_dispatcher, bot

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s")
log = logging.getLogger("main")

async def async_main():
    db = Database(DB_PATH)
    log.info("Инициализация базы данных...")
    await db.setup()
    global_state.DB_READY = True

    log.info("Загружаем Gift IDs...")
    await populate_gift_ids()

    # Регистрация команд
    from aiogram.types import BotCommand
    await bot.set_my_commands([
        BotCommand(command="start",     description="Главное меню"),
        BotCommand(command="inventory", description="Мои выигранные призы"),
    ])

    app = web.Application()
    
    # Configure CORS
    cors = aiohttp_cors.setup(app, defaults={
        "*": aiohttp_cors.ResourceOptions(
            allow_credentials=True,
            expose_headers="*",
            allow_headers="*",
        )
    })

    # Inject db and bot into app
    app['db'] = db
    app['bot'] = bot
    setup_routes(app)
    
    # Apply CORS to all routes
    for route in list(app.router.routes()):
        cors.add(route)

    runner = web.AppRunner(app)
    await runner.setup()
    # Railway provides PORT env variable
    port = int(os.getenv('PORT', 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    log.info(f"Aiohttp web API running on http://0.0.0.0:{port}")

    dp = setup_dispatcher()
    
    # Передача DB в хендлеры через middleware data
    @dp.update.outer_middleware()
    async def inject_db(handler, event, data):
        data["db"] = db
        return await handler(event, data)

    log.info("Бот запущен!")
    await dp.start_polling(bot)

def main():
    try:
        asyncio.run(async_main())
    except (KeyboardInterrupt, SystemExit):
        log.info("🛑 Stopped.")

if __name__ == "__main__":
    main()

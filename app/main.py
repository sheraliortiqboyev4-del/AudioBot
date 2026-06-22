from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.access import AccessStore
from app.bot import create_router
from app.config import AppConfig
from app.processor import MediaProcessor
from app.storage import SessionManager


async def main() -> None:
    config = AppConfig.from_env()
    config.ensure_dirs()

    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    access = AccessStore(
        path=config.access_store_path,
        mode=config.access_mode,
        allowed_user_ids=config.allowed_user_ids,
    )
    sessions = SessionManager(config)
    processor = MediaProcessor(config)

    bot = Bot(
        token=config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher()
    dispatcher.include_router(create_router(config, access, sessions, processor))

    cleanup_task = asyncio.create_task(sessions.cleanup_loop())
    try:
        await dispatcher.start_polling(bot, allowed_updates=dispatcher.resolve_used_update_types())
    finally:
        cleanup_task.cancel()
        await bot.session.close()


def run() -> None:
    asyncio.run(main())


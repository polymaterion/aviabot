from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage

from app.bot.handlers import (
    admin,
    broadcast,
    errors,
    help as help_handlers,
    membership,
    search,
    settings as settings_handlers,
    start,
    subscriptions,
)
from app.bot.middlewares.db import DatabaseMiddleware
from app.config.settings import get_settings
from app.container import Services, build_services
from app.logging_config import setup_logging
from app.scheduler.monitoring import setup_scheduler
from app.services.alerting import AdminAlerter, MonitoringHealth

logger = logging.getLogger(__name__)


def create_storage(redis_url: str | None) -> BaseStorage:
    """Redis - если задан REDIS_URL, иначе хранение в памяти процесса."""
    if redis_url:
        return RedisStorage.from_url(redis_url)
    return MemoryStorage()


def build_dispatcher(storage: BaseStorage, services: Services, alerter: AdminAlerter) -> Dispatcher:
    """Диспетчер со всеми роутерами и общими зависимостями.

    Всё, что передано Dispatcher именованными аргументами, aiogram подставляет
    в обработчики по имени параметра (``services``, ``alerter``)."""
    dp = Dispatcher(storage=storage, services=services, alerter=alerter)
    dp.update.middleware(DatabaseMiddleware())

    dp.include_router(errors.router)
    dp.include_router(admin.router)
    dp.include_router(broadcast.router)
    dp.include_router(membership.router)
    dp.include_router(start.router)
    # help - до search: иначе «/help» в середине диалога поиска перехватил бы
    # обработчик текстового ввода.
    dp.include_router(help_handlers.router)
    dp.include_router(search.router)
    dp.include_router(subscriptions.router)
    dp.include_router(settings_handlers.router)
    return dp


async def main() -> None:
    settings = get_settings()
    setup_logging(settings.log_level)

    logger.info("bot_starting")

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    storage = create_storage(settings.redis_url)
    logger.info("fsm_storage", extra={"backend": type(storage).__name__})
    services = build_services(settings)
    alerter = AdminAlerter(
        bot, settings.admin_telegram_ids, cooldown_seconds=settings.alert_cooldown_seconds
    )
    if settings.support_url and not settings.support_link:
        logger.warning("support_url_invalid", extra={"value": settings.support_url})
    dp = build_dispatcher(storage, services, alerter)

    health = MonitoringHealth(alerter, failure_threshold=settings.monitoring_failure_threshold)
    scheduler = setup_scheduler(bot, services, dp.storage, health)
    scheduler.start()
    logger.info(
        "monitoring_scheduler_started",
        extra={"interval_minutes": settings.monitoring_interval_minutes},
    )

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("bot_polling_started")
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown(wait=False)
        await storage.close()
        await bot.session.close()
        logger.info("bot_stopped")


if __name__ == "__main__":
    asyncio.run(main())

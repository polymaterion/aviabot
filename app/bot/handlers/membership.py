from __future__ import annotations

import logging

from aiogram import Router
from aiogram.types import ChatMemberUpdated
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)

router = Router(name="membership")

_BLOCKED_STATUSES = {"kicked", "left"}


@router.my_chat_member()
async def bot_membership_changed(event: ChatMemberUpdated, session: AsyncSession) -> None:
    """Telegram присылает это событие, когда пользователь блокирует бота
    или разблокирует его. Так заблокировавшие попадают в базу сразу, а не
    только после неудачной рассылки."""
    if event.chat.type != "private":
        return
    blocked = event.new_chat_member.status in _BLOCKED_STATUSES
    await UserRepository(session).set_blocked([event.chat.id], blocked)
    logger.info("bot_membership_changed", extra={"telegram_id": event.chat.id, "blocked": blocked})

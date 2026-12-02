from __future__ import annotations

import html
import logging
import traceback

from aiogram import Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import ErrorEvent, Update

from app.bot.texts import admin as admin_texts
from app.i18n import t
from app.services.alerting import AdminAlerter

logger = logging.getLogger(__name__)

router = Router(name="errors")

# Эти ошибки Telegram возникают в обычной жизни (двойной тап по кнопке, старое
# сообщение) и не требуют ни ответа пользователю, ни оповещения админа.
_BENIGN_BAD_REQUEST_MARKERS = (
    "message is not modified",
    "query is too old",
    "message to edit not found",
    "message can't be edited",
    "message to delete not found",
)


def _is_benign(exc: BaseException) -> bool:
    if isinstance(exc, TelegramForbiddenError):
        return True  # пользователь заблокировал бота посреди диалога
    if isinstance(exc, TelegramBadRequest):
        text = str(exc).lower()
        return any(marker in text for marker in _BENIGN_BAD_REQUEST_MARKERS)
    return False


def _user_id(update: Update) -> int | str:
    for part in (update.message, update.callback_query, update.my_chat_member):
        if part is not None and part.from_user is not None:
            return part.from_user.id
    return "?"


def _location(exc: BaseException) -> str:
    """Последний кадр стека («файл:строка в функции») - без полного traceback."""
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return "?"
    last = frames[-1]
    filename = last.filename
    marker = filename.rfind("/app/")
    short = filename[marker + 1 :] if marker != -1 else filename.rsplit("/", 1)[-1]
    return f"{short}:{last.lineno} in {last.name}"


@router.errors()
async def on_unhandled_error(event: ErrorEvent, alerter: AdminAlerter) -> bool:
    exc = event.exception

    if _is_benign(exc):
        logger.info("benign_telegram_error", extra={"error": str(exc)})
        return True

    # Полный traceback остаётся в логах, админу уходит краткая сводка.
    logger.error("unhandled_handler_error", exc_info=exc)

    update = event.update
    try:
        if update.callback_query is not None:
            await update.callback_query.answer(t.GENERIC_ERROR, show_alert=True)
        elif update.message is not None:
            await update.message.answer(t.GENERIC_ERROR)
    except Exception:
        logger.warning("error_reply_failed")

    error_type = type(exc).__name__
    await alerter.alert(
        f"handler_error:{error_type}",
        admin_texts.ALERT_HANDLER_ERROR.format(
            error_type=html.escape(error_type),
            message=html.escape(str(exc)[:300]) or "-",
            location=html.escape(_location(exc)),
            user_id=_user_id(update),
        ),
    )
    return True

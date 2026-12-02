from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

logger = logging.getLogger(__name__)

MAX_BUTTONS = 8
MAX_BUTTON_TEXT_LENGTH = 64

# «Текст - https://url», «Текст | https://url», «Текст — tg://...» или
# просто «Текст https://url». Ленивый текст + разделитель гарантируют, что
# дефисы внутри текста кнопки или внутри URL не ломают разбор.
_BUTTON_RE = re.compile(
    r"^(?P<text>[^\s|—–-].*?)(?:\s*[|—–-]\s*|\s+)(?P<url>(?:https?|tg)://\S+)$"
)

# Лимит Telegram для массовой рассылки - около 30 сообщений в секунду.
_SEND_DELAY_SECONDS = 0.05
_MAX_ATTEMPTS = 3


class ButtonParseError(ValueError):
    """Администратор прислал кнопки в неверном формате."""


@dataclass(frozen=True)
class LinkButton:
    text: str
    url: str


@dataclass
class BroadcastReport:
    total: int
    sent: int = 0
    blocked: int = 0
    failed: int = 0
    # telegram_id тех, кто заблокировал бота - чтобы пометить их в базе.
    blocked_ids: list[int] = field(default_factory=list)


def parse_buttons(raw: str) -> list[LinkButton]:
    """Разбирает текст администратора в список кнопок-ссылок."""
    buttons: list[LinkButton] = []
    for line_number, line in enumerate(raw.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        match = _BUTTON_RE.match(line)
        if match is None:
            raise ButtonParseError(
                f"Строка {line_number}: не похоже на «Текст - https://адрес»."
            )
        text = match.group("text").strip()
        if len(text) > MAX_BUTTON_TEXT_LENGTH:
            raise ButtonParseError(
                f"Строка {line_number}: текст кнопки длиннее {MAX_BUTTON_TEXT_LENGTH} символов."
            )
        buttons.append(LinkButton(text=text, url=match.group("url")))

    if not buttons:
        raise ButtonParseError("Не нашёл ни одной кнопки.")
    if len(buttons) > MAX_BUTTONS:
        raise ButtonParseError(f"Слишком много кнопок: максимум {MAX_BUTTONS}.")
    return buttons


def build_keyboard(buttons: Sequence[LinkButton]) -> InlineKeyboardMarkup | None:
    """Каждая кнопка - в своей строке. Нет кнопок - нет клавиатуры."""
    if not buttons:
        return None
    builder = InlineKeyboardBuilder()
    for button in buttons:
        builder.button(text=button.text, url=button.url)
    builder.adjust(1)
    return builder.as_markup()


async def _copy_with_retry(
    bot: Bot,
    chat_id: int,
    from_chat_id: int,
    message_id: int,
    reply_markup: InlineKeyboardMarkup | None,
) -> str:
    """Возвращает 'sent', 'blocked' или 'failed'."""
    for _ in range(_MAX_ATTEMPTS):
        try:
            await bot.copy_message(
                chat_id=chat_id,
                from_chat_id=from_chat_id,
                message_id=message_id,
                reply_markup=reply_markup,
            )
            return "sent"
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after + 1)
        except TelegramForbiddenError:
            # Пользователь заблокировал бота или удалил аккаунт.
            return "blocked"
        except TelegramAPIError as exc:
            logger.warning(
                "broadcast_send_failed", extra={"chat_id": chat_id, "error": str(exc)}
            )
            return "failed"
    return "failed"


async def run_broadcast(
    bot: Bot,
    recipient_ids: Sequence[int],
    from_chat_id: int,
    message_id: int,
    reply_markup: InlineKeyboardMarkup | None,
    delay: float = _SEND_DELAY_SECONDS,
) -> BroadcastReport:
    """Копирует сообщение администратора каждому получателю.

    copy_message сохраняет форматирование, фото и видео без перезагрузки
    файлов и позволяет прикрепить свою клавиатуру.
    """
    report = BroadcastReport(total=len(recipient_ids))
    for chat_id in recipient_ids:
        outcome = await _copy_with_retry(bot, chat_id, from_chat_id, message_id, reply_markup)
        if outcome == "sent":
            report.sent += 1
        elif outcome == "blocked":
            report.blocked += 1
            report.blocked_ids.append(chat_id)
        else:
            report.failed += 1
        if delay:
            await asyncio.sleep(delay)

    logger.info(
        "broadcast_finished",
        extra={
            "total": report.total,
            "sent": report.sent,
            "blocked": report.blocked,
            "failed": report.failed,
        },
    )
    return report

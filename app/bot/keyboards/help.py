from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.keyboards.main import CB_MAIN_HELP, back_to_menu_button
from app.i18n import t
from app.services.date_service import date_examples

CB_HELP_MENU = CB_MAIN_HELP
CB_HELP_TOPIC_PREFIX = "help_topic"

# Вопросы раздела «Помощь». Для темы ``x`` в texts лежат два ключа:
# FAQ_X_BTN (кнопка со списка) и FAQ_X (ответ). Порядок - порядок кнопок.
HELP_TOPICS: tuple[str, ...] = ("about", "price", "tracking", "buying", "flexible")


def topic_button_text(topic: str) -> str:
    return getattr(t, f"FAQ_{topic.upper()}_BTN")


def topic_answer_text(topic: str) -> str:
    # В ответах бывают примеры дат ({example_range}) - всегда в будущем.
    return getattr(t, f"FAQ_{topic.upper()}").format(**date_examples())


def _support_button(support_url: str | None) -> InlineKeyboardButton | None:
    if not support_url:
        return None
    return InlineKeyboardButton(text=t.BTN_SUPPORT, url=support_url)


def help_menu_keyboard(support_url: str | None) -> InlineKeyboardMarkup:
    """Список вопросов; кнопка поддержки - только если SUPPORT_URL задан."""
    builder = InlineKeyboardBuilder()
    for topic in HELP_TOPICS:
        builder.button(text=topic_button_text(topic), callback_data=f"{CB_HELP_TOPIC_PREFIX}:{topic}")
    builder.adjust(1)
    support = _support_button(support_url)
    if support is not None:
        builder.row(support)
    builder.row(back_to_menu_button())
    return builder.as_markup()


def help_topic_keyboard(support_url: str | None) -> InlineKeyboardMarkup:
    """Экран ответа: поддержка (если задана) и возврат к списку вопросов."""
    builder = InlineKeyboardBuilder()
    support = _support_button(support_url)
    if support is not None:
        builder.row(support)
    builder.row(InlineKeyboardButton(text=t.BTN_HELP_BACK, callback_data=CB_HELP_MENU))
    return builder.as_markup()

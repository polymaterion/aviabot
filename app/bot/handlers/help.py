from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.keyboards.help import (
    CB_HELP_MENU,
    CB_HELP_TOPIC_PREFIX,
    HELP_TOPICS,
    help_menu_keyboard,
    help_topic_keyboard,
    topic_answer_text,
)
from app.bot.screen.manager import clear_state_keep_screen, show_screen, update_screen
from app.config.settings import get_settings
from app.i18n import t

router = Router(name="help")


def _menu_screen() -> tuple[str, object]:
    support_url = get_settings().support_link
    caption = t.HELP_MENU_WITH_SUPPORT if support_url else t.HELP_MENU
    return caption, help_menu_keyboard(support_url)


@router.message(Command("help"))
async def cmd_help(message: Message, state: FSMContext) -> None:
    # Как и /start, команда прерывает незаконченный диалог (иначе следующий
    # введённый текст ушёл бы в старый шаг поиска).
    await clear_state_keep_screen(state)
    caption, markup = _menu_screen()
    await show_screen(
        bot=message.bot, state=state, chat_id=message.chat.id, caption=caption, reply_markup=markup
    )


@router.callback_query(F.data == CB_HELP_MENU)
async def open_help(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    caption, markup = _menu_screen()
    await update_screen(callback=callback, state=state, caption=caption, reply_markup=markup)


@router.callback_query(F.data.startswith(f"{CB_HELP_TOPIC_PREFIX}:"))
async def open_help_topic(callback: CallbackQuery, state: FSMContext) -> None:
    topic = callback.data.split(":", 1)[1]
    if topic not in HELP_TOPICS:
        await callback.answer()
        return
    await callback.answer()
    await update_screen(
        callback=callback,
        state=state,
        caption=topic_answer_text(topic),
        reply_markup=help_topic_keyboard(get_settings().support_link),
    )

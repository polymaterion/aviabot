from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message

from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.main import CB_BACK_TO_MAIN_MENU, main_menu_keyboard
from app.bot.keyboards.settings import CB_FIRST_LANG_PREFIX, SUPPORTED_LANGUAGES, first_language_keyboard
from app.bot.screen.manager import clear_state_keep_screen, show_screen, update_screen
from app.database.models import User
from app.database.repositories.user_repository import UserRepository
from app.i18n import set_language, t

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, user: User) -> None:
    # ВАЖНО: используем clear_state_keep_screen, а не state.clear() -
    # иначе screen_message_id стирается раньше, чем show_screen успевает
    # прочитать и удалить старое сообщение, и старый системный экран
    # остаётся висеть в чате.
    await clear_state_keep_screen(state)

    if not user.language_chosen:
        # Новый пользователь: сначала выбор языка (на двух языках сразу).
        await show_screen(
            bot=message.bot,
            state=state,
            chat_id=message.chat.id,
            caption=t.CHOOSE_LANGUAGE_FIRST,
            reply_markup=first_language_keyboard(),
        )
        return

    await show_screen(
        bot=message.bot,
        state=state,
        chat_id=message.chat.id,
        caption=t.WELCOME,
        reply_markup=main_menu_keyboard(),
    )


@router.callback_query(F.data.startswith(f"{CB_FIRST_LANG_PREFIX}:"))
async def first_language_selected(
    callback: CallbackQuery, state: FSMContext, user: User, session: AsyncSession
) -> None:
    code = callback.data.split(":", 1)[1]
    if code not in dict(SUPPORTED_LANGUAGES):
        await callback.answer()
        return

    await UserRepository(session).update_language(user, code)
    set_language(code)  # приветствие - уже на выбранном языке
    await callback.answer()
    await update_screen(
        callback=callback, state=state, caption=t.WELCOME, reply_markup=main_menu_keyboard()
    )


@router.callback_query(F.data == CB_BACK_TO_MAIN_MENU)
async def back_to_main_menu(callback: CallbackQuery, state: FSMContext) -> None:
    """Универсальный выход в главное меню - работает с ЛЮБОГО экрана бота
    (поиск, подписки, настройки), сбрасывая FSM-состояние. Гарантирует,
    что ни один экран не оказывается тупиком без пути назад."""
    await state.clear()
    await callback.answer()
    await update_screen(
        callback=callback, state=state, caption=t.MAIN_MENU, reply_markup=main_menu_keyboard()
    )

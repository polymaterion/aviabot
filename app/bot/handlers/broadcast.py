from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.admin import is_admin
from app.bot.states.broadcast import BroadcastState
from app.bot.texts import admin as t
from app.database.repositories.user_repository import UserRepository
from app.database.session import get_session
from app.services.broadcast_service import (
    MAX_BUTTONS,
    ButtonParseError,
    LinkButton,
    build_keyboard,
    parse_buttons,
    run_broadcast,
)

logger = logging.getLogger(__name__)

router = Router(name="broadcast")

CB_BROADCAST_NO_BUTTONS = "broadcast_no_buttons"
CB_BROADCAST_SEND = "broadcast_send"
CB_BROADCAST_CANCEL = "broadcast_cancel"

_ANY_BROADCAST_STATE = StateFilter(
    BroadcastState.waiting_content, BroadcastState.waiting_buttons, BroadcastState.confirm
)

# Ссылки на фоновые задачи - иначе event loop может собрать их сборщиком
# мусора посреди рассылки.
_background_tasks: set[asyncio.Task] = set()
_broadcast_running = False


async def _is_not_command(message: Message) -> bool:
    """Команды (/start, /users, ...) не должны попадать в рассылку как её
    содержимое - пусть доходят до своих обработчиков."""
    return not (message.text and message.text.startswith("/"))


def _cancel_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=t.BTN_BROADCAST_CANCEL, callback_data=CB_BROADCAST_CANCEL)
    return builder.as_markup()


def _buttons_step_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=t.BTN_BROADCAST_NO_BUTTONS, callback_data=CB_BROADCAST_NO_BUTTONS)
    builder.button(text=t.BTN_BROADCAST_CANCEL, callback_data=CB_BROADCAST_CANCEL)
    builder.adjust(1)
    return builder.as_markup()


def _confirm_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=t.BTN_BROADCAST_SEND, callback_data=CB_BROADCAST_SEND)
    builder.button(text=t.BTN_BROADCAST_CANCEL, callback_data=CB_BROADCAST_CANCEL)
    builder.adjust(2)
    return builder.as_markup()


@router.message(Command("broadcast"))
async def start_broadcast(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await message.answer(t.ADMIN_ONLY)
        return
    await state.clear()
    await state.set_state(BroadcastState.waiting_content)
    await message.answer(t.BROADCAST_ASK_CONTENT, reply_markup=_cancel_keyboard())


@router.message(Command("cancel"), _ANY_BROADCAST_STATE)
async def cancel_by_command(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(t.BROADCAST_CANCELLED)


@router.callback_query(F.data == CB_BROADCAST_CANCEL, _ANY_BROADCAST_STATE)
async def cancel_by_button(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.answer(t.BROADCAST_CANCELLED)
    await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(F.data == CB_BROADCAST_CANCEL)
async def cancel_stale_button(callback: CallbackQuery) -> None:
    # Кнопка от уже закрытого черновика.
    await callback.answer(t.BROADCAST_NOTHING_TO_CANCEL, show_alert=True)


@router.message(BroadcastState.waiting_content, _is_not_command)
async def receive_content(message: Message, state: FSMContext) -> None:
    # Запоминаем только ссылку на исходное сообщение: copy_message
    # скопирует его целиком (текст, фото, видео, оформление).
    await state.update_data(
        source_chat_id=message.chat.id, source_message_id=message.message_id
    )
    await state.set_state(BroadcastState.waiting_buttons)
    await message.answer(
        t.BROADCAST_ASK_BUTTONS.format(max_buttons=MAX_BUTTONS),
        reply_markup=_buttons_step_keyboard(),
    )


async def _show_preview(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    session: AsyncSession,
    buttons: list[LinkButton],
) -> None:
    data = await state.get_data()
    keyboard = build_keyboard(buttons)

    try:
        await bot.copy_message(
            chat_id=chat_id,
            from_chat_id=data["source_chat_id"],
            message_id=data["source_message_id"],
            reply_markup=keyboard,
        )
    except TelegramAPIError as exc:
        # Например, Telegram не принял URL кнопки - лучше узнать об этом
        # в предпросмотре, а не посреди рассылки.
        await state.clear()
        await bot.send_message(chat_id, t.BROADCAST_PREVIEW_FAILED.format(error=exc.message))
        return

    user_repo = UserRepository(session)
    recipients = await user_repo.list_telegram_ids()
    skipped = await user_repo.count_blocked()
    await state.update_data(buttons=[{"text": b.text, "url": b.url} for b in buttons])
    await state.set_state(BroadcastState.confirm)
    await bot.send_message(
        chat_id,
        t.BROADCAST_CONFIRM.format(count=len(recipients))
        + (t.BROADCAST_SKIPPED_BLOCKED.format(count=skipped) if skipped else ""),
        reply_markup=_confirm_keyboard(),
    )


@router.callback_query(F.data == CB_BROADCAST_NO_BUTTONS, BroadcastState.waiting_buttons)
async def no_buttons(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    await callback.answer()
    await _show_preview(callback.bot, callback.message.chat.id, state, session, [])


@router.message(BroadcastState.waiting_buttons, F.text, _is_not_command)
async def receive_buttons(message: Message, state: FSMContext, session: AsyncSession) -> None:
    try:
        buttons = parse_buttons(message.text)
    except ButtonParseError as exc:
        await message.answer(
            t.BROADCAST_BAD_BUTTONS.format(error=exc), reply_markup=_buttons_step_keyboard()
        )
        return
    await _show_preview(message.bot, message.chat.id, state, session, buttons)


@router.message(BroadcastState.waiting_buttons, _is_not_command)
async def buttons_need_text(message: Message) -> None:
    await message.answer(
        t.BROADCAST_BAD_BUTTONS.format(error="Кнопки нужно прислать текстом."),
        reply_markup=_buttons_step_keyboard(),
    )


async def _broadcast_and_report(
    bot: Bot,
    admin_chat_id: int,
    recipients: list[int],
    from_chat_id: int,
    message_id: int,
    keyboard: InlineKeyboardMarkup | None,
) -> None:
    global _broadcast_running
    try:
        report = await run_broadcast(bot, recipients, from_chat_id, message_id, keyboard)
        try:
            # Заблокировавших бота запоминаем, чтобы не писать им снова.
            async with get_session() as session:
                await UserRepository(session).set_blocked(report.blocked_ids, True)
        except Exception:
            logger.exception("broadcast_mark_blocked_failed")
        await bot.send_message(
            admin_chat_id,
            t.BROADCAST_REPORT.format(
                total=report.total,
                sent=report.sent,
                blocked=report.blocked,
                failed=report.failed,
            ),
        )
    except Exception:
        logger.exception("broadcast_crashed")
    finally:
        _broadcast_running = False


@router.callback_query(F.data == CB_BROADCAST_SEND, BroadcastState.confirm)
async def confirm_broadcast(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession
) -> None:
    global _broadcast_running

    if not is_admin(callback.from_user.id):
        await callback.answer(t.ADMIN_ONLY, show_alert=True)
        return

    if _broadcast_running:
        await callback.answer(t.BROADCAST_ALREADY_RUNNING, show_alert=True)
        return

    data = await state.get_data()
    if "source_message_id" not in data:
        await state.clear()
        await callback.answer(t.BROADCAST_EXPIRED, show_alert=True)
        return

    recipients = await UserRepository(session).list_telegram_ids()
    if not recipients:
        await state.clear()
        await callback.answer(t.BROADCAST_NO_RECIPIENTS, show_alert=True)
        return

    keyboard = build_keyboard([LinkButton(**b) for b in data.get("buttons", [])])
    await state.clear()
    await callback.answer()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(t.BROADCAST_STARTED.format(count=len(recipients)))

    _broadcast_running = True
    task = asyncio.create_task(
        _broadcast_and_report(
            callback.bot,
            callback.message.chat.id,
            recipients,
            data["source_chat_id"],
            data["source_message_id"],
            keyboard,
        )
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

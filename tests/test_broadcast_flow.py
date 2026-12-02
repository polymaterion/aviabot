"""Сквозные тесты диалога /broadcast и учёта заблокировавших бота."""
import asyncio
from datetime import datetime

import pytest
from aiogram.methods import CopyMessage, SendMessage
from aiogram.types import ChatMemberBanned, ChatMemberMember, ChatMemberUpdated
from aiogram.types import Chat, User as TgUser
from sqlalchemy import select

from app.bot.handlers import broadcast, membership
from app.database.models import User
from tests.harness import ADMIN, feed, make_callback, make_message, open_env


@pytest.fixture
async def env(monkeypatch):
    async with open_env(monkeypatch, broadcast.router, membership.router) as e:
        broadcast._broadcast_running = False
        yield e


@pytest.mark.asyncio
async def test_full_broadcast_flow(env):
    await feed(env.dp, env.bot, message=make_message("/broadcast", 1))
    await feed(env.dp, env.bot, message=make_message("Всем привет!", 2))
    await feed(env.dp, env.bot, message=make_message("Сайт - https://example.com", 3))

    # Предпросмотр: копия сообщения админу с URL-кнопкой.
    preview = env.session.calls_of(CopyMessage)
    assert len(preview) == 1 and preview[0].chat_id == ADMIN
    assert preview[0].from_chat_id == ADMIN and preview[0].message_id == 2
    assert preview[0].reply_markup.inline_keyboard[0][0].url == "https://example.com"
    assert any("Получателей: 3" in text for text in env.session.texts())

    await feed(env.dp, env.bot, callback_query=make_callback(broadcast.CB_BROADCAST_SEND))
    await asyncio.gather(*broadcast._background_tasks)

    sent_to = sorted(c.chat_id for c in env.session.calls_of(CopyMessage))
    # 1 предпросмотр админу + рассылка всем троим (админ тоже в базе).
    assert sent_to == [ADMIN, ADMIN, 1001, 1002]
    assert "Доставлено: 3" in env.session.last_text()
    assert broadcast._broadcast_running is False


@pytest.mark.asyncio
async def test_non_admin_is_refused_and_commands_not_swallowed(env):
    await feed(env.dp, env.bot, message=make_message("/broadcast", 1, user_id=7))
    assert "только администраторам" in env.session.last_text()

    # Админ начал рассылку, но ввёл команду - она не становится содержимым.
    env.session.calls.clear()
    await feed(env.dp, env.bot, message=make_message("/broadcast", 2))
    await feed(env.dp, env.bot, message=make_message("/start", 3))
    asks = [c.text for c in env.session.calls_of(SendMessage)]
    assert len(asks) == 1  # только приглашение к вводу, на /start шаг не сдвинулся


@pytest.mark.asyncio
async def test_bad_buttons_keep_state_and_cancel_works(env):
    await feed(env.dp, env.bot, message=make_message("/broadcast", 1))
    await feed(env.dp, env.bot, message=make_message("Текст", 2))
    await feed(env.dp, env.bot, message=make_message("не кнопка", 3))
    assert "Исправьте" in env.session.last_text()

    await feed(env.dp, env.bot, callback_query=make_callback(broadcast.CB_BROADCAST_CANCEL))
    assert not env.session.calls_of(CopyMessage)


async def _blocked_ids(env) -> set[int]:
    async with env.factory() as db:
        rows = await db.execute(select(User.telegram_id).where(User.bot_blocked.is_(True)))
        return set(rows.scalars().all())


@pytest.mark.asyncio
async def test_broadcast_remembers_blocked_users_and_skips_them_next_time(env):
    env.session.blocked_chats = {1002}

    for update in (
        {"message": make_message("/broadcast", 1)},
        {"message": make_message("Всем привет!", 2)},
        {"callback_query": make_callback(broadcast.CB_BROADCAST_NO_BUTTONS)},
        {"callback_query": make_callback(broadcast.CB_BROADCAST_SEND)},
    ):
        await feed(env.dp, env.bot, **update)
    await asyncio.gather(*broadcast._background_tasks)

    assert "Доставлено: 2" in env.session.last_text()
    assert "Заблокировали бота: 1" in env.session.last_text()
    assert await _blocked_ids(env) == {1002}

    # Вторая рассылка: заблокировавший пропущен, о нём сказано на экране подтверждения.
    env.session.calls.clear()
    await feed(env.dp, env.bot, message=make_message("/broadcast", 10))
    await feed(env.dp, env.bot, message=make_message("Ещё раз", 11))
    await feed(env.dp, env.bot, callback_query=make_callback(broadcast.CB_BROADCAST_NO_BUTTONS))
    confirm = env.session.last_text()
    assert "Получателей: 2" in confirm
    assert "Пропущено заблокировавших бота: 1" in confirm

    await feed(env.dp, env.bot, callback_query=make_callback(broadcast.CB_BROADCAST_SEND))
    await asyncio.gather(*broadcast._background_tasks)
    delivered_to = {c.chat_id for c in env.session.calls_of(CopyMessage)}
    assert 1002 not in delivered_to


def _membership_update(user_id, new_status):
    chat = Chat(id=user_id, type="private")
    user = TgUser(id=user_id, is_bot=False, first_name="U")
    bot_user = TgUser(id=123456, is_bot=True, first_name="Bot")
    member = ChatMemberMember(user=bot_user)
    banned = ChatMemberBanned(user=bot_user, until_date=datetime.now())
    return ChatMemberUpdated(
        chat=chat,
        from_user=user,
        date=datetime.now(),
        old_chat_member=member if new_status == "kicked" else banned,
        new_chat_member=banned if new_status == "kicked" else member,
    )


@pytest.mark.asyncio
async def test_block_event_marks_user_and_returning_user_is_unmarked(env):
    # Пользователь нажал «Заблокировать бота» - событие my_chat_member.
    await feed(env.dp, env.bot, my_chat_member=_membership_update(1001, "kicked"))
    assert await _blocked_ids(env) == {1001}

    # Разблокировал и сразу написал боту: пометка снимается сама.
    await feed(env.dp, env.bot, message=make_message("hello", 5, user_id=1001))
    assert await _blocked_ids(env) == set()

    # А событие разблокировки тоже снимает пометку.
    await feed(env.dp, env.bot, my_chat_member=_membership_update(1002, "kicked"))
    assert await _blocked_ids(env) == {1002}
    await feed(env.dp, env.bot, my_chat_member=_membership_update(1002, "member"))
    assert await _blocked_ids(env) == set()

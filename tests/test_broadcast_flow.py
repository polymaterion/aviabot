"""Сквозной тест диалога /broadcast: настоящий Dispatcher + поддельный Telegram."""
import asyncio
from datetime import datetime

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    AnswerCallbackQuery,
    CopyMessage,
    EditMessageReplyMarkup,
    SendMessage,
)
from aiogram.types import CallbackQuery, Chat, Message, MessageEntity, MessageId, Update
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.bot.handlers import broadcast
from app.bot.middlewares.db import DatabaseMiddleware  # noqa: F401  (проверка импорта)
from app.database.models import Base, User

ADMIN = 42


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def close(self):
        pass

    async def stream_content(self, *a, **kw):  # pragma: no cover
        raise NotImplementedError

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, CopyMessage):
            return MessageId(message_id=500)
        if isinstance(method, SendMessage):
            return Message(
                message_id=600,
                date=datetime.now(),
                chat=Chat(id=method.chat_id, type="private"),
                text=method.text,
            )
        return True  # AnswerCallbackQuery, EditMessageReplyMarkup


def _admin_message(text, message_id, user_id=ADMIN):
    entities = [MessageEntity(type="bot_command", offset=0, length=len(text))] if text.startswith("/") else None
    return Message(
        message_id=message_id,
        date=datetime.now(),
        chat=Chat(id=user_id, type="private"),
        from_user=TgUser(id=user_id, is_bot=False, first_name="U"),
        text=text,
        entities=entities,
    )


def _callback(data):
    return CallbackQuery(
        id="cb",
        from_user=TgUser(id=ADMIN, is_bot=False, first_name="Admin"),
        chat_instance="x",
        message=_admin_message("prompt", 900),
        data=data,
    )


@pytest.fixture
async def env():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        s.add_all([User(telegram_id=ADMIN), User(telegram_id=1001), User(telegram_id=1002)])
        await s.commit()

    async def db_middleware(handler, event, data):
        async with factory() as session:
            data["session"] = session
            return await handler(event, data)

    session = FakeSession()
    bot = Bot("123456:TEST", session=session)
    dp = Dispatcher()
    dp.update.middleware(db_middleware)
    broadcast.router._parent_router = None  # роутер модульный - отцепляем от прошлого теста
    dp.include_router(broadcast.router)
    yield dp, bot, session
    await engine.dispose()


async def _feed(dp, bot, **update_fields):
    await dp.feed_update(bot, Update(update_id=1, **update_fields))


@pytest.mark.asyncio
async def test_full_broadcast_flow(env):
    dp, bot, session = env
    broadcast._broadcast_running = False

    await _feed(dp, bot, message=_admin_message("/broadcast", 1))
    await _feed(dp, bot, message=_admin_message("Всем привет!", 2))
    await _feed(dp, bot, message=_admin_message("Сайт - https://example.com", 3))

    # Предпросмотр: копия сообщения админу с URL-кнопкой.
    preview = [c for c in session.calls if isinstance(c, CopyMessage)]
    assert len(preview) == 1 and preview[0].chat_id == ADMIN
    assert preview[0].from_chat_id == ADMIN and preview[0].message_id == 2
    assert preview[0].reply_markup.inline_keyboard[0][0].url == "https://example.com"
    confirm_texts = [c.text for c in session.calls if isinstance(c, SendMessage)]
    assert any("Получателей: 3" in text for text in confirm_texts)

    await _feed(dp, bot, callback_query=_callback(broadcast.CB_BROADCAST_SEND))
    await asyncio.gather(*broadcast._background_tasks)

    sent_to = sorted(
        c.chat_id for c in session.calls if isinstance(c, CopyMessage)
    )
    # 1 предпросмотр админу + рассылка всем троим (админ тоже в базе).
    assert sent_to == [ADMIN, ADMIN, 1001, 1002]
    report = [c.text for c in session.calls if isinstance(c, SendMessage)][-1]
    assert "Доставлено: 3" in report
    assert broadcast._broadcast_running is False


@pytest.mark.asyncio
async def test_non_admin_is_refused_and_commands_not_swallowed(env):
    dp, bot, session = env

    await _feed(dp, bot, message=_admin_message("/broadcast", 1, user_id=7))
    assert "только администраторам" in session.calls[-1].text

    # Админ начал рассылку, но ввёл команду - она не становится содержимым.
    session.calls.clear()
    await _feed(dp, bot, message=_admin_message("/broadcast", 2))
    await _feed(dp, bot, message=_admin_message("/start", 3))
    asks = [c.text for c in session.calls if isinstance(c, SendMessage)]
    assert len(asks) == 1  # только приглашение к вводу, на /start шаг не сдвинулся


@pytest.mark.asyncio
async def test_bad_buttons_keep_state_and_cancel_works(env):
    dp, bot, session = env
    await _feed(dp, bot, message=_admin_message("/broadcast", 1))
    await _feed(dp, bot, message=_admin_message("Текст", 2))
    await _feed(dp, bot, message=_admin_message("не кнопка", 3))
    assert "Исправьте" in session.calls[-1].text

    await _feed(dp, bot, callback_query=_callback(broadcast.CB_BROADCAST_CANCEL))
    assert not any(isinstance(c, CopyMessage) for c in session.calls)

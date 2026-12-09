"""Общий каркас сквозных тестов: настоящий Dispatcher + поддельный Telegram +
SQLite в памяти. Позволяет прогнать обработчики целиком, без сети."""
from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramForbiddenError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import CopyMessage, SendMessage, SendPhoto
from aiogram.types import (
    CallbackQuery,
    Chat,
    Message,
    MessageEntity,
    MessageId,
    PhotoSize,
    Update,
)
from aiogram.types import User as TgUser
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.bot.middlewares import db as db_middleware_module
from app.bot.middlewares.db import DatabaseMiddleware
from app.database import session as session_module
from app.database.models import Base, User

ADMIN = 42


class FakeSession(BaseSession):
    """Вместо сети запоминает вызовы методов Bot API и отвечает правдоподобно."""

    def __init__(self):
        super().__init__()
        self.calls: list = []
        self.blocked_chats: set[int] = set()  # этим чатам любая отправка даёт Forbidden
        self._next_message_id = 1000

    async def close(self):
        pass

    async def stream_content(self, *a, **kw):  # pragma: no cover
        raise NotImplementedError

    def _new_id(self) -> int:
        self._next_message_id += 1
        return self._next_message_id

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        chat_id = getattr(method, "chat_id", None)
        if chat_id in self.blocked_chats and isinstance(method, (CopyMessage, SendMessage, SendPhoto)):
            raise TelegramForbiddenError(method, "Forbidden: bot was blocked by the user")

        if isinstance(method, CopyMessage):
            return MessageId(message_id=500)
        if isinstance(method, SendMessage):
            return Message(
                message_id=self._new_id(),
                date=datetime.now(),
                chat=Chat(id=method.chat_id, type="private"),
                text=method.text,
            )
        if isinstance(method, SendPhoto):
            return Message(
                message_id=self._new_id(),
                date=datetime.now(),
                chat=Chat(id=method.chat_id, type="private"),
                caption=method.caption,
                photo=[PhotoSize(file_id="logo-file-id", file_unique_id="u", width=1, height=1)],
            )
        return True  # AnswerCallbackQuery, EditMessage*, DeleteMessage, ...

    # --- удобные выборки для проверок ---

    def texts(self) -> list[str]:
        """Всё, что бот показал пользователю: тексты, подписи, правки подписей."""
        shown = []
        for call in self.calls:
            text = getattr(call, "text", None) or getattr(call, "caption", None)
            if text:
                shown.append(text)
        return shown

    def last_text(self) -> str:
        return self.texts()[-1]

    def calls_of(self, method_type) -> list:
        return [c for c in self.calls if isinstance(c, method_type)]


def make_message(text: str, message_id: int = 1, user_id: int = ADMIN, **extra) -> Message:
    entities = (
        [MessageEntity(type="bot_command", offset=0, length=len(text.split()[0]))]
        if text.startswith("/")
        else None
    )
    return Message(
        message_id=message_id,
        date=datetime.now(),
        chat=Chat(id=user_id, type="private"),
        from_user=TgUser(id=user_id, is_bot=False, first_name="U", **extra),
        text=text,
        entities=entities,
    )


def make_callback(data: str, user_id: int = ADMIN, message_id: int = 900, **extra) -> CallbackQuery:
    return CallbackQuery(
        id="cb",
        from_user=TgUser(id=user_id, is_bot=False, first_name="U", **extra),
        chat_instance="x",
        message=make_message("prompt", message_id=message_id, user_id=user_id),
        data=data,
    )


async def feed(dp: Dispatcher, bot: Bot, **update_fields) -> None:
    await dp.feed_update(bot, Update(update_id=1, **update_fields))


@dataclass
class Env:
    dp: Dispatcher
    bot: Bot
    session: FakeSession
    factory: async_sessionmaker


def _patch_get_session(monkeypatch, replacement) -> None:
    """Подменяет get_session во всех модулях приложения, где он импортирован."""
    original = session_module.get_session
    monkeypatch.setattr(session_module, "get_session", replacement)
    for name, module in list(sys.modules.items()):
        if name.startswith("app.") and getattr(module, "get_session", None) is original:
            monkeypatch.setattr(module, "get_session", replacement)


@asynccontextmanager
async def open_env(
    monkeypatch, *routers, user_ids=(ADMIN, 1001, 1002), app_dispatcher=False, **workflow_data
):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as seed:
        # language_chosen=True: тестовые пользователи «уже выбрали язык»
        seed.add_all([User(telegram_id=uid, language_chosen=True) for uid in user_ids])
        await seed.commit()

    @asynccontextmanager
    async def test_get_session():
        async with factory() as session:
            yield session
            await session.commit()

    _patch_get_session(monkeypatch, test_get_session)
    # настоящий middleware: создаёт пользователя, снимает пометку «заблокировал»
    assert db_middleware_module.get_session is test_get_session

    fake = FakeSession()
    bot = Bot("123456:TEST", session=fake)
    if app_dispatcher:
        # Настоящая сборка приложения (все роутеры, middleware, зависимости).
        import importlib
        import pkgutil

        from app.bot import handlers as handlers_package
        from app.main import build_dispatcher

        # Модульные роутеры переиспользуются между тестами: отцепляем их все
        # (список не ведём вручную - новый роутер подхватится сам).
        for info in pkgutil.iter_modules(handlers_package.__path__):
            module = importlib.import_module(f"{handlers_package.__name__}.{info.name}")
            if hasattr(module, "router"):
                module.router._parent_router = None
        dp = build_dispatcher(MemoryStorage(), workflow_data["services"], workflow_data["alerter"])
    else:
        dp = Dispatcher(storage=MemoryStorage(), **workflow_data)
        dp.update.middleware(DatabaseMiddleware())
        for router in routers:
            router._parent_router = None  # модульные роутеры переиспользуются между тестами
            dp.include_router(router)
    try:
        yield Env(dp=dp, bot=bot, session=fake, factory=factory)
    finally:
        await engine.dispose()

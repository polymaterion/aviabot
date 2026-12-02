from types import SimpleNamespace

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramForbiddenError
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.models import Base, NotificationType, User
from app.providers.base import FlightResult
from app.scheduler.monitoring import _process_subscription
from app.services.notification_service import NotificationService


class ForbiddenSession(BaseSession):
    """Любая отправка сообщения заканчивается «бот заблокирован»."""

    async def close(self):
        pass

    async def stream_content(self, *a, **kw):  # pragma: no cover
        raise NotImplementedError

    async def make_request(self, bot, method, timeout=None):
        raise TelegramForbiddenError(method, "Forbidden: bot was blocked by the user")


def _flight() -> FlightResult:
    return FlightResult(
        external_id="x",
        provider="fake",
        airline="TK",
        flight_number=None,
        origin="MOW",
        destination="ASB",
        price=100.0,
        currency="USD",
    )


@pytest.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        session.add(User(telegram_id=777))
        await session.commit()
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_forbidden_on_price_alert_marks_user_blocked(db):
    city = SimpleNamespace(name="Москва", display_name="Москва")
    service = NotificationService(
        bot=Bot("123456:TEST", session=ForbiddenSession()),
        session=db,
        storage=MemoryStorage(),
        city_service=SimpleNamespace(get_by_iata=lambda iata: city),
        airport_service=SimpleNamespace(city_name=lambda iata: iata),
        affiliate_service=SimpleNamespace(build_search_link=lambda **kw: "https://example.com"),
    )

    await service._send_notification(
        telegram_id=777,
        notification_type=NotificationType.NEW_FLIGHT,
        flight=_flight(),
        date_str="01.01.2027",
        price=100.0,
        previous_price=None,
    )

    user = (await db.execute(select(User).where(User.telegram_id == 777))).scalar_one()
    assert user.bot_blocked is True


class _RecordingNotifier:
    def __init__(self):
        self.calls = []

    async def process_subscription_result(
        self, subscription, best, flight_id, telegram_id, notifications_enabled
    ):
        self.calls.append((telegram_id, notifications_enabled, best))


def _subscription(*, notifications_enabled, bot_blocked):
    return SimpleNamespace(
        direct_only=False,
        max_price=None,
        user=SimpleNamespace(
            telegram_id=777, notifications_enabled=notifications_enabled, bot_blocked=bot_blocked
        ),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("notifications_enabled", "bot_blocked", "expected"),
    [(True, False, True), (True, True, False), (False, False, False)],
)
async def test_monitoring_does_not_notify_blocked_users(notifications_enabled, bot_blocked, expected):
    notifier = _RecordingNotifier()
    await _process_subscription(
        _subscription(notifications_enabled=notifications_enabled, bot_blocked=bot_blocked),
        [_flight()],
        {},
        notifier,
    )

    (telegram_id, send_allowed, best) = notifier.calls[0]
    assert send_allowed is expected
    assert best is not None  # цены по подписке отслеживаются и у заблокировавших

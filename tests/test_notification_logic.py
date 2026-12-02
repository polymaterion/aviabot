"""Логика решений мониторинга цен: когда слать уведомление, а когда промолчать."""
from datetime import date, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.models import Base, Notification, NotificationType, Subscription, User
from app.providers.base import FlightResult
from app.services.notification_service import NotificationService


def _flight(price: float, currency: str = "USD", external_id: str = "x") -> FlightResult:
    return FlightResult(
        provider="fake",
        external_id=external_id,
        airline="T5",
        flight_number=None,
        origin="MOW",
        destination="ASB",
        price=price,
        currency=currency,
        departure_datetime=datetime(2027, 1, 10, 8, 30),
    )


class RecordingNotificationService(NotificationService):
    """Вместо отправки в Telegram запоминает, что было бы отправлено."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sent: list[tuple[NotificationType, float | None]] = []

    async def _send_notification(self, *, notification_type, price, previous_price, **kwargs):
        self.sent.append((notification_type, previous_price))


@pytest.fixture
async def env():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        user = User(telegram_id=1)
        session.add(user)
        await session.flush()
        subscription = Subscription(
            user_id=user.id,
            origin="MOW",
            destination="ASB",
            departure_date=date(2027, 1, 10),
            currency="USD",
            search_key="k",
            last_seen_available=False,
            last_known_price=None,
        )
        session.add(subscription)
        await session.commit()
        service = RecordingNotificationService(
            bot=None,
            session=session,
            storage=None,
            city_service=None,
            airport_service=None,
            affiliate_service=None,
        )
        yield service, subscription, session
    await engine.dispose()


async def _feed(service, subscription, best, *, enabled=True):
    await service.process_subscription_result(
        subscription, best, flight_id=None, telegram_id=1, notifications_enabled=enabled
    )


@pytest.mark.asyncio
async def test_first_found_ticket_is_reported_as_new(env):
    service, sub, _ = env
    await _feed(service, sub, _flight(100))

    assert service.sent == [(NotificationType.NEW_FLIGHT, None)]
    assert (sub.last_seen_available, float(sub.last_known_price)) == (True, 100.0)


@pytest.mark.asyncio
async def test_price_drop_above_threshold_notifies(env):
    service, sub, _ = env
    await _feed(service, sub, _flight(100))
    service.sent.clear()

    await _feed(service, sub, _flight(90))  # -10 USD > порога 5

    assert service.sent == [(NotificationType.PRICE_DROP, 100.0)]


@pytest.mark.asyncio
@pytest.mark.parametrize("new_price", [96, 100, 130])  # мелкое снижение, без изменений, рост
async def test_small_drop_unchanged_or_rise_stays_silent(env, new_price):
    service, sub, _ = env
    await _feed(service, sub, _flight(100))
    service.sent.clear()

    await _feed(service, sub, _flight(new_price))

    assert service.sent == []
    assert float(sub.last_known_price) == new_price  # состояние при этом обновляется


@pytest.mark.asyncio
@pytest.mark.parametrize(("drop", "expected"), [(200, False), (301, True)])
async def test_threshold_is_per_currency(env, drop, expected):
    """300 рублей - существенно, а 300 долларов - нет: порог задан по валюте."""
    service, sub, _ = env
    await _feed(service, sub, _flight(10_000, currency="RUB"))
    service.sent.clear()

    await _feed(service, sub, _flight(10_000 - drop, currency="RUB"))

    assert bool(service.sent) is expected


@pytest.mark.asyncio
async def test_ticket_that_disappears_and_returns_is_reported_as_back(env):
    """Регрессия: раньше при исчезновении билета цена стиралась, и
    «снова доступен» не срабатывало никогда - всегда шло «найден новый»."""
    service, sub, _ = env
    await _feed(service, sub, _flight(100))
    service.sent.clear()

    await _feed(service, sub, None)  # билета нет
    assert service.sent == []
    assert sub.last_seen_available is False

    await _feed(service, sub, _flight(95))  # вернулся

    assert service.sent == [(NotificationType.FLIGHT_BACK, 100.0)]


@pytest.mark.asyncio
async def test_no_repeat_alert_while_state_does_not_change(env):
    service, sub, _ = env
    await _feed(service, sub, _flight(100))
    service.sent.clear()

    for _ in range(3):
        await _feed(service, sub, _flight(100))

    assert service.sent == []


@pytest.mark.asyncio
async def test_disabled_notifications_track_state_but_send_nothing(env):
    service, sub, session = env

    await _feed(service, sub, _flight(100), enabled=False)

    assert service.sent == []
    assert (sub.last_seen_available, float(sub.last_known_price)) == (True, 100.0)
    # Событие всё равно попадает в историю уведомлений.
    kinds = (await session.execute(select(Notification.type))).scalars().all()
    assert kinds == [NotificationType.NEW_FLIGHT]

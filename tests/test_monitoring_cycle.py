"""Цикл мониторинга цен целиком: группировка запросов, фильтры подписок, сбои."""
import pytest
from aiogram import Bot
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import select

from app.config.settings import get_settings
from app.container import build_services
from app.database.models import Notification, NotificationType, Subscription, User
from app.scheduler import monitoring
from app.scheduler.monitoring import CycleResult, monitoring_job, run_monitoring_cycle
from app.services.notification_service import NotificationService
from app.services.search_key import SearchParams
from app.services.subscription_service import SubscriptionService
from datetime import date

from tests.fakes import FakeProvider, make_flight
from tests.harness import FakeSession, open_env

DEPARTURE = date(2027, 1, 10)


@pytest.fixture
async def env(monkeypatch):
    sent = []

    async def record(self, *, telegram_id, notification_type, **kwargs):
        sent.append((telegram_id, notification_type))

    monkeypatch.setattr(NotificationService, "_send_notification", record)
    async with open_env(monkeypatch, user_ids=(1, 2, 3)) as e:
        e.sent = sent
        yield e


async def _subscribe(env, telegram_id, destination="ASB", max_price=None, direct_only=False):
    async with env.factory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == telegram_id))).scalar_one()
        params = SearchParams(
            origin="MOW",
            destination=destination,
            departure_date=DEPARTURE,
            max_price=max_price,
            direct_only=direct_only,
        )
        await SubscriptionService(session).create_subscription(user_id=user.id, params=params)
        await session.commit()


def _services(provider):
    return build_services(get_settings(), provider=provider)


def _bot():
    return Bot("123456:TEST", session=FakeSession())


@pytest.mark.asyncio
async def test_same_route_is_requested_once_and_each_subscription_applies_its_own_budget(env):
    provider = FakeProvider([make_flight("a", 150), make_flight("b", 300)])
    await _subscribe(env, 1, max_price=200)  # 150 укладывается
    await _subscribe(env, 2, max_price=100)  # ничего не подходит
    await _subscribe(env, 3, max_price=None)  # любая цена

    result = await run_monitoring_cycle(_bot(), _services(provider), MemoryStorage())

    assert len(provider.calls) == 1  # три подписки - один запрос к провайдеру
    assert result == CycleResult(groups=1, failed_groups=0)
    assert sorted(env.sent) == [(1, NotificationType.NEW_FLIGHT), (3, NotificationType.NEW_FLIGHT)]


@pytest.mark.asyncio
async def test_direct_only_subscription_ignores_flights_with_transfers(env):
    provider = FakeProvider([make_flight("cheap", 50, direct=False), make_flight("direct", 200)])
    await _subscribe(env, 1, direct_only=True)

    await run_monitoring_cycle(_bot(), _services(provider), MemoryStorage())

    async with env.factory() as session:
        sub = (await session.execute(select(Subscription))).scalar_one()
    assert float(sub.last_known_price) == 200.0  # дешёвый вариант с пересадкой не считается


@pytest.mark.asyncio
async def test_failed_group_does_not_stop_other_groups(env):
    provider = FakeProvider(by_destination={"IST": [make_flight("i", 80, destination="IST")]},
                            failing_destinations={"ASB"})
    await _subscribe(env, 1, destination="ASB")
    await _subscribe(env, 2, destination="IST")

    result = await run_monitoring_cycle(_bot(), _services(provider), MemoryStorage())

    assert result == CycleResult(groups=2, failed_groups=1)
    assert result.all_failed is False
    assert env.sent == [(2, NotificationType.NEW_FLIGHT)]


@pytest.mark.asyncio
async def test_no_subscriptions_is_neither_success_nor_failure(env):
    result = await run_monitoring_cycle(_bot(), _services(FakeProvider()), MemoryStorage())
    assert result == CycleResult()
    assert result.all_failed is False


@pytest.mark.asyncio
async def test_blocked_user_is_tracked_but_not_notified(env):
    async with env.factory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == 1))).scalar_one()
        user.bot_blocked = True
        await session.commit()
    await _subscribe(env, 1)

    await run_monitoring_cycle(_bot(), _services(FakeProvider([make_flight("a", 100)])), MemoryStorage())

    assert env.sent == []
    async with env.factory() as session:
        sub = (await session.execute(select(Subscription))).scalar_one()
        kinds = (await session.execute(select(Notification.type))).scalars().all()
    assert float(sub.last_known_price) == 100.0  # цена отслеживается
    assert kinds == [NotificationType.NEW_FLIGHT]  # история ведётся


class RecordingHealth:
    def __init__(self):
        self.records: list[tuple[bool, str]] = []

    async def record(self, *, failed, detail=""):
        self.records.append((failed, detail))


@pytest.mark.asyncio
async def test_job_reports_total_provider_outage_as_failed_cycle(env):
    await _subscribe(env, 1, destination="ASB")
    await _subscribe(env, 2, destination="IST")
    health = RecordingHealth()

    await monitoring_job(_bot(), _services(FakeProvider(failing_destinations={"ASB", "IST"})),
                         MemoryStorage(), health)

    assert [failed for failed, _ in health.records] == [True]
    assert "2" in health.records[0][1]


@pytest.mark.asyncio
async def test_job_reports_partial_outage_as_success_and_empty_cycle_as_nothing(env):
    health = RecordingHealth()
    await monitoring_job(_bot(), _services(FakeProvider()), MemoryStorage(), health)
    assert health.records == []  # подписок нет - ничего не записываем

    await _subscribe(env, 1, destination="ASB")
    await _subscribe(env, 2, destination="IST")
    await monitoring_job(_bot(), _services(FakeProvider(failing_destinations={"ASB"})),
                         MemoryStorage(), health)
    assert [failed for failed, _ in health.records] == [False]


@pytest.mark.asyncio
async def test_job_reports_crashed_cycle_as_failed(env, monkeypatch):
    async def crash(*args, **kwargs):
        raise RuntimeError("db is down")

    monkeypatch.setattr(monitoring, "run_monitoring_cycle", crash)
    health = RecordingHealth()

    await monitoring_job(_bot(), _services(FakeProvider()), MemoryStorage(), health)

    failed, detail = health.records[0]
    assert failed is True and "RuntimeError" in detail and "db is down" in detail

"""Подписки с прошедшей датой вылета сами выходят из мониторинга и из списка."""
from datetime import timedelta

import pytest
from aiogram import Bot
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import select

from app.config.settings import get_settings
from app.container import build_services
from app.database.models import Subscription, SubscriptionStatus, User
from app.scheduler.monitoring import run_monitoring_cycle
from app.services.notification_service import NotificationService
from app.services.search_key import SearchParams
from app.services.subscription_service import SubscriptionService, utc_today

from tests.fakes import FakeProvider, make_flight
from tests.harness import FakeSession, open_env

TODAY = utc_today()
YESTERDAY = TODAY - timedelta(days=1)
NEXT_MONTH = TODAY + timedelta(days=30)


@pytest.fixture
async def env(monkeypatch):
    sent = []

    async def record(self, *, telegram_id, notification_type, **kwargs):
        sent.append((telegram_id, notification_type))

    monkeypatch.setattr(NotificationService, "_send_notification", record)
    async with open_env(monkeypatch, user_ids=(1,)) as e:
        e.sent = sent
        yield e


async def _subscribe(env, **params) -> int:
    params.setdefault("origin", "MOW")
    params.setdefault("destination", "ASB")
    async with env.factory() as session:
        user = (await session.execute(select(User).where(User.telegram_id == 1))).scalar_one()
        sub = await SubscriptionService(session).create_subscription(
            user_id=user.id, params=SearchParams(**params)
        )
        await session.commit()
        return sub.id


async def _status(env, sub_id) -> SubscriptionStatus:
    async with env.factory() as session:
        return (await session.get(Subscription, sub_id)).status


async def _cycle(provider):
    bot = Bot("123456:TEST", session=FakeSession())
    return await run_monitoring_cycle(bot, build_services(get_settings(), provider=provider), MemoryStorage())


@pytest.mark.asyncio
async def test_cycle_expires_past_subscription_without_querying_provider(env):
    past = await _subscribe(env, departure_date=YESTERDAY)
    provider = FakeProvider([make_flight("a", 100)])

    await _cycle(provider)

    assert await _status(env, past) == SubscriptionStatus.EXPIRED
    assert provider.calls == []  # искать по прошедшей дате незачем
    assert env.sent == []  # и уведомлять тоже


@pytest.mark.asyncio
async def test_subscription_stays_active_on_departure_day(env):
    today_sub = await _subscribe(env, departure_date=TODAY)
    future = await _subscribe(env, departure_date=NEXT_MONTH)
    provider = FakeProvider([make_flight("a", 100)])

    await _cycle(provider)

    assert await _status(env, today_sub) == SubscriptionStatus.ACTIVE
    assert await _status(env, future) == SubscriptionStatus.ACTIVE
    assert len(provider.calls) == 2


@pytest.mark.asyncio
async def test_flexible_subscription_lives_until_end_of_range(env):
    ended = await _subscribe(
        env, flexible=True,
        departure_date_from=YESTERDAY - timedelta(days=5), departure_date_to=YESTERDAY,
    )
    running = await _subscribe(
        env, flexible=True,
        departure_date_from=YESTERDAY, departure_date_to=NEXT_MONTH,
    )

    await _cycle(FakeProvider([make_flight("a", 100)]))

    assert await _status(env, ended) == SubscriptionStatus.EXPIRED
    assert await _status(env, running) == SubscriptionStatus.ACTIVE  # диапазон ещё идёт


@pytest.mark.asyncio
async def test_expired_subscription_is_not_shown_even_before_the_cycle_runs(env):
    past = await _subscribe(env, departure_date=YESTERDAY)
    future = await _subscribe(env, departure_date=NEXT_MONTH)

    async with env.factory() as session:
        user = (await session.execute(select(User))).scalar_one()
        shown = await SubscriptionService(session).list_for_user(user.id)

    assert [s.id for s in shown] == [future]
    assert await _status(env, past) == SubscriptionStatus.ACTIVE  # в базе пока не помечена


@pytest.mark.asyncio
async def test_expired_subscription_does_not_block_a_new_identical_one(env):
    first = await _subscribe(env, departure_date=NEXT_MONTH)
    async with env.factory() as session:
        sub = await session.get(Subscription, first)
        sub.status = SubscriptionStatus.EXPIRED
        await session.commit()

    second = await _subscribe(env, departure_date=NEXT_MONTH)

    assert second != first
    assert await _status(env, second) == SubscriptionStatus.ACTIVE


@pytest.mark.asyncio
async def test_subscription_without_dates_is_never_expired(env):
    sub_id = await _subscribe(env)  # нет ни одной даты - срок неизвестен
    await _cycle(FakeProvider([make_flight("a", 100)]))
    assert await _status(env, sub_id) == SubscriptionStatus.ACTIVE

from datetime import date, datetime, timedelta, timezone

import pytest
from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.methods import AnswerCallbackQuery, SendMessage

from app.bot.handlers import admin, errors
from app.config.settings import get_settings
from app.container import build_services
from app.database.models import (
    Notification,
    NotificationType,
    Search,
    Subscription,
    SubscriptionStatus,
    User,
)
from app.services.stats_service import collect_stats
from tests.fakes import FakeProvider
from tests.harness import ADMIN, feed, make_callback, make_message, open_env

# ---------------- обработчик ошибок ----------------

crashing_router = Router(name="crashing")


@crashing_router.message(Command("boom"))
async def boom(message):
    raise ValueError("kaput <b>")


@crashing_router.message(Command("stale"))
async def stale(message):
    raise TelegramBadRequest(method=SendMessage(chat_id=1, text="x"), message="Bad Request: message is not modified")


@crashing_router.callback_query()
async def boom_callback(callback):
    raise KeyError("missing")


class RecordingAlerter:
    def __init__(self):
        self.alerts: list[tuple[str, str]] = []

    async def alert(self, kind, text, *, throttle=True):
        self.alerts.append((kind, text))
        return True


@pytest.fixture
async def err_env(monkeypatch):
    alerter = RecordingAlerter()
    async with open_env(monkeypatch, errors.router, crashing_router, alerter=alerter) as e:
        e.alerter = alerter
        yield e


@pytest.mark.asyncio
async def test_unhandled_error_replies_to_user_and_alerts_admin_without_traceback(err_env):
    await feed(err_env.dp, err_env.bot, message=make_message("/boom", 1, user_id=1001))

    assert "Что-то пошло не так" in err_env.session.last_text()
    ((kind, text),) = err_env.alerter.alerts
    assert kind == "handler_error:ValueError"
    assert "ValueError" in text and "1001" in text and "boom" in text
    assert "&lt;b&gt;" in text  # текст ошибки экранирован под HTML-режим
    assert "Traceback" not in text


@pytest.mark.asyncio
async def test_error_in_button_handler_answers_callback_with_alert(err_env):
    await feed(err_env.dp, err_env.bot, callback_query=make_callback("anything", user_id=1001))

    (answer,) = err_env.session.calls_of(AnswerCallbackQuery)
    assert answer.show_alert is True and "Что-то пошло не так" in answer.text
    assert [k for k, _ in err_env.alerter.alerts] == ["handler_error:KeyError"]


@pytest.mark.asyncio
async def test_benign_telegram_error_is_silent(err_env):
    await feed(err_env.dp, err_env.bot, message=make_message("/stale", 1, user_id=1001))

    assert err_env.session.texts() == []
    assert err_env.alerter.alerts == []


# ---------------- /stats ----------------

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def _ago(**delta):
    return NOW - timedelta(**delta)


@pytest.fixture
async def stats_env(monkeypatch):
    services = build_services(get_settings(), provider=FakeProvider())
    async with open_env(monkeypatch, admin.router, user_ids=(), services=services) as e:
        async with e.factory() as s:
            users = [
                User(telegram_id=1, created_at=_ago(hours=1)),
                User(telegram_id=2, created_at=_ago(hours=23)),
                User(telegram_id=3, created_at=_ago(days=3), bot_blocked=True),
                User(telegram_id=4, created_at=_ago(days=6, hours=23)),
                User(telegram_id=5, created_at=_ago(days=8)),
                User(telegram_id=ADMIN, created_at=_ago(days=30)),
            ]
            s.add_all(users)
            await s.flush()
            u = users[0].id

            def search(o, d, **delta):
                return Search(user_id=u, origin=o, destination=d, created_at=_ago(**delta))

            s.add_all(
                [search("MOW", "ASB", hours=1), search("MOW", "ASB", hours=2), search("MOW", "ASB", days=2),
                 search("IST", "ASB", hours=5), search("LED", "ASB", days=5),
                 search("MOW", "IST", days=9)]  # старше недели: ни в окнах, ни в топе
            )
            for status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.ACTIVE, SubscriptionStatus.EXPIRED,
                           SubscriptionStatus.DELETED):
                s.add(Subscription(user_id=u, origin="MOW", destination="ASB", departure_date=date(2027, 1, 1),
                                   search_key="k", status=status))
            await s.flush()
            for days in (1, 6, 8):
                s.add(Notification(user_id=u, type=NotificationType.NEW_FLIGHT, created_at=_ago(days=days)))
            await s.commit()
        e.services = services
        yield e


@pytest.mark.asyncio
async def test_collect_stats_uses_rolling_windows(stats_env):
    async with stats_env.factory() as session:
        stats = await collect_stats(session, now=NOW)

    assert stats.users_total == 6
    assert (stats.users_24h, stats.users_7d) == (2, 4)
    assert stats.users_blocked == 1
    assert stats.subscriptions_active == 2  # приостановленные и удалённые не в счёте
    assert (stats.searches_24h, stats.searches_7d) == (3, 5)
    assert stats.notifications_7d == 2
    assert stats.top_routes == [("MOW", "ASB", 3), ("IST", "ASB", 1), ("LED", "ASB", 1)]


@pytest.mark.asyncio
async def test_stats_command_for_admin_shows_report_with_city_names(stats_env):
    await feed(stats_env.dp, stats_env.bot, message=make_message("/stats", 1))

    text = stats_env.session.last_text()
    assert "Статистика" in text and "Всего: 6" in text
    assert "Москва (MOW) ➜ Ашхабад (ASB)" in text


@pytest.mark.asyncio
async def test_stats_command_is_admin_only(stats_env):
    await feed(stats_env.dp, stats_env.bot, message=make_message("/stats", 1, user_id=7))

    assert "только администраторам" in stats_env.session.last_text()
    assert "Статистика" not in stats_env.session.last_text()

import pytest
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

from app.services.alerting import AdminAlerter, MonitoringHealth


class FakeBot:
    def __init__(self, forbidden=()):
        self.sent: list[tuple[int, str]] = []
        self.forbidden = set(forbidden)

    async def send_message(self, chat_id, text):
        if chat_id in self.forbidden:
            raise TelegramForbiddenError(SendMessage(chat_id=chat_id, text=text), "blocked")
        self.sent.append((chat_id, text))


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.mark.asyncio
async def test_alert_is_throttled_per_kind_and_resumes_after_cooldown():
    bot, clock = FakeBot(), Clock()
    alerter = AdminAlerter(bot, {1, 2}, cooldown_seconds=1800, clock=clock)

    assert await alerter.alert("error:A", "первое") is True
    assert await alerter.alert("error:A", "то же самое") is False  # подавлено
    assert await alerter.alert("error:B", "другой вид") is True  # виды независимы
    assert [text for _, text in bot.sent] == ["первое", "первое", "другой вид", "другой вид"]  # 2 админа

    clock.now += 1801
    assert await alerter.alert("error:A", "снова") is True


@pytest.mark.asyncio
async def test_alert_without_admins_does_nothing():
    bot = FakeBot()
    assert await AdminAlerter(bot, set()).alert("k", "text") is False
    assert bot.sent == []


@pytest.mark.asyncio
async def test_blocked_admin_does_not_break_alert_for_others():
    bot = FakeBot(forbidden={1})
    assert await AdminAlerter(bot, {1, 2}).alert("k", "text") is True
    assert bot.sent == [(2, "text")]


class RecordingAlerter:
    def __init__(self):
        self.alerts: list[tuple[str, str]] = []

    async def alert(self, kind, text, *, throttle=True):
        self.alerts.append((kind, text))
        return True


@pytest.mark.asyncio
async def test_health_alerts_once_on_third_consecutive_failure_and_once_on_recovery():
    alerter = RecordingAlerter()
    health = MonitoringHealth(alerter, failure_threshold=3)

    await health.record(failed=True, detail="d")
    await health.record(failed=True, detail="d")
    assert alerter.alerts == []  # два сбоя - ещё не авария

    await health.record(failed=True, detail="провайдер молчит")
    assert [k for k, _ in alerter.alerts] == ["monitoring_down"]
    assert "провайдер молчит" in alerter.alerts[0][1] and "3" in alerter.alerts[0][1]

    await health.record(failed=True)
    await health.record(failed=True)
    assert len(alerter.alerts) == 1  # без повторов, пока авария не закончилась

    await health.record(failed=False)
    assert [k for k, _ in alerter.alerts] == ["monitoring_down", "monitoring_recovered"]

    await health.record(failed=False)
    assert len(alerter.alerts) == 2  # «восстановился» - тоже один раз


@pytest.mark.asyncio
async def test_health_non_consecutive_failures_never_alert():
    alerter = RecordingAlerter()
    health = MonitoringHealth(alerter, failure_threshold=3)

    for failed in (True, True, False, True, True, False, True):
        await health.record(failed=failed)

    assert alerter.alerts == []
    assert health.consecutive_failures == 1

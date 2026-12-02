"""Главные кнопки через НАСТОЯЩУЮ сборку приложения (app.main.build_dispatcher).

Остальные сквозные тесты подключают только нужные роутеры; этот ловит ошибки
сборки: не переданную обработчику зависимость, забытый роутер, сломанный
порядок middleware."""
import pytest

from app.bot.keyboards.settings import (
    CB_SETTINGS_CURRENCY,
    CB_SETTINGS_LANGUAGE,
    CB_SETTINGS_NOTIFICATIONS_TOGGLE,
)
from app.config.settings import get_settings
from app.container import build_services
from tests.fakes import FakeProvider
from tests.harness import ADMIN, feed, make_callback, make_message, open_env


class RecordingAlerter:
    def __init__(self):
        self.alerts = []

    async def alert(self, kind, text, *, throttle=True):
        self.alerts.append((kind, text))
        return True


@pytest.fixture
async def app(monkeypatch):
    alerter = RecordingAlerter()
    services = build_services(get_settings(), provider=FakeProvider())
    async with open_env(
        monkeypatch, user_ids=(ADMIN, 9), app_dispatcher=True, services=services, alerter=alerter
    ) as env:
        env.alerter = alerter
        yield env


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "callback_data",
    [
        "main_find_ticket",
        "main_my_subscriptions",
        "main_settings",
        CB_SETTINGS_LANGUAGE,
        CB_SETTINGS_CURRENCY,
        CB_SETTINGS_NOTIFICATIONS_TOGGLE,
        "back_to_main_menu",
    ],
)
async def test_main_buttons_work_in_the_real_app(app, callback_data):
    await feed(app.dp, app.bot, callback_query=make_callback(callback_data, user_id=9))

    assert app.alerter.alerts == [], f"кнопка {callback_data!r} упала: {app.alerter.alerts}"
    assert app.session.texts(), f"кнопка {callback_data!r} ничего не показала"


@pytest.mark.asyncio
@pytest.mark.parametrize("command", ["/start", "/users", "/new_users", "/stats", "/broadcast"])
async def test_commands_work_in_the_real_app(app, command):
    await feed(app.dp, app.bot, message=make_message(command, 1, user_id=ADMIN))

    assert app.alerter.alerts == [], f"{command} упала: {app.alerter.alerts}"
    assert app.session.texts()


@pytest.mark.asyncio
async def test_error_handler_is_registered_in_the_real_app(app, monkeypatch):
    """Падение обработчика не должно оставлять пользователя без ответа."""
    from app.bot.handlers import start

    async def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(start, "show_screen", boom)
    await feed(app.dp, app.bot, message=make_message("/start", 1, user_id=9))

    assert "Что-то пошло не так" in app.session.last_text()
    assert [kind for kind, _ in app.alerter.alerts] == ["handler_error:RuntimeError"]

"""Туркменский язык: данные, поиск городов, диалоги и уведомления."""
import json
from datetime import date, timedelta

import pytest
from aiogram import Bot
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import EditMessageCaption, SendMessage, SendPhoto
from sqlalchemy import select

from app.bot.handlers import search, settings, start
from app.bot.keyboards.dates import CB_DATE_EXACT, CB_ROUND_TRIP_NO
from app.bot.keyboards.filters import CB_RUN_SEARCH
from app.bot.texts import ru as ru_texts
from app.bot.texts import tk as tk_texts
from app.config.settings import get_settings
from app.container import build_services
from app.database.models import NotificationType, User
from app.i18n import set_language, use_language
from app.services.city_service import CityService
from app.services.notification_service import NotificationService
from tests.fakes import FakeProvider, make_flight
from tests.harness import feed, make_callback, make_message, open_env

DATA = get_settings().cities_file.parent


@pytest.fixture(autouse=True)
def _reset_language():
    set_language("ru")
    yield
    set_language("ru")


# ---------------- данные ----------------


def test_every_city_and_airport_has_a_turkmen_name():
    """Добавили город по-русски - не забудьте туркменское название."""
    cities = json.load(open(DATA / "cities.json", encoding="utf-8"))
    airports = json.load(open(DATA / "airports.json", encoding="utf-8"))

    assert [c["iata"] for c in cities if not c.get("name_tk") or not c.get("country_tk")] == []
    assert [a["iata"] for a in airports if not a.get("city_tk")] == []
    assert [a["iata"] for a in airports if a.get("airport_note") and not a.get("airport_note_tk")] == []


# ---------------- поиск и названия ----------------


@pytest.fixture
def cities():
    return CityService(get_settings().cities_file)


@pytest.mark.parametrize(
    ("query", "iata"),
    [
        ("Aşgabat", "ASB"), ("asgabat", "ASB"),  # туркменское название и ASCII-вариант
        ("moskwa", "MOW"), ("Daşkent", "TAS"), ("daskent", "TAS"), ("Dubaý", "DXB"),
        ("Москва", "MOW"), ("ашхабад", "ASB"), ("Istanbul", "IST"),  # прежние способы работают
    ],
)
def test_city_search_understands_turkmen_spelling(cities, query, iata):
    assert cities.search(query)[0].iata == iata


def test_city_display_name_follows_language(cities):
    moscow = cities.get_by_iata("MOW")
    assert (moscow.display_name, moscow.display_country) == ("Москва", "Россия")
    with use_language("tk"):
        assert (moscow.display_name, moscow.display_country) == ("Moskwa", "Russiýa")
    assert moscow.name == "Москва"  # основное (русское) название не меняется


def test_airport_names_are_localized():
    airports = build_services(get_settings(), provider=FakeProvider()).airport_service
    assert airports.display_name("SVO") == "Москва (шереметьево)"
    with use_language("tk"):
        assert airports.display_name("SVO") == "Moskwa (şeremetýewo)"
        assert airports.city_name("ASB") == "Aşgabat"


# ---------------- диалоги ----------------


def _buttons(call) -> list[str]:
    return [b.text for row in call.reply_markup.inline_keyboard for b in row]


@pytest.mark.asyncio
async def test_new_user_picks_language_on_first_start(monkeypatch):
    async with open_env(monkeypatch, start.router, user_ids=()) as env:
        await feed(env.dp, env.bot, message=make_message("/start", 1, user_id=555))

        (picker,) = env.session.calls_of(SendPhoto)
        assert picker.caption == "Выберите язык / Dil saýlaň:"
        assert _buttons(picker) == ["🇷🇺 Русский", "🇹🇲 Türkmençe"]

        await feed(env.dp, env.bot, callback_query=make_callback("lang_first:tk", user_id=555))
        assert tk_texts.WELCOME.splitlines()[-1] in env.session.last_text()

        async with env.factory() as db:
            user = (await db.execute(select(User).where(User.telegram_id == 555))).scalar_one()
        assert (user.language, user.language_chosen) == ("tk", True)

        # Повторный /start: выбора больше нет, сразу меню на туркменском.
        env.session.calls.clear()
        await feed(env.dp, env.bot, message=make_message("/start", 2, user_id=555))
        assert not any("Dil saýlaň" in text for text in env.session.texts())
        assert tk_texts.WELCOME.splitlines()[-1] in env.session.last_text()


@pytest.mark.asyncio
async def test_existing_user_stays_on_russian_without_picker(monkeypatch):
    async with open_env(monkeypatch, start.router, user_ids=(777,)) as env:  # language_chosen=True
        await feed(env.dp, env.bot, message=make_message("/start", 1, user_id=777))

        assert ru_texts.WELCOME.splitlines()[-1] in env.session.last_text()
        assert "Dil saýlaň" not in env.session.last_text()


@pytest.mark.asyncio
async def test_language_switch_in_settings_applies_immediately(monkeypatch):
    async with open_env(monkeypatch, settings.router, user_ids=(777,)) as env:
        await feed(env.dp, env.bot, callback_query=make_callback("lang:tk", user_id=777))
        assert env.session.last_text().startswith("⚙️ Sazlamalar")

        await feed(env.dp, env.bot, callback_query=make_callback("lang:ru", user_id=777))
        assert env.session.last_text().startswith("⚙️ Настройки")

        # Подделанный код языка игнорируется.
        env.session.calls.clear()
        await feed(env.dp, env.bot, callback_query=make_callback("lang:xx", user_id=777))
        assert env.session.texts() == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("language", "route", "departure", "pick_origin"),
    [
        ("ru", "Ашхабад ➜ Москва", "вылет", "Ашхабад"),
        ("tk", "Aşgabat ➜ Moskwa", "uçuş", "Aşgabat"),
    ],
)
async def test_full_ticket_search_in_each_language(monkeypatch, language, route, departure, pick_origin):
    flight = make_flight("a", 150, origin="ASB", destination="MOW")
    services = build_services(get_settings(), provider=FakeProvider([flight]))
    async with open_env(monkeypatch, search.router, user_ids=(), services=services) as env:
        async with env.factory() as db:
            db.add(User(telegram_id=9, language=language, language_chosen=True))
            await db.commit()

        async def press(data):
            await feed(env.dp, env.bot, callback_query=make_callback(data, user_id=9))

        async def type_text(text):
            await feed(env.dp, env.bot, message=make_message(text, 7, user_id=9))

        await press("main_find_ticket")
        origin_buttons = _buttons(env.session.calls_of(EditMessageCaption)[-1])
        assert any(pick_origin in label for label in origin_buttons)  # города на языке пользователя

        await press("city:origin:ASB")
        await press("other_city:destination")
        await type_text("moskwa" if language == "tk" else "москва")
        await press(CB_DATE_EXACT)
        await type_text((date.today() + timedelta(days=30)).strftime("%d.%m.%y"))
        await press(CB_ROUND_TRIP_NO)
        await press(CB_RUN_SEARCH)

        card = env.session.calls_of(SendPhoto)[-1].caption
        assert route in card and departure in card and "150 USD" in card


# ---------------- уведомления ----------------


@pytest.fixture
async def notifier(monkeypatch):
    services = build_services(get_settings(), provider=FakeProvider())
    async with open_env(monkeypatch, user_ids=(1,)) as env:
        async with env.factory() as db:
            service = NotificationService(
                Bot("123456:TEST", session=env.session),
                db,
                MemoryStorage(),
                services.city_service,
                services.airport_service,
                services.affiliate_service,
            )
            yield service, env.session


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("language", "expected", "button"),
    [
        ("tk", "Ýazylmaňyz boýunça bilet tapyldy\n\nMoskwa ➜ Aşgabat", "🎫 Bilet satyn al"),
        ("ru", "Нашёлся билет по вашей подписке\n\nМосква ➜ Ашхабад", "🎫 Купить билет"),
        (None, "Нашёлся билет по вашей подписке", "🎫 Купить билет"),
    ],
)
async def test_price_alert_is_sent_in_recipients_language(notifier, language, expected, button):
    service, session = notifier
    set_language("ru" if language == "tk" else "tk")  # «чужой» язык текущей задачи не должен влиять

    await service._send_notification(
        telegram_id=1,
        notification_type=NotificationType.NEW_FLIGHT,
        flight=make_flight("x", 100, origin="MOW", destination="ASB"),
        date_str="10.01.27",
        price=100,
        previous_price=None,
        language=language,
    )

    (message,) = session.calls_of(SendMessage)
    assert expected in message.text
    assert _buttons(message) == [button]

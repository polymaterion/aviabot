"""Список городов: данные согласованы, новые города находятся, подсказка при ошибке."""
import json

import pytest
from aiogram.methods import SendPhoto

from app.bot.texts import ru, tk
from app.config.settings import get_settings
from app.container import build_services
from app.i18n import use_language
from app.services.airport_service import AirportService
from app.services.city_service import CityService
from tests.fakes import FakeProvider
from tests.harness import ADMIN, feed, make_callback, make_message, open_env


@pytest.fixture
def cities():
    return CityService(get_settings().cities_file)


def test_city_codes_are_unique_and_all_have_airport_names(cities):
    """Каждому городу есть название в карточке билета (иначе вместо города покажется код)."""
    airports = AirportService(get_settings().airports_file)
    codes = [c.iata for c in cities._cities]
    assert len(codes) == len(set(codes))
    assert [code for code in codes if airports.get(code) is None] == []


def test_every_city_has_both_language_names(cities):
    assert [c.iata for c in cities._cities if not (c.name and c.name_tk and c.country_tk)] == []


@pytest.mark.parametrize(
    ("query", "iata"),
    [
        ("Тбилиси", "TBS"), ("tbilisi", "TBS"), ("Астана", "NQZ"), ("Нур-Султан", "NQZ"),
        ("Ankara", "ESB"), ("Анталья", "AYT"), ("antalya", "AYT"), ("Бомбей", "BOM"),
        ("Rostov", "ROV"), ("Ростов", "ROV"), ("Nizhny Novgorod", "GOJ"), ("Бухара", "BHK"),
        ("Sochi", "AER"), ("Новосибирск", "OVB"), ("Ufa", "UFA"), ("Sharjah", "SHJ"),
        ("Izmir", "ADB"),
    ],
)
def test_added_cities_are_found_by_name_and_alias(cities, query, iata):
    assert iata in [c.iata for c in cities.search(query)]


def test_old_cities_still_work(cities):
    assert [c.iata for c in cities.search("Москва")][:1] == ["MOW"]
    assert [c.iata for c in cities.search("asgabat")][:1] == ["ASB"]


def test_quick_buttons_are_unchanged_by_new_cities(cities):
    """Новые города лежат в резерве и не должны менять привычные кнопки быстрого выбора."""
    assert [c.iata for c in cities.get_quick_select()] == ["ASB", "CRZ", "IST", "DXB", "MOW", "KZN", "TAS"]


@pytest.mark.parametrize(("language", "texts"), [("ru", ru), ("tk", tk)])
def test_not_found_message_lists_available_cities_and_fits_a_caption(cities, language, texts):
    with use_language(language):
        text = texts.CITY_NOT_FOUND.format(cities=", ".join(cities.display_names()))
        names = cities.display_names()
    assert len(names) == len(json.loads(get_settings().cities_file.read_text(encoding="utf-8")))
    assert all(name in text for name in names)
    assert len(text) <= 1024


@pytest.mark.asyncio
async def test_unknown_city_in_bot_shows_the_list(monkeypatch):
    services = build_services(get_settings(), provider=FakeProvider())

    class Alerter:
        async def alert(self, *a, **kw):
            return True

    async with open_env(
        monkeypatch, user_ids=(ADMIN, 9), app_dispatcher=True, services=services, alerter=Alerter()
    ) as env:
        for data in ("main_find_ticket", "city:origin:ASB", "other_city:destination"):
            await feed(env.dp, env.bot, callback_query=make_callback(data, user_id=9))
        await feed(env.dp, env.bot, message=make_message("Нарния", 5, user_id=9))

    caption = env.session.calls_of(SendPhoto)[-1].caption
    assert caption.startswith("😔 Такого города не нашлось.")
    assert "Тбилиси" in caption and "Ашхабад" in caption

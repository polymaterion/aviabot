"""Цены для человека: целые числа с пробелом между тысячами, без «.0» и «.5»."""
import pytest
from aiogram.methods import SendMessage

from app.bot.keyboards.render import render_flight_card
from app.config.settings import get_settings
from app.container import build_services
from tests.fakes import FakeProvider
from app.database.models import NotificationType
from app.services.formatting import NBSP, format_price
from tests.fakes import make_flight
from tests.test_localization import notifier  # noqa: F401  (фикстура)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "0"),
        (999, "999"),
        (1000, f"1{NBSP}000"),
        (46150.0, f"46{NBSP}150"),
        (44990.5, f"44{NBSP}991"),  # половина округляется вверх, а не к чётному
        (44990.4, f"44{NBSP}990"),
        (1234567, f"1{NBSP}234{NBSP}567"),
    ],
)
def test_format_price(value, expected):
    assert format_price(value) == expected


@pytest.mark.asyncio
async def test_price_drop_notification_has_clean_numbers(notifier):  # noqa: F811
    service, session = notifier
    await service._send_notification(
        telegram_id=1,
        notification_type=NotificationType.PRICE_DROP,
        flight=make_flight("x", 44990.5, origin="MOW", destination="ASB"),
        date_str="10.01.27",
        price=44990.5,
        previous_price=46150.0,
        language="ru",
    )
    (message,) = session.calls_of(SendMessage)
    assert f"Было: 46{NBSP}150 " in message.text
    assert f"Стало: 44{NBSP}991 " in message.text
    assert "46150" not in message.text and "44990" not in message.text  # сырые числа с .0 / .5


def test_flight_card_shows_price_with_thousands_separator():
    services = build_services(get_settings(), provider=FakeProvider())
    card = render_flight_card(
        make_flight("x", 46150, origin="MOW", destination="ASB", currency="RUB"),
        services.city_service,
        services.airline_service,
        services.airport_service,
    )
    assert f"💰 46{NBSP}150 RUB" in card

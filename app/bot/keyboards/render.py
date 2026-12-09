from __future__ import annotations

from datetime import datetime

from app.i18n import t
from app.providers.base import FlightResult
from app.services.airline_service import AirlineService
from app.services.airport_service import AirportService
from app.services.city_service import CityService
from app.services.formatting import format_price

def _format_day_month(dt: datetime) -> str:
    return f"{dt.day} {t.MONTH_NAMES[dt.month]}"


def _city_name(city_service: CityService, iata: str) -> str:
    city = city_service.get_by_iata(iata)
    return city.display_name if city is not None else iata


def render_flight_card(
    flight: FlightResult,
    city_service: CityService,
    airline_service: AirlineService,
    airport_service: AirportService,
) -> str:
    """Строит карточку билета в формате:

    🇦🇪 Flydubai

    Ашхабад — Москва (внуково)

    вылет 21 сентября в 05:15
    прилёт в 15:00

    🔁 С пересадкой (строка убирается, если рейс прямой)

    💰 46150 RUB

    Названия городов/аэропортов резолвятся через AirportService, который
    покрывает и групповые городские коды, и коды конкретных аэропортов
    (например, SHJ -> Шарджа, SVO -> Москва (шереметьево)), чтобы никакой
    код не оставался непереведённым в карточке.

    Travelpayouts (/aviasales/v3/prices_for_dates) не отдаёт город
    пересадки и время ожидания между рейсами - только число пересадок
    (transfers), поэтому карточка показывает «🔁 С пересадкой» одной
    строкой вместо выдуманной детализации, которой у провайдера нет.
    """
    airline_display = airline_service.display_name(flight.airline)

    # origin_airport/destination_airport - конкретный аэропорт (может
    # отличаться от общего городского кода) - используем его для
    # отображения, если он есть, иначе городской код origin/destination.
    origin_display = airport_service.display_name(flight.origin_airport or flight.origin)
    destination_display = airport_service.display_name(flight.destination_airport or flight.destination)

    departure_line = "-"
    if flight.departure_datetime:
        date_str = _format_day_month(flight.departure_datetime)
        time_str = flight.departure_datetime.strftime("%H:%M")
        departure_line = t.FLIGHT_CARD_DEPARTURE.format(date=date_str, time=time_str)

    arrival_line = "-"
    if flight.arrival_datetime:
        time_str = flight.arrival_datetime.strftime("%H:%M")
        arrival_line = t.FLIGHT_CARD_ARRIVAL.format(time=time_str)

    lines = [
        airline_display,
        "",
        f"{origin_display} ➜ {destination_display}",
        "",
        departure_line,
        arrival_line,
    ]

    if flight.direct is False:
        lines.append("")
        lines.append(t.FLIGHT_CARD_HAS_TRANSFERS)

    lines.append("")
    lines.append(t.FLIGHT_CARD_PRICE.format(price=format_price(flight.price), currency=flight.currency))

    return "\n".join(lines)


def render_subscription_card(subscription, city_service: CityService) -> str:
    """Строит карточку подписки для карусельного фото-экрана «Мои подписки»."""
    origin_name = _city_name(city_service, subscription.origin)
    destination_name = _city_name(city_service, subscription.destination)

    if subscription.flexible:
        date_str = (
            f"{_format_day_month(datetime.combine(subscription.departure_date_from, datetime.min.time()))}"
            f" - {_format_day_month(datetime.combine(subscription.departure_date_to, datetime.min.time()))}"
            if subscription.departure_date_from and subscription.departure_date_to
            else t.SUB_FLEXIBLE_DATES
        )
    else:
        date_str = (
            _format_day_month(datetime.combine(subscription.departure_date, datetime.min.time()))
            if subscription.departure_date
            else "-"
        )

    status_label = {
        "active": t.SUB_STATUS_ACTIVE,
    }.get(subscription.status.value if hasattr(subscription.status, "value") else subscription.status, "")

    # Цена показывается, только пока билет доступен: после исчезновения
    # билета last_known_price хранит прошлую цену (для уведомления
    # «снова доступен»), но как текущую её показывать нельзя.
    price = subscription.last_known_price if subscription.last_seen_available else None
    price_line = (
        t.SUB_PRICE_FROM.format(price=format_price(price), currency=subscription.currency)
        if price is not None
        else t.SUB_PRICE_NOT_FOUND
    )

    max_price_line = (
        t.SUB_BUDGET_UP_TO.format(price=format_price(subscription.max_price), currency=subscription.currency)
        if subscription.max_price is not None
        else t.SUB_BUDGET_UNLIMITED
    )
    direct_only_line = t.SUB_DIRECT_ONLY if subscription.direct_only else t.SUB_DIRECT_AND_TRANSFERS

    lines = [
        f"🔔 {origin_name} ➜ {destination_name}",
        "",
        date_str,
        price_line,
        "",
        max_price_line,
        direct_only_line,
        "",
        status_label,
    ]
    return "\n".join(lines)

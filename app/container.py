"""Сборка сервисов приложения в одном месте.

Раньше сервисы создавались прямо в handlers/search.py, а main.py и
планировщик брали их оттуда. Теперь их собирает build_services(), а
обработчики получают готовый набор через aiogram (параметр ``services``),
поэтому в тестах провайдер Travelpayouts легко заменить поддельным.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.config.settings import Settings
from app.providers.base import FlightProvider
from app.providers.travelpayouts.client import TravelpayoutsClient
from app.providers.travelpayouts.provider import TravelpayoutsProvider
from app.services.affiliate_service import AffiliateService
from app.services.airline_service import AirlineService
from app.services.airport_service import AirportService
from app.services.city_service import CityService
from app.services.search_cache import SearchCache
from app.services.search_service import SearchService


@dataclass(frozen=True)
class Services:
    city_service: CityService
    airline_service: AirlineService
    airport_service: AirportService
    affiliate_service: AffiliateService
    search_service: SearchService

    def booking_link(self, origin: str, destination: str) -> str:
        """Общая партнёрская ссылка на поиск по маршруту (запасной вариант,
        когда у билета нет собственной ссылки)."""
        return self.affiliate_service.build_search_link(origin=origin, destination=destination)


def build_services(settings: Settings, provider: FlightProvider | None = None) -> Services:
    """provider можно подменить (тесты); по умолчанию - Travelpayouts."""
    affiliate_service = AffiliateService(
        marker=settings.travelpayouts_marker, base_url=settings.travelpayouts_affiliate_base_url
    )
    if provider is None:
        client = TravelpayoutsClient(
            token=settings.travelpayouts_token,
            marker=settings.travelpayouts_marker,
            base_url=settings.travelpayouts_base_url,
            timeout_seconds=settings.http_timeout_seconds,
            max_retries=settings.http_max_retries,
            retry_backoff_seconds=settings.http_retry_backoff_seconds,
        )
        provider = TravelpayoutsProvider(client, affiliate_service.build_booking_link)

    return Services(
        city_service=CityService(settings.cities_file),
        airline_service=AirlineService(settings.airlines_file),
        airport_service=AirportService(settings.airports_file),
        affiliate_service=affiliate_service,
        search_service=SearchService(
            provider, SearchCache(ttl_seconds=settings.search_cache_ttl, max_entries=2000)
        ),
    )

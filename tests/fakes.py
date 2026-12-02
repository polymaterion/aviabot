"""Поддельные адаптеры и фабрики данных, общие для тестов."""
from __future__ import annotations

from datetime import datetime

from app.providers.base import FlightProvider, FlightResult
from app.providers.travelpayouts.client import TravelpayoutsAPIError


def make_flight(
    external_id: str = "x",
    price: float = 100.0,
    currency: str = "USD",
    origin: str = "MOW",
    destination: str = "ASB",
    direct: bool = True,
) -> FlightResult:
    return FlightResult(
        provider="fake",
        external_id=external_id,
        airline="T5",
        flight_number=None,
        origin=origin,
        destination=destination,
        price=price,
        currency=currency,
        departure_datetime=datetime(2027, 1, 10, 8, 30),
        direct=direct,
    )


class FakeProvider(FlightProvider):
    """Второй адаптер FlightProvider: без сети, с записью вызовов.

    results - что вернуть всем; by_destination - свой ответ для направления;
    failing_destinations - для них поиск завершается ошибкой провайдера."""

    def __init__(self, results=(), by_destination=None, failing_destinations=()):
        self.results = list(results)
        self.by_destination = dict(by_destination or {})
        self.failing_destinations = set(failing_destinations)
        self.calls: list[dict] = []

    async def search(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["destination"] in self.failing_destinations:
            raise TravelpayoutsAPIError("boom")
        return list(self.by_destination.get(kwargs["destination"], self.results))

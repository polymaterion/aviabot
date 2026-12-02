import time
from datetime import date

import pytest

from app.providers.base import FlightProvider, FlightResult
from app.services.search_cache import SearchCache
from app.services.search_key import SearchParams, build_search_key
from app.services.search_service import SearchService


def _flight(external_id: str, price: float) -> FlightResult:
    return FlightResult(
        provider="fake",
        external_id=external_id,
        airline="TK",
        flight_number=None,
        origin="MOW",
        destination="ASB",
        price=price,
        currency="USD",
    )


class FakeProvider(FlightProvider):
    """Второй адаптер FlightProvider - без сети, с записью вызовов."""

    def __init__(self, results):
        self.results = results
        self.calls = []

    async def search(self, **kwargs):
        self.calls.append(kwargs)
        return list(self.results)


def _params(max_price=None) -> SearchParams:
    return SearchParams(
        origin="MOW", destination="ASB", departure_date=date(2026, 12, 20), max_price=max_price
    )


@pytest.mark.asyncio
async def test_search_returns_over_budget_results_unfiltered():
    """Регрессия: раньше провайдер сам отсекал дорогие билеты, и экран
    «дороже бюджета» был недостижим - пользователь видел «ничего не найдено»."""
    provider = FakeProvider([_flight("a", 300), _flight("b", 500)])
    service = SearchService(provider, SearchCache(ttl_seconds=60))

    results = await service.search(_params(max_price=100))

    assert [r.price for r in results] == [300, 500]  # бюджет НЕ применён
    assert "max_price" not in provider.calls[0]
    assert service.cheapest(results).price == 300  # подсказка «самый дешёвый - 300»


@pytest.mark.asyncio
async def test_different_budgets_share_one_provider_request():
    provider = FakeProvider([_flight("a", 300)])
    service = SearchService(provider, SearchCache(ttl_seconds=60))

    await service.search(_params(max_price=100))
    await service.search(_params(max_price=900))
    await service.search(_params(max_price=None))

    assert len(provider.calls) == 1
    assert build_search_key(_params(100)) == build_search_key(_params(900))


def test_cache_evicts_least_recently_used():
    cache = SearchCache[int](ttl_seconds=60, max_entries=2)
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") == 1  # «a» использовали - теперь «b» самая старая
    cache.set("c", 3)

    assert cache.get("b") is None
    assert (cache.get("a"), cache.get("c")) == (1, 3)
    assert len(cache) == 2


def test_cache_drops_expired_before_live_entries(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    cache = SearchCache[int](ttl_seconds=10, max_entries=2)
    cache.set("old", 1)
    now[0] += 11  # «old» просрочен
    cache.set("x", 2)
    cache.set("y", 3)

    assert cache.get("old") is None
    assert (cache.get("x"), cache.get("y")) == (2, 3)


def test_cache_accepts_int_keys():
    cache = SearchCache[list](ttl_seconds=60, max_entries=10)
    cache.set(12345, [1, 2])  # chat_id
    assert cache.get(12345) == [1, 2]
    cache.invalidate(12345)
    assert cache.get(12345) is None

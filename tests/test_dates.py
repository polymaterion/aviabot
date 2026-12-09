"""Разбор дат: форматы ввода и гибкий период."""
from datetime import date, timedelta

import pytest

from app.providers.travelpayouts.provider import (
    MAX_FLEXIBLE_PROBES,
    TravelpayoutsProvider,
    pick_probe_dates,
    pick_probe_pairs,
)
from app.services.date_service import (
    DateInPastError,
    DateParseError,
    DateRangeOrderError,
    parse_date_range,
    parse_exact_date,
)

TODAY = date(2026, 12, 6)


# ---------------- одна дата ----------------


@pytest.mark.parametrize(
    "raw",
    ["15.01.27", "15.01.2027", " 15.01.2027 ", "15/01/27", "15.1.27", "15.01"],
)
def test_exact_date_accepts_common_ways_to_write_it(raw):
    assert parse_exact_date(raw, today=TODAY) == date(2027, 1, 15)


def test_date_without_year_means_the_nearest_future_date():
    assert parse_exact_date("20.12", today=TODAY) == date(2026, 12, 20)  # этот год
    assert parse_exact_date("06.12", today=TODAY) == date(2026, 12, 6)  # сегодня
    assert parse_exact_date("05.12", today=TODAY) == date(2027, 12, 5)  # уже прошло - в следующем году


@pytest.mark.parametrize("raw", ["", "завтра", "15-01-27", "15.01.2027.5", "31.02.27", "32.01.27", "15.13.27", "1.1.1"])
def test_unrecognized_dates_raise_parse_error(raw):
    with pytest.raises(DateParseError):
        parse_exact_date(raw, today=TODAY)


@pytest.mark.parametrize("raw", ["05.12.26", "05.12.2026", "01.01.26"])
def test_explicit_past_date_is_rejected(raw):
    with pytest.raises(DateInPastError):
        parse_exact_date(raw, today=TODAY)


# ---------------- период ----------------


@pytest.mark.parametrize(
    "raw",
    [
        "15.01.27-25.01.27",
        "15.01.2027-25.01.2027",
        "15.01.27 - 25.01.27",
        "15.01.27–25.01.27",  # короткое тире
        "15.01.27—25.01.27",  # длинное тире
        "15.01-25.01",
    ],
)
def test_range_accepts_common_ways_to_write_it(raw):
    result = parse_date_range(raw, today=TODAY)
    assert (result.start, result.end) == (date(2027, 1, 15), date(2027, 1, 25))


def test_range_end_without_year_is_not_before_its_start():
    result = parse_date_range("28.12-05.01", today=TODAY)  # через Новый год
    assert (result.start, result.end) == (date(2026, 12, 28), date(2027, 1, 5))


def test_range_errors():
    with pytest.raises(DateParseError):
        parse_date_range("15.01.27", today=TODAY)
    with pytest.raises(DateParseError):
        parse_date_range("15.01.27-25.01.27-30.01.27", today=TODAY)
    with pytest.raises(DateInPastError):
        parse_date_range("01.12.26-20.12.26", today=TODAY)
    with pytest.raises(DateRangeOrderError):
        parse_date_range("25.01.27-15.01.27", today=TODAY)


# ---------------- гибкий период: какие дни опрашиваются ----------------


def _days(n: int) -> tuple[date, date]:
    start = date(2027, 1, 1)
    return start, start + timedelta(days=n - 1)


@pytest.mark.parametrize("span", [1, 2, 7, 14])
def test_short_period_is_checked_day_by_day(span):
    start, end = _days(span)
    assert pick_probe_dates(start, end) == [start + timedelta(days=i) for i in range(span)]


@pytest.mark.parametrize("span", [15, 20, 27, 28, 29, 30, 45, 90, 365])
def test_long_period_is_covered_to_the_last_day(span):
    start, end = _days(span)
    days = pick_probe_dates(start, end)

    assert len(days) == MAX_FLEXIBLE_PROBES  # число запросов к провайдеру ограничено
    assert days[0] == start and days[-1] == end  # раньше хвост периода не проверялся
    assert days == sorted(set(days))  # без повторов
    assert all(start <= d <= end for d in days)
    gaps = [(b - a).days for a, b in zip(days, days[1:])]
    assert max(gaps) - min(gaps) <= 1  # дни разложены равномерно


def test_empty_period_has_no_probes():
    assert pick_probe_dates(date(2027, 1, 5), date(2027, 1, 1)) == []


class RecordingClient:
    def __init__(self):
        self.departures: list[date] = []

    async def search_prices_for_dates(self, *, departure_at, **kwargs):
        self.departures.append(departure_at)
        return {"data": []}


async def _flexible(start, end, today):
    client = RecordingClient()
    provider = TravelpayoutsProvider(client, lambda *a, **kw: "")
    await provider._search_flexible(
        origin="ASB", destination="MOW", departure_date_from=start, departure_date_to=end,
        currency="USD", direct_only=False,
    )
    return client.departures


@pytest.mark.asyncio
async def test_provider_requests_cover_the_whole_period(monkeypatch):
    start = date.today() + timedelta(days=10)
    end = start + timedelta(days=19)  # 20 дней - раньше последние 6 не проверялись
    asked = await _flexible(start, end, date.today())

    assert asked[0] == start and asked[-1] == end
    assert len(asked) == MAX_FLEXIBLE_PROBES


@pytest.mark.asyncio
async def test_provider_skips_days_that_already_passed():
    today = date.today()
    asked = await _flexible(today - timedelta(days=5), today + timedelta(days=4), today)
    assert asked[0] == today
    assert asked[-1] == today + timedelta(days=4)

    assert await _flexible(today - timedelta(days=9), today - timedelta(days=1), today) == []


# ---------------- гибкое возвращение ----------------


class PairClient:
    def __init__(self):
        self.calls: list[tuple[date, date | None]] = []

    async def search_prices_for_dates(self, *, departure_at, return_at=None, **kwargs):
        self.calls.append((departure_at, return_at))
        return {"data": []}


async def _flexible_trip(**kwargs):
    client = PairClient()
    provider = TravelpayoutsProvider(client, lambda *a, **kw: "")
    await provider._search_flexible(
        origin="ASB", destination="MOW", currency="USD", direct_only=False, **kwargs
    )
    return client.calls


def test_pairs_never_return_before_departure():
    d = date(2027, 3, 1)
    deps = [d + timedelta(days=i) for i in range(5)]
    rets = [d + timedelta(days=i) for i in range(3, 8)]
    pairs = pick_probe_pairs(deps, rets, max_probes=100)
    assert pairs and all(r >= dep for dep, r in pairs)
    assert (d + timedelta(days=4), d + timedelta(days=3)) not in pairs


def test_pairs_are_capped_and_include_first_and_last():
    d = date(2027, 3, 1)
    deps = [d + timedelta(days=i) for i in range(7)]
    rets = [d + timedelta(days=10 + i) for i in range(7)]
    everything = [(a, b) for a in deps for b in rets]
    picked = pick_probe_pairs(deps, rets)
    assert len(picked) == MAX_FLEXIBLE_PROBES
    assert picked[0] == everything[0] and picked[-1] == everything[-1]
    assert len(set(picked)) == len(picked)


@pytest.mark.asyncio
async def test_flexible_return_range_is_actually_requested():
    """Раньше диапазон возвращения терялся: запросы шли без return_at."""
    start = date.today() + timedelta(days=10)
    calls = await _flexible_trip(
        departure_date_from=start,
        departure_date_to=start + timedelta(days=2),
        return_date_from=start + timedelta(days=7),
        return_date_to=start + timedelta(days=9),
    )
    assert calls and all(back is not None for _, back in calls)
    assert all(back >= dep for dep, back in calls)
    assert len(calls) == 9  # 3 дня вылета x 3 дня возвращения
    assert len(set(calls)) == len(calls)


@pytest.mark.asyncio
async def test_long_flexible_trip_stays_within_the_request_limit():
    start = date.today() + timedelta(days=10)
    calls = await _flexible_trip(
        departure_date_from=start,
        departure_date_to=start + timedelta(days=29),
        return_date_from=start + timedelta(days=30),
        return_date_to=start + timedelta(days=60),
    )
    assert len(calls) == MAX_FLEXIBLE_PROBES
    assert calls[0][0] == start and calls[-1][0] == start + timedelta(days=29)


@pytest.mark.asyncio
async def test_flexible_departure_with_exact_return_uses_that_return():
    start = date.today() + timedelta(days=10)
    back = start + timedelta(days=14)
    calls = await _flexible_trip(
        departure_date_from=start, departure_date_to=start + timedelta(days=3), return_date=back
    )
    assert len(calls) == 4 and {b for _, b in calls} == {back}


@pytest.mark.asyncio
async def test_flexible_one_way_is_unchanged():
    start = date.today() + timedelta(days=10)
    calls = await _flexible_trip(departure_date_from=start, departure_date_to=start + timedelta(days=2))
    assert [b for _, b in calls] == [None, None, None]

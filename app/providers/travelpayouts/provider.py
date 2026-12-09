from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Optional

from app.providers.base import FlightProvider, FlightResult
from app.providers.travelpayouts.client import TravelpayoutsAPIError, TravelpayoutsClient
from app.providers.travelpayouts.parser import (
    parse_prices_for_dates_response,
)

logger = logging.getLogger(__name__)


MAX_FLEXIBLE_PROBES = 14


def pick_probe_dates(
    start: date, end: date, max_probes: int = MAX_FLEXIBLE_PROBES
) -> list[date]:
    """Какие дни периода опрашивать при гибких датах.

    Период короче лимита - каждый день. Длиннее - max_probes дней, равномерно
    по всему периоду, включая первый и последний (раньше шли подряд с шагом и
    хвост периода не проверялся вовсе)."""
    span = (end - start).days + 1
    if span <= 0:
        return []
    if span <= max_probes:
        return [start + timedelta(days=i) for i in range(span)]
    return [
        start + timedelta(days=round(i * (span - 1) / (max_probes - 1)))
        for i in range(max_probes)
    ]


def pick_probe_pairs(
    departures: list[date],
    returns: list[Optional[date]],
    max_probes: int = MAX_FLEXIBLE_PROBES,
) -> list[tuple[date, Optional[date]]]:
    """Пары (вылет, возвращение) для опроса при гибких датах.

    Возвращение раньше вылета не бывает - такие пары отбрасываются. Если пар
    больше лимита, берём max_probes штук равномерно по всему списку (первая и
    последняя пары входят): запросов к провайдеру столько же, сколько и раньше."""
    pairs = [(d, r) for d in departures for r in returns if r is None or r >= d]
    if len(pairs) <= max_probes:
        return pairs
    return [pairs[round(i * (len(pairs) - 1) / (max_probes - 1))] for i in range(max_probes)]


# Когда гибкими бывают и вылет, и возвращение, каждую ось сначала сжимаем до
# этого числа дней, иначе пар было бы слишком много (14 x 14).
MAX_PROBES_PER_AXIS = 7


class TravelpayoutsProvider(FlightProvider):
    """Реализация FlightProvider поверх Travelpayouts Data API (п.22-23 ТЗ)."""

    name = "travelpayouts"

    def __init__(self, client: TravelpayoutsClient, affiliate_link_builder) -> None:
        self._client = client
        self._affiliate_link_builder = affiliate_link_builder

    async def search(
        self,
        *,
        origin: str,
        destination: str,
        departure_date: Optional[date] = None,
        departure_date_from: Optional[date] = None,
        departure_date_to: Optional[date] = None,
        return_date: Optional[date] = None,
        return_date_from: Optional[date] = None,
        return_date_to: Optional[date] = None,
        flexible: bool = False,
        currency: str = "USD",
        direct_only: bool = False,
        max_price: Optional[float] = None,
    ) -> list[FlightResult]:
        try:
            if not flexible:
                results = await self._search_exact(
                    origin=origin,
                    destination=destination,
                    departure_date=departure_date,
                    return_date=return_date,
                    currency=currency,
                    direct_only=direct_only,
                )
            else:
                results = await self._search_flexible(
                    origin=origin,
                    destination=destination,
                    departure_date_from=departure_date_from,
                    departure_date_to=departure_date_to,
                    return_date=return_date,
                    return_date_from=return_date_from,
                    return_date_to=return_date_to,
                    currency=currency,
                    direct_only=direct_only,
                )
        except TravelpayoutsAPIError:
            logger.error(
                "travelpayouts_search_failed",
                extra={"origin": origin, "destination": destination},
            )
            raise

        if max_price is not None:
            results = [r for r in results if r.price <= max_price]

        results.sort(key=lambda r: (r.price, r.duration or 0, r.departure_datetime or date.min))
        return results

    async def _search_exact(
        self,
        *,
        origin: str,
        destination: str,
        departure_date: Optional[date],
        return_date: Optional[date],
        currency: str,
        direct_only: bool,
    ) -> list[FlightResult]:
        payload = await self._client.search_prices_for_dates(
            origin=origin,
            destination=destination,
            departure_at=departure_date,
            return_at=return_date,
            currency=currency,
            direct=direct_only,
        )
        return parse_prices_for_dates_response(
            payload,
            origin=origin,
            destination=destination,
            currency=currency,
            affiliate_link_builder=self._affiliate_link_builder,
        )

    async def _search_flexible(
        self,
        *,
        origin: str,
        destination: str,
        departure_date_from: Optional[date],
        departure_date_to: Optional[date],
        currency: str,
        direct_only: bool,
        return_date: Optional[date] = None,
        return_date_from: Optional[date] = None,
        return_date_to: Optional[date] = None,
    ) -> list[FlightResult]:
        """Для гибких дат выполняем поиск по точным датам в пределах периода
        и объединяем результаты. Число запросов ограничено, чтобы не
        перегружать API. Если нужен обратный билет, опрашиваем пары
        «день вылета + день возвращения», а не только день вылета."""
        if departure_date_from is None or departure_date_to is None:
            return []

        # Прошедшие дни периода не опрашиваем: по ним билетов не бывает.
        start = max(departure_date_from, date.today())

        returns: list[Optional[date]]
        if return_date_from is not None and return_date_to is not None:
            returns = list(
                pick_probe_dates(max(return_date_from, start), return_date_to, MAX_PROBES_PER_AXIS)
            )
            departures = pick_probe_dates(start, departure_date_to, MAX_PROBES_PER_AXIS)
        elif return_date is not None:
            returns = [return_date]
            departures = pick_probe_dates(start, departure_date_to)
        else:
            returns = [None]
            departures = pick_probe_dates(start, departure_date_to)

        all_results: list[FlightResult] = []
        for departure, back in pick_probe_pairs(departures, returns):
            payload = await self._client.search_prices_for_dates(
                origin=origin,
                destination=destination,
                departure_at=departure,
                return_at=back,
                currency=currency,
                direct=direct_only,
            )
            all_results.extend(
                parse_prices_for_dates_response(
                    payload,
                    origin=origin,
                    destination=destination,
                    currency=currency,
                    affiliate_link_builder=self._affiliate_link_builder,
                )
            )

        return all_results

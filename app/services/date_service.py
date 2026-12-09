from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta


class DateParseError(Exception):
    """Не удалось распознать формат даты."""


class DateRangeOrderError(Exception):
    """Первая дата диапазона позже второй."""


class DateInPastError(Exception):
    """Дата находится в прошлом."""


@dataclass(slots=True, frozen=True)
class DateRange:
    start: date
    end: date


def _strip(text: str) -> str:
    return text.strip()


# День.месяц[.год]; разделитель - точка или косая черта; год - 2 или 4 цифры.
_DATE_RE = re.compile(r"^(\d{1,2})[./](\d{1,2})(?:[./](\d{4}|\d{2}))?$")
# Между датами периода - дефис, короткое или длинное тире, с пробелами или без.
_RANGE_SEPARATOR = re.compile(r"\s*[-\u2013\u2014]\s*")


def _build_date(day: int, month: int, year: int) -> date:
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise DateParseError(str(exc)) from exc


def _parse_date(raw: str, *, today: date, not_before: date | None = None) -> date:
    """Разбирает одну дату: 15.10.26, 15.10.2026, 15/10/26 или 15.10 (без года).

    Без года берётся ближайшая дата не раньше not_before (по умолчанию - не
    раньше сегодняшнего дня): «05.01» в декабре - это январь следующего года.
    """
    match = _DATE_RE.match(_strip(raw))
    if match is None:
        raise DateParseError(f"unrecognized date: {raw!r}")
    day, month = int(match.group(1)), int(match.group(2))
    year_raw = match.group(3)

    if year_raw is not None:
        year = int(year_raw) + (2000 if len(year_raw) == 2 else 0)
        return _build_date(day, month, year)

    floor = not_before or today
    parsed = _build_date(day, month, floor.year)
    if parsed < floor:
        parsed = _build_date(day, month, floor.year + 1)
    return parsed


def parse_exact_date(raw: str, *, today: date | None = None) -> date:
    """Парсит дату: ДД.ММ.ГГ, ДД.ММ.ГГГГ или ДД.ММ (п.13, п.48 ТЗ)."""
    today = today or date.today()
    parsed = _parse_date(raw, today=today)
    if parsed < today:
        raise DateInPastError(f"{parsed} is in the past")
    return parsed


def parse_date_range(raw: str, *, today: date | None = None) -> DateRange:
    """Парсит период: ДД.ММ.ГГ-ДД.ММ.ГГ (п.14, п.48 ТЗ). Год можно не писать
    (28.12-05.01), конец периода без года - не раньше его начала."""
    today = today or date.today()
    parts = _RANGE_SEPARATOR.split(_strip(raw))
    if len(parts) != 2:
        raise DateParseError("expected format DD.MM.YY-DD.MM.YY")

    start = _parse_date(parts[0], today=today)
    end = _parse_date(parts[1], today=today, not_before=start)

    if start < today:
        raise DateInPastError(f"{start} is in the past")

    if start > end:
        raise DateRangeOrderError(f"{start} is after {end}")

    return DateRange(start=start, end=end)


def validate_return_not_before_departure(
    departure: date, return_: date
) -> None:
    """Дата/диапазон возврата не может противоречить дате/диапазону вылета
    (п.16 ТЗ): возврат не раньше вылета."""
    if return_ < departure:
        raise DateRangeOrderError("return date is before departure date")


def format_date_ru(value: date) -> str:
    return value.strftime("%d.%m.%y")


def date_examples(today: date | None = None) -> dict[str, str]:
    """Примеры дат для подсказок («Например: 19.12.26»). Считаются от сегодняшнего
    дня, чтобы пример никогда не оказывался в прошлом: человек часто просто
    переписывает пример, и получал бы ошибку «дата уже прошла»."""
    today = today or date.today()

    def day(offset: int) -> str:
        return format_date_ru(today + timedelta(days=offset))

    return {
        "example_date": day(14),
        "example_range": f"{day(14)}-{day(24)}",
        "example_return": day(21),
        "example_return_range": f"{day(21)}-{day(31)}",
    }

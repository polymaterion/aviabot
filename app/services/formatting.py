from __future__ import annotations

import math

NBSP = "\u00a0"


def format_price(value: float | int) -> str:
    """Цена для показа человеку: целое число с пробелом между тысячами.

    46150.0 -> «46 150», 44990.5 -> «44 991». Пробел неразрывный, чтобы число
    не рвалось на два куска при переносе строки в Telegram. Копейки не
    показываем: Travelpayouts отдаёт округлённые цены."""
    rounded = math.floor(float(value) + 0.5)
    return f"{rounded:,}".replace(",", NBSP)

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class SubscriptionStatus(str, enum.Enum):
    ACTIVE = "active"
    DELETED = "deleted"
    # Дата вылета прошла: подписка сама выводится из мониторинга и из списка
    # «Мои подписки» (см. SubscriptionRepository.expire_past).
    EXPIRED = "expired"


class NotificationType(str, enum.Enum):
    NEW_FLIGHT = "new_flight"
    PRICE_DROP = "price_drop"
    FLIGHT_BACK = "flight_back"

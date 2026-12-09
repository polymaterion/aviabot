from __future__ import annotations

from datetime import date

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.models import Subscription, SubscriptionStatus


def _last_departure_day():
    """Последний день, когда по подписке ещё можно улететь: дата вылета, а для
    гибких дат - последний день диапазона. NULL, если дат нет вообще."""
    return case(
        (
            Subscription.flexible.is_(True),
            func.coalesce(Subscription.departure_date_to, Subscription.departure_date),
        ),
        else_=func.coalesce(Subscription.departure_date, Subscription.departure_date_to),
    )


class SubscriptionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, subscription: Subscription) -> Subscription:
        self.session.add(subscription)
        await self.session.flush()
        return subscription

    async def get_by_id(self, subscription_id: int) -> Subscription | None:
        result = await self.session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: int,
        statuses: list[SubscriptionStatus] | None = None,
        *,
        not_past_on: date | None = None,
    ) -> list[Subscription]:
        """not_past_on - скрыть подписки, у которых вылет раньше этого дня (ещё
        не помеченные завершёнными: фоновая задача отстаёт от смены суток)."""
        query = select(Subscription).where(Subscription.user_id == user_id)
        if statuses:
            query = query.where(Subscription.status.in_(statuses))
        if not_past_on is not None:
            last_day = _last_departure_day()
            query = query.where(or_(last_day.is_(None), last_day >= not_past_on))
        query = query.order_by(Subscription.created_at.desc())
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def list_active(self) -> list[Subscription]:
        result = await self.session.execute(
            select(Subscription)
            .options(selectinload(Subscription.user))
            .where(Subscription.status == SubscriptionStatus.ACTIVE)
        )
        return list(result.scalars().all())

    async def expire_past(self, today: date) -> int:
        """Помечает завершёнными активные подписки, у которых дата вылета (или
        конец диапазона гибких дат) раньше today. В день вылета подписка ещё
        жива. Возвращает число завершённых подписок."""
        result = await self.session.execute(
            update(Subscription)
            .where(
                Subscription.status == SubscriptionStatus.ACTIVE,
                _last_departure_day() < today,
            )
            .values(status=SubscriptionStatus.EXPIRED)
            .execution_options(synchronize_session=False)
        )
        return int(result.rowcount or 0)

    async def set_status(self, subscription: Subscription, status: SubscriptionStatus) -> None:
        subscription.status = status
        await self.session.flush()

    async def update_last_known_state(
        self,
        subscription: Subscription,
        *,
        price: float | None,
        flight_id: int | None,
        available: bool,
    ) -> None:
        from datetime import datetime, timezone

        subscription.last_known_price = price
        subscription.last_known_flight_id = flight_id
        subscription.last_seen_available = available
        subscription.last_checked_at = datetime.now(timezone.utc)
        await self.session.flush()

    async def find_duplicate(
        self, user_id: int, search_key: str
    ) -> Subscription | None:
        """Защита от дублей подписок (п.45 ТЗ): один и тот же пользователь
        не должен иметь две активные подписки с одинаковым search_key."""
        result = await self.session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.search_key == search_key,
                Subscription.status.notin_(
                    [SubscriptionStatus.DELETED, SubscriptionStatus.EXPIRED]
                ),
            )
        )
        return result.scalar_one_or_none()

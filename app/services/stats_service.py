"""Сводная статистика для админ-команды /stats."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Notification, Search, Subscription, SubscriptionStatus, User

TOP_ROUTES_LIMIT = 5


@dataclass(frozen=True)
class Stats:
    users_total: int
    users_24h: int
    users_7d: int
    users_blocked: int
    subscriptions_active: int
    searches_24h: int
    searches_7d: int
    notifications_7d: int
    # (откуда, куда, число поисков) за неделю, по убыванию
    top_routes: list[tuple[str, str, int]] = field(default_factory=list)


async def _count(session: AsyncSession, column, *conditions) -> int:
    query = select(func.count()).select_from(column.class_)
    for condition in conditions:
        query = query.where(condition)
    return int((await session.execute(query)).scalar_one())


async def collect_stats(session: AsyncSession, now: datetime | None = None) -> Stats:
    """«За сутки» и «за неделю» - скользящие окна 24 часа и 7 суток от now,
    а не календарные дни."""
    now = now or datetime.now(timezone.utc)
    day_ago = now - timedelta(hours=24)
    week_ago = now - timedelta(days=7)

    top_rows = await session.execute(
        select(Search.origin, Search.destination, func.count().label("cnt"))
        .where(Search.created_at >= week_ago)
        .group_by(Search.origin, Search.destination)
        .order_by(desc("cnt"), Search.origin, Search.destination)
        .limit(TOP_ROUTES_LIMIT)
    )

    return Stats(
        users_total=await _count(session, User.id),
        users_24h=await _count(session, User.id, User.created_at >= day_ago),
        users_7d=await _count(session, User.id, User.created_at >= week_ago),
        users_blocked=await _count(session, User.id, User.bot_blocked.is_(True)),
        subscriptions_active=await _count(
            session, Subscription.id, Subscription.status == SubscriptionStatus.ACTIVE
        ),
        searches_24h=await _count(session, Search.id, Search.created_at >= day_ago),
        searches_7d=await _count(session, Search.id, Search.created_at >= week_ago),
        notifications_7d=await _count(session, Notification.id, Notification.created_at >= week_ago),
        top_routes=[(o, d, int(c)) for o, d, c in top_rows.all()],
    )

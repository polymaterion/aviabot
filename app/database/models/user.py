from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.database.models.notification import Notification
    from app.database.models.search import Search
    from app.database.models.subscription import Subscription


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    language: Mapped[str] = mapped_column(String(8), default="ru", nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="USD", nullable=False)
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Отмечает, что этот пользователь уже был выгружен командой /new_users -
    # позволяет /new_users показывать только тех, кто появился с прошлого раза.
    reported_as_new: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Пользователь заблокировал бота (или удалил аккаунт): писать ему
    # бессмысленно - рассылка и уведомления его пропускают. Снимается сам,
    # как только пользователь снова что-то присылает боту.
    bot_blocked: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    # Пользователь уже выбрал язык интерфейса. Новые пользователи при первом
    # /start видят экран выбора языка; у тех, кто был до появления выбора
    # (в том числе у импортированных), стоит true - остаются на русском.
    language_chosen: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false(), nullable=False
    )

    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="user")
    searches: Mapped[list["Search"]] = relationship(back_populates="user")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="user")

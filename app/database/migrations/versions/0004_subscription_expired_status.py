"""add 'expired' to subscription_status

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    # Только Postgres: у него нативный тип ENUM. В SQLite статус хранится
    # обычной строкой, и менять там ничего не нужно (как и в миграции 0001,
    # боевая база - Postgres).
    if not _is_postgres():
        return
    # Новое значение ENUM нельзя использовать в той же транзакции, где оно
    # добавлено, поэтому добавляем его вне транзакции миграции.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE subscription_status ADD VALUE IF NOT EXISTS 'expired'")
    # Статус «приостановлена» убран из кода вместе с функцией паузы (кнопки паузы
    # в боте давно нет), поэтому такие записи, если они остались от старых версий,
    # закрываем: код их больше не знает, а возобновить их было бы нечем.
    # Само значение 'paused' остаётся в типе ENUM Postgres - на работу не влияет.
    op.execute("UPDATE subscriptions SET status = 'deleted' WHERE status = 'paused'")


def downgrade() -> None:
    if not _is_postgres():
        return
    # Значение ENUM из Postgres штатно не удаляется, поэтому остаётся в типе
    # (на работу не влияет). Завершённые подписки возвращаем в «удалённые», чтобы
    # старый код не встретил статус, которого не знает.
    op.execute("UPDATE subscriptions SET status = 'deleted' WHERE status = 'expired'")

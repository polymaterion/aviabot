"""add users.language_chosen

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-01

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Все существующие пользователи считаются «уже выбравшими язык» (true):
    # они остаются на русском и экран выбора не увидят.
    op.add_column(
        "users",
        sa.Column("language_chosen", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    # Для новых пользователей значение по умолчанию - false: при первом /start
    # им покажут выбор языка.
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "language_chosen",
            existing_type=sa.Boolean(),
            existing_nullable=False,
            server_default=sa.false(),
        )


def downgrade() -> None:
    op.drop_column("users", "language_chosen")

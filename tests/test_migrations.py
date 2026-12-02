import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _alembic(db_path: Path, *args: str) -> None:
    env = {
        **os.environ,
        "DATABASE_URL": f"sqlite+aiosqlite:///{db_path}",
        "PYTHONPATH": str(ROOT),
    }
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), *args],
        cwd=ROOT, env=env, check=True, capture_output=True, text=True,
    )  # fmt: skip


def _user_columns(db_path: Path) -> dict[str, tuple]:
    with sqlite3.connect(db_path) as conn:
        return {row[1]: row for row in conn.execute("PRAGMA table_info(users)")}


def test_user_column_migrations_upgrade_and_downgrade(tmp_path):
    """Проверяются миграции 0002 и 0003. Миграция 0001 рассчитана на Postgres
    (ALTER ограничений, которых нет в SQLite), поэтому состояние «после
    0001» воспроизводится вручную и помечается командой stamp."""
    db = tmp_path / "migrate.db"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, telegram_id BIGINT NOT NULL UNIQUE)"
        )
        conn.execute("INSERT INTO users (telegram_id) VALUES (111)")

    _alembic(db, "stamp", "0001")
    assert not {"bot_blocked", "language_chosen"} & set(_user_columns(db))

    _alembic(db, "upgrade", "head")
    assert {"bot_blocked", "language_chosen"} <= set(_user_columns(db))

    with sqlite3.connect(db) as conn:
        # Пользователь, созданный ДО миграций: не заблокировал бота и считается
        # «уже выбравшим язык» (остаётся на русском, экран выбора не увидит).
        old = conn.execute(
            "SELECT bot_blocked, language_chosen FROM users WHERE telegram_id = 111"
        ).fetchone()
        # Новый пользователь без явных значений: выбор языка ему ещё покажут.
        conn.execute("INSERT INTO users (telegram_id) VALUES (222)")
        new = conn.execute(
            "SELECT bot_blocked, language_chosen FROM users WHERE telegram_id = 222"
        ).fetchone()
    assert old == (0, 1)
    assert new == (0, 0)

    _alembic(db, "downgrade", "0001")
    assert not {"bot_blocked", "language_chosen"} & set(_user_columns(db))

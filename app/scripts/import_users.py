"""Импорт пользователей из сохранённого ответа команды /users.

Запуск (внутри контейнера бота):

    python -m app.scripts.import_users /tmp/users.txt            # импорт
    python -m app.scripts.import_users /tmp/users.txt --dry-run  # только проверка

Понимает строки формата, который выдаёт /users:
    1. @username — id: 123456789
    2. Имя — id: 987654321
    3. без имени — id: 555555555
а также просто id по одному на строке. Уже существующие пользователи
не затрагиваются.
"""
from __future__ import annotations

import argparse
import asyncio
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User

_USERNAME_MAX = 64
_FIRST_NAME_MAX = 128
_CHUNK_SIZE = 500

_LINE_RE = re.compile(
    r"^\s*(?:\d+\s*[.)]\s*)?(?P<name>.*?)\s*[—–-]+\s*id\s*:\s*(?P<id>\d+)\s*$",
    re.IGNORECASE,
)
_BARE_ID_RE = re.compile(r"^\s*(?:id\s*:?\s*)?(?P<id>\d{4,})\s*$", re.IGNORECASE)
_NO_NAME_MARKER = "без имени"


@dataclass(frozen=True)
class ImportedUser:
    telegram_id: int
    username: str | None = None
    first_name: str | None = None


@dataclass
class ParseResult:
    users: list[ImportedUser]
    unparsed_lines: list[str]
    duplicates: int


def _split_display_name(display_name: str) -> tuple[str | None, str | None]:
    """Обратное преобразование admin._display_name: @username / имя / без имени."""
    display_name = display_name.strip()
    if not display_name or display_name.lower() == _NO_NAME_MARKER:
        return None, None
    if display_name.startswith("@") and len(display_name) > 1:
        return display_name[1:][:_USERNAME_MAX], None
    return None, display_name[:_FIRST_NAME_MAX]


def parse_users_text(text: str) -> ParseResult:
    users: dict[int, ImportedUser] = {}
    unparsed: list[str] = []
    duplicates = 0

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        match = _LINE_RE.match(line)
        if match is not None:
            username, first_name = _split_display_name(match.group("name"))
        else:
            match = _BARE_ID_RE.match(line)
            if match is None:
                unparsed.append(line)
                continue
            username, first_name = None, None

        telegram_id = int(match.group("id"))
        if telegram_id <= 0:
            unparsed.append(line)
            continue
        if telegram_id in users:
            duplicates += 1
            continue
        users[telegram_id] = ImportedUser(telegram_id, username, first_name)

    return ParseResult(list(users.values()), unparsed, duplicates)


def _insert_ignoring_conflicts(session: AsyncSession, rows: list[dict]):
    """INSERT ... ON CONFLICT DO NOTHING: безопасно, даже если бот уже
    работает и успел создать часть этих пользователей."""
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    return insert(User).values(rows).on_conflict_do_nothing(index_elements=["telegram_id"])


async def import_users(
    session: AsyncSession, users: list[ImportedUser], *, mark_reported: bool = True
) -> tuple[int, int]:
    """Возвращает (добавлено, уже было в базе).

    mark_reported=True помечает импортированных как уже выгруженных, чтобы
    /new_users не показал их все разом как «новых».
    """
    inserted = 0
    for start in range(0, len(users), _CHUNK_SIZE):
        chunk = users[start : start + _CHUNK_SIZE]
        ids = [u.telegram_id for u in chunk]
        existing = set(
            (await session.execute(select(User.telegram_id).where(User.telegram_id.in_(ids))))
            .scalars()
            .all()
        )
        rows = [
            {
                "telegram_id": u.telegram_id,
                "username": u.username,
                "first_name": u.first_name,
                "language": "ru",
                "currency": "USD",
                "notifications_enabled": True,
                "reported_as_new": mark_reported,
            }
            for u in chunk
            if u.telegram_id not in existing
        ]
        if rows:
            await session.execute(_insert_ignoring_conflicts(session, rows))
        inserted += len(rows)

    return inserted, len(users) - inserted


async def _run(path: Path, dry_run: bool, mark_reported: bool) -> int:
    parsed = parse_users_text(path.read_text(encoding="utf-8-sig"))

    print(f"Распознано пользователей: {len(parsed.users)}")
    if parsed.duplicates:
        print(f"Дубликатов в файле (пропущено): {parsed.duplicates}")
    if parsed.unparsed_lines:
        print(f"Не распознано строк: {len(parsed.unparsed_lines)}")
        for line in parsed.unparsed_lines[:10]:
            print(f"  ? {line}")

    if dry_run:
        print("Режим --dry-run: в базу ничего не записано.")
        return 0
    if not parsed.users:
        print("Нечего импортировать.")
        return 1

    # Импорт после парсинга, чтобы --dry-run работал без подключения к БД.
    from app.database.session import engine, get_session

    try:
        async with get_session() as session:
            inserted, existed = await import_users(
                session, parsed.users, mark_reported=mark_reported
            )
    finally:
        await engine.dispose()

    print(f"Добавлено: {inserted}, уже были в базе: {existed}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Импорт пользователей из вывода /users")
    parser.add_argument("file", type=Path, help="текстовый файл с сохранённым ответом /users")
    parser.add_argument("--dry-run", action="store_true", help="только разобрать файл")
    parser.add_argument(
        "--show-as-new",
        action="store_true",
        help="не помечать импортированных как выгруженных (попадут в /new_users)",
    )
    args = parser.parse_args()

    if not args.file.is_file():
        sys.exit(f"Файл не найден: {args.file}")
    sys.exit(asyncio.run(_run(args.file, args.dry_run, not args.show_as_new)))


if __name__ == "__main__":
    main()

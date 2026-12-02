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

# Запись целиком: «12. @username — id: 123456789». Разбор идёт по сплошному
# тексту (переносы строк схлопываются), потому что при копировании из чата и
# вставке в терминал записи склеиваются в одну строку или рвутся пополам.
# Имя не может содержать начало следующей записи («N. »): так потерянная
# при вставке запись не «съедает» соседнюю.
_RECORD_RE = re.compile(
    r"(?<!\S)(?P<index>\d+)\s*[.)]\s+"
    r"(?P<name>(?:(?!(?<=\s)\d+[.)]\s).)*?)"
    r"\s*[—–-]+\s*id\s*:\s*(?P<id>\d+)",
    re.IGNORECASE,
)
_BARE_ID_RE = re.compile(r"^(?:id\s*:?\s*)?(?P<id>\d{6,})$", re.IGNORECASE)
_EXPECTED_TOTAL_RE = re.compile(r"Всего пользователей\s*:\s*(?P<count>\d+)", re.IGNORECASE)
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
    # Номера записей, которых нет в тексте между 1 и максимальным найденным
    # (признак того, что часть списка потерялась при копировании).
    missing_indices: list[int]
    # Число из заголовка «Всего пользователей: N», если он есть в тексте.
    expected_total: int | None = None


def _split_display_name(display_name: str) -> tuple[str | None, str | None]:
    """Обратное преобразование admin._display_name: @username / имя / без имени."""
    display_name = display_name.strip()
    if not display_name or display_name.lower() == _NO_NAME_MARKER:
        return None, None
    if display_name.startswith("@") and len(display_name) > 1:
        return display_name[1:][:_USERNAME_MAX], None
    return None, display_name[:_FIRST_NAME_MAX]


def parse_users_text(text: str) -> ParseResult:
    flat = re.sub(r"\s+", " ", text)

    users: dict[int, ImportedUser] = {}
    seen_indices: set[int] = set()
    duplicates = 0

    for match in _RECORD_RE.finditer(flat):
        telegram_id = int(match.group("id"))
        if telegram_id <= 0:
            continue
        seen_indices.add(int(match.group("index")))
        if telegram_id in users:
            duplicates += 1
            continue
        username, first_name = _split_display_name(match.group("name"))
        users[telegram_id] = ImportedUser(telegram_id, username, first_name)

    # Всё, что не вошло в записи: заголовок, мусор и - отдельно - голые id.
    leftovers = [part.strip() for part in _RECORD_RE.sub("\n", flat).split("\n")]
    unparsed: list[str] = []
    for fragment in leftovers:
        if not fragment:
            continue
        bare = _BARE_ID_RE.match(fragment)
        if bare is not None:
            users.setdefault(int(bare.group("id")), ImportedUser(int(bare.group("id"))))
        else:
            unparsed.append(fragment)

    missing = (
        [i for i in range(1, max(seen_indices) + 1) if i not in seen_indices]
        if seen_indices
        else []
    )
    total_match = _EXPECTED_TOTAL_RE.search(flat)
    expected_total = int(total_match.group("count")) if total_match else None

    return ParseResult(list(users.values()), unparsed, duplicates, missing, expected_total)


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
                "language_chosen": True,  # остаются на русском, экран выбора языка не видят
                "reported_as_new": mark_reported,
            }
            for u in chunk
            if u.telegram_id not in existing
        ]
        if rows:
            await session.execute(_insert_ignoring_conflicts(session, rows))
        inserted += len(rows)

    return inserted, len(users) - inserted


def _format_ranges(numbers: list[int]) -> str:
    """[8, 9, 10, 15] -> '8-10, 15'."""
    parts: list[str] = []
    start = prev = numbers[0]
    for n in numbers[1:] + [None]:
        if n is not None and n == prev + 1:
            prev = n
            continue
        parts.append(str(start) if start == prev else f"{start}-{prev}")
        if n is not None:
            start = prev = n
    return ", ".join(parts)


async def _run(path: Path, dry_run: bool, mark_reported: bool) -> int:
    parsed = parse_users_text(path.read_text(encoding="utf-8-sig"))

    print(f"Распознано пользователей: {len(parsed.users)}")
    if parsed.expected_total is not None:
        print(f"В заголовке файла указано: {parsed.expected_total}")
    if parsed.duplicates:
        print(f"Дубликатов в файле (пропущено): {parsed.duplicates}")
    if parsed.missing_indices:
        print(
            f"⚠ Пропущены номера в списке ({len(parsed.missing_indices)}): "
            f"{_format_ranges(parsed.missing_indices)} - эти записи не попали в файл."
        )
    if parsed.unparsed_lines:
        print(f"Нераспознанных фрагментов: {len(parsed.unparsed_lines)}")
        for fragment in parsed.unparsed_lines[:10]:
            print(f"  ? {fragment[:100]}")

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

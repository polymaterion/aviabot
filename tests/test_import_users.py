import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.models import Base, User
from app.scripts.import_users import ImportedUser, import_users, parse_users_text

SAMPLE = """\
👥 Всего пользователей: 5
1. @alice — id: 111111111
2. Иван Петров — id: 222222222
3. без имени — id: 333333333
4. Anna - Lee — id: 444444444
555555555
2. Иван Петров — id: 222222222
"""


def test_parse_users_text():
    result = parse_users_text(SAMPLE)

    by_id = {u.telegram_id: u for u in result.users}
    assert set(by_id) == {111111111, 222222222, 333333333, 444444444, 555555555}
    assert by_id[111111111] == ImportedUser(111111111, username="alice")
    assert by_id[222222222] == ImportedUser(222222222, first_name="Иван Петров")
    assert by_id[333333333] == ImportedUser(333333333)
    assert by_id[444444444].first_name == "Anna - Lee"
    assert result.duplicates == 1
    # Заголовок «Всего пользователей» - единственная нераспознанная строка.
    assert len(result.unparsed_lines) == 1


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
    await engine.dispose()


@pytest.mark.asyncio
async def test_import_is_idempotent_and_keeps_existing(session):
    session.add(User(telegram_id=111111111, username="real_alice", reported_as_new=False))
    await session.commit()

    users = parse_users_text(SAMPLE).users
    inserted, existed = await import_users(session, users)
    assert (inserted, existed) == (4, 1)

    inserted, existed = await import_users(session, users)
    assert (inserted, existed) == (0, 5)

    rows = {u.telegram_id: u for u in (await session.execute(select(User))).scalars()}
    assert len(rows) == 5
    # Существующий пользователь не перезаписан.
    assert rows[111111111].username == "real_alice"
    assert rows[111111111].reported_as_new is False
    # Импортированные помечены как уже выгруженные, язык/валюта по умолчанию.
    assert rows[222222222].reported_as_new is True
    assert rows[222222222].first_name == "Иван Петров"
    assert (rows[222222222].language, rows[222222222].currency) == ("ru", "USD")

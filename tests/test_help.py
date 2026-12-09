"""Раздел «Помощь»: меню, вопросы, кнопка поддержки из SUPPORT_URL, /help."""
import pytest
from aiogram.methods import EditMessageCaption, SendPhoto

from app import i18n
from app.bot.keyboards.help import HELP_TOPICS
from app.bot.keyboards.main import main_menu_keyboard
from app.bot.texts import ru, tk
from app.config.settings import get_settings, normalize_support_url
from app.container import build_services
from tests.fakes import FakeProvider
from tests.harness import ADMIN, feed, make_callback, make_message, open_env

SUPPORT = "https://t.me/PetekliSupport"


@pytest.fixture(autouse=True)
def _reset_language():
    i18n.set_language("ru")
    yield
    i18n.set_language("ru")


@pytest.fixture
async def app(monkeypatch):
    services = build_services(get_settings(), provider=FakeProvider())

    class Alerter:
        async def alert(self, *a, **kw):
            return True

    async with open_env(
        monkeypatch, user_ids=(ADMIN, 9), app_dispatcher=True, services=services, alerter=Alerter()
    ) as env:
        yield env


def _support(monkeypatch, value):
    monkeypatch.setattr(get_settings(), "support_url", value)


def _buttons(call):
    return [b for row in call.reply_markup.inline_keyboard for b in row]


# ---------------- SUPPORT_URL ----------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://t.me/PetekliSupport", SUPPORT),
        ("  https://t.me/PetekliSupport  ", SUPPORT),
        ("http://example.com/help", "http://example.com/help"),
        ("t.me/PetekliSupport", SUPPORT),
        ("@PetekliSupport", SUPPORT),
        (None, None),
        ("", None),
        ("   ", None),
        ("PetekliSupport", None),  # без @ - не угадываем
        ("@ab", None),  # слишком короткий username
        ("javascript:alert(1)", None),
        ("https://t.me/a b", None),
    ],
)
def test_support_url_is_normalized_or_rejected(raw, expected):
    assert normalize_support_url(raw) == expected


# ---------------- главное меню ----------------


def test_main_menu_has_help_button_in_both_languages():
    for code, texts in (("ru", ru), ("tk", tk)):
        with i18n.use_language(code):
            rows = main_menu_keyboard().inline_keyboard
        assert [len(r) for r in rows] == [1, 2, 1]
        assert rows[-1][0].text == texts.BTN_HELP
        assert rows[-1][0].callback_data == "main_help"


# ---------------- меню и вопросы ----------------


@pytest.mark.asyncio
async def test_help_menu_lists_all_topics_and_back_button(app, monkeypatch):
    _support(monkeypatch, None)
    await feed(app.dp, app.bot, callback_query=make_callback("main_help", user_id=9))

    call = app.session.calls_of(EditMessageCaption)[-1]
    assert call.caption == ru.HELP_MENU
    labels = [b.text for b in _buttons(call)]
    assert labels == [getattr(ru, f"FAQ_{t.upper()}_BTN") for t in HELP_TOPICS] + [ru.BTN_MAIN_MENU]
    assert not any(b.url for b in _buttons(call))  # SUPPORT_URL не задан - кнопки нет


@pytest.mark.asyncio
async def test_support_button_is_a_url_button_when_configured(app, monkeypatch):
    _support(monkeypatch, "@PetekliSupport")
    await feed(app.dp, app.bot, callback_query=make_callback("main_help", user_id=9))

    call = app.session.calls_of(EditMessageCaption)[-1]
    assert call.caption == ru.HELP_MENU_WITH_SUPPORT
    (support,) = [b for b in _buttons(call) if b.url]
    assert (support.text, support.url) == (ru.BTN_SUPPORT, SUPPORT)

    # и под ответом на вопрос тоже
    await feed(app.dp, app.bot, callback_query=make_callback("help_topic:price", user_id=9))
    answer = app.session.calls_of(EditMessageCaption)[-1]
    assert [b.url for b in _buttons(answer) if b.url] == [SUPPORT]


@pytest.mark.asyncio
async def test_invalid_support_url_hides_the_button_instead_of_breaking_the_screen(app, monkeypatch):
    _support(monkeypatch, "not a link")
    await feed(app.dp, app.bot, callback_query=make_callback("main_help", user_id=9))

    call = app.session.calls_of(EditMessageCaption)[-1]
    assert call.caption == ru.HELP_MENU
    assert not any(b.url for b in _buttons(call))


@pytest.mark.asyncio
@pytest.mark.parametrize("topic", HELP_TOPICS)
async def test_every_topic_answers_with_a_way_back(app, monkeypatch, topic):
    _support(monkeypatch, None)
    await feed(app.dp, app.bot, callback_query=make_callback(f"help_topic:{topic}", user_id=9))

    call = app.session.calls_of(EditMessageCaption)[-1]
    assert call.caption.startswith(getattr(ru, f"FAQ_{topic.upper()}").split("\n")[0])
    assert "{" not in call.caption  # плейсхолдеры подставлены
    assert [b.callback_data for b in _buttons(call)] == ["main_help"]  # назад - к списку вопросов


@pytest.mark.asyncio
async def test_flexible_dates_answer_shows_a_future_example(app):
    from datetime import date, datetime

    await feed(app.dp, app.bot, callback_query=make_callback("help_topic:flexible", user_id=9))
    text = app.session.calls_of(EditMessageCaption)[-1].caption
    first = text.split("например ")[1].split("-")[0]
    assert datetime.strptime(first, "%d.%m.%y").date() > date.today()


@pytest.mark.asyncio
async def test_unknown_topic_is_ignored(app):
    await feed(app.dp, app.bot, callback_query=make_callback("help_topic:hack", user_id=9))
    assert app.session.texts() == []


@pytest.mark.asyncio
async def test_help_follows_user_language(app):
    from sqlalchemy import select

    from app.database.models import User

    async with app.factory() as db:
        user = (await db.execute(select(User).where(User.telegram_id == 9))).scalar_one()
        user.language = "tk"
        await db.commit()

    await feed(app.dp, app.bot, callback_query=make_callback("main_help", user_id=9))
    call = app.session.calls_of(EditMessageCaption)[-1]
    assert call.caption.startswith("❓ Kömek")
    assert tk.FAQ_ABOUT_BTN in [b.text for b in _buttons(call)]


# ---------------- /help ----------------


@pytest.mark.asyncio
async def test_help_command_opens_the_menu(app, monkeypatch):
    _support(monkeypatch, None)
    await feed(app.dp, app.bot, message=make_message("/help", 1, user_id=9))
    assert app.session.calls_of(SendPhoto)[-1].caption == ru.HELP_MENU


@pytest.mark.asyncio
async def test_help_command_in_the_middle_of_a_search_is_not_swallowed(app, monkeypatch):
    """«/help» посреди ввода города должна открыть помощь, а не уйти в поиск как текст."""
    _support(monkeypatch, None)
    for data in ("main_find_ticket", "city:origin:ASB", "other_city:destination"):
        await feed(app.dp, app.bot, callback_query=make_callback(data, user_id=9))
    assert app.session.last_text() == ru.ASK_CITY_MANUAL

    await feed(app.dp, app.bot, message=make_message("/help", 5, user_id=9))
    assert app.session.calls_of(SendPhoto)[-1].caption == ru.HELP_MENU

    # диалог поиска прерван: обычный текст больше не принимается за название города
    app.session.calls.clear()
    await feed(app.dp, app.bot, message=make_message("москва", 6, user_id=9))
    assert app.session.texts() == []

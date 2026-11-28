import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import CopyMessage

from app.services.broadcast_service import (
    MAX_BUTTONS,
    ButtonParseError,
    LinkButton,
    build_keyboard,
    parse_buttons,
    run_broadcast,
)

_METHOD = CopyMessage(chat_id=1, from_chat_id=2, message_id=3)


def test_parse_buttons_formats():
    buttons = parse_buttons(
        "Сайт - https://example.com\n"
        "\n"
        "Open-source | https://github.com/a-b/c-d\n"
        "Канал — tg://resolve?domain=durov\n"
        "Без разделителя https://example.org/x"
    )
    assert buttons == [
        LinkButton("Сайт", "https://example.com"),
        LinkButton("Open-source", "https://github.com/a-b/c-d"),
        LinkButton("Канал", "tg://resolve?domain=durov"),
        LinkButton("Без разделителя", "https://example.org/x"),
    ]


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   \n  ",
        "просто текст",
        "Кнопка - example.com",
        "Кнопка - javascript://alert(1)",
        "- https://example.com",
        "x" * 65 + " - https://example.com",
        "\n".join(f"K{i} - https://e.com/{i}" for i in range(MAX_BUTTONS + 1)),
    ],
)
def test_parse_buttons_rejects_bad_input(raw):
    with pytest.raises(ButtonParseError):
        parse_buttons(raw)


def test_build_keyboard():
    assert build_keyboard([]) is None
    kb = build_keyboard([LinkButton("A", "https://a.com"), LinkButton("B", "https://b.com")])
    rows = kb.inline_keyboard
    assert [[b.url for b in row] for row in rows] == [["https://a.com"], ["https://b.com"]]


class FakeBot:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.calls = []

    async def copy_message(self, **kwargs):
        self.calls.append(kwargs["chat_id"])
        action = self.behaviour.get(kwargs["chat_id"])
        if callable(action):
            action = action(self.calls.count(kwargs["chat_id"]))
        if action is not None:
            raise action


@pytest.mark.asyncio
async def test_run_broadcast_counts_outcomes():
    bot = FakeBot(
        {
            2: TelegramForbiddenError(_METHOD, "blocked by the user"),
            3: TelegramBadRequest(_METHOD, "chat not found"),
        }
    )
    report = await run_broadcast(bot, [1, 2, 3, 4], 99, 7, None, delay=0)
    assert (report.total, report.sent, report.blocked, report.failed) == (4, 2, 1, 1)
    assert bot.calls == [1, 2, 3, 4]


@pytest.mark.asyncio
async def test_run_broadcast_retries_after_flood_wait(monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr("app.services.broadcast_service.asyncio.sleep", no_sleep)
    bot = FakeBot(
        {1: lambda attempt: TelegramRetryAfter(_METHOD, "flood", 1) if attempt == 1 else None}
    )
    report = await run_broadcast(bot, [1], 99, 7, None, delay=0)
    assert (report.sent, report.failed) == (1, 0)
    assert bot.calls == [1, 1]

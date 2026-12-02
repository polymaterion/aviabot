"""Язык интерфейса и доступ к текстам.

Обработчики и клавиатуры пишут ``t.WELCOME`` - а какой именно перевод
вернётся, решает «текущий язык» (ContextVar): middleware выставляет его из
настроек пользователя в начале обработки каждого обновления. Так не нужно
протаскивать язык через сотни сигнатур.

Фоновые задачи без пользовательского обновления (уведомления о ценах) берут
язык адресата явно: ``with use_language(user.language): ...``.
"""
from __future__ import annotations

import importlib
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from types import ModuleType

DEFAULT_LANGUAGE = "ru"
SUPPORTED_LANGUAGES: tuple[str, ...] = ("ru", "tk")

_current: ContextVar[str] = ContextVar("current_language", default=DEFAULT_LANGUAGE)
_modules: dict[str, ModuleType] = {}


def normalize_language(code: str | None) -> str:
    """Неизвестный или пустой код - русский (язык по умолчанию)."""
    return code if code in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def current_language() -> str:
    return _current.get()


def set_language(code: str | None) -> None:
    """Выставляет язык для текущей обработки (вызывается middleware).

    Сброс не нужен: при long polling каждое обновление обрабатывается в
    собственной задаче asyncio, а middleware в начале каждого обновления
    выставляет язык заново."""
    _current.set(normalize_language(code))


@contextmanager
def use_language(code: str | None) -> Iterator[None]:
    """Временно переключает язык (фоновые задачи) и возвращает прежний."""
    token = _current.set(normalize_language(code))
    try:
        yield
    finally:
        _current.reset(token)


def texts_module(code: str) -> ModuleType:
    code = normalize_language(code)
    if code not in _modules:
        _modules[code] = importlib.import_module(f"app.bot.texts.{code}")
    return _modules[code]


class _Texts:
    """``t.KEY`` -> текст на текущем языке; если в переводе ключа нет -
    русский текст (пользователь увидит непереведённое, но бот не упадёт)."""

    def __getattr__(self, name: str):
        module = texts_module(current_language())
        try:
            return getattr(module, name)
        except AttributeError:
            return getattr(texts_module(DEFAULT_LANGUAGE), name)


t = _Texts()

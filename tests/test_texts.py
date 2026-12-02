"""Переводы не должны расходиться: те же ключи, те же {плейсхолдеры}."""
import re

import pytest

from app import i18n
from app.bot.texts import ru, tk

# Намеренно двуязычный текст: содержит и русский, и туркменский.
BILINGUAL = {"CHOOSE_LANGUAGE_FIRST"}
CYRILLIC = re.compile("[А-Яа-яЁё]")
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _keys(module) -> set[str]:
    return {name for name in vars(module) if name.isupper()}


def test_same_keys_in_both_languages():
    assert _keys(ru) - _keys(tk) == set(), "не переведено на туркменский"
    assert _keys(tk) - _keys(ru) == set(), "лишние ключи в туркменском"


@pytest.mark.parametrize("key", sorted(_keys(ru)))
def test_placeholders_match(key):
    ru_value, tk_value = getattr(ru, key), getattr(tk, key)
    if isinstance(ru_value, str):
        assert set(PLACEHOLDER.findall(tk_value)) == set(PLACEHOLDER.findall(ru_value)), key
        assert tk_value.strip(), f"{key}: пустой перевод"
        # Все шаблоны должны форматироваться без ошибок.
        fields = {name: "x" for name in PLACEHOLDER.findall(ru_value)}
        tk_value.format(**fields)
    else:  # словарь названий месяцев
        assert set(tk_value) == set(ru_value) == set(range(1, 13))
        assert all(v.strip() for v in tk_value.values())


def test_no_russian_left_in_turkmen_texts():
    leftovers = [
        key
        for key in _keys(tk)
        if key not in BILINGUAL
        and isinstance(getattr(tk, key), str)
        and CYRILLIC.search(getattr(tk, key))
    ]
    assert leftovers == [], f"русский текст в туркменском переводе: {leftovers}"


# ---------------- i18n ----------------


def test_t_follows_current_language():
    i18n.set_language("ru")
    assert i18n.t.BTN_FIND_TICKET == ru.BTN_FIND_TICKET
    with i18n.use_language("tk"):
        assert i18n.t.BTN_FIND_TICKET == tk.BTN_FIND_TICKET
        assert i18n.current_language() == "tk"
    assert i18n.current_language() == "ru"  # прежний язык возвращён


@pytest.mark.parametrize("code", [None, "", "xx", "TK"])
def test_unknown_language_falls_back_to_russian(code):
    with i18n.use_language(code):
        assert i18n.current_language() == "ru"


def test_missing_translation_falls_back_to_russian(monkeypatch):
    monkeypatch.delattr(tk, "BTN_SETTINGS")
    with i18n.use_language("tk"):
        assert i18n.t.BTN_SETTINGS == ru.BTN_SETTINGS

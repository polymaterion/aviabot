"""Формат файлов с текстами (ru.txt / tk.txt) и устойчивость загрузчика."""
import pytest

from app.bot.texts import ru, tk
from app.bot.texts.loader import TextFileError, load_text_file

MONTHS = "\n".join(f"{n}: м{n}" for n in range(1, 13))


def _load(tmp_path, content):
    path = tmp_path / "x.txt"
    path.write_text(content, encoding="utf-8")
    return load_text_file(path)


def test_sections_comments_and_blank_lines(tmp_path):
    texts = _load(
        tmp_path,
        "// шапка\n\n### A\nПервая строка\n\nТретья строка с {price}\n\n// заметка\n### B\n  один  \n\n\n### MONTH_NAMES\n"
        + MONTHS
        + "\n",
    )
    assert texts["A"] == "Первая строка\n\nТретья строка с {price}"
    assert texts["B"] == "один"
    assert texts["MONTH_NAMES"][3] == "м3" and len(texts["MONTH_NAMES"]) == 12


def test_windows_line_endings_and_bom(tmp_path):
    path = tmp_path / "x.txt"
    path.write_bytes("\ufeff### A\r\nстрока 1\r\nстрока 2\r\n".encode("utf-8"))
    assert load_text_file(path) == {"A": "строка 1\nстрока 2"}


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("просто текст\n### A\nx\n", "вне раздела"),
        ("### A\nx\n### A\ny\n", "уже был"),
        ("### A\n\n### B\nx\n", "пустой текст"),
        ("### a-b\nx\n", "неверный ключ"),
        ("### MONTH_NAMES\n1: января\n", "12 месяцев"),
        ("### MONTH_NAMES\nянварь\n", "вида"),
    ],
)
def test_malformed_files_fail_loudly_with_a_clear_message(tmp_path, content, message):
    with pytest.raises(TextFileError, match=message):
        _load(tmp_path, content)


def test_real_text_files_are_in_sync():
    """Правка файла не должна терять и плодить ключи: оба языка из одного набора."""
    keys = lambda m: {k for k in vars(m) if k.isupper()}  # noqa: E731
    assert keys(ru) == keys(tk)
    assert len(keys(ru)) > 100


def test_russian_hints_in_turkmen_file_are_not_read_as_texts():
    assert "// RU" not in "".join(v for v in vars(tk).values() if isinstance(v, str))

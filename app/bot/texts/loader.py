"""Чтение текстов бота из обычных текстовых файлов (ru.txt, tk.txt).

Формат файла:

    // строка, начинающаяся с двух косых черт - комментарий, бот её пропускает
    ### КЛЮЧ
    Текст сообщения. Переносы строк и пустые строки - как есть.

    Вторая строка того же текста.

    ### СЛЕДУЮЩИЙ_КЛЮЧ
    ...

Текст раздела - всё между его заголовком ``### КЛЮЧ`` и следующим заголовком
(пустые строки в начале и конце отбрасываются). В тексте можно оставлять
{плейсхолдеры}: бот подставляет в них значения. Раздел MONTH_NAMES - строки
вида ``1: января`` для 12 месяцев.
"""
from __future__ import annotations

import re
from pathlib import Path

_KEY = re.compile(r"^[A-Z][A-Z0-9_]*$")
_MONTH_LINE = re.compile(r"^\s*(\d{1,2})\s*:\s*(.+?)\s*$")
MONTHS_KEY = "MONTH_NAMES"


class TextFileError(ValueError):
    """Файл с текстами составлен неверно (ошибка с именем файла и строкой)."""


def _parse_months(path: Path, body: str, line_no: int) -> dict[int, str]:
    months: dict[int, str] = {}
    for offset, line in enumerate(body.splitlines()):
        if not line.strip():
            continue
        match = _MONTH_LINE.match(line)
        if match is None:
            raise TextFileError(f"{path.name}:{line_no + offset}: ожидалась строка вида «1: января»")
        months[int(match.group(1))] = match.group(2)
    if set(months) != set(range(1, 13)):
        raise TextFileError(f"{path.name}: в разделе {MONTHS_KEY} должны быть все 12 месяцев (1-12)")
    return months


def load_text_file(path: Path) -> dict[str, str | dict[int, str]]:
    texts: dict[str, str | dict[int, str]] = {}
    key: str | None = None
    key_line = 0
    body: list[str] = []

    def finish() -> None:
        if key is None:
            return
        value = "\n".join(body).strip()
        if not value:
            raise TextFileError(f"{path.name}:{key_line}: пустой текст у ключа {key}")
        texts[key] = _parse_months(path, value, key_line + 1) if key == MONTHS_KEY else value

    for line_no, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if line.startswith("//"):
            continue
        if line.startswith("###"):
            finish()
            key, key_line, body = line[3:].strip(), line_no, []
            if not _KEY.match(key):
                raise TextFileError(f"{path.name}:{line_no}: неверный ключ {key!r} (нужны A-Z, 0-9, _)")
            if key in texts:
                raise TextFileError(f"{path.name}:{line_no}: ключ {key} уже был выше")
        elif key is None:
            if line.strip():
                raise TextFileError(f"{path.name}:{line_no}: текст вне раздела (перед ним нужна строка «### КЛЮЧ»)")
        else:
            body.append(line)
    finish()
    return texts

"""Туркменские тексты бота.

Сами тексты лежат в обычном файле tk.txt (его и правят); этот модуль
читает его при запуске и отдаёт тексты как ``texts.tk.KEY``. Формат файла и
правила - в шапке tk.txt и в app/bot/texts/loader.py.
"""
from pathlib import Path

from app.bot.texts.loader import load_text_file

globals().update(load_text_file(Path(__file__).with_name("tk.txt")))

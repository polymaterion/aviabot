import os

# Настройки читаются из окружения - для тестов хватает заглушек.
os.environ.setdefault("BOT_TOKEN", "123456:TEST")
os.environ.setdefault("TRAVELPOUTS_TOKEN", "test")
os.environ.setdefault("TRAVELPOUTS_MARKER", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("ADMIN_TELEGRAM_IDS", "42")

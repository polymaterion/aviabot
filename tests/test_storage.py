from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage

from app.main import create_storage


def test_memory_storage_without_redis_url():
    assert isinstance(create_storage(None), MemoryStorage)
    assert isinstance(create_storage(""), MemoryStorage)


def test_redis_storage_with_redis_url():
    # from_url не подключается к серверу, поэтому Redis для теста не нужен.
    assert isinstance(create_storage("redis://localhost:6379/0"), RedisStorage)

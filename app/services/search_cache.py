from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Hashable
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(slots=True)
class _CacheEntry(Generic[T]):
    value: T
    expires_at: float


class SearchCache(Generic[T]):
    """Простой in-memory TTL-кэш результатов поиска (п.34 ТЗ).

    Ключ кэша должен учитывать все параметры, влияющие на результат
    (это гарантируется тем, что вызывающий код строит ключ через
    search_key_service.build_search_key(...) перед обращением к кэшу).

    Для продакшена с несколькими инстансами бота этот кэш стоит заменить
    на Redis (см. п.53 ТЗ - Redis зарезервирован для будущего масштабирования).
    """

    def __init__(self, ttl_seconds: int, max_entries: int | None = None) -> None:
        """max_entries ограничивает размер: при переполнении вытесняются самые
        давно использованные записи. Без лимита просроченные записи, к
        которым никто не обращается, копились бы в памяти бесконечно."""
        self._ttl = ttl_seconds
        self._max_entries = max_entries
        self._store: OrderedDict[Hashable, _CacheEntry[T]] = OrderedDict()

    def get(self, key: Hashable) -> T | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if entry.expires_at < time.monotonic():
            del self._store[key]
            return None
        self._store.move_to_end(key)
        return entry.value

    def set(self, key: Hashable, value: T) -> None:
        self._store[key] = _CacheEntry(value=value, expires_at=time.monotonic() + self._ttl)
        self._store.move_to_end(key)
        if self._max_entries is not None:
            self._evict()

    def invalidate(self, key: Hashable) -> None:
        self._store.pop(key, None)

    def _evict(self) -> None:
        if len(self._store) <= self._max_entries:
            return
        # Сначала выбрасываем просроченное, и только потом - давно не нужное.
        now = time.monotonic()
        for key in [k for k, e in self._store.items() if e.expires_at < now]:
            del self._store[key]
        while len(self._store) > self._max_entries:
            self._store.popitem(last=False)

    def __len__(self) -> int:
        return len(self._store)

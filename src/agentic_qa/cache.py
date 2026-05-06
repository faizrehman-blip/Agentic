"""Simple thread-safe TTL cache for tool results."""
from __future__ import annotations
import time
import threading
from typing import Any
from .config import settings


class TTLCache:
    def __init__(self, ttl: int | None = None, max_items: int | None = None):
        self._ttl = ttl if ttl is not None else settings.cache_ttl_seconds
        self._max = max_items if max_items is not None else settings.cache_max_items
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if time.time() > expires_at:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            if len(self._store) >= self._max:
                # Evict the oldest entry (simple FIFO; LRU would need an OrderedDict).
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                self._store.pop(oldest_key, None)
            self._store[key] = (time.time() + self._ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


tool_cache = TTLCache()

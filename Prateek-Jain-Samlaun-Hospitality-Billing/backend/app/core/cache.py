import time
from typing import Any, Callable, Optional

from app.core.config import get_settings


class TTLCache:
    def __init__(self) -> None:
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Optional[Any]:
        item = self._store.get(key)
        if item is None:
            return None
        expires, value = item
        if time.monotonic() > expires:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        seconds = ttl if ttl is not None else get_settings().cache_ttl_seconds
        self._store[key] = (time.monotonic() + seconds, value)

    def invalidate(self, *keys: str) -> None:
        if not keys:
            self._store.clear()
            return
        for k in keys:
            self._store.pop(k, None)

    def get_or_set(self, key: str, factory: Callable[[], Any], ttl: Optional[int] = None) -> Any:
        cached = self.get(key)
        if cached is not None:
            return cached
        value = factory()
        self.set(key, value, ttl)
        return value


cache = TTLCache()

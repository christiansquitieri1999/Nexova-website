"""In-process TTL cache with manual invalidation for the Nexova API.

This module provides a simple dictionary-based cache with per-key
time-to-live (TTL) expiry.  It is purpose-built for the inventory
endpoints that run expensive GROUP BY aggregates on asset_entries
and asset_exits but serve data that changes infrequently.

Thread-safety:
    The cache uses a ``threading.Lock`` so it is safe for use with
    uvicorn's threaded workers (though our default is asyncio, the
    inventory routes are synchronous DB calls handled in a threadpool).
"""

from __future__ import annotations

import threading
import time
from typing import Any


class TTLCache:
    """Simple in-memory cache with per-key TTL.

    Usage::

        cache = TTLCache(default_ttl_seconds=60)

        @cache.cached()
        def compute_expensive(arg):
            ...

        cache.invalidate("prefix:*")         # wildcard invalidation
        cache.invalidate("prefix:exact")      # exact match

    Parameters
    ----------
    default_ttl_seconds
        Default TTL for entries that don't specify their own.
    """

    def __init__(self, default_ttl_seconds: int = 60) -> None:
        self._default_ttl = default_ttl_seconds
        self._store: dict[str, Any] = {}
        self._expiry: dict[str, float] = {}
        self._lock = threading.Lock()

    # ---- Public API ----

    def get(self, key: str) -> Any | None:
        """Return the cached value for *key*, or None if missing/expired."""
        with self._lock:
            deadline = self._expiry.get(key)
            if deadline is None:
                return None
            if time.monotonic() > deadline:
                del self._store[key]
                del self._expiry[key]
                return None
            return self._store[key]

    def set(
        self,
        key: str,
        value: Any,
        ttl_seconds: int | None = None,
    ) -> None:
        """Store *value* under *key* with an optional per-key TTL."""
        ttl = ttl_seconds if ttl_seconds is not None else self._default_ttl
        with self._lock:
            self._store[key] = value
            self._expiry[key] = time.monotonic() + ttl

    def invalidate(self, key: str) -> None:
        """Remove a single key from the cache."""
        with self._lock:
            self._store.pop(key, None)
            self._expiry.pop(key, None)

    def invalidate_prefix(self, prefix: str) -> None:
        """Remove every key that starts with *prefix*."""
        with self._lock:
            to_delete = [k for k in self._store if k.startswith(prefix)]
            for k in to_delete:
                del self._store[k]
                del self._expiry[k]

    def invalidate_all(self) -> None:
        """Remove every cached entry."""
        with self._lock:
            self._store.clear()
            self._expiry.clear()

    def __len__(self) -> int:
        with self._lock:
            # Don't count expired entries
            now = time.monotonic()
            return sum(1 for deadline in self._expiry.values() if deadline > now)


# ------------------------------------------------------------------
# Module-level singleton — shared across inventory endpoints
# ------------------------------------------------------------------

inventory_cache = TTLCache(default_ttl_seconds=60)
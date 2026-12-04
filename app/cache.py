"""In-memory LRU cache keyed by a hash of the request, so the same resume + job never pays twice.

Swap for Redis when running more than one server process.
"""

from __future__ import annotations

import hashlib
import json
from collections import OrderedDict
from threading import Lock


def request_key(payload: dict, model: str) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False) + "|" + model
    return hashlib.sha256(raw.encode()).hexdigest()


class LRUCache:
    def __init__(self, size: int = 5000):
        self.size = size
        self._data: OrderedDict[str, dict] = OrderedDict()
        self._lock = Lock()

    def get(self, key: str) -> dict | None:
        with self._lock:
            if key not in self._data:
                return None
            self._data.move_to_end(key)
            return self._data[key]

    def put(self, key: str, value: dict) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self.size:
                self._data.popitem(last=False)

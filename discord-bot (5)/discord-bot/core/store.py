"""Tiny JSON-file datastore. No external DB needed."""
import json
import os
import threading
from typing import Any

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
os.makedirs(DATA_DIR, exist_ok=True)

_lock = threading.Lock()
_cache: dict[str, Any] = {}


def _path(name: str) -> str:
    return os.path.join(DATA_DIR, f"{name}.json")


def load(name: str, default: Any = None) -> Any:
    with _lock:
        if name in _cache:
            return _cache[name]
        p = _path(name)
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    _cache[name] = json.load(f)
            except Exception:
                _cache[name] = default if default is not None else {}
        else:
            _cache[name] = default if default is not None else {}
        return _cache[name]


def save(name: str) -> None:
    with _lock:
        if name not in _cache:
            return
        tmp = _path(name) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_cache[name], f, indent=2)
        os.replace(tmp, _path(name))


def guild(name: str, guild_id: int) -> dict:
    """Get (and create) a per-guild sub-dict inside a store file."""
    d = load(name, {})
    return d.setdefault(str(guild_id), {})


def user(name: str, user_id: int) -> dict:
    d = load(name, {})
    return d.setdefault(str(user_id), {})

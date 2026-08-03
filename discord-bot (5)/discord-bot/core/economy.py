"""Shared economy helpers used by economy, games, gambling and code cogs."""
import time

from core import store

FILE = "economy"
START_BALANCE = 500


def acc(user_id: int) -> dict:
    a = store.user(FILE, user_id)
    a.setdefault("wallet", START_BALANCE)
    a.setdefault("bank", 0)
    a.setdefault("bank_limit", 10_000)
    a.setdefault("inventory", {})
    a.setdefault("cooldowns", {})
    a.setdefault("codes", {})
    a.setdefault("xp", 0)
    a.setdefault("rep", 0)
    return a


def commit() -> None:
    store.save(FILE)


def balance(user_id: int) -> int:
    return acc(user_id)["wallet"]


def add(user_id: int, amount: int) -> int:
    a = acc(user_id)
    a["wallet"] += int(amount)
    commit()
    return a["wallet"]


def take(user_id: int, amount: int) -> bool:
    a = acc(user_id)
    if a["wallet"] < amount:
        return False
    a["wallet"] -= int(amount)
    commit()
    return True


def cooldown(user_id: int, key: str, seconds: int) -> float:
    """Return remaining seconds (0 if ready). Marks used when ready."""
    a = acc(user_id)
    now = time.time()
    last = a["cooldowns"].get(key, 0)
    remaining = (last + seconds) - now
    if remaining > 0:
        return remaining
    a["cooldowns"][key] = now
    commit()
    return 0.0


def fmt_time(seconds: float) -> str:
    seconds = int(seconds)
    d, seconds = divmod(seconds, 86400)
    h, seconds = divmod(seconds, 3600)
    m, s = divmod(seconds, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h:
        parts.append(f"{h}h")
    if m:
        parts.append(f"{m}m")
    if s or not parts:
        parts.append(f"{s}s")
    return " ".join(parts)


def money(n: int) -> str:
    return f"${n:,}"


def leaderboard(limit: int = 10) -> list[tuple[str, int]]:
    data = store.load(FILE, {})
    rows = [(uid, v.get("wallet", 0) + v.get("bank", 0)) for uid, v in data.items()]
    rows.sort(key=lambda r: r[1], reverse=True)
    return rows[:limit]

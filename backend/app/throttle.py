"""Slows password guessing: ten wrong tries on one account, then a one-minute wait."""
import time
from collections import defaultdict, deque

from .errors import AppError

_LIMIT, _WINDOW = 10, 60
_failures: dict[str, deque] = defaultdict(deque)


def _recent(key: str) -> deque:
    tries, cutoff = _failures[key], time.monotonic() - _WINDOW
    while tries and tries[0] < cutoff:
        tries.popleft()
    return tries


def check(key: str) -> None:
    if len(_recent(key)) >= _LIMIT:
        raise AppError(429, "TOO_MANY_TRIES", "Too many wrong passwords. Wait a minute, then try again.")
    if not _failures[key]:
        del _failures[key]


def failed(key: str) -> None:
    if len(_failures) > 10_000:
        _failures.clear()
    _failures[key].append(time.monotonic())

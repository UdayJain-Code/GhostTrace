"""One source of time, so demo data can be given realistic past timestamps."""
from contextvars import ContextVar
from datetime import datetime, timezone

_fixed: ContextVar[datetime | None] = ContextVar("fixed_time", default=None)


def now() -> datetime:
    return _fixed.get() or datetime.now(timezone.utc)


def set_time(value: datetime | None) -> None:
    _fixed.set(value)

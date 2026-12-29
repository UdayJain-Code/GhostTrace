"""Runs PDF work in a separate process, so a hostile file can't hang or crash the app."""
import logging
import multiprocessing
import sys
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures import TimeoutError as Timeout
from concurrent.futures.process import BrokenProcessPool

from .. import config
from ..errors import AppError

log = logging.getLogger("ghosttrace")
_lock = threading.Lock()
_pool: ProcessPoolExecutor | None = None


def _limit() -> None:
    if sys.platform == "linux":
        import resource

        limit = config.PDF_MEMORY_MB * 2**20
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def _get_pool() -> ProcessPoolExecutor:
    global _pool
    with _lock:
        if _pool is None:
            _pool = ProcessPoolExecutor(config.PDF_WORKERS, multiprocessing.get_context("spawn"), _limit)
        return _pool


def _discard(pool: ProcessPoolExecutor) -> None:
    global _pool
    with _lock:
        if _pool is pool:
            _pool = None
    for process in list((pool._processes or {}).values()):
        process.kill()
    pool.shutdown(wait=False, cancel_futures=True)


def call(function, *args, timeout: float | None = None):
    if not config.PDF_ISOLATION:
        return function(*args)
    pool = _get_pool()
    try:
        return pool.submit(function, *args).result(timeout or config.PDF_TIMEOUT)
    except (Timeout, BrokenProcessPool, MemoryError) as exc:
        log.warning("PDF worker stopped: %s", type(exc).__name__)
        _discard(pool)
        raise AppError(422, "PDF_TOO_COMPLEX", "This PDF couldn't be processed within the safety limits. Export a simpler copy and try again.") from exc

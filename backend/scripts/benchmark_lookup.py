"""Times the marker lookup as the registry grows.

    python -m scripts.benchmark_lookup

Fills temporary rows in the database named by DATABASE_URL, then rolls them back.
"""
import os
import platform
import statistics
import time
import uuid

from sqlalchemy import insert, select, text

from app import clock
from app.db import SessionLocal, engine
from app.models import Excerpt, Marker, User
from app.services import markers, matching
from app.services.validation import prepare_sample

SIZES = (100, 1_000, 10_000, 100_000)
RUNS = 500


def main():
    print(f"{engine.dialect.name}, Python {platform.python_version()}, {os.cpu_count()} CPU cores, {RUNS} lookups per size")
    with SessionLocal() as db:
        document, token, _ = prepare_sample(db, db.scalar(select(User).where(User.role == "OWNER")))
        message, total = f"The Jaipur pilot starts on 14 May. {token}", 1
        for size in SIZES:
            ids = [uuid.uuid4() for _ in range(size - total)]
            total = size
            now = clock.now()
            for i in range(0, len(ids), 5000):
                part = ids[i:i + 5000]
                db.execute(insert(Excerpt), [{"id": x, "document_id": document.id, "page_number": 1, "start_word": 0, "end_word": 0,
                                              "text": "x", "redacted_text": "x", "rects": [], "created_at": now} for x in part])
                db.execute(insert(Marker), [{"id": uuid.uuid4(), "excerpt_id": x, "token_digest": markers.digest(markers.new_token()),
                                             "active": True, "created_at": now} for x in part])
            db.execute(text("ANALYZE"))
            times = []
            for _ in range(RUNS):
                db.expire_all()
                start = time.perf_counter()
                found, _ = matching.find(db, message)
                times.append((time.perf_counter() - start) * 1000)
                assert len(found) == 1
            times.sort()
            print(f"  {size:>7,} markers   median {statistics.median(times):.2f} ms   p95 {times[int(RUNS * 0.95) - 1]:.2f} ms")
        db.rollback()


if __name__ == "__main__":
    main()

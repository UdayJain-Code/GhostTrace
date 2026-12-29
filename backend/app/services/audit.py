"""Append-only audit history. Each entry's hash covers the entry before it."""
import hashlib
import json
import uuid

from sqlalchemy import select, text

from .. import clock
from ..db import Session
from ..models import AuditEvent, User

GENESIS = "0" * 64
_LOCK_KEY = 7_142_026


def entry_hash(prev_hash: str, entry: AuditEvent) -> str:
    def ref(value):
        return str(value) if value else None

    canonical = json.dumps(
        {
            "seq": entry.seq,
            "type": entry.event_type,
            "actor": ref(entry.actor_id),
            "entity": ref(entry.entity_id),
            "document": ref(entry.document_id),
            "destination": ref(entry.destination_id),
            "at": entry.created_at.isoformat(timespec="microseconds"),
            "payload": entry.payload_redacted,
        },
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hashlib.sha256(f"{prev_hash}\n{canonical}".encode()).hexdigest()


def lock(db: Session) -> None:
    """Held until commit, so sequence and incident numbers have no gaps or duplicates."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})


def record(db: Session, event_type: str, actor: User | None, *, entity_id: uuid.UUID | None = None,
           document_id: uuid.UUID | None = None, destination_id: uuid.UUID | None = None, **payload) -> AuditEvent:
    lock(db)
    head = db.scalar(select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(1))
    entry = AuditEvent(
        id=uuid.uuid4(), seq=head.seq + 1 if head else 1, actor_id=actor.id if actor else None,
        event_type=event_type, entity_id=entity_id, document_id=document_id, destination_id=destination_id,
        payload_redacted=payload, created_at=clock.now(), prev_hash=head.event_hash if head else GENESIS,
    )
    entry.event_hash = entry_hash(entry.prev_hash, entry)
    db.add(entry)
    db.flush()
    return entry


def verify(db: Session) -> dict:
    """Recompute the whole chain and report the first entry that doesn't fit."""
    prev, count = GENESIS, 0
    for entry in db.scalars(select(AuditEvent).order_by(AuditEvent.seq)).yield_per(500):
        count += 1
        if entry.seq != count or entry.prev_hash != prev or entry.event_hash != entry_hash(prev, entry):
            return {"intact": False, "checked": count, "broken_seq": count, "head": None}
        prev = entry.event_hash
    return {"intact": True, "checked": count, "broken_seq": None, "head": prev if count else None}

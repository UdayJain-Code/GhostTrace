"""Checks what arrives in a test destination: match, decide, record."""
import hashlib
import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select

from .. import clock, config, views
from ..db import Session
from ..errors import AppError
from ..models import Destination, Detection, Incident, IngestionEvent, User
from . import audit, extract, matching, notify, policy

_AUDIT_TYPE = {"ALERT": "SHARE_ALERTED", "LOG_ONLY": "SHARE_ALLOWED", "REVIEW": "REVOKED_MARKER_SEEN"}


@dataclass
class Outcome:
    event: IngestionEvent
    duplicate: bool = False
    unknown_tokens: int = 0
    notes: list[str] = field(default_factory=list)


def ingest(db: Session, user: User, destination: Destination, external_event_id: str, text: str,
           attachment: tuple[str, bytes] | None = None, actor_ref: str | None = None, via: str | None = None) -> Outcome:
    """`via` names the connection that reported the message; without it, `user` sent a test."""
    if attachment and len(attachment[1]) > config.MAX_UPLOAD_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", f"Files can be up to {config.MAX_UPLOAD_BYTES // 2**20} MB.")
    extra, files, notes = extract.read(attachment)

    audit.lock(db)
    existing = db.scalar(select(IngestionEvent).where(IngestionEvent.destination_id == destination.id,
                                                      IngestionEvent.external_event_id == external_event_id))
    if existing:
        return Outcome(existing, duplicate=True)

    content = hashlib.sha256(text.encode())
    if attachment:
        content.update(b"\0" + attachment[1])
    event = IngestionEvent(id=uuid.uuid4(), destination_id=destination.id, destination=destination,
                           external_event_id=external_event_id, received_at=clock.now(), actor_ref=actor_ref,
                           content_digest=content.hexdigest(), submitted_by=user.id)
    db.add(event)

    matches, unknown = matching.find(db, f"{text}\n{extra}", files)
    alerted: set[uuid.UUID] = set()
    for position, match in enumerate(matches):
        if match.match_type == "REVOKED_MARKER":
            decision, reason, snapshot = "REVIEW", "This marker was revoked. Check whether an old copy is still in use.", {
                "destination": destination.name, "rule": "not checked", "rule_updated_at": None}
        else:
            decision, reason, snapshot = policy.decide(db, match.document, destination)
        if match.excerpt:
            evidence = match.excerpt.redacted_text
        else:
            which = "registered original" if match.version_kind == "ORIGINAL" else "marked distribution copy"
            evidence = f"Whole file, identical byte for byte to the {which}."
        detection = Detection(
            id=uuid.uuid4(), position=position, document=match.document, excerpt=match.excerpt,
            match_type=match.match_type, decision=decision, reason=reason, redacted_evidence=evidence,
            matched_filename=match.filename, carrier=match.carrier,
            policy_snapshot=snapshot)
        event.detections.append(detection)
        db.flush()
        incident = None
        if decision == "ALERT" and match.document.id not in alerted:
            alerted.add(match.document.id)
            number = (db.scalar(select(func.max(Incident.number))) or 0) + 1
            incident = Incident(id=uuid.uuid4(), number=number, detection=detection, status="OPEN",
                                created_at=clock.now())
            db.add(incident)
            db.flush()
        audit.record(db, _AUDIT_TYPE[decision], None if via else user, entity_id=incident.id if incident else detection.id,
                     document_id=match.document.id, destination_id=destination.id, title=match.document.title,
                     destination=destination.name, match=match.match_type, excerpt=evidence, reason=reason,
                     **({"incident": incident.number} if incident else {}), **({"via": via} if via else {}))
    db.flush()
    return Outcome(event, unknown_tokens=unknown, notes=notes)


def announce(db: Session, event: IngestionEvent, tasks) -> None:
    """Queue the chat notice for new alerts, after the data is saved."""
    if not config.ALERT_WEBHOOK_URL:
        return
    text = notify.alert_text(views.full_event(db, event))
    if text:
        tasks.add_task(notify.send, text)

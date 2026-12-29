"""What the API returns. Raw excerpt text appears only in the owner's document view."""
from sqlalchemy import func, select

from .db import Session
from .models import (AuditEvent, Connection, Destination, Detection, Document, Incident, IngestionEvent, SharingPolicy, User)
from .services import markers, registry


def user(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role}


def destination(d: Destination) -> dict:
    return {"id": d.id, "name": d.name, "kind": d.kind}


def sees(u: User, document: Document) -> bool:
    return u.role == "ANALYST" or document.owner_id == u.id


def _version(v) -> dict | None:
    return {"sha256": v.sha256, "size": v.size, "created_at": v.created_at} if v else None


def document_card(d: Document) -> dict:
    return {
        "id": d.id, "title": d.title, "original_filename": d.original_filename, "owner": d.owner.name,
        "page_count": d.page_count, "has_text": d.has_text, "created_at": d.created_at, "page_map": d.page_maps[0],
        "markers": sum(e.marker.active for e in d.excerpts),
        "marked_rects": [r for e in d.excerpts if e.page_number == 1 and e.marker.active for r in e.rects],
    }


def document_detail(db: Session, d: Document, u: User) -> dict:
    own = d.owner_id == u.id
    tokens = registry.known_tokens(db, d) if own else {}
    rules = {r.destination_id: r for r in db.scalars(select(SharingPolicy).where(SharingPolicy.document_id == d.id))}
    return {
        **document_card(d),
        "is_owner": own,
        "page_maps": d.page_maps,
        "original": _version(registry.latest(d, "ORIGINAL")),
        "marked": _version(registry.latest(d, "MARKED")),
        "excerpts": [{
            "id": e.id, "page": e.page_number, "start": e.start_word, "end": e.end_word, "rects": e.rects,
            "redacted": e.redacted_text, "active": e.marker.active, "created_at": e.created_at,
            "text": e.text if own else None,
            "token": (token := tokens.get(e.marker.token_digest) if e.marker.active else None),
            "marked_line": markers.marked_line(e.text.split(), token) if token else None,
        } for e in d.excerpts],
        "policies": [{**destination(x), "allowed": rules[x.id].allowed if x.id in rules else None}
                     for x in db.scalars(select(Destination).where(Destination.active).order_by(Destination.created_at))],
    }


def _source(d: Document) -> dict:
    return {"id": d.id, "title": d.title, "deleted": d.deleted_at is not None}


def detection(x: Detection) -> dict:
    page = x.excerpt.page_number if x.excerpt else 1
    return {
        "id": x.id, "document": _source(x.document), "match_type": x.match_type, "carrier": x.carrier,
        "decision": x.decision, "reason": x.reason, "evidence": x.redacted_evidence,
        "matched_filename": x.matched_filename, "policy": x.policy_snapshot, "page": page,
        "page_count": x.document.page_count, "page_map": x.document.page_maps[page - 1],
        "rects": x.excerpt.rects if x.excerpt else None,
    }


def event(db: Session, e: IngestionEvent, u: User) -> dict:
    return _event(db, e, [d for d in e.detections if sees(u, d.document)])


def full_event(db: Session, e: IngestionEvent) -> dict:
    return _event(db, e, e.detections)


def _event(db: Session, e: IngestionEvent, visible: list[Detection]) -> dict:
    numbers = {i.detection_id: i for i in db.scalars(
        select(Incident).where(Incident.detection_id.in_([d.id for d in visible])))} if visible else {}
    return {
        "id": e.id, "destination": destination(e.destination), "received_at": e.received_at, "actor_ref": e.actor_ref,
        "detections": [{**detection(d), "incident": {"id": numbers[d.id].id, "number": numbers[d.id].number}
                        if d.id in numbers else None} for d in visible],
        "hidden_matches": len(e.detections) - len(visible),
    }


def incident_row(i: Incident) -> dict:
    d = i.detection
    return {
        "id": i.id, "number": i.number, "status": i.status, "created_at": i.created_at, "resolved_at": i.resolved_at,
        "document": _source(d.document), "destination": destination(d.event.destination),
        "match_type": d.match_type, "reason": d.reason, "evidence": d.redacted_evidence,
        "assignee": i.assignee.name if i.assignee else None, "restriction_requested_at": i.restriction_requested_at,
    }


def incident_detail(db: Session, i: Incident) -> dict:
    d = i.detection
    return {
        **incident_row(i), "resolution_note": i.resolution_note, "actor_ref": d.event.actor_ref,
        "detections": [detection(x) for x in d.event.detections if x.document_id == d.document_id],
        "history": [audit_row(a) for a in db.scalars(
            select(AuditEvent).where(AuditEvent.entity_id == i.id).order_by(AuditEvent.seq))],
    }


def audit_row(a: AuditEvent) -> dict:
    return {"id": a.id, "seq": a.seq, "type": a.event_type, "actor": a.actor.name if a.actor else "System",
            "created_at": a.created_at, "payload": a.payload_redacted, "document_id": a.document_id,
            "destination_id": a.destination_id, "event_hash": a.event_hash, "prev_hash": a.prev_hash}


def connection(c: Connection) -> dict:
    return {"id": c.id, "name": c.name, "destination": destination(c.destination), "created_at": c.created_at,
            "last_seen_at": c.last_seen_at}


def count(db: Session, query) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery()))

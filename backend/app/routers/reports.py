import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select

from .. import views
from ..db import Session, get_db
from ..models import AuditEvent, Destination, Detection, Document, Incident, IngestionEvent, User
from ..security import current_owner, current_user
from ..services import audit, validation
from .incidents import visible

router = APIRouter(prefix="/api", tags=["Overview, audit and validation"])


def _audit_query(user: User):
    if user.role == "ANALYST":
        return select(AuditEvent)
    mine = select(Document.id).where(Document.owner_id == user.id)
    return select(AuditEvent).where(or_(AuditEvent.document_id.in_(mine), AuditEvent.actor_id == user.id))


@router.get("/overview")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    documents = select(Document).where(Document.deleted_at.is_(None)).order_by(Document.created_at.desc())
    flows = (select(Detection.document_id, IngestionEvent.destination_id, Detection.decision,
                    func.count(func.distinct(Detection.event_id)), func.max(IngestionEvent.received_at))
             .join(IngestionEvent).join(Document, Detection.document_id == Document.id)
             .group_by(Detection.document_id, IngestionEvent.destination_id, Detection.decision))
    if user.role == "OWNER":
        documents = documents.where(Document.owner_id == user.id)
        flows = flows.where(Document.owner_id == user.id)
    unresolved = visible(user).where(Incident.status != "RESOLVED").order_by(Incident.number.desc())
    return {
        "documents": [views.document_card(d) for d in db.scalars(documents)],
        "destinations": [views.destination(d) for d in db.scalars(
            select(Destination).where(Destination.active).order_by(Destination.created_at))],
        "flows": [{"document_id": a, "destination_id": b, "decision": c, "count": n} for a, b, c, n, _ in db.execute(flows)],
        "open_incidents": views.count(db, visible(user).where(Incident.status == "OPEN")),
        "reviewing_incidents": views.count(db, visible(user).where(Incident.status == "REVIEWING")),
        "incidents": [views.incident_row(i) for i in db.scalars(unresolved.limit(5))],
        "activity": [views.audit_row(a) for a in db.scalars(_audit_query(user).order_by(AuditEvent.seq.desc()).limit(7))],
    }


@router.get("/pulse")
def pulse(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Small enough to poll: drives the live badge and new-incident notices."""
    latest = db.scalar(visible(user).order_by(Incident.number.desc()).limit(1))
    return {"open": views.count(db, visible(user).where(Incident.status == "OPEN")),
            "latest": views.incident_row(latest) if latest else None}


@router.get("/audit")
def audit_history(document_id: uuid.UUID | None = None, destination_id: uuid.UUID | None = None,
                  before: int | None = None, limit: int = 40, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    query = _audit_query(user)
    if document_id:
        query = query.where(AuditEvent.document_id == document_id)
    if destination_id:
        query = query.where(AuditEvent.destination_id == destination_id)
    if before:
        query = query.where(AuditEvent.seq < before)
    limit = min(max(limit, 1), 100)
    rows = db.scalars(query.order_by(AuditEvent.seq.desc()).limit(limit + 1)).all()
    return {"events": [views.audit_row(a) for a in rows[:limit]], "more": len(rows) > limit}


@router.post("/audit/verify")
def verify_audit(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return audit.verify(db)


@router.post("/validation/run")
def run_validation(owner: User = Depends(current_owner), db: Session = Depends(get_db)):
    return validation.run(db, owner)

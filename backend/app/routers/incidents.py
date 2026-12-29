import uuid

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import clock, views
from ..db import Session, get_db
from ..errors import AppError, not_found
from ..models import Detection, Document, Incident, User
from ..security import current_user
from ..services import audit, report

router = APIRouter(prefix="/api/incidents", tags=["Incidents"])
_NEXT = {"OPEN": {"REVIEWING", "RESOLVED"}, "REVIEWING": {"OPEN", "RESOLVED"}, "RESOLVED": {"REVIEWING"}}


class IncidentPatch(BaseModel):
    status: str | None = Field(None, pattern="^(OPEN|REVIEWING|RESOLVED)$")
    note: str | None = Field(None, max_length=500)
    request_restriction: bool = False


def visible(user: User):
    query = select(Incident).join(Detection).join(Document, Detection.document_id == Document.id)
    return query if user.role == "ANALYST" else query.where(Document.owner_id == user.id)


def _get(db: Session, user: User, incident_id: uuid.UUID) -> Incident:
    incident = db.scalar(visible(user).where(Incident.id == incident_id))
    if incident is None:
        raise not_found("This incident")
    return incident


@router.get("")
def list_incidents(status: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = visible(user).order_by(Incident.number.desc())
    if status:
        query = query.where(Incident.status == status)
    return [views.incident_row(i) for i in db.scalars(query)]


@router.get("/{incident_id}")
def get_incident(incident_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return views.incident_detail(db, _get(db, user, incident_id))


@router.get("/{incident_id}/report")
def incident_report(incident_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    incident = _get(db, user, incident_id)
    detail = views.incident_detail(db, incident)
    first = detail["history"][0] if detail["history"] else None
    now = clock.now().strftime("%Y-%m-%d %H:%M UTC")
    data = report.build(detail, user.name, now, (first["seq"], first["event_hash"]) if first else None)
    audit.record(db, "REPORT_DOWNLOADED", user, entity_id=incident.id, document_id=incident.detection.document_id,
                 destination_id=incident.detection.event.destination_id, incident=incident.number)
    db.commit()
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="GhostTrace_incident_{incident.number}.pdf"'})


@router.patch("/{incident_id}")
def update_incident(incident_id: uuid.UUID, body: IncidentPatch, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    incident = _get(db, user, incident_id)
    d = incident.detection
    about = dict(entity_id=incident.id, document_id=d.document_id, destination_id=d.event.destination_id,
                 title=d.document.title, destination=d.event.destination.name, incident=incident.number)
    if body.request_restriction and incident.restriction_requested_at is None:
        incident.restriction_requested_at = clock.now()
        audit.record(db, "RESTRICTION_REQUESTED", user, **about)
    if body.status and body.status != incident.status:
        if body.status not in _NEXT[incident.status]:
            raise AppError(409, "BAD_TRANSITION", f"A {incident.status.lower()} incident can't move to {body.status.lower()}.")
        note = (body.note or "").strip() or None
        incident.status = body.status
        incident.resolved_at = clock.now() if body.status == "RESOLVED" else None
        incident.resolution_note = note if body.status == "RESOLVED" else None
        if body.status == "REVIEWING":
            incident.assigned_to = user.id
        audit.record(db, "INCIDENT_UPDATED", user, **about, status=body.status, **({"note": note} if note else {}))
    db.commit()
    db.refresh(incident)
    return views.incident_detail(db, incident)

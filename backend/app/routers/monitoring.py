import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import config, views
from ..db import Session, get_db
from ..errors import AppError, not_found
from ..models import Destination, Detection, Document, IngestionEvent, User
from ..security import current_owner, current_user
from ..services import monitoring, registry, similar
from .documents import read_upload, safe_name

router = APIRouter(prefix="/api", tags=["Test destinations"])


class DestinationIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: str = Field(pattern="^(INBOX|FOLDER)$")


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=config.MAX_TEXT_CHARS)


@router.get("/destinations")
def list_destinations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [views.destination(d) for d in db.scalars(
        select(Destination).where(Destination.active).order_by(Destination.created_at))]


@router.post("/destinations", status_code=201)
def create_destination(body: DestinationIn, owner: User = Depends(current_owner), db: Session = Depends(get_db)):
    name = " ".join(body.name.split())
    if not name:
        raise AppError(422, "INVALID_INPUT", "Give the destination a name.")
    if db.scalar(select(Destination).where(Destination.name == name)):
        raise AppError(409, "NAME_TAKEN", f"There is already a destination called {name}.")
    destination = registry.create_destination(db, owner, name, body.kind)
    db.commit()
    return views.destination(destination)


@router.post("/monitoring/ingest", status_code=201)
def ingest(tasks: BackgroundTasks, destination_id: uuid.UUID = Form(), external_event_id: str = Form(min_length=1, max_length=120),
                 text: str = Form("", max_length=config.MAX_TEXT_CHARS), actor_ref: str | None = Form(None, max_length=120),
                 attachment: UploadFile | None = File(None), user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    destination = db.get(Destination, destination_id)
    if destination is None or not destination.active:
        raise not_found("This destination")
    upload = (safe_name(attachment.filename), read_upload(attachment)) if attachment and attachment.filename else None
    if not text.strip() and upload is None:
        raise AppError(422, "EMPTY_MESSAGE", "Write a message or attach a file first.")
    outcome = monitoring.ingest(db, user, destination, external_event_id, text, upload, actor_ref or None)
    db.commit()
    if not outcome.duplicate:
        monitoring.announce(db, outcome.event, tasks)
    return {**views.event(db, outcome.event, user), "duplicate": outcome.duplicate,
            "unknown_tokens": outcome.unknown_tokens, "notes": outcome.notes}


@router.get("/monitoring/events")
def recent_events(destination_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    events = db.scalars(select(IngestionEvent).where(IngestionEvent.destination_id == destination_id)
                        .order_by(IngestionEvent.received_at.desc()).limit(8))
    return [{k: v for k, v in views.event(db, e, user).items() if k != "detections"} | {
        "decisions": [{"title": d.document.title, "decision": d.decision} for d in e.detections
                      if views.sees(user, d.document)]} for e in events]


@router.post("/monitoring/similar")
def similar_sources(body: TextIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Unverified suggestions for text that had no exact match. Nothing is stored and no alert is raised."""
    return {"threshold": similar.THRESHOLD, "candidates": similar.possible_sources(db, user, body.text)}


@router.get("/detections")
def list_detections(limit: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = (select(Detection).join(IngestionEvent).join(Document, Detection.document_id == Document.id)
             .order_by(IngestionEvent.received_at.desc(), Detection.position).limit(min(max(limit, 1), 200)))
    if user.role == "OWNER":
        query = query.where(Document.owner_id == user.id)
    return [views.detection(d) | {"received_at": d.event.received_at, "destination": views.destination(d.event.destination)}
            for d in db.scalars(query)]

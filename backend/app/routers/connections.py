"""Real folders and mailboxes. Each reports to one destination with its own revocable key."""
import hashlib
import secrets
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import clock, config, views
from ..db import Session, get_db
from ..errors import AppError, not_found
from ..models import Connection, Destination, User
from ..security import current_owner, current_user
from ..services import audit, monitoring, notify
from .documents import read_upload, safe_name

router = APIRouter(prefix="/api", tags=["Real connections"])


class ConnectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    destination_id: uuid.UUID


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def by_key(authorization: str = Header(""), db: Session = Depends(get_db)) -> Connection:
    key = authorization.removeprefix("Bearer ").strip()
    found = db.scalar(select(Connection).where(Connection.key_digest == _digest(key), Connection.revoked_at.is_(None)))
    if not key or found is None:
        raise AppError(401, "BAD_KEY", "This connection key isn't valid. Create a new connection in GhostTrace.")
    found.last_seen_at = clock.now()
    return found


@router.get("/connections")
def list_connections(user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Connection).where(Connection.revoked_at.is_(None)).order_by(Connection.created_at)
    if user.role == "OWNER":
        query = query.where(Connection.created_by == user.id)
    return [views.connection(c) for c in db.scalars(query)]


@router.post("/connections", status_code=201)
def create_connection(body: ConnectionIn, owner: User = Depends(current_owner), db: Session = Depends(get_db)):
    destination = db.get(Destination, body.destination_id)
    if destination is None or not destination.active:
        raise not_found("This destination")
    key = "gtk_" + secrets.token_urlsafe(32)
    connection = Connection(id=uuid.uuid4(), destination_id=destination.id, created_by=owner.id,
                            name=" ".join(body.name.split()) or "Connection", key_digest=_digest(key), created_at=clock.now())
    db.add(connection)
    db.flush()
    audit.record(db, "CONNECTION_CREATED", owner, entity_id=connection.id, destination_id=destination.id,
                 destination=destination.name, name=connection.name)
    db.commit()
    db.refresh(connection)
    return {**views.connection(connection), "key": key}  # shown once; only its digest is kept


@router.delete("/connections/{connection_id}", status_code=204)
def remove_connection(connection_id: uuid.UUID, owner: User = Depends(current_owner), db: Session = Depends(get_db)):
    connection = db.get(Connection, connection_id)
    if connection is None or connection.created_by != owner.id or connection.revoked_at:
        raise not_found("This connection")
    connection.revoked_at = clock.now()
    audit.record(db, "CONNECTION_REMOVED", owner, entity_id=connection.id, destination_id=connection.destination_id,
                 destination=connection.destination.name, name=connection.name)
    db.commit()


@router.get("/connect/connector.py")
def connector_file():
    return FileResponse(config.CONNECTOR_FILE, media_type="text/x-python", filename="ghosttrace_connector.py")


@router.post("/connect/hello")
def hello(connection: Connection = Depends(by_key), db: Session = Depends(get_db)):
    db.commit()
    return {"connection": connection.name, "destination": connection.destination.name}


@router.post("/connect/ingest", status_code=201)
def ingest(tasks: BackgroundTasks, external_event_id: str = Form(min_length=1, max_length=120),
           text: str = Form("", max_length=config.MAX_TEXT_CHARS), actor_ref: str | None = Form(None, max_length=120),
           attachment: UploadFile | None = File(None), connection: Connection = Depends(by_key), db: Session = Depends(get_db)):
    upload = (safe_name(attachment.filename), read_upload(attachment)) if attachment and attachment.filename else None
    if not text.strip() and upload is None:
        raise AppError(422, "EMPTY_MESSAGE", "Send text or a file.")
    outcome = monitoring.ingest(db, connection.creator, connection.destination, external_event_id, text, upload,
                                actor_ref or None, via=connection.name)
    db.commit()
    if not outcome.duplicate:
        monitoring.announce(db, outcome.event, tasks)
    # The connector learns only the decision, never which document or line matched.
    return {"duplicate": outcome.duplicate, "decisions": [d.decision for d in outcome.event.detections]}

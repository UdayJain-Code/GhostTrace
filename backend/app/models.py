import uuid
from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import clock
from .db import Base, UTCDateTime


def _pk():
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _now():
    return mapped_column(UTCDateTime, default=clock.now)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))  # OWNER or ANALYST
    created_at: Mapped[datetime] = _now()


class StoredFile(Base):
    """Private file bytes. Reached only through authorized routes."""

    __tablename__ = "stored_files"
    key: Mapped[uuid.UUID] = _pk()
    data: Mapped[bytes] = mapped_column(LargeBinary)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[uuid.UUID] = _pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    original_filename: Mapped[str] = mapped_column(String(255))
    page_count: Mapped[int]
    has_text: Mapped[bool]
    pages_text: Mapped[list] = mapped_column(JSON)
    page_maps: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = _now()
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    owner: Mapped[User] = relationship()
    versions: Mapped[list["FileVersion"]] = relationship(order_by="FileVersion.created_at", back_populates="document")
    excerpts: Mapped[list["Excerpt"]] = relationship(order_by="Excerpt.created_at", back_populates="document")


class FileVersion(Base):
    __tablename__ = "file_versions"
    id: Mapped[uuid.UUID] = _pk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # ORIGINAL or MARKED
    sha256: Mapped[str] = mapped_column(String(64), index=True)  # not unique: two documents may share bytes
    size: Mapped[int]
    storage_key: Mapped[uuid.UUID] = mapped_column(ForeignKey("stored_files.key"))
    created_at: Mapped[datetime] = _now()

    document: Mapped[Document] = relationship(back_populates="versions")


class Excerpt(Base):
    __tablename__ = "excerpts"
    id: Mapped[uuid.UUID] = _pk()
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    page_number: Mapped[int]  # 1-based
    start_word: Mapped[int]
    end_word: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    redacted_text: Mapped[str] = mapped_column(Text)
    rects: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = _now()

    document: Mapped[Document] = relationship(back_populates="excerpts")
    marker: Mapped["Marker"] = relationship(back_populates="excerpt", uselist=False)


class Marker(Base):
    __tablename__ = "markers"
    id: Mapped[uuid.UUID] = _pk()
    excerpt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("excerpts.id"), unique=True)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = _now()
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    excerpt: Mapped[Excerpt] = relationship(back_populates="marker")


class Destination(Base):
    __tablename__ = "destinations"
    id: Mapped[uuid.UUID] = _pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(80), unique=True)
    kind: Mapped[str] = mapped_column(String(16))  # INBOX or FOLDER
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = _now()


class Connection(Base):
    """A real folder or mailbox that reports to one destination, using its own key."""

    __tablename__ = "connections"
    id: Mapped[uuid.UUID] = _pk()
    destination_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("destinations.id"))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(80))
    key_digest: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = _now()
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    destination: Mapped[Destination] = relationship()
    creator: Mapped[User] = relationship()


class SharingPolicy(Base):
    __tablename__ = "sharing_policies"
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    destination_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("destinations.id"), primary_key=True)
    allowed: Mapped[bool]
    updated_at: Mapped[datetime] = _now()


class IngestionEvent(Base):
    __tablename__ = "ingestion_events"
    __table_args__ = (UniqueConstraint("destination_id", "external_event_id"),)
    id: Mapped[uuid.UUID] = _pk()
    destination_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("destinations.id"), index=True)
    external_event_id: Mapped[str] = mapped_column(String(120))
    received_at: Mapped[datetime] = _now()
    actor_ref: Mapped[str | None] = mapped_column(String(120))
    content_digest: Mapped[str] = mapped_column(String(64))  # the message itself is not kept
    submitted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))

    destination: Mapped[Destination] = relationship()
    detections: Mapped[list["Detection"]] = relationship(back_populates="event", order_by="Detection.position")


class Detection(Base):
    __tablename__ = "detections"
    id: Mapped[uuid.UUID] = _pk()
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_events.id"), index=True)
    position: Mapped[int]
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    excerpt_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("excerpts.id"))
    match_type: Mapped[str] = mapped_column(String(16))  # MARKER, FILE_HASH or REVOKED_MARKER
    carrier: Mapped[str | None] = mapped_column(String(8))  # VISIBLE or HIDDEN, for markers
    decision: Mapped[str] = mapped_column(String(16))  # ALERT, LOG_ONLY or REVIEW
    reason: Mapped[str] = mapped_column(String(400))
    redacted_evidence: Mapped[str] = mapped_column(Text)
    matched_filename: Mapped[str | None] = mapped_column(String(255))  # the name the file was shared under
    policy_snapshot: Mapped[dict] = mapped_column(JSON)

    event: Mapped[IngestionEvent] = relationship(back_populates="detections")
    document: Mapped[Document] = relationship()
    excerpt: Mapped[Excerpt | None] = relationship()


class Incident(Base):
    """One per leaked document per event. Further matches from the same event are extra evidence."""

    __tablename__ = "incidents"
    id: Mapped[uuid.UUID] = _pk()
    number: Mapped[int] = mapped_column(unique=True)
    detection_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("detections.id"), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="OPEN")  # OPEN, REVIEWING or RESOLVED
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    restriction_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    resolution_note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = _now()
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    detection: Mapped[Detection] = relationship()
    assignee: Mapped[User | None] = relationship()


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_document", "document_id"), Index("ix_audit_destination", "destination_id"))
    id: Mapped[uuid.UUID] = _pk()
    seq: Mapped[int] = mapped_column(unique=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    event_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None]
    document_id: Mapped[uuid.UUID | None]
    destination_id: Mapped[uuid.UUID | None]
    payload_redacted: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    prev_hash: Mapped[str] = mapped_column(String(64))
    event_hash: Mapped[str] = mapped_column(String(64))

    actor: Mapped[User | None] = relationship()

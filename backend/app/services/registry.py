"""Registering documents, marking excerpts and setting sharing rules."""
import uuid

from .. import clock, config
from ..db import Session
from ..errors import AppError, not_found
from sqlalchemy import delete, func, select

from ..models import (Destination, Document, Excerpt, FileVersion, Marker, SharingPolicy, StoredFile, User)
from . import audit, markers, pdf, redaction, sandbox
from .matching import sha256


def _store(db: Session, document: Document, kind: str, data: bytes) -> FileVersion:
    stored = StoredFile(key=uuid.uuid4(), data=data)
    db.add(stored)
    db.flush()
    version = FileVersion(id=uuid.uuid4(), kind=kind, sha256=sha256(data), size=len(data),
                          storage_key=stored.key, created_at=clock.now())
    document.versions.append(version)
    db.flush()
    return version


def latest(document: Document, kind: str) -> FileVersion | None:
    return next((v for v in reversed(document.versions) if v.kind == kind), None)


def read(db: Session, version: FileVersion) -> bytes:
    return db.get(StoredFile, version.storage_key).data


def owned(db: Session, document_id: uuid.UUID, owner: User) -> Document:
    document = db.get(Document, document_id)
    if document is None or document.owner_id != owner.id or document.deleted_at:
        raise not_found("This document")  # the same answer either way, so ids can't be probed
    return document


def register(db: Session, owner: User, title: str, filename: str, data: bytes) -> Document:
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", f"Files can be up to {config.MAX_UPLOAD_BYTES // 2**20} MB.")
    held = db.scalar(select(func.count()).select_from(Document).where(Document.owner_id == owner.id, Document.deleted_at.is_(None)))
    if held >= config.MAX_DOCUMENTS:
        raise AppError(409, "TOO_MANY_DOCUMENTS", f"You can register up to {config.MAX_DOCUMENTS} documents. Delete one first.")
    maps, texts = sandbox.call(pdf.inspect, data, config.MAX_PAGES)
    document = Document(id=uuid.uuid4(), owner_id=owner.id, title=title, original_filename=filename,
                        page_count=len(maps), has_text=any(texts), pages_text=texts, page_maps=maps,
                        created_at=clock.now())
    db.add(document)
    db.flush()
    version = _store(db, document, "ORIGINAL", data)
    audit.record(db, "DOCUMENT_REGISTERED", owner, entity_id=document.id, document_id=document.id,
                 title=title, sha256=version.sha256)
    return document


def page_words(db: Session, document: Document, page_number: int) -> list[pdf.Word]:
    if not 1 <= page_number <= document.page_count:
        raise not_found("This page")
    return sandbox.call(pdf.words_on, read(db, latest(document, "ORIGINAL")), page_number - 1, config.MAX_PAGES)


def page_image(db: Session, document: Document, page_number: int) -> bytes:
    if not 1 <= page_number <= document.page_count:
        raise not_found("This page")
    return sandbox.call(pdf.render, read(db, latest(document, "ORIGINAL")), page_number - 1, config.MAX_PAGES)


def known_tokens(db: Session, document: Document) -> dict[str, str]:
    """digest -> token, read back from the current marked copy. The registry itself holds digests only."""
    version = latest(document, "MARKED")
    if version is None:
        return {}
    text = sandbox.call(pdf.extract_text, read(db, version), config.MAX_PAGES)
    return {markers.digest(t): t for t in markers.find_tokens(text)}


def mark_excerpt(db: Session, owner: User, document: Document, page_number: int, start: int, end: int,
                 text: str, hidden: list[int]) -> tuple[Excerpt, str]:
    words = page_words(db, document, page_number)
    if not 0 <= start <= end < len(words) or end - start >= 80:
        raise AppError(422, "BAD_SELECTION", "Select a passage of 1 to 80 words on one page.")
    chosen = words[start:end + 1]
    actual = " ".join(w.text for w in chosen)
    if " ".join(text.split()) != actual:
        raise AppError(422, "SELECTION_MISMATCH", "The selection doesn't match the registered page. Select it again.")
    active = [e for e in document.excerpts if e.marker.active]
    if any(e.page_number == page_number and e.start_word <= end and start <= e.end_word for e in active):
        raise AppError(409, "ALREADY_MARKED", "Part of this passage already carries a marker.")

    redacted = redaction.redact([w.text for w in chosen], hidden)
    tokens = known_tokens(db, document)
    token = markers.new_token()
    excerpt = Excerpt(id=uuid.uuid4(), page_number=page_number, start_word=start, end_word=end, text=actual,
                      redacted_text=redacted, rects=pdf.line_rects(chosen), created_at=clock.now())
    excerpt.marker = Marker(id=uuid.uuid4(), token_digest=markers.digest(token), active=True, created_at=clock.now())
    document.excerpts.append(excerpt)
    db.flush()

    placements = [pdf.Placement(e.page_number - 1, e.start_word, e.end_word, tokens[e.marker.token_digest]) for e in active]
    placements.append(pdf.Placement(page_number - 1, start, end, token))
    copy = sandbox.call(pdf.marked_copy, read(db, latest(document, "ORIGINAL")), placements, document.title, config.MAX_PAGES)
    version = _store(db, document, "MARKED", copy)
    audit.record(db, "EXCERPT_MARKED", owner, entity_id=excerpt.id, document_id=document.id,
                 title=document.title, excerpt=redacted, page=page_number, sha256=version.sha256)
    return excerpt, token


def revoke_marker(db: Session, owner: User, excerpt: Excerpt) -> None:
    if not excerpt.marker.active:
        return
    excerpt.marker.active = False
    excerpt.marker.revoked_at = clock.now()
    audit.record(db, "MARKER_REVOKED", owner, entity_id=excerpt.id, document_id=excerpt.document_id,
                 title=excerpt.document.title, excerpt=excerpt.redacted_text)


def delete_document(db: Session, owner: User, document: Document) -> None:
    """Erases files and text for good. Incidents and history stay, with redacted evidence only."""
    now = clock.now()
    keys = [v.storage_key for v in document.versions]
    for excerpt in document.excerpts:
        excerpt.text = ""
        if excerpt.marker.active:
            excerpt.marker.active, excerpt.marker.revoked_at = False, now
    document.pages_text, document.deleted_at = [], now
    db.execute(delete(FileVersion).where(FileVersion.document_id == document.id))
    db.execute(delete(StoredFile).where(StoredFile.key.in_(keys)))
    db.execute(delete(SharingPolicy).where(SharingPolicy.document_id == document.id))
    audit.record(db, "DOCUMENT_DELETED", owner, entity_id=document.id, document_id=document.id, title=document.title)


def set_policy(db: Session, owner: User, document: Document, destination: Destination, allowed: bool) -> None:
    rule = db.get(SharingPolicy, (document.id, destination.id))
    if rule and rule.allowed == allowed:
        return
    if rule is None:
        rule = SharingPolicy(document_id=document.id, destination_id=destination.id)
        db.add(rule)
    rule.allowed, rule.updated_at = allowed, clock.now()
    audit.record(db, "POLICY_CHANGED", owner, entity_id=document.id, document_id=document.id,
                 destination_id=destination.id, title=document.title, destination=destination.name, allowed=allowed)


def create_destination(db: Session, owner: User, name: str, kind: str) -> Destination:
    destination = Destination(id=uuid.uuid4(), owner_id=owner.id, name=name, kind=kind, created_at=clock.now())
    db.add(destination)
    db.flush()
    audit.record(db, "DESTINATION_CREATED", owner, entity_id=destination.id, destination_id=destination.id,
                 destination=name, kind=kind)
    return destination

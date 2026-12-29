import re
import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import config, views
from ..db import Session, get_db
from ..errors import AppError, not_found
from ..models import Destination, Document, Excerpt, User
from ..security import current_owner, current_user
from ..services import audit, markers, redaction, registry

router = APIRouter(prefix="/api/documents", tags=["Documents"])


class ExcerptIn(BaseModel):
    page: int
    start: int
    end: int
    text: str = Field(max_length=4000)
    hidden: list[int] = Field(max_length=80)


class PolicyIn(BaseModel):
    allowed: bool


def read_upload(file: UploadFile) -> bytes:
    data = file.file.read(config.MAX_UPLOAD_BYTES + 1)
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise AppError(413, "FILE_TOO_LARGE", f"Files can be up to {config.MAX_UPLOAD_BYTES // 2**20} MB.")
    return data


def safe_name(name: str | None, fallback: str = "file") -> str:
    base = re.split(r"[\\/]", name or "")[-1]
    return re.sub(r"[^\w. ()\-]", "_", base).strip(". ")[:200] or fallback


def pdf_response(data: bytes, filename: str) -> Response:
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}", "Cache-Control": "no-store"})


@router.post("", status_code=201)
def register_document(title: str = Form(min_length=1, max_length=160), file: UploadFile = File(),
                            owner: User = Depends(current_owner), db: Session = Depends(get_db)):
    data = read_upload(file)
    document = registry.register(db, owner, " ".join(title.split()) or "Untitled", safe_name(file.filename), data)
    db.commit()
    db.refresh(document)
    return views.document_detail(db, document, owner)


@router.get("")
def list_documents(user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Document).where(Document.deleted_at.is_(None)).order_by(Document.created_at.desc())
    if user.role == "OWNER":
        query = query.where(Document.owner_id == user.id)
    return [views.document_card(d) for d in db.scalars(query)]


@router.get("/sample")
def sample_brief(owner: User = Depends(current_owner)):
    """The synthetic Project Aurora brief, so anyone can try registration."""
    return pdf_response((config.SAMPLES_DIR / "Project_Aurora_brief.pdf").read_bytes(), "Project_Aurora_brief.pdf")


@router.get("/{document_id}")
def get_document(document_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if document is None or document.deleted_at or not views.sees(user, document):
        raise not_found("This document")
    return views.document_detail(db, document, user)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, owner: User = Depends(current_owner), db: Session = Depends(get_db)):
    registry.delete_document(db, owner, registry.owned(db, document_id, owner))
    db.commit()


@router.get("/{document_id}/pages/{number}")
def get_page(document_id: uuid.UUID, number: int, owner: User = Depends(current_owner), db: Session = Depends(get_db)):
    document = registry.owned(db, document_id, owner)
    words = registry.page_words(db, document, number)
    return {"words": [[w.text, round(w.x0, 1), round(w.y0, 1), round(w.x1, 1), round(w.y1, 1)] for w in words]}


@router.get("/{document_id}/pages/{number}/image")
def get_page_image(document_id: uuid.UUID, number: int, owner: User = Depends(current_owner),
                   db: Session = Depends(get_db)):
    document = registry.owned(db, document_id, owner)
    return Response(registry.page_image(db, document, number), media_type="image/png", headers={"Cache-Control": "private, max-age=600"})


@router.post("/{document_id}/redaction")
def suggest_redaction(document_id: uuid.UUID, words: list[str], owner: User = Depends(current_owner),
                      db: Session = Depends(get_db)):
    registry.owned(db, document_id, owner)
    return {"hidden": redaction.suggest(words[:80])}


@router.post("/{document_id}/excerpts", status_code=201)
def mark_excerpt(document_id: uuid.UUID, body: ExcerptIn, owner: User = Depends(current_owner),
                 db: Session = Depends(get_db)):
    document = registry.owned(db, document_id, owner)
    excerpt, token = registry.mark_excerpt(db, owner, document, body.page, body.start, body.end, body.text, body.hidden)
    db.commit()
    return {"id": excerpt.id, "token": token, "marked_line": markers.marked_line(excerpt.text.split(), token)}


@router.delete("/{document_id}/excerpts/{excerpt_id}/marker", status_code=204)
def revoke_marker(document_id: uuid.UUID, excerpt_id: uuid.UUID, owner: User = Depends(current_owner),
                  db: Session = Depends(get_db)):
    document = registry.owned(db, document_id, owner)
    excerpt = db.get(Excerpt, excerpt_id)
    if excerpt is None or excerpt.document_id != document.id:
        raise not_found("This marker")
    registry.revoke_marker(db, owner, excerpt)
    db.commit()


@router.get("/{document_id}/download")
def download(document_id: uuid.UUID, kind: str = "marked", owner: User = Depends(current_owner),
             db: Session = Depends(get_db)):
    document = registry.owned(db, document_id, owner)
    version = registry.latest(document, "ORIGINAL" if kind == "original" else "MARKED")
    if version is None:
        raise AppError(404, "NO_MARKED_COPY", "Mark a line first. That creates the distribution copy.")
    data = registry.read(db, version)
    audit.record(db, "FILE_DOWNLOADED", owner, entity_id=document.id, document_id=document.id, title=document.title,
                 kind=version.kind)
    db.commit()
    stem = document.original_filename.removesuffix(".pdf").removesuffix(".PDF")
    return pdf_response(data, document.original_filename if version.kind == "ORIGINAL" else f"{stem}_marked.pdf")


@router.put("/{document_id}/policies/{destination_id}")
def set_policy(document_id: uuid.UUID, destination_id: uuid.UUID, body: PolicyIn,
               owner: User = Depends(current_owner), db: Session = Depends(get_db)):
    document = registry.owned(db, document_id, owner)
    destination = db.get(Destination, destination_id)
    if destination is None:
        raise not_found("This destination")
    registry.set_policy(db, owner, document, destination, body.allowed)
    db.commit()
    return {"allowed": body.allowed}

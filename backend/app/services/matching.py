"""Exact matching only: an indexed lookup by marker digest and by file hash."""
import hashlib
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from ..db import Session
from ..models import Document, Excerpt, FileVersion, Marker
from . import markers


@dataclass(frozen=True)
class Match:
    match_type: str  # MARKER, FILE_HASH or REVOKED_MARKER
    document: Document
    excerpt: Excerpt | None = None
    version_kind: str | None = None
    filename: str | None = None
    carrier: str | None = None  # VISIBLE or HIDDEN


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find(db: Session, text: str, files: list[tuple[str, bytes]] = []) -> tuple[list[Match], int]:
    """Matches, plus how many codes looked valid but aren't registered."""
    found: list[Match] = []
    names = {sha256(data): name for name, data in reversed(files)}
    if names:
        rows = db.scalars(
            select(FileVersion).where(FileVersion.sha256.in_(names))
            .options(joinedload(FileVersion.document)).order_by(FileVersion.created_at)
        )
        seen = set()
        for version in rows:
            if version.document_id not in seen:
                seen.add(version.document_id)
                found.append(Match("FILE_HASH", version.document, version_kind=version.kind, filename=names[version.sha256]))

    carriers = markers.find(text)
    tokens = list(carriers)
    known = 0
    if tokens:
        order = {markers.digest(t): i for i, t in enumerate(tokens)}
        rows = db.scalars(
            select(Marker).where(Marker.token_digest.in_(order))
            .options(joinedload(Marker.excerpt).joinedload(Excerpt.document))
        ).all()
        known = len(rows)
        for marker in sorted(rows, key=lambda m: order[m.token_digest]):
            kind = "MARKER" if marker.active else "REVOKED_MARKER"
            found.append(Match(kind, marker.excerpt.document, marker.excerpt,
                               carrier=carriers[tokens[order[marker.token_digest]]]))
    return found, len(tokens) - known

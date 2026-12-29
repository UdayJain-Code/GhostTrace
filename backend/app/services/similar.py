"""Suggests possible sources for a line that lost its marker.

Plain text similarity (weighted character sequences), not a match: it never
creates an alert, and results are shown as unverified. The threshold comes from
scripts/evaluate_similarity.py.
"""
import math
import re
from collections import Counter

from sqlalchemy import select

from ..db import Session
from ..models import Document, User
from . import redaction

THRESHOLD = 0.55
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n\n")


def sentences(text: str) -> list[str]:
    parts = (re.sub(r"\s+", " ", s).strip() for s in _SENTENCE.split(text))
    return [s for s in parts if len(s.split()) >= 3]


def _grams(text: str) -> Counter:
    clean = " " + " ".join(re.findall(r"\w+", text.lower())) + " "
    return Counter(clean[i:i + 4] for i in range(len(clean) - 3))


class Index:
    def __init__(self, passages: list[str]):
        self.grams = [_grams(p) for p in passages]
        seen = Counter(g for grams in self.grams for g in grams)
        self.idf = {g: math.log((1 + len(passages)) / (1 + n)) + 1 for g, n in seen.items()}
        self.default = math.log(1 + len(passages)) + 1
        self.vectors = [self._weigh(g) for g in self.grams]

    def _weigh(self, grams: Counter) -> dict[str, float]:
        v = {g: (1 + math.log(n)) * self.idf.get(g, self.default) for g, n in grams.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        return {g: x / norm for g, x in v.items()}

    def scores(self, query: str) -> list[float]:
        q = self._weigh(_grams(query))
        return [sum(w * v.get(g, 0) for g, w in q.items()) for v in self.vectors]


def possible_sources(db: Session, user: User, text: str, limit: int = 3) -> list[dict]:
    query = select(Document).where(Document.deleted_at.is_(None)).order_by(Document.created_at)
    if user.role == "OWNER":
        query = query.where(Document.owner_id == user.id)
    entries = [(doc, page + 1, s) for doc in db.scalars(query)
               for page, body in enumerate(doc.pages_text) for s in sentences(body)]
    if not entries:
        return []
    index = Index([e[2] for e in entries])
    best: dict = {}
    for part in sentences(text) or [text]:
        for (doc, page, sentence), score in zip(entries, index.scores(part)):
            if score >= THRESHOLD and score > best.get(doc.id, {"score": 0})["score"]:
                words = sentence.split()
                best[doc.id] = {"document": {"id": doc.id, "title": doc.title}, "page": page,
                                "score": round(score, 2),
                                "evidence": redaction.redact(words, redaction.suggest(words))}
    return sorted(best.values(), key=lambda b: -b["score"])[:limit]

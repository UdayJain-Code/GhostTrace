"""Runs the pitch's five validation cases, and edge cases, through the real pipeline.

Everything happens in one transaction that is rolled back, so a run never
leaves test incidents or audit entries behind.
"""
import statistics
import time
import uuid

import pymupdf
from sqlalchemy import func, select

from .. import config
from ..db import Session
from ..models import Destination, Document, FileVersion, Incident, IngestionEvent, Marker, User
from . import markers, matching, monitoring, registry

SAMPLE = config.SAMPLES_DIR / "Project_Aurora_brief.pdf"
LINE = "The Jaipur pilot starts on 14 May."
_MATCH = {"MARKER": "Marker", "FILE_HASH": "File hash", "REVOKED_MARKER": "Revoked marker"}
_ACTION = {"ALERT": "Alert", "LOG_ONLY": "Log only", "REVIEW": "Review"}


def prepare_sample(db: Session, owner: User) -> tuple[Document, str, bytes]:
    data = SAMPLE.read_bytes()
    document = registry.register(db, owner, "Project Aurora brief", SAMPLE.name, data)
    words = [w.text for w in registry.page_words(db, document, 1)]
    target = LINE.split()
    start = next(i for i in range(len(words)) if words[i:i + len(target)] == target)
    _, token = registry.mark_excerpt(db, owner, document, 1, start, start + len(target) - 1, LINE, [5, 6])
    return document, token, data


def _summary(outcome: monitoring.Outcome, document: Document) -> tuple[str, str]:
    """Only the sample's own detections count: other registered documents may share its bytes."""
    mine = [d for d in outcome.event.detections if d.document_id == document.id]
    if not mine:
        return "None", "No alert"
    return (" and ".join(dict.fromkeys(_MATCH[d.match_type] for d in mine)),
            " and ".join(dict.fromkeys(_ACTION[d.decision] for d in mine)))


def run(db: Session, owner: User, repeats: int = 200) -> dict:
    try:
        return _run(db, owner, repeats)
    finally:
        db.rollback()


def _run(db: Session, owner: User, repeats: int) -> dict:
    document, token, original = prepare_sample(db, owner)
    tag = uuid.uuid4().hex[:8]
    inbox = registry.create_destination(db, owner, f"Shared inbox {tag}", "INBOX")
    folder = registry.create_destination(db, owner, f"Team folder {tag}", "FOLDER")
    unset = registry.create_destination(db, owner, f"New folder {tag}", "FOLDER")
    registry.set_policy(db, owner, document, folder, True)
    registry.set_policy(db, owner, document, inbox, False)
    marked = markers.marked_line(LINE.split(), token)

    def send(destination: Destination, text: str, attachment=None, event_id: str | None = None):
        return monitoring.ingest(db, owner, destination, event_id or uuid.uuid4().hex, text, attachment)

    def case(name, where, expected_match, expected_action, destination, text, attachment=None):
        started = time.perf_counter()
        outcome = send(destination, text, attachment)
        elapsed = (time.perf_counter() - started) * 1000
        match, action = _summary(outcome, document)
        return {"input": name, "destination": where, "expected_match": expected_match,
                "expected_action": expected_action, "actual_match": match, "actual_action": action,
                "passed": (match, action) == (expected_match, expected_action), "ms": round(elapsed, 2)}

    renamed = ("lunch_menu.pdf", original)
    cases = [
        case("Unrelated message", "Shared inbox", "None", "No alert", inbox, "Lunch is at one today. Bring your ID card."),
        case("Renamed original file", "Shared inbox", "File hash", "Alert", inbox, "See attached.", renamed),
        case("Marked Jaipur line", "Shared inbox", "Marker", "Alert", inbox, marked),
        case("Same marked line", "Team folder", "Marker", "Log only", folder, marked),
        case("Jaipur line without its marker", "Shared inbox", "None", "No alert", inbox, LINE),
    ]

    edge = []

    def check(name: str, expected: str, actual: str):
        edge.append({"input": name, "expected": expected, "actual": actual, "passed": expected == actual})

    def incidents() -> int:
        return db.scalar(select(func.count()).select_from(Incident))

    def result(outcome):
        match, action = _summary(outcome, document)
        return f"{match}, {action.lower()}"

    check("Visible code deleted, line pasted", "Marker, alert", result(send(inbox, marked.removesuffix(token).strip())))
    check("Last few words only, no visible code", "Marker, alert", result(send(inbox, " ".join(marked.split()[2:-1]))))
    check("Code that was never issued", "None, no alert", result(send(inbox, "Hello GT-" + "0" * 32)))
    check("Upper-case code with a long dash", "Marker, alert", result(send(inbox, token.upper().replace("-", "\u2014"))))
    with pymupdf.open(stream=original, filetype="pdf") as edited:
        edited.set_metadata({"title": "changed"})
        changed = edited.tobytes()
    check("Original with one edit", "None, no alert", result(send(inbox, "", ("brief.pdf", changed))))
    check("Destination with no rule", "Marker, alert", result(send(unset, marked)))
    once = send(inbox, marked, event_id="repeat")
    before = incidents()
    twice = send(inbox, marked, event_id="repeat")
    check("Same event delivered twice", "1 incident",
          "1 incident" if twice.duplicate and incidents() == before else "2 incidents")
    registry.set_policy(db, owner, document, inbox, True)
    check("Rule changed after an alert", "Alert kept", "Alert kept" if once.event.detections[0].decision == "ALERT"
          and once.event.detections[0].policy_snapshot["rule"] == "not allowed" else "Alert changed")
    registry.revoke_marker(db, owner, document.excerpts[0])
    check("Revoked marker", "Revoked marker, review", result(send(inbox, marked)))

    timings = []
    for _ in range(repeats):
        db.expire_all()
        started = time.perf_counter()
        matching.find(db, marked)
        timings.append((time.perf_counter() - started) * 1000)
    timings.sort()

    return {
        "cases": cases, "edge_cases": edge,
        "lookup": {"runs": repeats, "median_ms": round(statistics.median(timings), 3),
                   "p95_ms": round(timings[int(repeats * 0.95) - 1], 3),
                   "markers": db.scalar(select(func.count()).select_from(Marker)),
                   "files": db.scalar(select(func.count()).select_from(FileVersion)),
                   "database": "PostgreSQL" if db.get_bind().dialect.name == "postgresql" else "SQLite"},
    }

"""Creates demo accounts, two test destinations and synthetic history.

    python -m app.seed            fill an empty database (does nothing if it already has users)
    python -m app.seed --reset    erase everything first

Project Aurora is left out on purpose: registering it live is the demo.
"""
import sys
from datetime import timedelta

from sqlalchemy import select

from . import clock, config
from .db import Base, Session, SessionLocal
from .models import Incident, User
from .security import hash_password
from .services import audit, markers, monitoring, registry

DEMO_PASSWORD = "ghosttrace-demo"
_LINES = {
    "Lab_4_corrosion_results.pdf": ("Lab 4 corrosion results", "Batch 7 failed the 90-day corrosion test on day 61.", [1, 4, 8, 9]),
    "Northstar_pricing_note.pdf": ("Northstar pricing note", "The enterprise plan moves to Rs 4,20,000 a year from 1 April.", [5, 6, 10, 11]),
}


def _mark(db: Session, owner: User, filename: str):
    title, line, hidden = _LINES[filename]
    data = (config.SAMPLES_DIR / filename).read_bytes()
    document = registry.register(db, owner, title, filename, data)
    words, target = [w.text for w in registry.page_words(db, document, 1)], line.split()
    start = next(i for i in range(len(words)) if words[i:i + len(target)] == target)
    _, token = registry.mark_excerpt(db, owner, document, 1, start, start + len(target) - 1, line, hidden)
    return document, markers.marked_line(target, token), data


def seed(db: Session) -> None:
    began = clock.now() - timedelta(days=2)
    clock.set_time(began)
    owner = User(name="Meera Rao", email="owner@ghosttrace.demo", role="OWNER", password_hash=hash_password(DEMO_PASSWORD), created_at=began)
    analyst = User(name="Kabir Sethi", email="analyst@ghosttrace.demo", role="ANALYST", password_hash=hash_password(DEMO_PASSWORD), created_at=began)
    db.add_all([owner, analyst])
    db.flush()

    def at(hours: float):
        clock.set_time(began + timedelta(hours=hours))

    inbox = registry.create_destination(db, owner, "Shared Inbox", "INBOX")
    folder = registry.create_destination(db, owner, "Team Folder", "FOLDER")
    at(0.4)
    lab, lab_line, _ = _mark(db, owner, "Lab_4_corrosion_results.pdf")
    registry.set_policy(db, owner, lab, folder, True)
    registry.set_policy(db, owner, lab, inbox, False)
    at(3.1)
    price, price_line, price_file = _mark(db, owner, "Northstar_pricing_note.pdf")
    registry.set_policy(db, owner, price, folder, True)
    registry.set_policy(db, owner, price, inbox, False)

    at(6.2)
    monitoring.ingest(db, owner, folder, "seed-1", f"For the review: {lab_line}", actor_ref="lab-notes@team.example")
    at(9.5)
    monitoring.ingest(db, owner, folder, "seed-2", f"Numbers for tomorrow. {price_line}", actor_ref="sales@team.example")
    at(26.8)
    monitoring.ingest(db, owner, inbox, "seed-3", "Slides attached.", ("Q1_offsite_menu.pdf", price_file), "sales@team.example")
    at(28)
    first = db.scalar(select(Incident))
    first.status, first.assigned_to, first.resolved_at = "RESOLVED", analyst.id, clock.now()
    first.resolution_note = "Sent by mistake. The owner asked the inbox admin to delete the message."
    audit.record(db, "INCIDENT_UPDATED", analyst, entity_id=first.id, document_id=price.id, destination_id=inbox.id,
                 title=price.title, destination=inbox.name, incident=first.number, status="RESOLVED", note=first.resolution_note)
    at(46.3)
    monitoring.ingest(db, owner, inbox, "seed-4", f"Did you all see this? {lab_line}", actor_ref="intern@team.example")
    clock.set_time(None)
    db.commit()


def reset(db: Session) -> None:
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(table.delete())
    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        if "--reset" in sys.argv:
            reset(session)
        if session.scalar(select(User).limit(1)):
            print("The database already has data. Use --reset to start over.")
        else:
            seed(session)
            print(f"Demo data is ready. Sign in as owner@ghosttrace.demo or analyst@ghosttrace.demo, password {DEMO_PASSWORD}")

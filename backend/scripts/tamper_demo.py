"""Shows the audit check catching a direct database edit. For live demos.

    python -m scripts.tamper_demo           change one old entry behind the app's back
    python -m scripts.tamper_demo --undo    put it back
"""
import sys

from sqlalchemy import select, update

from app.db import SessionLocal
from app.models import AuditEvent

with SessionLocal() as db:
    undo = "--undo" in sys.argv
    old, new = ("SHARE_ALLOWED", "SHARE_ALERTED") if undo else ("SHARE_ALERTED", "SHARE_ALLOWED")
    rows = db.scalars(select(AuditEvent).where(AuditEvent.event_type == old).order_by(AuditEvent.seq)).all()
    # An entry about an incident is always an alert, so that's how --undo finds the edited one.
    entry = next((r for r in rows if "incident" in r.payload_redacted), None)
    if entry is None:
        sys.exit("Nothing to undo." if undo else "No alert in the history yet.")
    db.execute(update(AuditEvent).where(AuditEvent.id == entry.id).values(event_type=new))
    db.commit()
    print(f"Entry {entry.seq} {'restored' if undo else 'changed from an alert to an allowed share'}. Now press Check for tampering.")

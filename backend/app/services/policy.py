from ..db import Session
from ..models import Destination, Document, SharingPolicy


def decide(db: Session, document: Document, destination: Destination) -> tuple[str, str, dict]:
    """Decision, plain-language reason, and a snapshot that later rule changes can't alter."""
    rule = db.get(SharingPolicy, (document.id, destination.id))
    snapshot = {
        "destination": destination.name,
        "rule": "none" if rule is None else ("allowed" if rule.allowed else "not allowed"),
        "rule_updated_at": rule.updated_at.isoformat() if rule else None,
    }
    if rule is None:
        return "ALERT", f"No owner rule configured for {destination.name}.", snapshot
    if rule.allowed:
        return "LOG_ONLY", f"The owner allows {document.title} in {destination.name}.", snapshot
    return "ALERT", f"The owner does not allow {document.title} in {destination.name}.", snapshot

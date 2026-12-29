"""Posts new alerts to a chat webhook (Slack, Mattermost and similar) when ALERT_WEBHOOK_URL is set."""
import json
import logging
import urllib.request

from .. import config

log = logging.getLogger("ghosttrace")


def alert_text(event: dict) -> str | None:
    """Uses the same redacted evidence the app shows."""
    lines = [f"Incident {d['incident']['number']}: {d['document']['title']} turned up in {event['destination']['name']}. "
             f"{d['reason']}\n> {d['evidence']}" for d in event["detections"] if d["incident"]]
    return "\n".join(lines) or None


def send(text: str) -> None:
    request = urllib.request.Request(config.ALERT_WEBHOOK_URL, json.dumps({"text": text}).encode(),
                                     {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=5).close()
    except (OSError, ValueError) as exc:
        log.warning("Alert webhook failed: %s", type(exc).__name__)

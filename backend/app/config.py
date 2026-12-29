import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
# Demo sign-in and demo reset. Off in production unless switched on deliberately.
DEMO_MODE = os.getenv("DEMO_MODE", "0" if ENVIRONMENT == "production" else "1") == "1"
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024
MAX_PAGES = int(os.getenv("MAX_PAGES", "50"))
MAX_TEXT_CHARS = 50_000
SESSION_HOURS = 12
MAX_DOCUMENTS = int(os.getenv("MAX_DOCUMENTS", "200"))  # per owner

PDF_ISOLATION = os.getenv("PDF_ISOLATION", "1") == "1"
PDF_WORKERS = int(os.getenv("PDF_WORKERS", "1"))
PDF_TIMEOUT = float(os.getenv("PDF_TIMEOUT", "45"))
PDF_MEMORY_MB = int(os.getenv("PDF_MEMORY_MB", "1024"))
ALERT_WEBHOOK_URL = os.getenv("ALERT_WEBHOOK_URL", "")

_url = os.getenv("DATABASE_URL") or f"sqlite:///{ROOT / 'backend' / 'ghosttrace.db'}"
for _prefix in ("postgres://", "postgresql://"):
    if _url.startswith(_prefix):
        _url = "postgresql+psycopg://" + _url[len(_prefix):]
DATABASE_URL = _url

JWT_SECRET = os.getenv("JWT_SECRET", "")
if not JWT_SECRET:
    if ENVIRONMENT == "production":
        raise RuntimeError("Set JWT_SECRET before running in production.")
    JWT_SECRET = secrets.token_hex(32)  # development only: sessions end when the server restarts

SAMPLES_DIR = ROOT / "samples"
CONNECTOR_FILE = ROOT / "connector" / "ghosttrace_connector.py"
FRONTEND_DIST = ROOT / "frontend" / "dist"

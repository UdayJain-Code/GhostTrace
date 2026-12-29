import logging
import time
import uuid
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import config
from .db import engine
from .errors import AppError
from .routers import auth, connections, documents, incidents, monitoring, reports

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ghosttrace")

app = FastAPI(title="GhostTrace", version="2.0.0",
              description="Finds which registered document a marked line or an unchanged file came from.")
for module in (auth, documents, monitoring, connections, incidents, reports):
    app.include_router(module.router)

_CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


app.add_middleware(GZipMiddleware, minimum_size=1000)


def _other_site(request: Request) -> bool:
    """A browser form or script on another site trying to use this session."""
    origin = request.headers.get("origin")
    return (request.method not in ("GET", "HEAD", "OPTIONS") and bool(origin)
            and urlsplit(origin).netloc != request.headers.get("host"))


@app.middleware("http")
async def guard_and_log(request: Request, call_next):
    started, request_id, path = time.perf_counter(), uuid.uuid4().hex[:12], request.url.path
    if _other_site(request):
        response = _error(403, "OTHER_SITE", "This request came from another site.")
    else:
        try:
            response = await call_next(request)
        except Exception:
            log.exception("request %s failed: %s %s", request_id, request.method, path)
            response = _error(500, "SERVER_ERROR", f"Something went wrong on our side. Quote {request_id} if you report it.")
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    if config.ENVIRONMENT == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if not path.startswith(("/docs", "/openapi.json")):
        response.headers["Content-Security-Policy"] = _CSP
    if path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif path.startswith("/api") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    if path.startswith("/api") and path not in ("/api/health", "/api/pulse"):
        # Paths and timings only: never bodies, names or codes.
        log.info("%s %s %s %.0fms id=%s", request.method, path, response.status_code,
                 (time.perf_counter() - started) * 1000, request_id)
    return response


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status)


@app.exception_handler(AppError)
async def app_error(_: Request, exc: AppError):
    return _error(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def invalid_input(_: Request, exc: RequestValidationError):
    fields = ", ".join(dict.fromkeys(str(e["loc"][-1]) for e in exc.errors()))
    return _error(422, "INVALID_INPUT", f"Check these fields: {fields}.")


@app.get("/api/health", tags=["Health"])
def health():
    """Healthy only if the database answers."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"ok": True}


if config.FRONTEND_DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path.startswith("api/"):
            return _error(404, "NOT_FOUND", "No such endpoint.")
        file = (config.FRONTEND_DIST / path).resolve()
        if path and file.is_file() and file.is_relative_to(config.FRONTEND_DIST.resolve()):
            return FileResponse(file)
        return FileResponse(config.FRONTEND_DIST / "index.html", headers={"Cache-Control": "no-cache"})

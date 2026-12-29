import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import config
from app.db import SessionLocal
from app.main import app
from app.services import markers

from .conftest import AURORA, register


def code(response):
    return response.status_code, response.json()["error"]["code"]


def test_every_api_route_needs_a_session():
    client, open_routes = TestClient(app), {"/api/health", "/api/auth/login", "/api/auth/demo", "/api/auth/options", "/api/auth/logout",
                                        "/api/auth/session", "/api/connect/connector.py"}
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in open_routes:
            continue
        for method in methods:
            url = path
            for name in ("document_id", "destination_id", "excerpt_id", "incident_id", "connection_id"):
                url = url.replace("{%s}" % name, "00000000-0000-0000-0000-000000000000")
            assert client.request(method, url.replace("{number}", "1")).status_code == 401, (method, path)
            checked += 1
    assert checked >= 28


def test_another_owner_sees_nothing(world, rival):
    world.send(world.inbox, world.marked)
    incident = world.client.get("/api/incidents").json()[0]["id"]
    for url in (f"/api/documents/{world.doc}", f"/api/documents/{world.doc}/pages/1", f"/api/documents/{world.doc}/pages/1/image",
                f"/api/documents/{world.doc}/download", f"/api/incidents/{incident}"):
        assert rival.get(url).status_code == 404, url
    assert rival.get("/api/documents").json() == [] and rival.get("/api/incidents").json() == []
    assert rival.get("/api/detections").json() == [] and rival.get("/api/overview").json()["flows"] == []
    assert rival.put(f"/api/documents/{world.doc}/policies/{world.inbox}", json={"allowed": True}).status_code == 404
    seen = world.send(world.inbox, world.marked, client=rival).json()
    assert seen["detections"] == [] and seen["hidden_matches"] == 1


def test_analyst_reviews_redacted_evidence_only(world, analyst):
    world.send(world.inbox, world.marked)
    incident = analyst.get("/api/incidents").json()[0]["id"]
    pages = [analyst.get(u).text for u in ("/api/overview", "/api/incidents", f"/api/incidents/{incident}", "/api/audit",
                                           "/api/documents", f"/api/documents/{world.doc}", "/api/detections")]
    token = world.marked.split()[-1]
    assert not any("14 May" in p or token in p or markers.hidden(token) in p for p in pages)
    for url in (f"/api/documents/{world.doc}/pages/1", f"/api/documents/{world.doc}/pages/1/image", f"/api/documents/{world.doc}/download"):
        assert code(analyst.get(url)) == (403, "OWNER_ONLY")


def test_incident_review_and_restriction_request(world, analyst):
    world.send(world.inbox, world.marked)
    url = f"/api/incidents/{analyst.get('/api/incidents').json()[0]['id']}"
    assert analyst.patch(url, json={"status": "REVIEWING"}).json()["assignee"] == "Analyst"
    assert analyst.patch(url, json={"request_restriction": True}).json()["restriction_requested_at"]
    done = analyst.patch(url, json={"status": "RESOLVED", "note": "Removed by the inbox admin."}).json()
    assert done["resolved_at"] and [h["type"] for h in done["history"]] == [
        "SHARE_ALERTED", "INCIDENT_UPDATED", "RESTRICTION_REQUESTED", "INCIDENT_UPDATED"]
    assert code(analyst.patch(url, json={"status": "OPEN"})) == (409, "BAD_TRANSITION")


def test_bad_files_are_refused_clearly(owner, monkeypatch):
    assert code(register(owner, "x", b"hello")) == (422, "NOT_A_PDF")
    assert code(register(owner, "x", b"%PDF-1.7 broken")) == (422, "PDF_UNREADABLE")
    with pymupdf.open(stream=AURORA, filetype="pdf") as doc:
        locked = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
    assert code(register(owner, "x", locked)) == (422, "PDF_LOCKED")
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 1000)
    assert code(register(owner, "x", AURORA)) == (413, "FILE_TOO_LARGE")


def test_picture_only_pdf_registers_for_whole_file_matching(owner):
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.draw_rect((50, 50, 200, 200), fill=(0, 0, 0))
        data = doc.tobytes()
    body = register(owner, "Scan", data).json()
    assert body["has_text"] is False and len(body["original"]["sha256"]) == 64


def test_selection_must_match_the_page(world):
    url = f"/api/documents/{world.doc}/excerpts"
    base = {"page": 1, "start": 0, "end": 1, "hidden": [0]}
    assert code(world.client.post(url, json={**base, "text": "Project Borealis"})) == (422, "SELECTION_MISMATCH")
    assert code(world.client.post(url, json={**base, "text": "Project Aurora", "hidden": []})) == (422, "NOTHING_HIDDEN")
    marked = world.client.get(f"/api/documents/{world.doc}").json()["excerpts"][0]
    again = {"page": 1, "start": marked["start"], "end": marked["end"], "text": marked["text"], "hidden": [0]}
    assert code(world.client.post(url, json=again)) == (409, "ALREADY_MARKED")


def test_audit_chain_finds_the_altered_entry(world):
    world.send(world.inbox, world.marked)
    assert world.client.post("/api/audit/verify").json()["intact"]
    with SessionLocal() as db:
        db.execute(text("UPDATE audit_events SET event_type = 'SHARE_ALLOWED' WHERE seq = 3"))
        db.commit()
    result = world.client.post("/api/audit/verify").json()
    assert (result["intact"], result["broken_seq"]) == (False, 3)


def test_wrong_password_and_sign_out(owner):
    assert code(TestClient(app).post("/api/auth/login", json={"email": "owner@test.example", "password": "no"})) == (401, "WRONG_LOGIN")
    owner.post("/api/auth/logout")
    assert owner.get("/api/auth/me").status_code == 401

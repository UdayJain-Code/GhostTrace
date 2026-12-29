import io
import json
import threading
import time
import zipfile
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, HTTPServer

import pypdfium2
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import config
from app.db import SessionLocal
from app.main import app
from app.models import StoredFile
from app.services import extract, sandbox

from .conftest import AURORA, LINE, mark, sign_in


def code(response):
    return response.status_code, response.json()["error"]["code"]


def office(name: str, xml: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, xml)
    return buffer.getvalue()


def test_marks_are_found_in_office_files_even_when_split_across_runs(world):
    line, token = world.marked.rsplit(" ", 1)
    word = office("word/document.xml", f"<w:p><w:r><w:t>{line} {token[:9]}</w:t></w:r><w:r><w:t>{token[9:]}</w:t></w:r></w:p>")
    slides = office("ppt/slides/slide1.xml", f"<a:p><a:r><a:t>{line}</a:t></a:r></a:p>")
    sheet = office("xl/sharedStrings.xml", f"<si><t>{token}</t></si>")
    for name, data in (("a.docx", word), ("b.pptx", slides), ("c.xlsx", sheet)):
        [d] = world.send(world.inbox, "", (name, data)).json()["detections"]
        assert d["match_type"] == "MARKER", name


def test_saved_email_is_opened_and_its_attachments_checked(world):
    message = EmailMessage()
    message["Subject"], message["From"] = "Launch date", "intern@team.example"
    message.set_content("plain")
    message.add_alternative(f"<p>{world.marked.replace('GT-', 'GT-<wbr>')}</p>", subtype="html")
    message.add_attachment(AURORA, maintype="application", subtype="pdf", filename="lunch.pdf")
    found = world.send(world.inbox, "", ("mail.eml", message.as_bytes())).json()["detections"]
    assert {(d["match_type"], d["matched_filename"]) for d in found} == {("FILE_HASH", "lunch.pdf"), ("MARKER", None)}
    assert len(world.client.get("/api/incidents").json()) == 1


def test_oversized_archive_is_not_unpacked(world, monkeypatch):
    monkeypatch.setattr(extract, "_MAX_UNPACKED", 1000)
    body = world.send(world.inbox, "", ("bomb.docx", office("word/document.xml", "a" * 5000))).json()
    assert body["detections"] == [] and "couldn't be opened" in body["notes"][0]


def test_a_pdf_that_hangs_is_stopped_and_the_app_recovers(world):
    try:
        sandbox.call(time.sleep, 30, timeout=0.5)
        raise AssertionError("should have stopped")
    except Exception as exc:
        assert exc.code == "PDF_TOO_COMPLEX"
    assert world.client.get(f"/api/documents/{world.doc}/pages/1").status_code == 200


def test_deleting_a_document_erases_its_content(world, analyst):
    world.send(world.inbox, world.marked)
    url = f"/api/documents/{world.doc}"
    assert code(analyst.delete(url)) == (403, "OWNER_ONLY")
    assert world.client.delete(url).status_code == 204
    assert world.client.get(url).status_code == 404 and world.client.get("/api/documents").json() == []
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(StoredFile)) == 0
    [incident] = analyst.get("/api/incidents").json()
    assert incident["document"]["deleted"] and incident["evidence"] == "The Jaipur pilot starts on [REDACTED]."
    assert world.send(world.inbox, "", ("x.pdf", AURORA)).json()["detections"] == []
    assert world.send(world.inbox, world.marked).json()["detections"][0]["decision"] == "REVIEW"
    assert world.client.post("/api/monitoring/similar", json={"text": LINE}).json()["candidates"] == []
    assert world.client.post("/api/audit/verify").json()["intact"]


def test_incident_report_is_redacted(world, analyst, rival):
    world.send(world.inbox, "", ("lunch<b>.pdf", AURORA))
    world.send(world.inbox, world.marked.rsplit(" ", 1)[0])
    for incident in analyst.get("/api/incidents").json():
        response = analyst.get(f"/api/incidents/{incident['id']}/report")
        assert response.headers["content-type"] == "application/pdf"
        with pypdfium2.PdfDocument(response.content) as doc:
            text = doc[0].get_textpage().get_text_range()
        assert "Project Aurora brief" in text and "14 May" not in text and "GT-" not in text
        assert rival.get(f"/api/incidents/{incident['id']}/report").status_code == 404


def test_password_guessing_is_slowed():
    client = TestClient(app)
    for _ in range(10):
        assert client.post("/api/auth/login", json={"email": "owner@test.example", "password": "no"}).status_code == 401
    assert code(client.post("/api/auth/login", json={"email": "owner@test.example", "password": "pw-owner"})) == (429, "TOO_MANY_TRIES")
    assert sign_in("analyst")


def test_other_sites_cannot_use_the_session(world):
    response = world.client.post("/api/audit/verify", headers={"origin": "https://evil.example"})
    assert code(response) == (403, "OTHER_SITE")
    assert world.client.post("/api/audit/verify", headers={"origin": "http://testserver"}).status_code == 200


def test_health_checks_the_database_and_answers_carry_a_request_id():
    response = TestClient(app).get("/api/health")
    assert response.json() == {"ok": True} and len(response.headers["x-request-id"]) == 12


def test_pulse_reports_new_incidents(world):
    assert world.client.get("/api/pulse").json() == {"open": 0, "latest": None}
    world.send(world.inbox, world.marked)
    body = world.client.get("/api/pulse").json()
    assert body["open"] == 1 and body["latest"]["number"] == 1


def test_demo_reset_restores_the_starting_data_only_in_demo_mode(world, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)
    assert world.client.post("/api/auth/demo/reset").status_code == 404
    monkeypatch.setattr(config, "DEMO_MODE", True)
    assert world.client.post("/api/auth/demo/reset").json()["role"] == "OWNER"
    assert len(world.client.get("/api/documents").json()) == 2


def test_alerts_reach_the_chat_webhook_redacted(world, monkeypatch):
    got = []

    class Hook(BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", f"http://127.0.0.1:{server.server_port}/")
    world.send(world.folder, world.marked)
    world.send(world.inbox, world.marked)
    server.shutdown()
    assert len(got) == 1 and "Project Aurora brief turned up in Shared Inbox" in got[0]["text"]
    assert "[REDACTED]" in got[0]["text"] and "14 May" not in got[0]["text"]
    monkeypatch.setattr(config, "ALERT_WEBHOOK_URL", "http://127.0.0.1:1/")
    assert world.send(world.inbox, world.marked).status_code == 201


def test_second_marking_reads_codes_back_from_the_copy(world):
    second = mark(world.client, world.doc, "The approved pilot budget is Rs 18.4 lakh.").json()["marked_line"]
    for line in (world.marked, second):
        assert world.send(world.inbox, line.rsplit(" ", 1)[0]).json()["detections"][0]["carrier"] == "HIDDEN"

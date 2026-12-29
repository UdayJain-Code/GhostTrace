"""Runs the real connector program against a live server, a real folder and a small mail server."""
import os
import socketserver
import subprocess
import sys
import threading
import time
from email.message import EmailMessage

import pytest
import uvicorn

from app import config
from app.main import app

from .conftest import AURORA


def wait_for(check, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        if result := check():
            return result
        time.sleep(0.2)
    raise AssertionError("timed out")


@pytest.fixture(scope="module")
def live():
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for(lambda: server.started)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(5)


@pytest.fixture
def connect(world, live, tmp_path):
    started = []

    def run(kind, destination, *args):
        made = world.client.post("/api/connections", json={"name": f"Test {kind}", "destination_id": destination}).json()
        log = open(tmp_path / "log.txt", "w+")
        process = subprocess.Popen(
            [sys.executable, str(config.CONNECTOR_FILE), kind, *args, "--server", live, "--key", made["key"]],
            stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "GHOSTTRACE_MAIL_PASSWORD": "mail-pass"})
        started.append(process)
        wait_for(lambda: "Watching" in (tmp_path / "log.txt").read_text())
        return made, process

    yield run
    for process in started:
        process.kill()
        process.wait()


def test_folder_drop_raises_a_live_alert(world, connect, tmp_path):
    folder = tmp_path / "Team"
    folder.mkdir()
    (folder / "already_here.pdf").write_bytes(AURORA)
    made, process = connect("folder", world.inbox, str(folder))
    (folder / "notes.txt").write_text(world.marked.rsplit(" ", 1)[0], encoding="utf-8")
    [first] = wait_for(lambda: world.client.get("/api/incidents").json())
    assert first["match_type"] == "MARKER"
    (folder / "sub").mkdir()
    (folder / "sub" / "lunch_menu.pdf").write_bytes(AURORA)
    rows = wait_for(lambda: len(r := world.client.get("/api/incidents").json()) == 2 and r)
    assert rows[0]["match_type"] == "FILE_HASH"
    time.sleep(2.5)
    assert len(world.client.get("/api/incidents").json()) == 2  # nothing is reported twice
    assert "14 May" not in (tmp_path / "log.txt").read_text()

    [shown] = world.client.get("/api/connections").json()
    assert shown["last_seen_at"] and "key" not in shown
    newest = world.client.get("/api/audit").json()["events"][0]
    assert newest["actor"] == "System" and newest["payload"]["via"] == "Test folder"
    assert world.client.delete(f"/api/connections/{made['id']}").status_code == 204
    (folder / "after.txt").write_text(world.marked)
    assert process.wait(10) != 0


class Mail(socketserver.StreamRequestHandler):
    """Just enough IMAP to serve UIDs and messages."""

    def handle(self):
        box = self.server.box
        self.wfile.write(b"* OK ready\r\n")
        while line := self.rfile.readline().decode().strip():
            tag, command, *rest = line.split(" ", 2)
            arg = rest[0] if rest else ""
            box["seen"].append(f"{command} {arg}")
            out = b""
            if command == "CAPABILITY":
                out = b"* CAPABILITY IMAP4rev1\r\n"
            elif command in ("SELECT", "EXAMINE"):
                out = b"* %d EXISTS\r\n* OK [UIDVALIDITY 7] ok\r\n" % len(box["mail"])
            elif command == "UID" and arg.startswith("SEARCH"):
                out = b"* SEARCH " + " ".join(str(i + 1) for i in range(len(box["mail"]))).encode() + b"\r\n"
            elif command == "UID":
                raw = box["mail"][int(arg.split()[1]) - 1]
                out = b"* 1 FETCH (UID 1 BODY[] {%d}\r\n" % len(raw) + raw + b")\r\n"
            self.wfile.write(out + f"{tag} OK done\r\n".encode())


def test_real_mailbox_reports_new_mail_without_marking_it_read(world, connect):
    def mail(text):
        message = EmailMessage()
        message["From"], message["Subject"] = "Intern <intern@team.example>", "Hi"
        message.set_content(text)
        return message.as_bytes()

    class Threaded(socketserver.ThreadingTCPServer):
        allow_reuse_address = daemon_threads = True

    with Threaded(("127.0.0.1", 0), Mail) as server:
        server.box = {"mail": [mail("old: " + world.marked)], "seen": []}
        threading.Thread(target=server.serve_forever, daemon=True).start()
        connect("mailbox", world.inbox, "--host", "127.0.0.1", "--port", str(server.server_address[1]), "--user", "a@b.example", "--every", "0.3")
        server.box["mail"] += [mail("Lunch at one?"), mail("Look: " + world.marked.rsplit(" ", 1)[0])]
        [incident] = wait_for(lambda: world.client.get("/api/incidents").json())
        assert world.client.get(f"/api/incidents/{incident['id']}").json()["actor_ref"] == "intern@team.example"
        fetches = [s for s in server.box["seen"] if "FETCH" in s]
        assert fetches and all("BODY.PEEK" in f for f in fetches) and not any("STORE" in s for s in server.box["seen"])
        assert any(s.startswith("EXAMINE") for s in server.box["seen"])
        server.shutdown()


def test_bad_key_is_refused(world):
    client = world.client
    assert client.post("/api/connect/hello", headers={"Authorization": "Bearer gtk_wrong"}).json()["error"]["code"] == "BAD_KEY"

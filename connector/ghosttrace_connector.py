#!/usr/bin/env python3
"""Connects a real folder or mailbox to GhostTrace. Needs only Python 3.9+.

    python ghosttrace_connector.py folder  "C:/Shared/Team"  --server https://... --key gtk_...
    python ghosttrace_connector.py mailbox --host imap.gmail.com --user leaks@example.com --server https://... --key gtk_...

It only reads: files are never changed, and mail stays unread. Use it on folders
and mailboxes you own or are authorized to monitor. The key can also come from
GHOSTTRACE_KEY, and the mailbox password from GHOSTTRACE_MAIL_PASSWORD. Gmail
needs an app password.
"""
import argparse
import getpass
import hashlib
import imaplib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from email import message_from_bytes
from email.utils import parseaddr
from pathlib import Path

MAX_BYTES = 10 * 2**20
SKIP = re.compile(r"^(\.|~\$)|\.(tmp|part|crdownload|swp)$", re.IGNORECASE)
WORDS = {"ALERT": "ALERT", "LOG_ONLY": "allowed, logged", "REVIEW": "revoked marker, sent for review"}


def say(message):
    print(time.strftime("%H:%M:%S"), message, flush=True)


class Server:
    def __init__(self, url, key):
        self.url, self.key = url.rstrip("/"), key

    def _post(self, path, body=b"", content_type="application/json"):
        request = urllib.request.Request(self.url + path, body, {"Authorization": "Bearer " + self.key, "Content-Type": content_type})
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.load(response)

    def hello(self):
        return self._post("/api/connect/hello")

    def send(self, event_id, filename, data, sender=None):
        """Returns False if the server couldn't be reached, so the caller tries again later."""
        edge = uuid.uuid4().hex
        fields = {"external_event_id": event_id, **({"actor_ref": sender[:120]} if sender else {})}
        body = b"".join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
        safe = re.sub(r'[\r\n"\\]', "_", filename)
        body += f'--{edge}\r\nContent-Disposition: form-data; name="attachment"; filename="{safe}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()
        body += data + f"\r\n--{edge}--\r\n".encode()
        try:
            result = self._post("/api/connect/ingest", body, "multipart/form-data; boundary=" + edge)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                sys.exit("The connection key was removed or is wrong. Create a new connection in GhostTrace.")
            say(f"{filename}: refused by the server ({error.code})")
            return error.code < 500
        except OSError:
            say("GhostTrace can't be reached. Trying again shortly.")
            return False
        if not result["duplicate"]:
            decisions = [WORDS.get(d, d) for d in result["decisions"]]
            say(f"{filename}: {', '.join(decisions) if decisions else 'no match'}")
        return True


def scan(folder):
    found = {}
    for path in folder.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink() and not SKIP.search(path.name):
                info = path.stat()
                found[path] = (info.st_mtime_ns, info.st_size)
        except OSError:
            pass
    return found


def watch_folder(server, folder, existing):
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        sys.exit(f"There is no folder at {folder}")
    done = {} if existing else scan(folder)
    say(f"Watching {folder}. Drop a file in to test it. Press Ctrl+C to stop.")
    before, beat = {}, time.time()
    while True:
        time.sleep(1)
        now = scan(folder)
        for path, state in now.items():
            if done.get(path) == state or before.get(path) != state:
                continue  # already checked, or still being written
            if state[1] > MAX_BYTES:
                say(f"{path.name}: skipped, larger than 10 MB")
            else:
                try:
                    data = path.read_bytes()
                except OSError:
                    continue
                name = str(path.relative_to(folder))
                event_id = hashlib.sha256(f"{name}\0{state[0]}\0".encode() + data).hexdigest()
                if not server.send(event_id, path.name, data):
                    continue
            done[path] = state
        before = now
        beat = keep_alive(server, beat)


def watch_mailbox(server, args):
    password = os.environ.get("GHOSTTRACE_MAIL_PASSWORD") or getpass.getpass(f"Password for {args.user}: ")
    local = args.host in ("localhost", "127.0.0.1")
    after = None
    beat = time.time()
    while True:
        try:
            box = imaplib.IMAP4(args.host, args.port or 143) if local else imaplib.IMAP4_SSL(args.host, args.port or 993)
            try:
                box.login(args.user, password)
            except imaplib.IMAP4.error:
                sys.exit("The mail server refused that user name and password.")
            box.select(args.mailbox, readonly=True)
            validity = box.response("UIDVALIDITY")[1][0].decode()
            if after is None:
                uids = box.uid("search", None, "ALL")[1][0].split()
                after = int(uids[-1]) if uids else 0
                say(f"Watching {args.user}. New mail only; it stays unread. Press Ctrl+C to stop.")
            while True:
                box.noop()
                for uid in box.uid("search", None, f"UID {after + 1}:*")[1][0].split():
                    if int(uid) <= after:
                        continue
                    parts = box.uid("fetch", uid, "(BODY.PEEK[])")[1]
                    raw = next((p[1] for p in parts if isinstance(p, tuple)), b"")
                    message = message_from_bytes(raw)
                    if len(raw) > MAX_BYTES:
                        say("A message larger than 10 MB was skipped")
                    elif raw and not server.send(f"mail-{validity}-{int(uid)}", "message.eml", raw, parseaddr(str(message.get("From", "")))[1]):
                        break
                    after = int(uid)
                beat = keep_alive(server, beat)
                time.sleep(args.every)
        except (OSError, imaplib.IMAP4.abort, imaplib.IMAP4.error):
            say("Lost the mail server. Reconnecting.")
            time.sleep(5)


def keep_alive(server, last):
    if time.time() - last < 15:
        return last
    try:
        server.hello()
    except OSError:
        pass
    return time.time()


def main():
    parser = argparse.ArgumentParser(description="Connect a real folder or mailbox to GhostTrace.")
    kinds = parser.add_subparsers(dest="kind", required=True)
    folder = kinds.add_parser("folder", help="watch a folder")
    folder.add_argument("path")
    folder.add_argument("--existing", action="store_true", help="also check files already there")
    mail = kinds.add_parser("mailbox", help="watch a mailbox over IMAP")
    mail.add_argument("--host", required=True)
    mail.add_argument("--port", type=int)
    mail.add_argument("--user", required=True)
    mail.add_argument("--mailbox", default="INBOX")
    mail.add_argument("--every", type=float, default=5, help="seconds between checks")
    for sub in (folder, mail):
        sub.add_argument("--server", required=True)
        sub.add_argument("--key", default=os.environ.get("GHOSTTRACE_KEY"))
    args = parser.parse_args()
    if not args.key:
        sys.exit("Pass --key or set GHOSTTRACE_KEY.")
    server = Server(args.server, args.key)
    try:
        info = server.hello()
    except urllib.error.HTTPError:
        sys.exit("GhostTrace didn't accept that key. Create a new connection in the app.")
    except OSError:
        sys.exit(f"GhostTrace can't be reached at {args.server}")
    say(f"Connected as {info['connection']}, reporting to {info['destination']}.")
    try:
        watch_folder(server, args.path, args.existing) if args.kind == "folder" else watch_mailbox(server, args)
    except KeyboardInterrupt:
        say("Stopped.")


if __name__ == "__main__":
    main()

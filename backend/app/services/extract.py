"""Readable text from attachments: PDF, Word, PowerPoint, Excel, saved emails and plain text."""
import html
import io
import re
import zipfile
from email import message_from_bytes
from email.message import EmailMessage
from email.policy import default as email_policy

from .. import config
from ..errors import AppError
from . import pdf, sandbox

_TEXT_TYPES = (".txt", ".md", ".csv", ".html", ".htm", ".json", ".log")
_OFFICE = {
    ".docx": re.compile(r"word/(document|header\d*|footer\d*|comments|footnotes)\.xml"),
    ".pptx": re.compile(r"ppt/(slides|notesSlides)/[^/]+\.xml"),
    ".xlsx": re.compile(r"xl/(sharedStrings|comments\d*|worksheets/[^/]+)\.xml"),
}
_MAX_UNPACKED = 30 * 2**20
File = tuple[str, bytes]


def _strip_tags(markup: str) -> str:
    # Office apps and mail clients split words across tags, so tags vanish and only blocks break lines.
    markup = re.sub(r"(?is)<(style|script)\b.*?</\1>", "", markup)
    markup = re.sub(r"(?i)</(w:p|a:p|si|p|div|tr|li|h\d)>|<br\s*/?>", "\n", markup)
    return html.unescape(re.sub(r"<[^>]*>", "", markup))


def _office(data: bytes, wanted: re.Pattern) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        parts = [i for i in archive.infolist() if wanted.fullmatch(i.filename)]
        if sum(i.file_size for i in parts) > _MAX_UNPACKED:
            raise ValueError("unpacks too large")
        return "\n".join(_strip_tags(archive.read(i).decode("utf-8", "replace")) for i in parts)


def text_of(name: str, data: bytes) -> tuple[str, str | None]:
    """Text of one file, and a note when it can only be checked as a whole."""
    lower = name.lower()
    if b"%PDF-" in data[:1024]:
        try:
            text = sandbox.call(pdf.extract_text, data, config.MAX_PAGES)
        except AppError as exc:
            return "", f"{exc.message} {name} was checked as a whole file only."
        return text, None if text.strip() else f"{name} has no readable text. It was checked as a whole file only."
    for suffix, wanted in _OFFICE.items():
        if lower.endswith(suffix):
            try:
                return _office(data, wanted), None
            except (zipfile.BadZipFile, ValueError, RuntimeError, NotImplementedError):
                return "", f"{name} couldn't be opened. It was checked as a whole file only."
    if lower.endswith(_TEXT_TYPES):
        text = data.decode("utf-8", "replace")
        return (_strip_tags(text) + "\n" + text if lower.endswith((".html", ".htm")) else text), None
    return "", f"{name} can't be read for markers. It was checked as a whole file only."


def open_email(data: bytes) -> tuple[str, list[File]]:
    """Subject and body, then the attachments."""
    message: EmailMessage = message_from_bytes(data, policy=email_policy)
    text, files = [str(message.get("subject", ""))], []
    for part in message.walk():
        if part.is_multipart():
            continue
        name, kind = part.get_filename(), part.get_content_type()
        if name or part.get_content_disposition() == "attachment" or not kind.startswith("text/"):
            files.append((name or "attachment", part.get_payload(decode=True) or b""))
            continue
        try:
            body = part.get_content()
        except (LookupError, UnicodeError):
            body = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        text.append(_strip_tags(body) if kind == "text/html" else body)
    return "\n".join(text), files[:20]


def read(attachment: File | None) -> tuple[str, list[File], list[str]]:
    """All text to scan, every file to fingerprint, and notes for the person reading the result."""
    if attachment is None:
        return "", [], []
    text, files = "", [attachment]
    if attachment[0].lower().endswith(".eml"):
        text, inner = open_email(attachment[1])
        files += inner
    notes = []
    for name, data in files:
        if name.lower().endswith(".eml"):
            continue
        more, note = text_of(name, data)
        text += "\n" + more
        if note:
            notes.append(note)
    return text, files, notes

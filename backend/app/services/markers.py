"""Marker codes, and the two ways a marked line carries one.

Visible: the code printed after the line. Hidden: the same code spelled in
variation selectors, characters that take no space and show nothing, tucked
inside the line's own words. Deleting the visible code leaves the hidden one.
"""
import hashlib
import re
import secrets
import unicodedata

_TOKEN = re.compile(r"GT-([0-9a-f]{32})(?![0-9a-f])", re.IGNORECASE)
_HIDDEN = re.compile("[\ufe00-\ufe07](?:[\ufe08-\ufe0f][\ufe00-\ufe07]){21}")
_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"))
_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")
_SELECTORS = dict.fromkeys(range(0xFE00, 0xFE10))


def new_token() -> str:
    return "GT-" + secrets.token_hex(16)


def digest(token: str) -> str:
    """Only this digest is stored, so a leaked database does not reveal usable codes."""
    return hashlib.sha256(("GT-" + token[3:].lower()).encode()).hexdigest()


def hidden(token: str) -> str:
    """128 bits as 43 characters, three bits each.

    Even and odd positions use different halves of the 16 selectors, so no two
    neighbours are equal. PDF viewers drop equal characters that nearly overlap.
    """
    value = int(token[3:], 16)
    return "".join(chr(0xFE00 + (value >> 3 * (42 - i) & 7) + 8 * (i % 2)) for i in range(43))


def _read_hidden(run: str) -> str | None:
    value = 0
    for c in run:
        value = value << 3 | (ord(c) - 0xFE00) & 7
    return f"GT-{value:032x}" if value < 1 << 128 else None


def strip_hidden(text: str) -> str:
    return text.translate(_SELECTORS)


def hidden_positions(start: int, end: int) -> set[int]:
    """Words that carry the hidden code: the first, and one near the middle so part of a line still counts."""
    return {start} if end - start < 3 else {start, start + (end - start) // 2}


def marked_line(words: list[str], token: str) -> str:
    """The line as it comes out of the marked PDF."""
    carriers = hidden_positions(0, len(words) - 1)
    return " ".join(w + hidden(token) if i in carriers else w for i, w in enumerate(words)) + " " + token


def find(text: str) -> dict[str, str]:
    """token -> VISIBLE or HIDDEN, in order. VISIBLE wins when a token appears both ways.

    Tolerates case changes, smart dashes and invisible characters.
    """
    clean = strip_hidden(unicodedata.normalize("NFKC", text)).translate(_INVISIBLE).translate(_DASHES)
    found = {"GT-" + m.lower(): "VISIBLE" for m in _TOKEN.findall(clean)}
    for run in _HIDDEN.findall(text):
        token = _read_hidden(run)
        if token:
            found.setdefault(token, "HIDDEN")
    return found


def find_tokens(text: str) -> list[str]:
    return list(find(text))

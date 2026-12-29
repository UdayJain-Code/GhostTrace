"""Hides the sensitive words of an excerpt before it is shown as evidence."""
import re

from ..errors import AppError

HIDDEN = "[REDACTED]"
_MONTH = r"jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sep(t(ember)?)?|oct(ober)?|nov(ember)?|dec(ember)?"
_UNIT = r"lakh|crore|million|billion|percent|days?|weeks?|months?|years?|rs|inr|usd"
_SENSITIVE = re.compile(rf".*\d.*|({_MONTH}|{_UNIT})", re.IGNORECASE)


def _core(word: str) -> str:
    return word.strip(".,;:!?()[]\"'“”‘’")


def suggest(words: list[str]) -> list[int]:
    """Numbers, dates and amounts, with units only when they sit next to a number."""
    digits = {i for i, w in enumerate(words) if re.search(r"\d", w)}
    picked = set()
    for i, w in enumerate(words):
        near = any(j in digits for j in (i - 1, i + 1, i + 2, i - 2))
        if i in digits or (near and _SENSITIVE.fullmatch(_core(w))):
            picked.add(i)
    return sorted(picked) or ([len(words) - 1] if words else [])


def redact(words: list[str], hidden: list[int]) -> str:
    if not hidden:
        raise AppError(422, "NOTHING_HIDDEN", "Hide at least one word before marking this line.")
    if any(i < 0 or i >= len(words) for i in hidden):
        raise AppError(422, "BAD_REDACTION", "A hidden word is outside the selected line.")
    out: list[str] = []
    chosen = set(hidden)
    for i, w in enumerate(words):
        if i not in chosen:
            out.append(w)
            continue
        tail = w[len(w.rstrip(".,;:!?")):]
        if i - 1 in chosen and out:
            out[-1] = HIDDEN + tail
        else:
            out.append(HIDDEN + tail)
    return " ".join(out)

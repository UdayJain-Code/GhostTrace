"""PDF parsing, page geometry and marked distribution copies.

The original is never edited. A marked copy is rebuilt from it: each page is
redrawn as vector outlines, then given a fresh text layer in reading order with
the marker written directly after the excerpt. Appending a marker to the
original's own content stream would look the same on screen, but PDF viewers
copy text in stream order, so the marker would not travel with the line.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from ..errors import AppError
from . import markers

_FLAGS = pymupdf.TEXTFLAGS_WORDS & ~pymupdf.TEXT_PRESERVE_LIGATURES
_BLANK_FONT = (Path(__file__).parent.parent / "assets" / "blank.ttf").read_bytes()
_MARK_COLOR = "0.29 0.169 0.941"
_MAX_REDRAW_DIFF = 0.02
_HIDDEN_WIDTH = 0.07  # of the font size: small enough to miss, wide enough that viewers keep every character


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    line: tuple[int, int]


@dataclass(frozen=True)
class Placement:
    """A marker for words `start` to `end` of `page` (0-based)."""

    page: int
    start: int
    end: int
    token: str


def open_pdf(data: bytes, max_pages: int) -> pymupdf.Document:
    if b"%PDF-" not in data[:1024]:
        raise AppError(422, "NOT_A_PDF", "This file is not a PDF.")
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        if doc.needs_pass:
            raise AppError(422, "PDF_LOCKED", "This PDF is password protected. Remove the password and try again.")
        pages = doc.page_count
        if pages:
            doc[0].get_text()
    except AppError:
        raise
    except Exception as exc:
        raise AppError(422, "PDF_UNREADABLE", "This PDF is damaged and can't be opened.") from exc
    if pages == 0:
        raise AppError(422, "PDF_UNREADABLE", "This PDF has no pages.")
    if pages > max_pages:
        raise AppError(422, "TOO_MANY_PAGES", f"This PDF has {pages} pages. The limit is {max_pages}.")
    return doc


def words(page: pymupdf.Page) -> list[Word]:
    out = []
    for x0, y0, x1, y1, text, block, line, _ in page.get_text("words", flags=_FLAGS):
        text = unicodedata.normalize("NFKC", text).strip()
        if text and x1 > x0 and y1 > y0:
            out.append(Word(text, x0, y0, x1, y1, (block, line)))
    return out


def page_text(page: pymupdf.Page) -> str:
    """Page text, one line per printed line, with a blank line where the layout starts a new block."""
    out: list[str] = []
    last: Word | None = None
    for w in words(page):
        if last is None:
            out.append(w.text)
        elif w.line == last.line:
            out.append(" " + w.text)
        else:
            height = last.y1 - last.y0
            new_block = (abs(height - (w.y1 - w.y0)) > height * 0.12 or w.y0 - last.y1 > height * 0.45
                         or w.y0 < last.y0 - height)
            out.append(("\n\n" if new_block else "\n") + w.text)
        last = w
    return "".join(out)


def line_rects(items: list[Word]) -> list[list[float]]:
    """One box per printed line. Geometry only, so it reveals no text."""
    rects: list[list[float]] = []
    last = None
    for w in items:
        if w.line != last:
            rects.append([w.x0, w.y0, w.x1, w.y1])
            last = w.line
        else:
            r = rects[-1]
            r[0], r[1], r[2], r[3] = min(r[0], w.x0), min(r[1], w.y0), max(r[2], w.x1), max(r[3], w.y1)
    return [[round(v, 1) for v in r] for r in rects]


def page_map(page: pymupdf.Page) -> dict:
    return {"w": round(page.rect.width, 1), "h": round(page.rect.height, 1), "lines": line_rects(words(page))}


def inspect(data: bytes, max_pages: int) -> tuple[list[dict], list[str]]:
    """Layout and text of every page."""
    with open_pdf(data, max_pages) as doc:
        return [page_map(p) for p in doc], [page_text(p) for p in doc]


def words_on(data: bytes, index: int, max_pages: int) -> list[Word]:
    with open_pdf(data, max_pages) as doc:
        return words(doc[index])


def render(data: bytes, index: int, max_pages: int, width: int = 1240) -> bytes:
    with open_pdf(data, max_pages) as doc:
        zoom = width / doc[index].rect.width
        return doc[index].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")


def extract_text(data: bytes, max_pages: int) -> str:
    with open_pdf(data, max_pages) as doc:
        return "\n".join(page_text(p) for p in doc)


# --- marked copies ----------------------------------------------------------


def marked_copy(original: bytes, placements: list[Placement], title: str, max_pages: int) -> bytes:
    src = open_pdf(original, max_pages)
    out = pymupdf.open()
    for page in src:
        _redraw(page, out)
    blank = _add_blank_font(out)
    helv = out.get_new_xref()
    out.update_object(helv, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
    for index, page in enumerate(out):
        here = [p for p in placements if p.page == index]
        visible = {p.end: p.token for p in here}
        inside = {i: p.token for p in here for i in markers.hidden_positions(p.start, p.end)}
        _write_text_layer(out, page, words(src[index]), visible, inside, blank, helv)
    out.set_metadata({"title": f"{title} (distribution copy)", "producer": "GhostTrace"})
    data = out.tobytes(garbage=4, deflate=True)

    copy_text = extract_text(data, max_pages)
    if any(p.token not in copy_text or markers.hidden(p.token) not in copy_text for p in placements):
        raise AppError(500, "MARKER_NOT_READABLE", "The marked copy failed its own check. No copy was saved.")
    return data


def _redraw(page: pymupdf.Page, out: pymupdf.Document) -> None:
    """Add `page` to `out` as pure drawing, with no text, links or scripts."""
    width, height = page.rect.width, page.rect.height
    try:
        svg = page.get_svg_image(text_as_path=True)
        drawn = pymupdf.open("pdf", pymupdf.open("svg", svg.encode()).convert_to_pdf())
        if drawn.page_count == 1 and _difference(page, drawn[0]) <= _MAX_REDRAW_DIFF:
            new = out.new_page(width=width, height=height)
            new.show_pdf_page(new.rect, drawn, 0)
            return
    except Exception:  # an unusual page; the picture below always works
        pass
    new = out.new_page(width=width, height=height)
    new.insert_image(new.rect, stream=page.get_pixmap(dpi=200, alpha=False).tobytes("png"))


def _difference(a: pymupdf.Page, b: pymupdf.Page) -> float:
    """Share of sample points where two small greyscale renders clearly differ."""
    m = [p.get_pixmap(matrix=pymupdf.Matrix(300 / p.rect.width, 300 / p.rect.width), colorspace="gray", alpha=False)
         for p in (a, b)]
    if (m[0].width, m[0].height) != (m[1].width, m[1].height):
        return 1.0
    return sum(abs(x - y) > 48 for x, y in zip(m[0].samples, m[1].samples)) / len(m[0].samples)


def _add_blank_font(doc: pymupdf.Document) -> int:
    """An invisible font that maps every character to itself, so any script stays searchable."""
    file, gid, uni, desc, cid, font = (doc.get_new_xref() for _ in range(6))
    for xref, stream in (
        (file, _BLANK_FONT),
        (gid, b"\x00\x01" * 65536),
        (uni, b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CIDSystemInfo "
              b"<</Registry(Adobe)/Ordering(UCS)/Supplement 0>> def /CMapName /Adobe-Identity-UCS def "
              b"/CMapType 2 def 1 begincodespacerange <0000> <FFFF> endcodespacerange "
              b"1 beginbfrange <0000> <FFFF> <0000> endbfrange endcmap "
              b"CMapName currentdict /CMap defineresource pop end end"),
    ):
        doc.update_object(xref, "<<>>")
        doc.update_stream(xref, stream)
    doc.xref_set_key(file, "Length1", str(len(_BLANK_FONT)))
    doc.update_object(desc, f"<</Type/FontDescriptor/FontName/GhostTraceBlank/Flags 4/FontBBox[0 0 500 800]"
                            f"/ItalicAngle 0/Ascent 800/Descent -200/CapHeight 800/StemV 80/FontFile2 {file} 0 R>>")
    doc.update_object(cid, f"<</Type/Font/Subtype/CIDFontType2/BaseFont/GhostTraceBlank/DW 500/W[65024 65039 {_HIDDEN_WIDTH * 1000:.0f}]/CIDToGIDMap {gid} 0 R"
                           f"/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>/FontDescriptor {desc} 0 R>>")
    doc.update_object(font, f"<</Type/Font/Subtype/Type0/BaseFont/GhostTraceBlank/Encoding/Identity-H"
                            f"/DescendantFonts[{cid} 0 R]/ToUnicode {uni} 0 R>>")
    return font


def _write_text_layer(doc, page, items: list[Word], visible: dict[int, str], inside: dict[int, str],
                      blank: int, helv: int) -> None:
    height = page.rect.height
    margin = max((w.x1 for w in items), default=page.rect.width)
    ops = ["q"]
    for i, w in enumerate(items):
        size = max(w.y1 - w.y0, 1)
        nxt = items[i + 1] if i + 1 < len(items) else None
        gap = nxt.x0 - w.x1 if nxt and nxt.line == w.line and nxt.x0 > w.x1 else size * 0.25
        end = w.x1 + min(gap, size)
        text = w.text + " "
        width = len(text.encode("utf-16-be")) // 2 * 0.5
        if i in inside:
            text = w.text + markers.hidden(inside[i]) + " "
            width += 43 * _HIDDEN_WIDTH
        scale = 100 * (end - w.x0) / (width * size)
        ops.append(f"BT 3 Tr /GTBlank {size:.2f} Tf {scale:.2f} Tz 1 0 0 1 {w.x0:.2f} "
                   f"{height - w.y1 + size * 0.2:.2f} Tm <{text.encode('utf-16-be').hex()}> Tj ET")
        if i in visible:
            ops.append(_marker_ops(visible[i], w, nxt, items, margin, page.rect.width, height))
    ops.append("Q")
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, "\n".join(ops).encode("latin-1"))
    contents = " ".join(f"{x} 0 R" for x in [*page.get_contents(), xref])
    doc.xref_set_key(page.xref, "Contents", f"[{contents}]")
    fonts = f"<</GTBlank {blank} 0 R/GTHelv {helv} 0 R>>"  # redrawn pages have no fonts of their own
    kind, value = doc.xref_get_key(page.xref, "Resources")
    if kind == "xref":
        doc.xref_set_key(int(value.split()[0]), "Font", fonts)
    else:
        doc.xref_set_key(page.xref, "Resources/Font", fonts)


def _marker_ops(token: str, w: Word, nxt: Word | None, items, margin: float, page_width: float, height: float) -> str:
    """Visible marker: beside the line if there is room, otherwise in the gap beneath it."""
    size, width = 5.2, pymupdf.get_text_length(token, "helv", 5.2)
    alone = not (nxt and abs(nxt.y0 - w.y0) < (w.y1 - w.y0) / 2 and nxt.x0 >= w.x1)
    if alone and w.x1 + 6 + width <= max(margin, page_width - 36):
        x, y = w.x1 + 6, w.y1 - (w.y1 - w.y0) * 0.28
    else:
        below = [o.y0 for o in items if o.y0 > w.y0 + (w.y1 - w.y0) / 2]
        room = (min(below) - w.y1) if below else 8
        size = min(5.2, max(3.6, room + 2.4))
        width = pymupdf.get_text_length(token, "helv", size)
        x, y = max(18.0, min(w.x1 - width, page_width - 18 - width)), w.y1 + size * 0.55
    return (f"BT 0 Tr {_MARK_COLOR} rg /GTHelv {size:.2f} Tf 100 Tz 1 0 0 1 {x:.2f} {height - y:.2f} Tm "
            f"({token} ) Tj ET")

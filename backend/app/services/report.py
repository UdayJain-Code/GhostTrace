"""A one-page incident report, built only from redacted evidence."""
import html

import pymupdf

INK, ALERT, GHOST = (0.09, 0.086, 0.11), (0.8, 0.18, 0.09), (0.86, 0.855, 0.885)
_CSS = "* {font-family: sans-serif; color: #3b3944; font-size: 9.5pt; line-height: 1.4} b {color: #17161c} .m {color: #67646f} .a {color: #cc2e17; font-weight: bold}"


def _evidence(text: str) -> str:
    bar = "<span style='background-color:#17161c;color:#17161c'>MMMMM</span>"
    return html.escape(text).replace("[REDACTED]", bar)


def build(incident: dict, prepared_by: str, prepared_at: str, fingerprint: tuple[int, str] | None) -> bytes:
    lead = incident["detections"][0]
    esc = html.escape
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)

    def put(rect, body, size="9.5pt"):
        page.insert_htmlbox(pymupdf.Rect(rect), f"<div style='font-size:{size}'>{body}</div>", css=_CSS, scale_low=0.5)

    page.draw_rect((0, 0, 595, 64), color=None, fill=INK)
    for y, x1, color, w in ((24, 72, (0.42, 0.41, 0.47), 2.2), (32, 72, (0.67, 0.61, 1), 3), (40, 63, (0.42, 0.41, 0.47), 2.2)):
        page.draw_line((54, y), (x1, y), color=color, width=w, lineCap=1)
    page.insert_text((82, 37), "GhostTrace incident report", fontname="hebo", fontsize=14, color=(1, 1, 1))
    page.insert_text((54, 108), f"Incident {incident['number']}", fontname="hebo", fontsize=24, color=INK)
    put((54, 118, 541, 158), esc(lead["reason"]), "12pt")

    layout, scale = lead["page_map"], 150 / lead["page_map"]["w"]
    ox, oy = 54, 178
    page.draw_rect((ox, oy, ox + 150, oy + layout["h"] * scale), color=GHOST, fill=(1, 1, 1) if lead["rects"] else (0.99, 0.92, 0.905), width=0.7)
    for r in layout["lines"]:
        mid, half = (r[1] + r[3]) / 2, (r[3] - r[1]) * 0.25
        page.draw_rect((ox + r[0] * scale, oy + (mid - half) * scale, ox + r[2] * scale, oy + (mid + half) * scale), color=None, fill=GHOST)
    for r in lead["rects"] or []:
        page.draw_rect((ox + r[0] * scale - 2, oy + r[1] * scale - 1, ox + r[2] * scale + 2, oy + r[3] * scale + 1), color=None, fill=ALERT)
    put((ox, oy + layout["h"] * scale + 6, ox + 150, oy + layout["h"] * scale + 40), f"<span class='m'>Page {lead['page']} of {lead['page_count']}, layout only</span>", "8pt")

    names = {"MARKER": "Marker in the text", "FILE_HASH": "Unchanged file", "REVOKED_MARKER": "Revoked marker"}
    evidence = "".join(
        f"<p style='font-size:13pt;margin:0'>{_evidence(d['evidence'])}</p><p class='m' style='margin:0 0 10pt 0'>{names[d['match_type']]}"
        f"{', found through the hidden code' if d['carrier'] == 'HIDDEN' else ''}"
        f"{', shared as ' + esc(d['matched_filename']) if d['matched_filename'] else ''}</p>" for d in incident["detections"][:6])
    put((228, 176, 541, 390), "<b>Evidence</b>" + evidence)

    status = {"OPEN": "Open", "REVIEWING": "In review", "RESOLVED": "Resolved"}[incident["status"]]
    rule = {"none": "No rule set", "allowed": "Allowed", "not allowed": "Not allowed"}.get(lead["policy"]["rule"], "")
    rows = [("Status", status), ("Source document", incident["document"]["title"]), ("Found in", incident["destination"]["name"]),
            ("Detected", incident["created_at"].strftime("%Y-%m-%d %H:%M:%S UTC")), ("Rule at the time", rule),
            ("Reported sender", f"{incident['actor_ref']} (not verified)" if incident["actor_ref"] else "Not recorded"),
            ("Reviewer", incident["assignee"] or "Nobody yet"), ("Resolution", incident["resolution_note"] or "None recorded")]
    y = 430
    for name, value in rows:
        page.draw_line((54, y), (541, y), color=GHOST, width=0.7)
        put((54, y + 6, 160, y + 24), f"<span class='m'>{name}</span>")
        put((170, y + 6, 541, y + 26), f"<b>{esc(value)}</b>")
        y += 26
    page.draw_line((54, y), (541, y), color=GHOST, width=0.7)
    if fingerprint:
        put((54, y + 14, 541, y + 60), f"<b>Audit entry {fingerprint[0]}</b><br/><span style='font-family:monospace;font-size:8pt'>{fingerprint[1]}</span>")
    put((54, 742, 541, 806), "<span class='m'>This report names the registered source of the content. It does not identify who shared it. A marker shows the code "
        f"was present, not that the words around it are unchanged.<br/>Prepared for {esc(prepared_by)}, {prepared_at}.</span>", "8pt")
    doc.set_metadata({"title": f"GhostTrace incident {incident['number']}", "producer": "GhostTrace"})
    return doc.tobytes(garbage=4, deflate=True)

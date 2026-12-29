import pymupdf

from app.services import markers, pdf
from app.services.redaction import redact, suggest

from .conftest import AURORA, LINE, mark, register


def test_marked_copy_carries_the_code_next_to_the_line(world):
    copy = world.client.get(f"/api/documents/{world.doc}/download").content
    assert world.marked in " ".join(pdf.extract_text(copy, 50).split())  # visible and hidden codes, exactly as copied
    original = world.client.get(f"/api/documents/{world.doc}/download?kind=original").content
    assert original == AURORA


def test_attached_marked_copy_is_one_incident_with_two_pieces_of_evidence(world):
    copy = world.client.get(f"/api/documents/{world.doc}/download").content
    found = world.send(world.inbox, "", ("notes.pdf", copy)).json()["detections"]
    assert {d["match_type"] for d in found} == {"FILE_HASH", "MARKER"}
    [incident] = world.client.get("/api/incidents").json()
    assert len(world.client.get(f"/api/incidents/{incident['id']}").json()["detections"]) == 2


def test_marker_inside_an_edited_copy_still_matches(world):
    copy = world.client.get(f"/api/documents/{world.doc}/download").content
    with pymupdf.open(stream=copy, filetype="pdf") as edited:
        edited.new_page()
        changed = edited.tobytes()
    [d] = world.send(world.inbox, "", ("notes.pdf", changed)).json()["detections"]
    assert d["match_type"] == "MARKER"


def test_second_marker_keeps_the_first_one_working(world):
    second = mark(world.client, world.doc, "The approved pilot budget is Rs 18.4 lakh.").json()["marked_line"]
    text = " ".join(pdf.extract_text(world.client.get(f"/api/documents/{world.doc}/download").content, 50).split())
    assert world.marked in text and second in text
    assert len(world.send(world.inbox, f"{world.marked}\n{second}").json()["detections"]) == 2
    assert len(world.client.get("/api/incidents").json()) == 1


def test_duplicate_event_does_not_repeat_the_incident(world):
    first = world.send(world.inbox, world.marked, event_id="same").json()
    second = world.send(world.inbox, world.marked, event_id="same").json()
    assert second["duplicate"] and first["id"] == second["id"]
    assert len(world.client.get("/api/incidents").json()) == 1


def test_unknown_code_is_reported_but_is_not_a_match(world):
    body = world.send(world.inbox, "GT-" + "0" * 32).json()
    assert body["detections"] == [] and body["unknown_tokens"] == 1


def test_missing_rule_alerts_with_its_own_reason(world):
    new = world.client.post("/api/destinations", json={"name": "Partner Folder", "kind": "FOLDER"}).json()["id"]
    [d] = world.send(new, world.marked).json()["detections"]
    assert d["decision"] == "ALERT" and d["reason"] == "No owner rule configured for Partner Folder."


def test_changing_a_rule_does_not_rewrite_history(world):
    world.send(world.inbox, world.marked)
    world.policy(world.inbox, True)
    [incident] = world.client.get("/api/incidents").json()
    [d] = world.client.get(f"/api/incidents/{incident['id']}").json()["detections"]
    assert d["policy"]["rule"] == "not allowed" and d["decision"] == "ALERT"
    assert world.send(world.inbox, world.marked).json()["detections"][0]["decision"] == "LOG_ONLY"


def test_revoked_marker_goes_to_review_and_leaves_the_next_copy(world):
    excerpt = world.client.get(f"/api/documents/{world.doc}").json()["excerpts"][0]["id"]
    assert world.client.delete(f"/api/documents/{world.doc}/excerpts/{excerpt}/marker").status_code == 204
    [d] = world.send(world.inbox, world.marked).json()["detections"]
    assert (d["match_type"], d["decision"], d["incident"]) == ("REVOKED_MARKER", "REVIEW", None)
    assert mark(world.client, world.doc, LINE).status_code == 201
    copy = pdf.extract_text(world.client.get(f"/api/documents/{world.doc}/download").content, 50)
    assert len(markers.find_tokens(copy)) == 1


def test_identical_files_show_every_possible_source(world):
    register(world.client, "Aurora, second copy", AURORA)
    found = world.send(world.inbox, "", ("x.pdf", AURORA)).json()["detections"]
    assert {d["document"]["title"] for d in found} == {"Project Aurora brief", "Aurora, second copy"}


def test_similar_text_is_suggested_but_never_alerts(world):
    text = "the jaipur pilot will start on 14 may"
    assert world.send(world.inbox, text).json()["detections"] == []
    [hit] = world.client.post("/api/monitoring/similar", json={"text": text}).json()["candidates"]
    assert hit["document"]["title"] == "Project Aurora brief" and "[REDACTED]" in hit["evidence"]
    assert world.client.post("/api/monitoring/similar", json={"text": "Lunch is at one today."}).json()["candidates"] == []
    assert world.client.get("/api/incidents").json() == []


def test_token_reader_tolerates_what_mail_apps_do_to_text():
    token = markers.new_token()
    for variant in (token.upper(), token.replace("-", "\u2013"), token[:9] + "\u200b" + token[9:], f"May.{token}, ok"):
        assert markers.find_tokens(variant) == [token]
    assert markers.find_tokens(token + "a") == []


def test_other_scripts_survive_marking():
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 100), "本项目于五月开始", fontname="china-s")
        data = doc.tobytes()
    token = markers.new_token()
    copy = pdf.extract_text(pdf.marked_copy(data, [pdf.Placement(0, 0, 0, token)], "t", 5), 5)
    assert "本项目于五月开始 " + token in " ".join(markers.strip_hidden(copy).split())


def test_redaction_picks_dates_and_amounts():
    words = LINE.split()
    assert redact(words, suggest(words)) == "The Jaipur pilot starts on [REDACTED]."
    words = "We may move the Rs 18.4 lakh budget in March 2027".split()
    assert redact(words, suggest(words)) == "We may move the [REDACTED] budget in [REDACTED]"

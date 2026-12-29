"""The second mark: deleting the visible code isn't enough."""
import random

import pypdfium2
import pytest

from app import config
from app.services import markers, pdf

from .conftest import AURORA, LINE


def test_deleting_the_visible_code_still_alerts(world):
    text = world.marked.rsplit(" ", 1)[0]
    assert "GT-" not in text and markers.strip_hidden(text) == LINE
    [d] = world.send(world.inbox, text).json()["detections"]
    assert (d["match_type"], d["decision"], d["carrier"]) == ("MARKER", "ALERT", "HIDDEN")
    [d] = world.send(world.inbox, world.marked).json()["detections"]
    assert d["carrier"] == "VISIBLE"


def test_part_of_the_line_is_enough(world):
    words = world.marked.split()[:-1]
    for part in (words[:2], words[2:], words[1:5]):
        [d] = world.send(world.inbox, " ".join(part)).json()["detections"]
        assert d["carrier"] == "HIDDEN"


def test_retyping_the_line_is_still_a_miss(world):
    assert world.send(world.inbox, LINE).json()["detections"] == []


def test_codes_survive_encoding():
    for _ in range(500):
        token = markers.new_token()
        run = markers.hidden(token)
        assert markers.find(f"a{run}b") == {token: "HIDDEN"}
        assert all(a != b for a, b in zip(run, run[1:]))
    for edge in ("0" * 32, "f" * 32):
        assert markers.find(markers.hidden("GT-" + edge)) == {"GT-" + edge: "HIDDEN"}
    assert markers.find("❤\ufe0f plain emoji \ufe0f\ufe0f") == {}


@pytest.mark.parametrize("name", ["Project_Aurora_brief.pdf", "Lab_4_corrosion_results.pdf", "Northstar_pricing_note.pdf"])
def test_chromes_pdf_engine_copies_both_marks(name):
    data = (config.SAMPLES_DIR / name).read_bytes()
    random.seed(name)
    count, placements, at = len(pdf.words_on(data, 0, 5)), [], 0
    while at + 8 < count:
        placements.append(pdf.Placement(0, at, at + 6, markers.new_token()))
        at += random.randint(8, 20)
    with pypdfium2.PdfDocument(pdf.marked_copy(data, placements, "t", 5)) as doc:
        text = doc[0].get_textpage().get_text_range()
    for p in placements:
        assert text.count(markers.hidden(p.token)) == 2 and p.token in text


def test_built_in_checks_include_the_hidden_mark(world):
    names = [c["input"] for c in world.client.post("/api/validation/run").json()["edge_cases"]]
    assert "Visible code deleted, line pasted" in names


def test_original_carries_no_marks():
    assert markers.find(pdf.extract_text(AURORA, 5)) == {}

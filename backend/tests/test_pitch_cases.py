"""The five validation cases from the submission, through the public API."""
from .conftest import AURORA, LINE


def only(response):
    assert response.status_code == 201
    return response.json()["detections"]


def test_1_unrelated_message_raises_nothing(world):
    assert only(world.send(world.inbox, "Lunch is at one today.")) == []
    assert world.client.get("/api/incidents").json() == []


def test_2_renamed_original_is_caught_by_hash(world):
    [d] = only(world.send(world.inbox, "See attached.", ("lunch_menu.pdf", AURORA)))
    assert (d["match_type"], d["decision"], d["matched_filename"]) == ("FILE_HASH", "ALERT", "lunch_menu.pdf")


def test_3_marked_line_in_shared_inbox_alerts(world):
    [d] = only(world.send(world.inbox, world.marked))
    assert (d["match_type"], d["decision"]) == ("MARKER", "ALERT")
    assert d["document"]["title"] == "Project Aurora brief"
    assert d["evidence"] == "The Jaipur pilot starts on [REDACTED]."
    assert d["incident"]["number"] == 1


def test_4_same_line_in_team_folder_is_only_logged(world):
    [d] = only(world.send(world.folder, world.marked))
    assert (d["match_type"], d["decision"], d["incident"]) == ("MARKER", "LOG_ONLY", None)
    assert world.client.get("/api/incidents").json() == []
    assert "SHARE_ALLOWED" in [e["type"] for e in world.client.get("/api/audit").json()["events"]]


def test_5_line_without_marker_is_a_known_miss(world):
    assert only(world.send(world.inbox, LINE)) == []


def test_built_in_runner_passes_and_leaves_nothing_behind(world):
    before = world.client.get("/api/audit").json()
    result = world.client.post("/api/validation/run").json()
    assert all(c["passed"] for c in result["cases"] + result["edge_cases"])
    assert world.client.get("/api/audit").json() == before
    assert len(world.client.get("/api/documents").json()) == 1

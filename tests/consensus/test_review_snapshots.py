"""Constructed controls for the evidence available at each premise review."""

from apps.consensus import workspace
from apps.consensus.example import fare_trial, source_event
from apps.consensus.workspace import Workspace


def review(profile, state="accepted"):
    return dict(
        type="review", profile=profile, target="p2", state=state, reason="Trial rule"
    )


def test_start_captures_each_review_before_later_entries(tmp_path, monkeypatch):
    event = fare_trial()
    event["entries"].extend(
        [
            review("A", "open"),
            source_event("Register", "First count", "p2"),
            source_event("Survey", "Second count", "p2"),
            source_event("Revision", "Corrected count", "p2", supersedes="s2"),
            review("B"),
            source_event("Update", "Later count", "p2"),
        ]
    )
    monkeypatch.setattr(workspace, "fare_trial", lambda: event)
    ws = Workspace(tmp_path / "trial.jsonl")
    expected = {
        "A": {"p2": {"revision": ws.head, "sources": []}},
        "B": {"p2": {"revision": ws.head, "sources": ["s3", "s4"]}},
    }
    assert ws.debates["q1"].review_snapshots == expected
    assert Workspace(ws.path).debates["q1"].review_snapshots == expected


def test_reassessment_and_inherit_preserve_prior_events(tmp_path):
    ws = Workspace(tmp_path / "trial.jsonl")
    assert ws.debates["q1"].review_snapshots == {"A": {}, "B": {}}
    ws.submit({"base": ws.head, "type": "advance"})
    expected = {}
    for profile in ("A", "B"):
        ws.submit({"base": ws.head, **review(profile)})
        expected[profile] = {"p2": {"revision": ws.head, "sources": ["s2"]}}
    prefix = ws.path.read_bytes()
    ws.submit({"base": ws.head, "type": "advance"})
    assert ws.debates["q1"].review_snapshots == expected
    ws.submit({"base": ws.head, **review("A")})
    expected["A"] = {"p2": {"revision": ws.head, "sources": ["s3"]}}
    assert ws.debates["q1"].review_snapshots == expected
    ws.submit({"base": ws.head, **review("B", "inherit")})
    expected["B"] = {}
    assert ws.debates["q1"].review_snapshots == expected

    raw = ws.path.read_bytes()
    assert raw.startswith(prefix)
    replay = Workspace(ws.path)
    assert replay.debates["q1"].review_snapshots == expected
    assert replay.export() == ws.export()
    reviews = [row["event"] for row in replay.events if row["event"]["type"] == "review"]
    assert reviews == [
        review("A"),
        review("B"),
        review("A"),
        review("B", "inherit"),
    ]
    assert ws.path.read_bytes() == raw

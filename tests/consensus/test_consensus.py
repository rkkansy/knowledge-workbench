"""Workspace integration with local fixtures and a stub model panel."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from apps.consensus import argument_panel
from apps.consensus.workspace import Workspace


@pytest.fixture
def ws(tmp_path):
    return Workspace(tmp_path / "debates.jsonl")


def send(ws, action, **data):
    return ws.submit({"base": ws.head, "type": action, **data})


def test_replay_preserves_initial_case_and_reopened_history(ws):
    first = ws.export()
    initial_bytes = ws.path.read_bytes()
    send(ws, "advance")
    corrected = send(ws, "advance")
    assert [h["outcome"] for h in corrected["history"]] == [
        "open",
        "agreement_for",
        "split",
    ]
    assert [h["reopened"] for h in corrected["history"]] == [False, False, True]
    assert corrected["history"][-1]["changed"] == {"A": ["a2"], "B": ["a2", "a3"]}
    assert ws.path.read_bytes().startswith(initial_bytes)
    assert ws.export()["events"][0] == first["events"][0]
    assert Workspace(ws.path).export() == ws.export()
    fresh = send(ws, "demo")
    assert fresh["stage"] == 0 and fresh["sources"] == first["current"]["sources"]
    assert send(ws, "select", id="q1")["history"] == corrected["history"]


def test_new_question_isolated_and_export_is_a_copy(ws):
    new = send(ws, "new", question="New question?", profiles={"A": "One", "B": "Two"})
    assert new["active"] == "q2" and new["stage"] is None
    assert not (new["arguments"] or new["sources"] or new["premises"])
    text = "Cafe\u0301\r\nA premise."
    send(ws, "premise", text=text)
    assert send(ws, "select", id="q1")["premises"]["p1"]["text"] != text
    send(ws, "select", id="q2")
    exported = ws.export()
    assert exported["events"] == [
        json.loads(line) for line in ws.path.read_bytes().splitlines()
    ]
    assert exported["current"]["premises"]["p1"]["text"] == text
    exported["events"].clear()
    exported["current"]["premises"].clear()
    assert Workspace(ws.path).export() == ws.export()


def test_stale_and_untrusted_events_cannot_change_the_log(ws):
    old = ws.head
    send(ws, "advance")
    before = ws.path.read_bytes()
    with pytest.raises(RuntimeError):
        ws.submit({"base": old, "type": "advance"})
    for event in [
        {"type": "panel", "calls": [{}]},
        {"type": "start"},
        {"type": "new", "profiles": {"A": "Ada", "B": " ada "}, "question": "Test?"},
        {"type": "premise", "text": "Untrusted", "origin": "model"},
    ]:
        with pytest.raises(ValueError):
            ws.submit({"base": ws.head, **event})
    assert ws.path.read_bytes() == before
    assert ws.export() == Workspace(ws.path).export()


def test_simultaneous_writers_cannot_fork_the_chain(ws):
    other = Workspace(ws.path)
    barrier = Barrier(2)

    def submit(client):
        barrier.wait(timeout=5)
        try:
            return send(client, "advance")
        except RuntimeError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, [ws, other]))
    assert results.count(None) == 1
    assert sorted([ws.state()["stage"], other.state()["stage"]]) == [0, 1]
    replay = Workspace(ws.path)
    assert replay.state() in results and len(replay.events) == 2


def test_damaged_and_out_of_order_records_fail_closed(ws):
    send(ws, "advance")
    raw = ws.path.read_bytes()
    for damaged in [raw[:-1], raw.replace(b"Mira", b"Nora"), raw + raw]:
        ws.path.write_bytes(damaged)
        with pytest.raises(ValueError):
            Workspace(ws.path)
        assert ws.path.read_bytes() == damaged


def test_operator_panel_records_raw_data_without_changing_positions(ws, monkeypatch):
    send(ws, "advance")
    before = send(ws, "advance")

    def panel(context, models, *, port):
        assert models == ["fixture"] and port == 11434
        assert [s["id"] for s in context["sources"]] == ["s1", "s3"]
        return [
            {
                "model": "fixture",
                "role": "for",
                "error": "incomplete",
                "response_hex": "0d0a",
            },
            {
                "model": "fixture",
                "role": "against",
                "proposal": {
                    "title": "Capacity concerns",
                    "premises": ["p1"],
                    "direction": "attacks",
                    "warrant": "Additional boardings might lead to crowding.",
                    "objection": "Capacity could also have increased.",
                },
            },
        ]

    monkeypatch.setattr(argument_panel, "run_panel", panel)
    calls = ws.panel(["fixture"], 11434)
    row = ws.export()["events"][-1]
    assert row["origin"] == "model" and row["event"]["calls"] == calls
    assert ws.state()["views"] == before["views"]
    assert ws.state()["calls"]["m1"]["error"] == "incomplete"
    assert "response_hex" not in ws.state()["calls"]["m1"]
    admitted = send(ws, "promote", call="m2")
    assert admitted["arguments"]["a4"]["model_call"] == "m2"
    assert admitted["outcome"] == before["outcome"]
    assert Workspace(ws.path).export() == ws.export()


def test_reuse_pins_current_evidence_and_surfaces_corrections(ws):
    assert ws.state()["cruxes"][0]["id"] == "p2"
    original = send(ws, "advance")
    send(ws, "new", question="Second motion?", profiles={"A": "One", "B": "Two"})
    other = send(ws, "reuse", case="q1", claim="p2")
    assert other["premises"]["p1"]["origin"]["revision"] == original["revision"]
    assert other["sources"]["s1"]["copied_from"] == "q1/s2"
    assert other["sources"]["s1"]["quote"] == original["sources"]["s2"]["quote"]
    assert other["stale"] == [] and other["arguments"] == {}
    assert other["reviews"] == {"A": {}, "B": {}}
    send(ws, "select", id="q1")
    send(ws, "advance")
    previous = send(ws, "select", id="q2")
    assert previous["stale"] == ["p1"] and previous["facts"]["p1"] == "accepted"
    latest = send(ws, "reuse", case="q1", claim="p2")
    assert latest["facts"]["p2"] == "rejected"
    assert latest["sources"]["s2"]["copied_from"] == "q1/s3"
    with pytest.raises(ValueError):
        send(ws, "reuse", case="q2", claim="p1")
    assert Workspace(ws.path).state() == latest


def test_correction_can_change_reasons_without_changing_the_answer(ws):
    for target, state in [("a3", "rejected"), ("a1", "accepted")]:
        send(
            ws,
            "review",
            target=target,
            state=state,
            profile="B",
            reason="Trial criterion",
        )
    send(ws, "advance")
    current = send(ws, "advance")
    assert current["outcome"] == "agreement_for"
    step = current["history"][-1]
    assert step["reopened"]
    assert step["arguments"] == {
        p: {"lost": ["a2"], "gained": [], "retained": ["a1"]} for p in ("A", "B")
    }
    assert current["projection_version"] == "constructed-debate-view-v3"
    assert all(e["version"] == "constructed-debate-v1" for e in ws.export()["events"])
    assert Workspace(ws.path).state() == current


def test_unrelated_evidence_leaves_agreement_in_place(ws):
    send(ws, "advance")
    send(ws, "premise", text="The buses are blue.")
    latest = send(
        ws,
        "source",
        claim="p3",
        direction="supports",
        title="Paint",
        text="Blue buses",
        quote="Blue buses",
    )
    assert latest["outcome"] == "agreement_for"
    assert not latest["history"][-1]["reopened"]
    assert "p3" not in latest["common"]


def test_demo_uses_an_isolated_log(tmp_path, monkeypatch, capsys):
    from apps.consensus import __main__ as cli

    monkeypatch.setattr(cli, "DEFAULT_LOG", tmp_path / "existing.jsonl")
    cli.demo()
    assert not cli.DEFAULT_LOG.exists()
    output = capsys.readouterr().out
    assert "Review the copied premise" in output
    assert "retained A1" in output and "lost A2" in output and "gained A3" in output


def test_indirect_copy_alert_is_prefix_local_and_does_not_change_stale(ws, tmp_path):
    original = send(ws, "advance")
    for parent, claim in [("q1", "p2"), ("q2", "p1")]:
        send(ws, "new", question="Report?", profiles={"A": "One", "B": "Two"})
        copied = send(ws, "reuse", case=parent, claim=claim)
        assert copied["review_notices"] == []
    prefix = tmp_path / "prefix.jsonl"
    prefix.write_bytes(ws.path.read_bytes())

    send(ws, "select", id="q1")
    send(ws, "advance")
    direct = send(ws, "select", id="q2")
    indirect = send(ws, "select", id="q3")
    assert direct["stale"] == ["p1"] and indirect["stale"] == []
    for state in (direct, indirect):
        (notice,) = state["review_notices"]
        assert notice["kind"] == "upstream"
        assert notice["revision"] == original["revision"]
        assert notice["before"][0]["id"] == "q1/s2"
        assert notice["current"][0]["id"] == "q1/s3"
        assert state["sources"]["s1"]["quote"] == original["sources"]["s2"]["quote"]
        assert state["reviews"] == {"A": {}, "B": {}}
    assert notice["paths"] == [["q3/p1", "q2/p1", "q1/p2"]]
    assert indirect == {
        **copied,
        "library": indirect["library"],
        "revision": indirect["revision"],
        "review_notices": [notice],
    }
    assert Workspace(prefix).state() == copied
    assert Workspace(ws.path).state() == indirect


def test_assessment_alerts_clear_separately_without_reopening(ws):
    send(ws, "advance")

    def assess(role, state):
        return send(
            ws, "review", target="p2", profile=role, state=state, reason="Trial"
        )

    revisions = [assess(p, "accepted")["revision"] for p in ("A", "B")]
    current = send(ws, "advance")
    assert not current["history"][-1]["reopened"]
    assert current["common"]["p2"] == "accepted"
    assert current["facts"]["p2"] == "rejected"
    notices = current["review_notices"]
    assert [n["kind"] for n in notices] == ["assessment", "assessment"]
    assert [n["profile"] for n in notices] == ["A", "B"]
    assert [n["revision"] for n in notices] == revisions
    reaffirmed = assess("A", "accepted")
    assert reaffirmed["review_notices"] == notices[1:]
    assert reaffirmed["review_snapshots"]["A"]["p2"]["sources"] == ["s3"]
    latest = assess("B", "inherit")
    assert latest["review_notices"] == []
    assert latest["inputs"]["A"]["p2"] == "accepted"
    assert latest["inputs"]["B"]["p2"] == "rejected"
    assert Workspace(ws.path).state() == latest


def test_missing_copy_parent_reports_incomplete_provenance(ws):
    send(ws, "new", question="Report?", profiles={"A": "One", "B": "Two"})
    send(ws, "reuse", case="q1", claim="p1")
    ws.debates["q2"].premises["p1"]["origin"]["case"] = "q99"
    (notice,) = ws.state()["review_notices"]
    assert notice["kind"] == "incomplete"
    assert notice["before"] == notice["current"] == []

"""Constructed provenance paths for pinned copies and earlier assessments."""

from copy import deepcopy

import pytest

from apps.consensus.correction_review import review_notices
from apps.consensus.example import source_event
from apps.consensus.workspace import Workspace


@pytest.fixture
def ws(tmp_path):
    return Workspace(tmp_path / "fictional.jsonl")


def send(ws, kind, **data):
    ws.submit(dict(type=kind, base=ws.head, **data))
    return ws.head


def copy_to_new(ws, case="q1", claim="p2"):
    send(ws, "new", question="Renew?", profiles={"A": "One", "B": "Two"})
    return send(ws, "reuse", case=case, claim=claim)


def add(ws, claim, supersedes=None):
    source = source_event("Update", "Revised figure", claim, supersedes=supersedes)
    ws.submit(dict(base=ws.head, **source))


def test_one_cause_keeps_both_paths_and_each_pin(ws):
    first = send(ws, "advance")
    second = copy_to_new(ws)
    copy_to_new(ws, "q2", "p1")
    send(ws, "select", id="q1")
    add(ws, "p1", "s1")
    later = ws.head
    send(ws, "select", id="q3")
    send(ws, "reuse", case="q1", claim="p2")
    send(ws, "select", id="q1")
    assert review_notices(ws.debates, "q3") == []
    send(ws, "advance")
    before = deepcopy(ws.debates)
    (notice,) = review_notices(ws.debates, "q3")
    assert ws.debates == before
    assert notice["kind"] == "upstream"
    assert notice["premises"] == ["p1", "p2"]
    assert notice["paths"] == [["q3/p1", "q2/p1", "q1/p2"], ["q3/p2", "q1/p2"]]
    assert notice["path_revisions"] == [[second, first], [later]]
    assert notice["source_paths"] == [["q3/s1", "q2/s1", "q1/s2"], ["q3/s2", "q1/s2"]]
    assert notice["before"][0]["id"] == "q1/s2"
    assert notice["current"][0]["id"] == "q1/s4"
    assert notice["current"][0]["quote"] == ws.debates["q1"].sources["s4"]["quote"]
    assert review_notices(Workspace(ws.path).debates, "q3") == [notice]


def test_retired_copy_only_has_an_inventory_advisory(ws):
    send(ws, "advance")
    copy_to_new(ws)
    add(ws, "p1", "s1")
    send(ws, "select", id="q1")
    send(ws, "reuse", case="q2", claim="p1")
    assert review_notices(ws.debates, "q1") == []
    send(ws, "advance")
    (notice,) = review_notices(ws.debates, "q1")
    assert notice["paths"] == [["q1/p3", "q2/p1", "q1/p2"]]
    assert notice["replacements"] == [["q1/s2", "q1/s4"]]
    assert notice["source_paths"] == []
    assert review_notices(ws.debates, "q2")[0]["source_paths"] == []


def test_empty_pin_and_same_direction_changes_with_an_added_link(ws):
    copy_to_new(ws)
    send(ws, "select", id="q1")
    send(ws, "advance")
    (notice,) = review_notices(ws.debates, "q2")
    assert notice["before"] == notice["source_paths"] == []
    assert [s["id"] for s in notice["current"]] == ["q1/s2"]
    copy_to_new(ws)
    send(ws, "select", id="q1")
    add(ws, "p2")
    (addition,) = review_notices(ws.debates, "q3")
    assert addition["replacements"] == addition["source_paths"] == []
    assert [s["id"] for s in addition["current"]] == ["q1/s2", "q1/s3"]
    add(ws, "p2", "s2")
    add(ws, "p2", "s4")
    (change,) = review_notices(ws.debates, "q3")
    assert change["replacements"] == [["q1/s2", "q1/s4", "q1/s5"]]
    assert change["source_paths"] == [["q3/s1", "q1/s2"]]
    assert [s["id"] for s in change["current"]] == ["q1/s3", "q1/s5"]


def test_review_age_is_local_and_reaffirming_does_not_refresh_a_copy(ws):
    send(ws, "advance")
    copy_to_new(ws)
    review = dict(target="p1", state="accepted", profile="A", reason="Inspect count")
    revision = send(ws, "review", **review)
    send(ws, "select", id="q1")
    send(ws, "advance")
    assert [n["kind"] for n in review_notices(ws.debates, "q2")] == ["upstream"]
    send(ws, "select", id="q2")
    add(ws, "p1")
    upstream, assessment = review_notices(ws.debates, "q2")
    assert assessment["kind"] == "assessment" and assessment["profile"] == "A"
    assert assessment["revision"] == revision
    assert [s["id"] for s in assessment["current"]] == ["q2/s1", "q2/s2"]
    send(ws, "review", **review)
    assert review_notices(ws.debates, "q2") == [upstream]


@pytest.mark.parametrize(
    "damage",
    [
        "missing_case",
        "wrong_claim",
        "bad_revision",
        "missing_source",
        "wrong_copy",
        "wrong_replacement",
        "cycle",
        "bad_quote",
        "missing_id",
    ],
)
def test_inconsistent_trace_never_exports_unrelated_excerpts(ws, damage):
    send(ws, "advance")
    copy_to_new(ws)
    send(ws, "select", id="q1")
    send(ws, "advance")
    source, copy = ws.debates.values()
    pin = copy.premises["p1"]["origin"]
    if damage == "missing_case":
        pin["case"] = "q9"
    elif damage == "wrong_claim":
        pin["claim"] = "p1"
    elif damage == "bad_revision":
        pin["revision"] = "unknown"
    elif damage == "missing_source":
        pin["sources"] = ["s9"]
    elif damage == "wrong_copy":
        copy.sources["s1"]["copied_from"] = "q1/s1"
    elif damage == "wrong_replacement":
        source.sources["s2"]["replaced_by"] = "s1"
    elif damage == "cycle":
        source.premises["p2"]["origin"] = dict(
            case="q2", claim="p1", revision=copy.history[-1]["revision"], sources=["s1"]
        )
        source.sources["s2"]["copied_from"] = "q2/s1"
    elif damage == "missing_id":
        del source.sources["s2"]["id"]
    elif damage == "bad_quote":
        source.sources["s2"]["quote"] = "Unrelated"
    (notice,) = review_notices(ws.debates, "q2")
    assert notice["kind"] == "incomplete"
    assert notice["before"] == notice["current"] == notice["source_paths"] == []


@pytest.mark.parametrize("wrong_pin", ["before_release", "after_replacement"])
def test_a_real_revision_must_match_the_pinned_inventory(ws, wrong_pin):
    before = ws.head
    send(ws, "advance")
    copy_to_new(ws)
    send(ws, "select", id="q1")
    after = send(ws, "advance")
    replayed = Workspace(ws.path)
    pin = replayed.debates["q2"].premises["p1"]["origin"]
    pin["revision"] = before if wrong_pin == "before_release" else after
    (notice,) = review_notices(replayed.debates, "q2")
    assert notice["kind"] == "incomplete"
    assert notice["before"] == notice["current"] == notice["source_paths"] == []


def test_empty_pin_cannot_predate_the_copied_premise(ws):
    before = ws.head
    send(ws, "premise", text="A later premise.")
    copy_to_new(ws, claim="p3")
    assert review_notices(ws.debates, "q2") == []
    ws.debates["q2"].premises["p1"]["origin"]["revision"] = before
    (notice,) = review_notices(ws.debates, "q2")
    assert notice["kind"] == "incomplete"
    assert notice["before"] == notice["current"] == []


def test_grouped_copies_distinguish_an_active_link_from_a_retired_one(ws):
    send(ws, "advance")
    copy_to_new(ws)
    send(ws, "reuse", case="q1", claim="p2")
    add(ws, "p1", "s1")
    send(ws, "select", id="q1")
    send(ws, "advance")
    (notice,) = review_notices(ws.debates, "q2")
    assert notice["kind"] == "upstream"
    assert notice["premises"] == ["p1", "p2"]
    assert notice["paths"] == [["q2/p1", "q1/p2"], ["q2/p2", "q1/p2"]]
    assert notice["source_paths"] == [["q2/s2", "q1/s2"]]
    assert notice["replacements"] == [["q1/s2", "q1/s3"]]

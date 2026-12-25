"""Constructed argument controls only. The two profiles are fictional."""

import hashlib

import pytest

from apps.consensus.engine import NO, OPEN, YES, Debate
from apps.consensus.example import fare_trial, source_event


@pytest.fixture
def trial():
    spec = fare_trial()
    debate = Debate(spec["question"], spec["profiles"], spec["queue"])
    for event in spec["entries"]:
        debate.apply(event)
    return debate


def review(debate, target, state=YES, profile="B"):
    debate.apply(
        dict(
            type="review",
            profile=profile,
            target=target,
            state=state,
            reason="Constructed rule",
        )
    )


def argument(*premises, direction="supports", **options):
    return dict(
        type="argument",
        direction=direction,
        title="Example",
        premises=list(premises),
        warrant="Test rule",
        **options,
    )


def test_fare_trial_revises_the_evidence_and_reopens_agreement(trial):
    before = trial.project()
    assert before["outcome"] == "open"
    assert before["common"] == {"a2": YES}
    assert before["derived_matches"] == {"p1": YES}
    assert before["views"]["B"]["outcomes"]["a3"]["missing"] == ["!p2"]
    crux = next(c for c in before["cruxes"] if c["id"] == "p2")
    assert crux["changed"] == ["B"]
    assert set(crux["affected"]) == {"a2", "a3"}
    assert crux["alternatives"] == {
        YES: {"A": "for", "B": "for"},
        NO: {"A": "for", "B": "against"},
    }
    assert trial.project() == before

    trial.apply({"type": "advance"})
    first = trial.project()
    assert first["outcome"] == "agreement_for"
    assert first["views"]["B"]["outcomes"]["a3"]["blocked"] == ["!p2"]
    assert "a1" not in first["common"]
    trial.apply({"type": "advance"})
    corrected = trial.project()
    assert corrected["outcome"] == "split"
    assert "p2" not in corrected["common"]
    assert corrected["derived_matches"]["p2"] == NO
    assert corrected["views"]["B"]["reasons"]["attacks"] == ["a3"]
    assert corrected["cruxes"] and all(
        c["kind"] == "warrant" for c in corrected["cruxes"]
    )
    assert trial.sources["s2"]["replaced_by"] == "s3"
    assert [s["id"] for s in trial.exposure()["sources"]] == ["s1", "s3"]
    with pytest.raises(ValueError):
        trial.apply({"type": "advance"})


def test_explicit_and_derived_matches_are_disjoint(trial):
    review(trial, "p1", YES, "A")
    assert trial.project()["derived_matches"] == {"p1": YES}
    review(trial, "p1", YES, "B")
    assert trial.project()["common"]["p1"] == YES
    assert not trial.project()["derived_matches"]
    for state in (OPEN, NO):
        review(trial, "p1", state, "A")
        assert "p1" not in trial.project()["common"]
        assert not trial.project()["derived_matches"]
    review(trial, "p1", NO, "B")
    assert trial.project()["common"]["p1"] == NO
    assert trial.project()["facts"]["p1"] == YES
    review(trial, "p1", "inherit", "A")
    review(trial, "p1", "inherit", "B")
    assert "p1" not in trial.project()["common"]
    assert trial.project()["derived_matches"] == {"p1": YES}


def test_duplicate_reports_cannot_outvote_counterevidence(trial):
    body = "More people rode."
    for name in ("Original", "Reprint"):
        trial.apply(source_event(name, body, "p2"))
    assert trial.sources["s2"]["text_sha256"] == trial.sources["s3"]["text_sha256"]
    trial.apply(source_event("Counterclaim", "No increase.", "p2", "attacks"))
    result = trial.project()
    assert result["facts"]["p2"] == "contested"
    assert "p2" not in result["common"]
    assert result["views"]["B"]["stance"] == "open"


def test_explicit_reviews_override_then_return_to_source_state(trial):
    review(trial, "p2", NO)
    review(trial, "a1")
    result = trial.project()
    assert result["views"]["B"]["stance"] == "mixed"
    assert result["outcome"] == OPEN
    assert result["inputs"]["A"]["p2"] == result["facts"]["p2"] == OPEN
    review(trial, "p2", "inherit")
    review(trial, "a1", NO)
    assert trial.project()["views"]["B"]["stance"] == OPEN
    trial.apply({"type": "advance"})
    assert trial.project()["views"]["B"]["stance"] == "for"


def test_joint_premises_and_defense_against_an_undercut(trial):
    trial.apply(argument("p1", "p2"))
    review(trial, "a4")

    def outcomes():
        return trial.project()["views"]["B"]["outcomes"]

    assert outcomes()["a4"]["missing"] == ["p2"]
    trial.apply({"type": "advance"})
    assert outcomes()["a4"]["status"] == "standing"
    trial.apply(argument("p1", direction="attacks", target="a4"))
    review(trial, "a5")
    assert outcomes()["a4"]["status"] == "undercut"
    assert trial.project()["views"]["B"]["reasons"]["attacks"] == []
    trial.apply(argument("p1", direction="attacks", target="a5"))
    review(trial, "a6")
    assert outcomes()["a5"]["attacks"] == ["a6"]
    assert outcomes()["a4"]["status"] == "standing"
    trial.apply({"type": "advance"})
    assert outcomes()["a4"]["blocked"] == ["p2"]


def test_quote_coordinates_are_exact_utf8_bytes(trial):
    quote = "cafe\u0301"
    body = f"🚍\r\n{quote}."
    trial.apply({**source_event("Original", body, "p2"), "quote": quote})
    item = trial.sources["s2"]
    assert item["text_sha256"] == hashlib.sha256(body.encode()).hexdigest()
    assert body.encode()[item["start_byte"] : item["end_byte"]] == quote.encode()
    for invalid in ("café", quote + quote):
        with pytest.raises(ValueError, match="exactly once"):
            trial.apply({**source_event("Invalid", invalid, "p2"), "quote": quote})


@pytest.mark.parametrize(
    "event",
    [
        argument(),
        argument("p9"),
        argument("p1", "!p1"),
        argument("p1", target="a1"),
        argument("p1", direction="attacks", target="a4"),
        source_event("Wrong target", "Report", "p2", supersedes="s1"),
        {
            "type": "review",
            "profile": "A",
            "target": "a1",
            "state": "inherit",
            "reason": "x",
        },
        {"type": "premise", "text": "Example", "approved": True},
    ],
)
def test_invalid_event_leaves_projection_unchanged(trial, event):
    before = trial.project()
    with pytest.raises(ValueError):
        trial.apply(event)
    assert trial.project() == before


def test_model_requires_admission_then_warrant_review(trial):
    proposal = argument("p1")
    del proposal["type"]
    before = trial.project()
    trial.apply(
        {"type": "panel", "calls": [{"proposal": proposal}, {"error": "unavailable"}]}
    )
    assert trial.project() == before
    trial.apply({"type": "promote", "call": "m1"})
    assert trial.arguments["a4"]["model_call"] == "m1"
    assert trial.arguments["a4"]["status"] == "proposed"
    assert trial.project()["views"]["B"]["outcomes"]["a4"]["missing"] == ["warrant"]
    assert "a4" not in [a["id"] for a in trial.exposure()["arguments"]]
    for call in ("m1", "m2"):
        with pytest.raises(ValueError):
            trial.apply({"type": "promote", "call": call})
    review(trial, "a4")
    assert trial.project()["outcome"] == "agreement_for"

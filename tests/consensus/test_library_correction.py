"""Fictional library decision survives a correction copied into a grant."""
from apps.consensus.correction_review import review_notices
from apps.consensus.example import source_event
from apps.consensus.workspace import Workspace


def test_library_visits_still_justify_hours_but_copied_reach_needs_review(tmp_path):
    ws = Workspace(tmp_path / "fictional-library.jsonl")

    def send(kind, **data):
        return ws.submit(dict(type=kind, base=ws.head, **data))

    send("new", question="Keep the library open in the evening?", profiles={"A": "Librarian", "B": "Reviewer"})
    library = ws.active
    send("premise", text="Evening visits increased.")
    send("premise", text="The library reached more distinct visitors.")
    visits = "Evening visits increased from 100 to 120 in the fictional study periods."
    original = "The fictional card register lists 50 distinct visitors before and 60 after."
    correction = "Duplicate cards were removed. The corrected distinct visitor counts are 50 before and 50 after."
    for title, body, claim in [("Visit log", visits, "p1"), ("Card register", original, "p2")]:
        ws.submit(dict(base=ws.head, **source_event(title, body, claim)))
    for number, premise in enumerate(["p1", "p2"], 1):
        send("argument", title=f"Keep hours because of {premise}", direction="supports", premises=[premise], warrant="Either increased visits or increased reach is sufficient.", objection="Check the source counts.")
        for profile in ["A", "B"]:
            send("review", target=f"a{number}", profile=profile, state="accepted", reason="Explicit fictional decision rule.")
    for view in ws.state()["views"].values():
        assert view["reasons"]["supports"] == ["a2", "a1"]

    send("new", question="What should the grant application report?", profiles={"A": "Writer", "B": "Reviewer"})
    grant = ws.active
    send("reuse", case=library, claim="p2")
    pinned_quote = ws.debates[grant].sources["s1"]["quote"]
    assert pinned_quote == original
    assert review_notices(ws.debates, grant) == []

    send("select", id=library)
    ws.submit(dict(base=ws.head, **source_event("Corrected register", correction, "p2", "attacks", "s2")))
    for view in ws.state()["views"].values():
        assert view["stance"] == "for"
        assert view["outcomes"]["a1"]["status"] == "standing"
        assert view["outcomes"]["a2"]["status"] == "blocked"
        assert view["reasons"]["supports"] == ["a1"]

    send("select", id=grant)
    assert ws.debates[grant].sources["s1"]["quote"] == pinned_quote
    (notice,) = review_notices(ws.debates, grant)
    assert notice["kind"] == "upstream"
    assert notice["before"][0]["quote"] == original
    assert notice["current"][0]["quote"] == correction
    assert ws.state()["stale"] == ["p1"]
    reopened = Workspace(ws.path)
    assert reopened.export() == ws.export()
    assert review_notices(reopened.debates, grant) == [notice]

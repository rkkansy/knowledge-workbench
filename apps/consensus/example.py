"""Constructed bus trial and a second use of its rider count."""

from .engine import NO, PROFILES, YES


def source_event(title, body, claim, direction="supports", supersedes=None):
    return dict(
        type="source",
        title=title,
        text=body,
        quote=body,
        claim=claim,
        direction=direction,
        supersedes=supersedes,
    )


def fare_trial():
    """Authored controls. Vary evidence, never rewrite the two decision rules."""
    entries = [
        {"type": "premise", "text": "Weekend boardings increased on the trial routes."},
        {"type": "premise", "text": "More distinct people rode on those routes."},
        source_event(
            "Transit office · Boarding log",
            "On the two trial routes, weekend boardings rose from 1,000 to 1,200 "
            "compared with the same weekends last year.",
            "p1",
        ),
    ]
    for title, direction, required, warrant, objection, positions in [
        (
            "Keep buses free because people took more trips",
            "supports",
            ["p1"],
            "More trips justify renewal even if the same people travel more often.",
            "More trips alone do not establish that the policy reached more people.",
            [YES, NO],
        ),
        (
            "Renew if the service reached more people",
            "supports",
            ["p2"],
            "Reaching more distinct riders is enough to renew the trial.",
            "One person can use several rider IDs.",
            [YES, YES],
        ),
        (
            "End the trial if reach did not grow",
            "attacks",
            ["!p2"],
            "Without more distinct riders the trial misses its renewal criterion.",
            "Existing riders may benefit from being able to travel more often.",
            [NO, YES],
        ),
    ]:
        entries.append(
            dict(
                type="argument",
                title=title,
                direction=direction,
                premises=required,
                warrant=warrant,
                objection=objection,
            )
        )
        target = "a" + str(sum(e["type"] == "argument" for e in entries))
        for profile, state in zip(PROFILES, positions, strict=True):
            entries.append(
                dict(
                    type="review",
                    profile=profile,
                    target=target,
                    state=state,
                    reason="Constructed decision rule for this scenario.",
                )
            )
    return {
        "type": "start",
        "question": "Should weekend buses stay free?",
        "profiles": {"A": "Mira", "B": "Sam"},
        "entries": entries,
        "queue": [
            source_event(
                "Transit office · Rider register",
                "The register lists 600 distinct weekend riders this year and 500 "
                "last year on the two routes, counting each ID as one person.",
                "p2",
            ),
            source_event(
                "Transit office · Corrected register",
                "The first release counted 100 people twice. The revised totals are "
                "500 distinct weekend riders in each year.",
                "p2",
                "attacks",
                "previous_release",
            ),
        ],
    }

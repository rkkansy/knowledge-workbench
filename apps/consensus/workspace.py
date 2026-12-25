"""Run an offline, constructed consensus and argumentation workbench."""

from __future__ import annotations

import fcntl
import json
import os
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from .correction_review import review_notices
from .engine import (
    PROFILES,
    VERSION,
    Debate,
    choice,
    digest,
    encoded,
    fields,
    require,
    text,
)
from .example import fare_trial

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOG = ROOT / "tmp" / "consensus" / "debates.jsonl"
ACTIONS = ("premise", "source", "argument", "review", "advance", "promote", "reuse")


def current_sources(case, claim):
    return {
        k: s
        for k, s in case.sources.items()
        if s["claim"] == claim and not s.get("replaced_by")
    }


def reuse(case, debates, active, event):
    """Explicitly copy one premise and its current passages at a pinned revision."""
    fields(event, ("type", "case", "claim"))
    origin = choice(event["case"], debates)
    require(origin != active, "Choose a different debate")
    other = debates[origin]
    key = choice(event["claim"], other.premises)
    sources = current_sources(other, key)
    case.apply({"type": "premise", "text": other.premises[key]["text"]})
    new_key = f"p{len(case.premises)}"
    case.premises[new_key]["origin"] = {
        "case": origin,
        "claim": key,
        "revision": other.history[-1]["revision"],
        "sources": list(sources),
    }
    for sid, source in sources.items():
        case.add_source(
            {
                "claim": new_key,
                **{k: source[k] for k in ("title", "text", "quote", "direction")},
            }
        )
        case.sources[f"s{len(case.sources)}"]["copied_from"] = f"{origin}/{sid}"
    return f"Copied {origin.upper()} · {key.upper()} as {new_key.upper()}"


def _apply_entry(case, entry, revision):
    """Track the sources available at each explicit premise review during replay."""
    label = case.apply(entry)
    if entry["type"] == "review" and entry["target"] in case.premises:
        snapshots = case.review_snapshots[entry["profile"]]
        target = entry["target"]
        if entry["state"] == "inherit":
            snapshots.pop(target, None)
        else:
            snapshots[target] = {
                "revision": revision,
                "sources": list(current_sources(case, target)),
            }
    return label


def reduce_event(debates, active, event, revision, recorded):
    """Apply to a private copy. Publish only after validation and durable append."""
    kind = event["type"]
    if kind == "select":
        return choice(event["id"], debates), None
    if kind == "start":
        active = f"q{len(debates) + 1}"
        case = Debate(event["question"], event["profiles"], deepcopy(event["queue"]))
        for entry in event["entries"]:
            _apply_entry(case, entry, revision)
        label = "Opened question"
    else:
        case = deepcopy(debates[active])
        label = (
            reuse(case, debates, active, event)
            if kind == "reuse"
            else _apply_entry(case, event, revision)
        )
    case.revision_sizes[revision] = (len(case.premises), len(case.sources))
    view = case.project()
    outcome = view["outcome"]
    standing = {
        role: [
            k
            for k, v in view["views"][role]["outcomes"].items()
            if v["status"] == "standing"
        ]
        for role in PROFILES
    }
    prior = case.history[-1] if case.history else {}
    changes = {}
    for role in PROFILES:
        before = set(prior["standing"][role]) if prior else set()
        after = set(standing[role])
        changes[role] = dict(
            gained=sorted(after - before),
            lost=sorted(before - after),
            retained=sorted(before & after),
        )
    changed = {
        p: sorted(delta["gained"] + delta["lost"]) for p, delta in changes.items()
    }
    # Reconsider a shared conclusion when its supporting argument set changes,
    # even if another argument keeps both hypothetical positions aligned.
    reopened = prior.get("outcome", "").startswith("agreement_") and (
        prior["outcome"] != outcome or any(changed.values())
    )
    case.history.append(
        dict(
            revision=revision,
            recorded_at=recorded,
            label=label,
            outcome=outcome,
            stances={p: v["stance"] for p, v in view["views"].items()},
            standing=standing,
            changed=changed,
            arguments=changes,
            reopened=reopened,
            crux=view["cruxes"][0]["id"] if view["cruxes"] else None,
            reason=event.get("reason"),
        )
    )
    return active, case


class Workspace:
    """One local writer with a hash-linked event log and replayable snapshots."""

    def __init__(self, path: Path):
        self.path = path
        self.debates = {}
        self.events = []
        self.active = None
        self.size = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            with path.open("rb") as stream:
                fcntl.flock(stream, fcntl.LOCK_SH)
                for line in stream:
                    row = json.loads(line)
                    require(encoded(row) + b"\n" == line, "Damaged or incomplete log")
                    self._commit(row, replay=True)
                    self.size += len(line)
        if not self.events:
            self._append(fare_trial(), "fixture")

    @property
    def head(self):
        return self.events[-1]["revision"] if self.events else None

    def _append(self, event, origin):
        body = dict(
            version=VERSION,
            previous=self.head,
            event=deepcopy(event),
            origin=origin,
            recorded_at=datetime.now(UTC).isoformat(),
            available_case=self.active,
        )
        self._commit(dict(body, revision=digest(body)))

    def _commit(self, row, replay=False):
        body = {k: v for k, v in row.items() if k != "revision"}
        require(
            row["previous"] == self.head
            and row["version"] == VERSION
            and row["available_case"] == self.active
            and row["revision"] == digest(body),
            "Event chain mismatch",
        )
        active, case = reduce_event(
            self.debates, self.active, row["event"], row["revision"], row["recorded_at"]
        )
        if not replay:
            line = encoded(row) + b"\n"
            with open(
                self.path, "ab", opener=lambda p, flags: os.open(p, flags, 0o600)
            ) as stream:
                fcntl.flock(stream, fcntl.LOCK_EX)
                if os.fstat(stream.fileno()).st_size != self.size:
                    raise RuntimeError(
                        "Another process changed this log. Restart the workbench."
                    )
                stream.write(line)
                stream.flush()
                os.fsync(stream.fileno())
                self.size += len(line)
        if case is not None:
            self.debates[active] = case
        self.events.append(row)
        self.active = active

    def submit(self, payload):
        if payload.get("base") != self.head:
            raise RuntimeError("Stale revision")
        event = {k: v for k, v in payload.items() if k != "base"}
        action = choice(event.get("type"), (*ACTIONS, "select", "new", "demo"))
        origin = "sandbox"
        if action == "new":
            fields(event, ("type", "question", "profiles"))
            profiles = event["profiles"]
            fields(profiles, PROFILES)
            require(
                text(profiles["A"], 30).strip().casefold()
                != text(profiles["B"], 30).strip().casefold(),
                "Use distinct perspective names",
            )
            event = dict(
                type="start",
                question=text(event["question"], 240),
                profiles=profiles,
                entries=[],
                queue=[],
            )
        elif action == "demo":
            fields(event, ("type",))
            event = fare_trial()
            origin = "fixture"
        elif action == "select":
            fields(event, ("type", "id"))
        elif action == "advance":
            origin = "fixture"
        self._append(event, origin)
        return self.state()

    def panel(self, models, port):
        """Operator-only, opt-in. The browser cannot trigger model calls."""
        from .argument_panel import run_panel

        case = self.debates[self.active]
        calls = run_panel(case.exposure(), models, port=port)
        require(calls, "No calls requested")
        self._append({"type": "panel", "calls": calls}, "model")
        return calls

    def state(self):
        case = self.debates[self.active]
        library = [
            dict(
                case=k,
                claim=pid,
                text=p["text"],
                quotes=[s["quote"] for s in current_sources(other, pid).values()],
            )
            for k, other in self.debates.items()
            if k != self.active
            for pid, p in other.premises.items()
        ]
        stale = []
        for key, premise in case.premises.items():
            origin = premise.get("origin")
            # Keep the v2 direct-copy flag. The review view reports missing links.
            if not isinstance(origin, dict):
                continue
            parent, claim = origin.get("case"), origin.get("claim")
            if not isinstance(parent, str) or parent not in self.debates:
                continue
            other = self.debates[parent]
            if not isinstance(claim, str) or claim not in other.premises:
                continue
            if list(current_sources(other, claim)) != origin.get("sources"):
                stale.append(key)
        return deepcopy(
            dict(
                version=VERSION,
                mode="constructed",
                revision=self.head,
                active=self.active,
                cases={key: d.question for key, d in self.debates.items()},
                library=library,
                stale=stale,
                review_snapshots=case.review_snapshots,
                review_notices=review_notices(self.debates, self.active),
                question=case.question,
                profiles=case.profiles,
                premises=case.premises,
                arguments=case.arguments,
                sources=case.sources,
                reviews=case.reviews,
                calls=case.calls,
                history=case.history,
                next_release=case.queue[0]["title"] if case.queue else None,
                stage=len(case.releases) if case.releases or case.queue else None,
                **case.project(),
            )
        )

    def export(self):
        return dict(version=VERSION, events=deepcopy(self.events), current=self.state())

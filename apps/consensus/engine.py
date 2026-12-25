"""Small, deterministic argument simulator. All perspectives are hypothetical.

The shared argument types are used in proposed status only. Nothing here
authorizes canonical claims, represents human votes or certifies settlement.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from knowledge.arguments import Argument, ArgumentDirection, ArgumentPremise

VERSION = "constructed-debate-v1"
VIEW_VERSION = "constructed-debate-view-v3"
SIDES = ("supports", "attacks")
YES, NO, OPEN = "accepted", "rejected", "open"
REVERSE = {YES: NO, NO: YES}
PROFILES = ("A", "B")
LIMIT = 80


def encoded(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def digest(obj):
    return hashlib.sha256(encoded(obj)).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value, maximum=600):
    require(
        isinstance(value, str) and value.strip() and len(value) <= maximum,
        f"Expected nonempty text up to {maximum} characters",
    )
    return value


def choice(value, options):
    require(isinstance(value, str) and value in options, "Unknown choice or reference")
    return value


def fields(obj, required, optional=()):
    require(
        isinstance(obj, dict)
        and set(required) <= obj.keys() <= set(required) | set(optional),
        "Incomplete or unexpected fields",
    )


def evidence_state(sources):
    signs = {s["direction"] for s in sources}
    if not signs:
        return OPEN
    if len(signs) == 2:
        return "contested"
    return YES if "supports" in signs else NO


@dataclass
class Debate:
    question: str
    profiles: dict
    queue: list
    premises: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)
    arguments: dict = field(default_factory=dict)
    reviews: dict = field(default_factory=lambda: {"A": {}, "B": {}})
    calls: dict = field(default_factory=dict)
    history: list = field(default_factory=list)
    releases: list = field(default_factory=list)
    review_snapshots: dict = field(default_factory=lambda: {p: {} for p in PROFILES})
    # Replay-only bounds on the append-only premise and source dictionaries.
    revision_sizes: dict[str, tuple[int, int]] = field(default_factory=dict)

    def apply(self, event):
        kind = event["type"]
        data = {k: v for k, v in event.items() if k != "type"}
        if kind == "premise":
            fields(data, ["text"])
            require(len(self.premises) < LIMIT, "Premise limit reached")
            key = f"p{len(self.premises) + 1}"
            self.premises[key] = dict(id=key, text=text(data["text"]))
            return f"Added premise {key.upper()}"
        if kind == "source":
            return self.add_source(data)
        if kind == "argument":
            return self.add_argument(data)
        if kind == "review":
            fields(data, ["target", "profile", "state", "reason"])
            target = choice(
                data["target"], self.premises.keys() | self.arguments.keys()
            )
            profile = choice(data["profile"], PROFILES)
            options = [YES, NO, OPEN]
            if target in self.premises:
                options.append("inherit")
            state = choice(data["state"], options)
            text(data["reason"], 2000)
            self.reviews[profile][target] = data
            return f"{self.profiles[profile]} · {target.upper()} · {state}"
        if kind == "advance":
            fields(data, [])
            require(self.queue, "No further releases")
            next_source = self.queue.pop(0)
            if next_source["supersedes"] == "previous_release":
                prior = self.releases[-1]
                next_source["supersedes"] = (
                    None if self.sources[prior].get("replaced_by") else prior
                )
            label = self.apply(next_source)
            self.releases.append(f"s{len(self.sources)}")
            return label
        if kind == "panel":
            for call in data["calls"]:
                key = f"m{len(self.calls) + 1}"
                self.calls[key] = {
                    "id": key,
                    **{
                        k: call.get(k)
                        for k in (
                            "model",
                            "role",
                            "proposal",
                            "error",
                            "model_digest",
                            "started_at",
                        )
                    },
                }
            return f"Recorded {len(data['calls'])} model calls for review"
        if kind == "promote":
            fields(data, ["call"])
            call = self.calls[choice(data["call"], self.calls)]
            require(
                call["proposal"] and not call.get("admitted"), "Proposal unavailable"
            )
            label = self.add_argument(call["proposal"], call["id"])
            call["admitted"] = True
            return label
        raise ValueError("Unknown event")

    def add_source(self, data):
        fields(data, ["title", "text", "quote", "claim", "direction"], ["supersedes"])
        title = text(data["title"], 180)
        body, quote = text(data["text"], 12000), text(data["quote"], 12000)
        start = body.find(quote)
        require(
            start >= 0 and body.rfind(quote) == start, "Quote must occur exactly once"
        )
        claim = choice(data["claim"], self.premises)
        choice(data["direction"], SIDES)
        key = f"s{len(self.sources) + 1}"
        prior = data.get("supersedes")
        if prior is not None:
            old = self.sources[choice(prior, self.sources)]
            require(
                old["claim"] == claim and not old.get("replaced_by"),
                "Only a current source for this premise can be replaced",
            )
            old["replaced_by"] = key
        offset = len(body[:start].encode())
        self.sources[key] = {
            **data,
            "id": key,
            "start_byte": offset,
            "end_byte": offset + len(quote.encode()),
            "text_sha256": hashlib.sha256(body.encode()).hexdigest(),
        }
        return title

    def add_argument(self, data, model_call=None):
        fields(
            data, ["title", "direction", "premises", "warrant"], ["objection", "target"]
        )
        require(len(self.arguments) < LIMIT, "Argument limit reached")
        key = f"a{len(self.arguments) + 1}"
        title = text(data["title"], 180)
        text(data["warrant"], 1200)
        if data.get("objection") != "" and "objection" in data:
            text(data["objection"], 1200)
        direction = choice(data["direction"], SIDES)
        target = data.get("target")
        if target is not None:
            choice(target, self.arguments)
            require(direction == "attacks", "An undercut must challenge an argument")
        refs = data["premises"]
        require(isinstance(refs, list) and 1 <= len(refs) <= 10, "Choose 1–10 premises")
        keys = [choice(text(r).removeprefix("!"), self.premises) for r in refs]
        require(len(set(keys)) == len(keys), "Use each premise only once")
        # A negative literal is an explicit contrary claim, never missing evidence.
        arg = Argument(
            id=key,
            conclusion_claim_id=f"w:{target}" if target else "motion",
            direction=ArgumentDirection(direction),
            premises=tuple(ArgumentPremise(r, i) for i, r in enumerate(refs)),
            warrant_claim_id=f"w:{key}",
        )
        self.arguments[key] = {
            **data,
            "id": arg.id,
            "model_call": model_call,
            "conclusion": arg.conclusion_claim_id,
            "status": arg.status.value,
        }
        return title

    def evidence(self):
        return {
            k: evidence_state(
                s
                for s in self.sources.values()
                if s["claim"] == k and not s.get("replaced_by")
            )
            for k in self.premises
        }

    def exposure(self):
        states = self.evidence()
        return dict(
            question=self.question,
            premises=[
                {**p, "kind": "fact", "state": states[p["id"]]}
                for p in self.premises.values()
            ],
            sources=[
                {k: s[k] for k in ("id", "title", "text", "claim", "direction")}
                for s in self.sources.values()
                if not s.get("replaced_by")
            ],
            arguments=[
                {k: a[k] for k in ("id", "title", "direction", "premises", "warrant")}
                for a in self.arguments.values()
                if not a.get("target") and not a.get("model_call")
            ],
        )

    def evaluate(self, judgments):
        """Backward-only undercuts form a DAG. No attack automatically proves its opposite."""
        defeated_by = {}
        outcomes = {}
        reasons = {s: [] for s in SIDES}
        for key, arg in reversed(self.arguments.items()):
            unmet, unresolved = [], []
            for literal in arg["premises"]:
                state = judgments[literal.removeprefix("!")]
                if literal.startswith("!"):
                    state = REVERSE.get(state, state)
                if state == NO:
                    unmet.append(literal)
                elif state != YES:
                    unresolved.append(literal)
            if judgments[key] == NO:
                unmet.append("warrant")
            elif judgments[key] != YES:
                unresolved.append("warrant")
            defeats = defeated_by.get(key, [])
            if defeats:
                result = "undercut"
            elif unmet:
                result = "blocked"
            elif unresolved:
                result = "waiting"
            else:
                result = "standing"
                if arg.get("target"):
                    defeated_by.setdefault(arg["target"], []).append(key)
                else:
                    reasons[arg["direction"]].append(key)
            outcomes[key] = dict(
                status=result, blocked=unmet, missing=unresolved, attacks=defeats
            )
        pro, con = bool(reasons["supports"]), bool(reasons["attacks"])
        stance = ("mixed" if con else "for") if pro else ("against" if con else "open")
        return dict(stance=stance, outcomes=outcomes, reasons=reasons)

    def project(self):
        facts = self.evidence()
        inputs, views = {}, {}
        for role in PROFILES:
            readings = {**facts, **dict.fromkeys(self.arguments, OPEN)}
            for target, review in self.reviews[role].items():
                if review["state"] != "inherit":
                    readings[target] = review["state"]
            inputs[role] = readings
            views[role] = self.evaluate(readings)
        positions = [v["stance"] for v in views.values()]
        if positions[0] == positions[1] and positions[0] in ("for", "against"):
            outcome = f"agreement_{positions[0]}"
        elif set(positions) == {"for", "against"}:
            outcome = "split"
        else:
            outcome = "open"
        # A match under the source rule can be useful for the simulation.
        # Only a pair of explicit reviews can establish a shared judgment.
        common, derived_matches = {}, {}
        candidates = []
        for key in (*self.premises, *self.arguments):
            left, right = inputs["A"][key], inputs["B"][key]
            if left == right and left in (YES, NO):
                if all(
                    self.reviews[p].get(key, {}).get("state") == left for p in PROFILES
                ):
                    common[key] = left
                else:
                    derived_matches[key] = left
                continue
            # Hold all other inputs fixed. Count changed conclusions separately
            # from arguments gaining or losing standing (including undercuts).
            alternatives = {
                state: {p: self.evaluate({**inputs[p], key: state}) for p in PROFILES}
                for state in (YES, NO)
            }
            positions_if = {
                state: {p: v["stance"] for p, v in variants.items()}
                for state, variants in alternatives.items()
            }
            changed = [
                p for p in PROFILES if positions_if[YES][p] != positions_if[NO][p]
            ]
            affected = [
                a
                for a in self.arguments
                if any(
                    (alternatives[YES][p]["outcomes"][a]["status"] == "standing")
                    != (alternatives[NO][p]["outcomes"][a]["status"] == "standing")
                    for p in PROFILES
                )
            ]
            if affected:
                candidates.append(
                    dict(
                        id=key,
                        kind="premise" if key in facts else "warrant",
                        text=self.premises[key]["text"]
                        if key in facts
                        else self.arguments[key]["warrant"],
                        changed=changed,
                        affected=affected,
                        alternatives=positions_if,
                    )
                )

        def rank(candidate):
            # A switch between for and against is more decisive than becoming open.
            paths = candidate["alternatives"]
            flips = sum(
                {paths[YES][p], paths[NO][p]} == {"for", "against"} for p in PROFILES
            )
            return (
                -flips,
                -len(candidate["changed"]),
                -len(candidate["affected"]),
                candidate["id"],
            )

        candidates.sort(key=rank)
        return dict(
            projection_version=VIEW_VERSION,
            facts=facts,
            inputs=inputs,
            views=views,
            outcome=outcome,
            common=common,
            derived_matches=derived_matches,
            cruxes=candidates,
        )

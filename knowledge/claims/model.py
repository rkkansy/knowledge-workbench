"""Canonical claim identities, relations, and canonicalization decisions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum


class NLILabel(str, Enum):
    ENTAILMENT = "entailment"
    CONTRADICTION = "contradiction"
    NEUTRAL = "neutral"


class Relation(str, Enum):
    """Relation of a candidate claim A to an existing claim B."""

    EQUIVALENT = "equivalent"
    SPECIALIZES = "specializes"
    GENERALIZES = "generalizes"
    CONTRADICTS = "contradicts"
    DISTINCT = "distinct"


class ClaimOrigin(str, Enum):
    NATIVE = "native"
    EXTRACTED = "extracted"


class ClaimAvailability(str, Enum):
    ACTIVE = "active"
    RETRACTED = "retracted"


@dataclass(frozen=True)
class Claim:
    id: str
    text: str
    origin: ClaimOrigin = ClaimOrigin.NATIVE
    availability: ClaimAvailability = ClaimAvailability.ACTIVE

    @staticmethod
    def new(text: str, *, origin: ClaimOrigin = ClaimOrigin.NATIVE) -> Claim:
        return Claim(id=str(uuid.uuid4()), text=text, origin=origin)


@dataclass(frozen=True)
class Verdict:
    existing: Claim
    relation: Relation
    confidence: float
    similarity: float


class Action(str, Enum):
    PROPOSE_MERGE = "propose_merge"
    MERGE = "merge"
    CREATE_WITH_EDGES = "create_with_edges"
    CREATE = "create"


@dataclass
class Decision:
    text: str
    action: Action
    verdicts: list[Verdict] = field(default_factory=list)
    claim: Claim | None = None
    merged_into: Claim | None = None
    edges: list[tuple[Relation, Claim]] = field(default_factory=list)

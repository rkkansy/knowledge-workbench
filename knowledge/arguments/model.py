"""Argument hyperedges, component provenance, and audited durability.

An argument owns an ordered *set* of jointly applied premises.  It never
materializes those premises as independent support edges: doing so would lose
the inference's hypergraph semantics.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import Enum

from knowledge.claims import Authorization, AuthorizationMethod, Extractor
from knowledge.kernel import derive_id
from knowledge.provenance import Passage

_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://knowledge.invalid/arguments")


class ArgumentDirection(str, Enum):
    SUPPORTS = "supports"
    ATTACKS = "attacks"


class ArgumentStatus(str, Enum):
    PROPOSED = "proposed"
    DURABLE = "durable"


class PremiseRole(str, Enum):
    REQUIRED = "required"
    CONTEXT = "context"
    ASSUMPTION = "assumption"
    EVIDENCE = "evidence"


class ComponentKind(str, Enum):
    PREMISE = "premise"
    WARRANT = "warrant"
    CONCLUSION = "conclusion"


class ComponentSource(str, Enum):
    EXPLICIT = "explicit"
    RECONSTRUCTED = "reconstructed"


class ArgumentRelationKind(str, Enum):
    REBUTS = "rebuts"
    UNDERCUTS = "undercuts"


class DurabilitySubject(str, Enum):
    ARGUMENT = "argument"
    RELATION = "relation"


DurabilityMethod = AuthorizationMethod
DurabilityDecision = Authorization


@dataclass(frozen=True)
class ArgumentPremise:
    claim_id: str
    position: int
    role: PremiseRole = PremiseRole.REQUIRED

    def __post_init__(self) -> None:
        if not self.claim_id.strip():
            raise ValueError("premise claim_id is required")
        if self.position < 0:
            raise ValueError("premise position cannot be negative")


@dataclass(frozen=True)
class Argument:
    id: str
    conclusion_claim_id: str
    direction: ArgumentDirection
    premises: tuple[ArgumentPremise, ...]
    warrant_claim_id: str | None = None
    status: ArgumentStatus = ArgumentStatus.PROPOSED
    extractor: Extractor | None = None
    summary: str | None = None

    def __post_init__(self) -> None:
        if not self.conclusion_claim_id.strip():
            raise ValueError("argument conclusion claim_id is required")
        if not self.premises:
            raise ValueError("an argument needs at least one premise")
        positions = [premise.position for premise in self.premises]
        if positions != list(range(len(self.premises))):
            raise ValueError(
                "premises must be ordered at contiguous positions from zero"
            )
        claim_ids = [premise.claim_id for premise in self.premises]
        if len(claim_ids) != len(set(claim_ids)):
            raise ValueError("an argument cannot repeat a premise claim")
        if self.conclusion_claim_id in claim_ids:
            raise ValueError("an argument conclusion cannot also be a premise")
        if self.warrant_claim_id is not None:
            if not self.warrant_claim_id.strip():
                raise ValueError("warrant claim_id cannot be blank")
            if self.warrant_claim_id in {*claim_ids, self.conclusion_claim_id}:
                raise ValueError(
                    "a warrant must be distinct from premises and conclusion"
                )
        if self.summary is not None and not self.summary.strip():
            raise ValueError("argument summary cannot be blank")

    @staticmethod
    def propose(
        *,
        conclusion_claim_id: str,
        direction: ArgumentDirection,
        premises: tuple[ArgumentPremise, ...],
        warrant_claim_id: str | None = None,
        extractor: Extractor | None = None,
        summary: str | None = None,
    ) -> Argument:
        return Argument(
            id=str(uuid.uuid4()),
            conclusion_claim_id=conclusion_claim_id,
            direction=direction,
            premises=premises,
            warrant_claim_id=warrant_claim_id,
            extractor=extractor,
            summary=summary,
        )

    @property
    def component_keys(self) -> set[tuple[ComponentKind, int | None, str]]:
        keys: set[tuple[ComponentKind, int | None, str]] = {
            (ComponentKind.PREMISE, premise.position, premise.claim_id)
            for premise in self.premises
        }
        keys.add((ComponentKind.CONCLUSION, None, self.conclusion_claim_id))
        if self.warrant_claim_id is not None:
            keys.add((ComponentKind.WARRANT, None, self.warrant_claim_id))
        return keys


@dataclass(frozen=True)
class ComponentAttachment:
    """Provenance for one logical component of an argument.

    Explicit components are quotable exact spans. Reconstructed components
    retain a source passage but deliberately carry no quote or offsets.
    """

    id: str
    argument_id: str
    component: ComponentKind
    claim_id: str
    source: ComponentSource
    passage_id: str
    premise_position: int | None = None
    occurrence_id: str | None = None
    start: int | None = None
    end: int | None = None
    text: str | None = None

    def __post_init__(self) -> None:
        if self.component is ComponentKind.PREMISE:
            if self.premise_position is None or self.premise_position < 0:
                raise ValueError("premise attachments require a non-negative position")
        elif self.premise_position is not None:
            raise ValueError("only premise attachments have a premise position")
        if self.source is ComponentSource.EXPLICIT:
            if self.start is None or self.end is None or self.text is None:
                raise ValueError("explicit components require offsets and exact text")
            if not 0 <= self.start < self.end or not self.text:
                raise ValueError("explicit component span must be non-empty")
        elif any(
            value is not None
            for value in (self.occurrence_id, self.start, self.end, self.text)
        ):
            raise ValueError("reconstructed components cannot masquerade as quotes")

    @property
    def component_key(self) -> tuple[ComponentKind, int | None, str]:
        return self.component, self.premise_position, self.claim_id

    @staticmethod
    def explicit(
        *,
        argument_id: str,
        component: ComponentKind,
        claim_id: str,
        passage: Passage,
        start: int,
        end: int,
        premise_position: int | None = None,
        occurrence_id: str | None = None,
    ) -> ComponentAttachment:
        if not 0 <= start < end <= len(passage.text):
            raise ValueError("component offsets are outside the passage")
        text = passage.text[start:end]
        return ComponentAttachment(
            id=derive_id(
                _NAMESPACE,
                "component",
                argument_id,
                component.value,
                str(premise_position),
                claim_id,
                passage.id,
                str(start),
                str(end),
            ),
            argument_id=argument_id,
            component=component,
            claim_id=claim_id,
            source=ComponentSource.EXPLICIT,
            passage_id=passage.id,
            premise_position=premise_position,
            occurrence_id=occurrence_id,
            start=start,
            end=end,
            text=text,
        )

    @staticmethod
    def reconstructed(
        *,
        argument_id: str,
        component: ComponentKind,
        claim_id: str,
        passage_id: str,
        premise_position: int | None = None,
    ) -> ComponentAttachment:
        return ComponentAttachment(
            id=derive_id(
                _NAMESPACE,
                "component",
                argument_id,
                component.value,
                str(premise_position),
                claim_id,
                passage_id,
                "reconstructed",
            ),
            argument_id=argument_id,
            component=component,
            claim_id=claim_id,
            source=ComponentSource.RECONSTRUCTED,
            passage_id=passage_id,
            premise_position=premise_position,
        )


@dataclass(frozen=True)
class ArgumentRelation:
    id: str
    from_argument_id: str
    to_argument_id: str
    kind: ArgumentRelationKind
    passage_id: str
    start: int
    end: int
    text: str
    extractor: Extractor
    occurrence_id: str | None = None
    status: ArgumentStatus = ArgumentStatus.PROPOSED

    def __post_init__(self) -> None:
        if self.from_argument_id == self.to_argument_id:
            raise ValueError("an argument relation cannot be self-referential")
        if not 0 <= self.start < self.end or not self.text:
            raise ValueError("argument relation provenance must be an exact span")

    @staticmethod
    def propose(
        *,
        from_argument_id: str,
        to_argument_id: str,
        kind: ArgumentRelationKind,
        passage: Passage,
        start: int,
        end: int,
        extractor: Extractor,
        occurrence_id: str | None = None,
    ) -> ArgumentRelation:
        if not 0 <= start < end <= len(passage.text):
            raise ValueError("relation offsets are outside the passage")
        return ArgumentRelation(
            id=str(uuid.uuid4()),
            from_argument_id=from_argument_id,
            to_argument_id=to_argument_id,
            kind=kind,
            passage_id=passage.id,
            start=start,
            end=end,
            text=passage.text[start:end],
            extractor=extractor,
            occurrence_id=occurrence_id,
        )


@dataclass(frozen=True)
class DurabilityTransition:
    id: str
    subject: DurabilitySubject
    subject_id: str
    from_status: ArgumentStatus
    to_status: ArgumentStatus
    decision: DurabilityDecision

    def __post_init__(self) -> None:
        if (
            self.from_status is not ArgumentStatus.PROPOSED
            or self.to_status is not ArgumentStatus.DURABLE
        ):
            raise ValueError("the only durability transition is proposed to durable")

    @staticmethod
    def promote(
        subject: DurabilitySubject,
        subject_id: str,
        decision: DurabilityDecision,
    ) -> DurabilityTransition:
        return DurabilityTransition(
            id=derive_id(
                _NAMESPACE,
                "durability",
                subject.value,
                subject_id,
                decision.fingerprint,
            ),
            subject=subject,
            subject_id=subject_id,
            from_status=ArgumentStatus.PROPOSED,
            to_status=ArgumentStatus.DURABLE,
            decision=decision,
        )

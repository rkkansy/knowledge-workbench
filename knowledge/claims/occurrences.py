"""Exact-span observations of canonical claims in source passages.

Occurrences measure prevalence without cloning claim nodes. Their coordinates
are relative to a passage; passage coordinates are relative to a normalized
revision, so every observation composes to one unambiguous source span.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any

from knowledge.hygiene import screen
from knowledge.kernel import derive_id, fingerprint
from knowledge.provenance import Passage, Revision

from .authorization import Authorization, AuthorizationMethod
from .model import Relation

_NAMESPACE = uuid.uuid5(
    uuid.NAMESPACE_URL, "https://knowledge.invalid/claim-occurrences"
)
_FRAGMENT_START = re.compile(
    r"^(although|because|despite|during|except|if|in|of|since|through|to|"
    r"unless|until|when|whereas|while|with|without)\b",
    re.IGNORECASE,
)
_NON_PROPOSITION = re.compile(r"^(#{1,6}\s|[-*+]\s|\d+[.)]\s)|[:;]\s*$")


class OccurrenceStance(str, Enum):
    ASSERTS = "asserts"
    DENIES = "denies"
    QUESTIONS = "questions"
    MENTIONS = "mentions"


@dataclass(frozen=True)
class Extractor:
    name: str
    version: str
    configuration: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.version.strip():
            raise ValueError("extractor name and version are required")
        fingerprint(self.configuration)

    @property
    def fingerprint(self) -> str:
        return fingerprint(
            {
                "name": self.name,
                "version": self.version,
                "configuration": self.configuration,
            }
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "configuration": self.configuration,
            "fingerprint": self.fingerprint,
        }


ConfirmationKind = AuthorizationMethod
Confirmation = Authorization


@dataclass(frozen=True)
class ExtractiveCandidate:
    passage_id: str
    start: int
    end: int
    text: str
    extractor: Extractor
    issues: tuple[str, ...]

    @property
    def clean(self) -> bool:
        return not self.issues

    def reconstruct(self, passage: Passage) -> str:
        if passage.id != self.passage_id:
            raise ValueError("candidate belongs to a different passage")
        if not 0 <= self.start < self.end <= len(passage.text):
            raise ValueError("candidate offsets are outside its passage")
        reconstructed = passage.text[self.start : self.end]
        if reconstructed != self.text:
            raise ValueError("candidate text does not match its passage offsets")
        return reconstructed


def candidate_from_span(
    passage: Passage,
    start: int,
    end: int,
    extractor: Extractor,
) -> ExtractiveCandidate:
    """Build a conservative candidate from one exact contiguous source span."""
    if not 0 <= start < end <= len(passage.text):
        raise ValueError("candidate offsets are outside the passage")
    text = passage.text[start:end]
    issues = list(screen(text).issues)
    if text != text.strip():
        issues.append("boundary_whitespace")
    stripped = text.strip()
    if _FRAGMENT_START.search(stripped) or _NON_PROPOSITION.search(stripped):
        issues.append("fragment")
    return ExtractiveCandidate(
        passage_id=passage.id,
        start=start,
        end=end,
        text=text,
        extractor=extractor,
        issues=tuple(dict.fromkeys(issues)),
    )


@dataclass(frozen=True)
class ClaimOccurrence:
    id: str
    claim_id: str
    passage_id: str
    stance: OccurrenceStance
    start: int
    end: int
    text: str
    extractor: Extractor
    confirmation: Confirmation
    extraction_confidence: float | None = None

    def __post_init__(self) -> None:
        if not 0 <= self.start < self.end:
            raise ValueError("occurrence offsets must describe a non-empty span")
        if self.extraction_confidence is not None and not (
            0.0 <= self.extraction_confidence <= 1.0
        ):
            raise ValueError("extraction_confidence must be between 0 and 1")

    @staticmethod
    def from_candidate(
        claim_id: str,
        candidate: ExtractiveCandidate,
        stance: OccurrenceStance,
        confirmation: Confirmation,
        extraction_confidence: float | None = None,
    ) -> ClaimOccurrence:
        if not candidate.clean:
            raise ValueError(
                "unclean extractive candidate cannot become an occurrence: "
                + ", ".join(candidate.issues)
            )
        occurrence_id = derive_id(
            _NAMESPACE,
            "occurrence",
            claim_id,
            candidate.passage_id,
            stance.value,
            str(candidate.start),
            str(candidate.end),
        )
        return ClaimOccurrence(
            id=occurrence_id,
            claim_id=claim_id,
            passage_id=candidate.passage_id,
            stance=stance,
            start=candidate.start,
            end=candidate.end,
            text=candidate.text,
            extractor=candidate.extractor,
            confirmation=confirmation,
            extraction_confidence=extraction_confidence,
        )

    def reconstruct(self, passage: Passage, revision: Revision) -> str:
        passage.reconstruct(revision)
        if passage.id != self.passage_id:
            raise ValueError("occurrence belongs to a different passage")
        reconstructed = passage.text[self.start : self.end]
        if reconstructed != self.text:
            raise ValueError("occurrence text does not match its passage offsets")
        revision_start = passage.start + self.start
        revision_end = passage.start + self.end
        if revision.substring(revision_start, revision_end) != self.text:
            raise ValueError("occurrence does not compose to its revision span")
        return reconstructed


class ProposalStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


@dataclass(frozen=True)
class RelationProposal:
    id: str
    occurrence_id: str
    from_claim_id: str
    to_claim_id: str
    relation: Relation
    verifier_confidence: float
    similarity: float
    status: ProposalStatus = ProposalStatus.PENDING
    confirmation: Confirmation | None = None

    def __post_init__(self) -> None:
        if self.relation not in {
            Relation.CONTRADICTS,
            Relation.SPECIALIZES,
            Relation.GENERALIZES,
        }:
            raise ValueError("only edge-producing relations can be proposed")
        if self.from_claim_id == self.to_claim_id:
            raise ValueError("a relation proposal cannot be self-referential")
        if not 0.0 <= self.verifier_confidence <= 1.0:
            raise ValueError("verifier_confidence must be between 0 and 1")
        if not -1.0 <= self.similarity <= 1.0:
            raise ValueError("similarity must be between -1 and 1")
        if (self.status is ProposalStatus.PENDING) != (self.confirmation is None):
            raise ValueError("pending proposals have no confirmation; resolved ones do")

    @staticmethod
    def new(
        occurrence_id: str,
        from_claim_id: str,
        to_claim_id: str,
        relation: Relation,
        verifier_confidence: float,
        similarity: float,
    ) -> RelationProposal:
        return RelationProposal(
            id=derive_id(
                _NAMESPACE,
                "relation-proposal",
                occurrence_id,
                from_claim_id,
                to_claim_id,
                relation.value,
            ),
            occurrence_id=occurrence_id,
            from_claim_id=from_claim_id,
            to_claim_id=to_claim_id,
            relation=relation,
            verifier_confidence=verifier_confidence,
            similarity=similarity,
        )

    def resolve(
        self, status: ProposalStatus, confirmation: Confirmation
    ) -> RelationProposal:
        if status is ProposalStatus.PENDING:
            raise ValueError("a relation proposal cannot resolve to pending")
        if self.status is ProposalStatus.PENDING:
            return replace(self, status=status, confirmation=confirmation)
        if self.status is status and self.confirmation == confirmation:
            return self
        raise ValueError("relation proposal is already resolved")

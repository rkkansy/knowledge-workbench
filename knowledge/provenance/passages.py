"""Stable, exact-offset passages derived from normalized document text.

A passage is a coordinate, not merely a piece of text. Repeated wording at two
locations therefore produces two passages, and changing the derivation version
produces a new passage set while every old citation remains resolvable.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from knowledge.kernel import require_sha256

from .documents import Revision
from .identity import passage_id, passage_set_id

PARAGRAPH_DERIVER = "verbatim-paragraphs"
PARAGRAPH_DERIVER_VERSION = "1"


@dataclass(frozen=True)
class PassageDerivation:
    algorithm: str
    version: str
    input_hash: str

    def __post_init__(self) -> None:
        if not self.algorithm.strip() or not self.version.strip():
            raise ValueError("passage derivation algorithm and version are required")
        require_sha256(self.input_hash, "passage derivation input_hash")


@dataclass(frozen=True)
class Passage:
    id: str
    passage_set_id: str
    revision_id: str
    start: int
    end: int
    text: str
    content_hash: str

    def __post_init__(self) -> None:
        if not 0 <= self.start < self.end:
            raise ValueError("passage offsets must describe a non-empty span")
        if not self.text:
            raise ValueError("a passage needs text")
        if hashlib.sha256(self.text.encode("utf-8")).hexdigest() != self.content_hash:
            raise ValueError("passage content_hash does not match its text")

    def reconstruct(self, revision: Revision) -> str:
        if revision.id != self.revision_id:
            raise ValueError("passage belongs to a different revision")
        reconstructed = revision.substring(self.start, self.end)
        if reconstructed != self.text:
            raise ValueError("stored passage text does not match its revision span")
        return reconstructed


@dataclass(frozen=True)
class PassageSet:
    id: str
    revision_id: str
    derivation: PassageDerivation
    passages: tuple[Passage, ...]

    def __post_init__(self) -> None:
        if any(passage.passage_set_id != self.id for passage in self.passages):
            raise ValueError("every passage must belong to its passage set")
        if any(passage.revision_id != self.revision_id for passage in self.passages):
            raise ValueError("every passage must belong to the set's revision")
        locations = [(passage.start, passage.end) for passage in self.passages]
        if locations != sorted(locations) or len(locations) != len(set(locations)):
            raise ValueError("passages must have unique, ordered locations")


def derive_paragraphs(
    revision: Revision,
    *,
    algorithm: str = PARAGRAPH_DERIVER,
    version: str = PARAGRAPH_DERIVER_VERSION,
) -> PassageSet:
    """Split normalized text into non-empty paragraphs without rewriting it."""
    derivation = PassageDerivation(
        algorithm=algorithm,
        version=version,
        input_hash=revision.content_hash,
    )
    set_id = passage_set_id(revision.id, algorithm, version, derivation.input_hash)

    spans: list[tuple[int, int]] = []
    offset = 0
    start: int | None = None
    end: int | None = None
    for line in revision.text.splitlines(keepends=True):
        without_newline = line.rstrip("\r\n")
        if without_newline.strip():
            if start is None:
                start = offset + len(without_newline) - len(without_newline.lstrip())
            end = offset + len(without_newline.rstrip())
        elif start is not None and end is not None:
            spans.append((start, end))
            start = end = None
        offset += len(line)
    if start is not None and end is not None:
        spans.append((start, end))

    passages = []
    for start, end in spans:
        text = revision.substring(start, end)
        passages.append(
            Passage(
                id=passage_id(revision.id, algorithm, version, start, end),
                passage_set_id=set_id,
                revision_id=revision.id,
                start=start,
                end=end,
                text=text,
                content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        )
    return PassageSet(
        id=set_id,
        revision_id=revision.id,
        derivation=derivation,
        passages=tuple(passages),
    )

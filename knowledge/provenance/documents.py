"""Logical documents and their immutable, content-addressed revisions.

The split between the two is the whole point. A document keeps one identity
for as long as the source calls it the same thing; what it said at a moment is
a revision, and revisions never change. An edit therefore adds a revision and
leaves every passage of the old one addressable, so a citation made last year
still resolves to the text that was actually cited.

Currentness is *not* a column on the revision. It is an observed validity
interval in `history`, which is append-only, so a document that is edited and
later reverted produces a second interval over the earlier content rather than
a mutation that erases the gap. Exactly one interval is open at a time.
"""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any

from knowledge.kernel import require_aware, require_sha256

from .identity import document_id, revision_id

#: Normalization identifies its algorithm and version because passage offsets
#: are coordinates *into normalized text*. Without a recorded coordinate
#: system, an offset is a number with no meaning.
NORMALIZER = "unicode-nfc-lf"
NORMALIZER_VERSION = "1"


@dataclass(frozen=True)
class Normalization:
    """What turned raw bytes into the text passages are measured against."""

    tool: str
    version: str
    #: Hash of the raw input, before any transformation. This is what makes
    #: "the document has not changed" checkable without keeping the raw bytes.
    input_hash: str

    def __post_init__(self) -> None:
        if not self.tool.strip() or not self.version.strip():
            raise ValueError("normalization tool and version are required")
        require_sha256(self.input_hash, "normalization input_hash")


def normalize(raw: bytes) -> tuple[str, Normalization]:
    """Decode and normalize source bytes into the passage coordinate system.

    Unicode composition and line endings are normalized because both differ
    between exports of the same document and both shift every offset after the
    point where they differ. Nothing else is touched: this pass must not
    remove, reorder, or reflow content, or passages stop being quotations.
    """
    text = raw.decode("utf-8")
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, Normalization(
        tool=NORMALIZER,
        version=NORMALIZER_VERSION,
        input_hash=hashlib.sha256(raw).hexdigest(),
    )


@dataclass(frozen=True)
class Document:
    """Stable identity for one source document across all of its revisions."""

    id: str
    corpus_id: str
    #: How the corpus names this document over time. Must not depend on the
    #: content, or an edit would create a second document.
    source_key: str
    canonical_url: str | None = None
    title: str | None = None
    author: str | None = None
    language: str | None = None
    published_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.corpus_id.strip():
            raise ValueError("corpus_id is required")
        if not self.source_key.strip():
            raise ValueError("source_key is required for stable identity")
        if self.published_at is not None:
            require_aware(self.published_at, "published_at")

    @staticmethod
    def new(corpus_id: str, source_key: str, **rest: Any) -> Document:
        return Document(
            id=document_id(corpus_id, source_key),
            corpus_id=corpus_id,
            source_key=source_key,
            **rest,
        )


@dataclass(frozen=True)
class Revision:
    """Immutable content-addressed text of one document at one observation."""

    id: str
    document_id: str
    text: str
    content_hash: str
    normalization: Normalization
    first_observed_at: datetime

    def __post_init__(self) -> None:
        if not self.text:
            raise ValueError("a revision needs non-empty normalized text")
        if hashlib.sha256(self.text.encode("utf-8")).hexdigest() != self.content_hash:
            raise ValueError("revision content_hash does not match its text")
        require_aware(self.first_observed_at, "first_observed_at")

    @staticmethod
    def of(
        document_id: str,
        text: str,
        normalization: Normalization,
        observed_at: datetime,
    ) -> Revision:
        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return Revision(
            id=revision_id(document_id, content_hash),
            document_id=document_id,
            text=text,
            content_hash=content_hash,
            normalization=normalization,
            first_observed_at=observed_at,
        )

    def substring(self, start: int, end: int) -> str:
        """The exact span at these coordinates.

        Every citation in the system bottoms out here. Bounds are checked
        rather than clamped: a silently truncated quotation is worse than a
        loud failure, because nothing downstream would notice.
        """
        if not 0 <= start < end <= len(self.text):
            raise ValueError(
                f"span [{start}, {end}) is outside revision {self.id} "
                f"of length {len(self.text)}"
            )
        return self.text[start:end]


@dataclass(frozen=True)
class RevisionPeriod:
    """An interval during which a revision was the observed current content."""

    document_id: str
    revision_id: str
    observed_from: datetime
    observed_to: datetime | None = None

    def __post_init__(self) -> None:
        require_aware(self.observed_from, "observed_from")
        if self.observed_to is not None:
            require_aware(self.observed_to, "observed_to")
            if self.observed_to <= self.observed_from:
                raise ValueError("observed_to must be later than observed_from")

    @property
    def open(self) -> bool:
        return self.observed_to is None


@dataclass(frozen=True)
class RevisionObservation:
    closed: RevisionPeriod | None
    opened: RevisionPeriod | None

    @property
    def changed(self) -> bool:
        return self.opened is not None


def observe_revision(
    current: RevisionPeriod | None,
    *,
    document_id: str,
    revision_id: str,
    observed_at: datetime,
) -> RevisionObservation:
    """Decide the one-open-interval transition for a document observation."""
    require_aware(observed_at, "observed_at")
    if current is not None:
        if not current.open or current.document_id != document_id:
            raise ValueError("current revision period is not open for this document")
        if current.revision_id == revision_id:
            return RevisionObservation(None, None)
        if observed_at <= current.observed_from:
            raise ValueError(
                "a changed revision must be observed after the current one"
            )
    return RevisionObservation(
        closed=(replace(current, observed_to=observed_at) if current else None),
        opened=RevisionPeriod(document_id, revision_id, observed_at),
    )

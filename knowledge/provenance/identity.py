"""Deterministic identifiers for provenance objects.

Identity is derived rather than allocated, and that single decision is what
makes re-ingesting an unchanged source a no-op: the same input produces the
same identifiers, so an insert conflicts with the row already there instead of
creating a second copy of the same observation. Nothing needs to compare texts
or keep an "have I seen this?" side table.

The namespace is fixed forever. Changing it renames every object in the
system, which is a corpus rebuild, not a refactor.
"""

from __future__ import annotations

import uuid

from knowledge.kernel import derive_id

#: Fixed derivation namespace. Derived from a URL rather than written as a
#: magic literal so its provenance is legible, but it is a constant: its value
#: must never change.
NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "https://knowledge.invalid/provenance")


def corpus_id(name: str) -> str:
    """A corpus is identified by its name, which is unique by construction."""
    return derive_id(NAMESPACE, "corpus", name)


def document_id(corpus: str, source_key: str) -> str:
    """Logical document identity: stable across every edit of the document.

    `source_key` is whatever the corpus uses to name the same document over
    time — a canonical URL, a dump path, a platform item key. It must not
    contain the content, or an edit would create a second document.
    """
    return derive_id(NAMESPACE, "document", corpus, source_key)


def revision_id(document: str, content_hash: str) -> str:
    """Revision identity: the document plus what it said."""
    return derive_id(NAMESPACE, "revision", document, content_hash)


def passage_set_id(
    revision: str, derivation: str, version: str, input_hash: str
) -> str:
    """Identity for one reproducible derivation over a revision."""
    return derive_id(
        NAMESPACE, "passage-set", revision, f"{derivation}@{version}", input_hash
    )


def passage_id(
    revision: str, derivation: str, version: str, start: int, end: int
) -> str:
    """Passage identity: revision, derivation algorithm version, and location.

    Location rather than text, because a document may repeat a paragraph
    verbatim and those are two observations, each separately citable. Hashing
    the text would collapse them into one and silently drop a citation target.

    The derivation version is in here so that changing how a document is split
    produces a *different* passage set rather than mutating the existing one.
    Old citations keep resolving; new ones point at the new algorithm.
    """
    return derive_id(
        NAMESPACE,
        "passage",
        revision,
        f"{derivation}@{version}",
        str(start),
        str(end),
    )

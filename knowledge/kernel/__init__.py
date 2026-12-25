"""Small, dependency-free primitives shared by every domain layer.

Domain entities and policies do not belong here; only behavior-free identity,
serialization, and scalar validation helpers may cross every boundary.
"""

from .identity import (
    canonical_json,
    derive_id,
    fingerprint,
    require_aware,
    require_sha256,
)

__all__ = [
    "canonical_json",
    "derive_id",
    "fingerprint",
    "require_aware",
    "require_sha256",
]

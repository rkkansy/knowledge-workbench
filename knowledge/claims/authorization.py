"""One authorization record for every durable claim or argument decision."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from knowledge.kernel import fingerprint, require_aware


class AuthorizationMethod(str, Enum):
    HUMAN = "human"
    BATCH_POLICY = "batch_policy"
    LOGICAL_VERIFIER = "logical_verifier"


@dataclass(frozen=True, init=False)
class Authorization:
    method: AuthorizationMethod
    authority: str
    version: str
    recorded_at: datetime
    configuration: dict[str, Any] = field(default_factory=dict)

    def __init__(
        self,
        method: AuthorizationMethod | None = None,
        authority: str = "",
        version: str = "",
        recorded_at: datetime | None = None,
        configuration: dict[str, Any] | None = None,
        *,
        kind: AuthorizationMethod | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        selected = method if method is not None else kind
        if selected is None:
            raise TypeError("authorization method is required")
        if method is not None and kind is not None and method is not kind:
            raise ValueError("authorization method and kind disagree")
        if recorded_at is None:
            raise TypeError("authorization recorded_at is required")
        if configuration is not None and metadata is not None:
            raise ValueError("use either configuration or metadata, not both")
        values = configuration if configuration is not None else metadata or {}
        object.__setattr__(self, "method", AuthorizationMethod(selected))
        object.__setattr__(self, "authority", authority)
        object.__setattr__(self, "version", version)
        object.__setattr__(self, "recorded_at", recorded_at)
        object.__setattr__(self, "configuration", values)
        self._validate()

    def _validate(self) -> None:
        if not self.authority.strip() or not self.version.strip():
            raise ValueError("authorization authority and version are required")
        require_aware(self.recorded_at, "authorization recorded_at")
        fingerprint(self.configuration)
        if (
            self.method is AuthorizationMethod.LOGICAL_VERIFIER
            and not self.configuration
        ):
            raise ValueError("logical verification requires its configuration")
        if (
            self.method is AuthorizationMethod.BATCH_POLICY
            and self.configuration.get("confirmed") is not True
        ):
            raise ValueError("batch policy must explicitly record confirmed=true")

    @property
    def kind(self) -> AuthorizationMethod:
        return self.method

    @property
    def metadata(self) -> dict[str, Any]:
        return self.configuration

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.as_durability_dict())

    def as_dict(self) -> dict[str, Any]:
        """Occurrence JSON shape retained for stored-data compatibility."""
        return {
            "kind": self.method.value,
            "authority": self.authority,
            "version": self.version,
            "recorded_at": self.recorded_at.isoformat(),
            "metadata": self.configuration,
        }

    def as_durability_dict(self) -> dict[str, Any]:
        """Argument JSON shape retained for identifier compatibility."""
        return {
            "method": self.method.value,
            "authority": self.authority,
            "version": self.version,
            "recorded_at": self.recorded_at.isoformat(),
            "configuration": self.configuration,
        }

    @staticmethod
    def from_dict(value: dict[str, Any]) -> Authorization:
        """Restore either durable JSON shape used before consolidation."""
        method = value.get("method", value.get("kind"))
        configuration = value.get("configuration", value.get("metadata", {}))
        return Authorization(
            method=AuthorizationMethod(method),
            authority=value["authority"],
            version=value["version"],
            recorded_at=datetime.fromisoformat(value["recorded_at"]),
            configuration=configuration,
        )

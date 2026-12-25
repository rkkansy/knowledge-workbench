"""Layer 3 — the argument hypergraph.

Belongs here: arguments as first-class hyperedges with one or more premises, a
conclusion, an optional warrant, attacks between arguments, and the
acceptability and ranking computations over that structure.

Does not belong here: pairwise claim relations, which are layer 2. An argument
exists precisely because a pairwise `supports` edge cannot represent jointly
necessary premises; if something can be said with one edge it is not an
argument.

Ratings and measured persuasive effects are observations and analysis
respectively, not part of the structure itself.
"""

from .model import (
    Argument,
    ArgumentDirection,
    ArgumentPremise,
    ArgumentRelation,
    ArgumentRelationKind,
    ArgumentStatus,
    ComponentAttachment,
    ComponentKind,
    ComponentSource,
    DurabilityDecision,
    DurabilityMethod,
    DurabilitySubject,
    DurabilityTransition,
    PremiseRole,
)

__all__ = [
    "Argument",
    "ArgumentDirection",
    "ArgumentPremise",
    "ArgumentRelation",
    "ArgumentRelationKind",
    "ArgumentStatus",
    "ComponentAttachment",
    "ComponentKind",
    "ComponentSource",
    "DurabilityDecision",
    "DurabilityMethod",
    "DurabilitySubject",
    "DurabilityTransition",
    "PremiseRole",
]

"""OHCA Stage 1 — dual-tree anchoring and physical clustering.

Implements Section 3.4.2 of the paper.

Two anchoring dimensions run in parallel:

* **Logical anchoring** links each mention to its source MSL node through
  ``extracted_from`` relations, inheriting the chapter path, page number and
  document source.
* **Spatial anchoring** matches the candidate seven-level path
  ``LocCand_i`` of a spatially relevant ``StructuralComponent`` mention
  against the standard code ``LocCode(v_p)`` of BPT nodes through the
  weighted hierarchical matching function of Eq. (12).

Each mention is then classified into one of three anchoring states:

``precise``
    a unique component satisfies the high-confidence threshold **and** the
    uniqueness-margin requirement. Precise anchoring assigns the mention to a
    hard physical cluster, prohibits cross-cluster structural fusion, and
    prevents evidence conflicting with an explicitly resolved query location
    from entering the primary evidence set during online retrieval.

``fuzzy``
    the available spatial information is incomplete but the candidate scope
    can still be restricted to a distinguishable BPT neighbourhood. Fuzzily
    anchored mentions participate in fusion only within their soft candidate
    scopes and receive a confidence penalty.

``unanchored``
    the mention cannot be reliably localised. It may still contribute to
    semantic retrieval but cannot independently support a component-specific
    engineering conclusion.

Unresolved high-impact mentions are routed to the exception pool for manual
verification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Mapping, Sequence

from bpt.loccode import (
    DEFAULT_LEVEL_WEIGHTS,
    LocCode,
    uniqueness_margin,
    weighted_match_score,
)


class AnchorState(str, Enum):
    PRECISE = "precise"
    FUZZY = "fuzzy"
    UNANCHORED = "unanchored"


class EntityType(str, Enum):
    STRUCTURAL_COMPONENT = "StructuralComponent"
    DEFECT = "Defect"
    INSPECTION_METRIC = "InspectionMetric"
    AUXILIARY_ENTITY = "AuxiliaryEntity"


#: Entity types that undergo spatial anchoring. ``AuxiliaryEntity`` carries no
#: physical identity and is never anchored (Section 3.4.1).
ANCHORABLE_TYPES = frozenset(
    {EntityType.STRUCTURAL_COMPONENT.value}
)

#: Entity types whose spatial candidates are inherited from a host component
#: rather than inferred independently (Section 3.4.1).
HOST_INHERITING_TYPES = frozenset(
    {EntityType.DEFECT.value, EntityType.INSPECTION_METRIC.value}
)


@dataclass
class Mention:
    """A normalised mention record, Eq. (11).

    ``m_i = <name_i, type_i, desc_i, LocCand_i, tau_i, e_i, leaf_i>``
    """

    mention_id: str
    name: str
    ontology_type: str
    description: str = ""
    loc_cand: LocCode = field(default_factory=LocCode)
    timestamp: str | None = None
    evidence_ids: tuple[str, ...] = ()
    leaf_id: str | None = None
    spatial_conflict: bool = False

    # filled by Stage 1
    anchor_state: AnchorState | None = None
    anchor_node: str | None = None
    anchor_score: float = 0.0
    anchor_margin: float | None = None
    anchor_cluster: str | None = None
    host_mention_id: str | None = None
    high_impact: bool = False

    @property
    def anchorable(self) -> bool:
        return self.ontology_type in ANCHORABLE_TYPES


@dataclass(frozen=True)
class BPTNode:
    """A node of the Bridge Physical Tree."""

    node_id: str
    loc_code: LocCode
    parent: str | None = None
    is_component: bool = True

    def __hash__(self) -> int:  # LocCode is frozen but holds a tuple; fine
        return hash((self.node_id, self.loc_code))


@dataclass
class AnchorThresholds:
    """Anchoring thresholds, selected by grid search on the validation set.

    The values below are *defaults for the code*; the values actually used in
    the paper are reported in the hyperparameter table of Section 4.1.4 and
    should be supplied from configuration.
    """

    tau_high: float = 0.88
    tau_low: float = 0.65
    uniqueness_margin: float = 0.05
    level_weights: tuple[float, ...] = DEFAULT_LEVEL_WEIGHTS
    #: a fuzzy anchor additionally requires at least this many resolved levels
    min_levels_for_fuzzy: int = 2


@dataclass
class AnchorResult:
    mention_id: str
    state: AnchorState
    node_id: str | None
    score: float
    margin: float | None
    candidates: tuple[tuple[str, float], ...] = ()
    reason: str | None = None

    def to_dict(self) -> dict:
        return {
            "mention_id": self.mention_id,
            "state": self.state.value,
            "node_id": self.node_id,
            "score": round(self.score, 4),
            "margin": None if self.margin is None else round(self.margin, 4),
            "n_candidates": len(self.candidates),
            "reason": self.reason,
        }


# --------------------------------------------------------------------------
# Spatial anchoring
# --------------------------------------------------------------------------

def score_candidates(
    mention: Mention,
    nodes: Sequence[BPTNode],
    weights: Sequence[float] = DEFAULT_LEVEL_WEIGHTS,
) -> list[tuple[BPTNode, float, tuple[int, ...]]]:
    """Score every component node against a mention's candidate path.

    Nodes sharing no level with the mention are *not comparable* and are
    dropped: a score of 0.0 from an empty Ω_ip must not be read as a
    confident non-match (see :func:`bpt.loccode.weighted_match_score`).
    """
    out: list[tuple[BPTNode, float, tuple[int, ...]]] = []
    for node in nodes:
        if not node.is_component:
            continue
        score, shared = weighted_match_score(mention.loc_cand, node.loc_code, weights)
        if not shared:
            continue
        out.append((node, score, shared))
    out.sort(key=lambda t: (-t[1], t[0].node_id))
    return out


def anchor_mention(
    mention: Mention,
    nodes: Sequence[BPTNode],
    thresholds: AnchorThresholds | None = None,
) -> AnchorResult:
    """Classify one mention into precise / fuzzy / unanchored."""
    th = thresholds or AnchorThresholds()

    if not mention.anchorable:
        return AnchorResult(
            mention_id=mention.mention_id,
            state=AnchorState.UNANCHORED,
            node_id=None,
            score=0.0,
            margin=None,
            reason=f"type_not_anchorable:{mention.ontology_type}",
        )

    if mention.loc_cand.is_empty():
        return AnchorResult(
            mention_id=mention.mention_id,
            state=AnchorState.UNANCHORED,
            node_id=None,
            score=0.0,
            margin=None,
            reason="no_spatial_candidate",
        )

    scored = score_candidates(mention, nodes, th.level_weights)
    if not scored:
        return AnchorResult(
            mention_id=mention.mention_id,
            state=AnchorState.UNANCHORED,
            node_id=None,
            score=0.0,
            margin=None,
            reason="no_comparable_node",
        )

    best_node, best_score, best_shared = scored[0]
    margin = uniqueness_margin([s for _n, s, _sh in scored])
    cands = tuple((n.node_id, s) for n, s, _sh in scored[:10])

    # A mention whose explicit textual spatial identifier conflicts with the
    # inferred LocCode carries a spatial_conflict flag from Section 3.3.3;
    # this reduces anchoring confidence without discarding the mention.
    effective_score = best_score * (0.9 if mention.spatial_conflict else 1.0)

    # Precise: unique component above tau_high AND uniqueness margin met.
    if (
        effective_score >= th.tau_high
        and margin is not None
        and margin >= th.uniqueness_margin
    ):
        return AnchorResult(
            mention_id=mention.mention_id,
            state=AnchorState.PRECISE,
            node_id=best_node.node_id,
            score=effective_score,
            margin=margin,
            candidates=cands,
        )

    # Fuzzy: above tau_low with enough resolved levels to bound the scope.
    if effective_score >= th.tau_low and len(best_shared) >= th.min_levels_for_fuzzy:
        return AnchorResult(
            mention_id=mention.mention_id,
            state=AnchorState.FUZZY,
            node_id=best_node.node_id,
            score=effective_score,
            margin=margin,
            candidates=cands,
            reason="below_tau_high_or_margin",
        )

    return AnchorResult(
        mention_id=mention.mention_id,
        state=AnchorState.UNANCHORED,
        node_id=None,
        score=effective_score,
        margin=margin,
        candidates=cands,
        reason=(
            "uniqueness_margin_unavailable"
            if margin is None
            else "below_tau_low_or_insufficient_levels"
        ),
    )


# --------------------------------------------------------------------------
# Logical anchoring
# --------------------------------------------------------------------------

def logical_anchor(mention: Mention, msl_to_doc: Mapping[str, str]) -> dict:
    """``extracted_from`` relation from a mention to its source MSL node."""
    return {
        "mention_id": mention.mention_id,
        "relation": "extracted_from",
        "leaf_id": mention.leaf_id,
        "document": msl_to_doc.get(mention.leaf_id or "", None),
    }


# --------------------------------------------------------------------------
# Physical clustering and host inheritance
# --------------------------------------------------------------------------

def apply_anchoring(
    mentions: Sequence[Mention],
    nodes: Sequence[BPTNode],
    thresholds: AnchorThresholds | None = None,
) -> list[AnchorResult]:
    """Anchor every mention and write the state back onto the mention."""
    th = thresholds or AnchorThresholds()
    results: list[AnchorResult] = []
    for m in mentions:
        r = anchor_mention(m, nodes, th)
        m.anchor_state = r.state
        m.anchor_node = r.node_id
        m.anchor_score = r.score
        m.anchor_margin = r.margin
        results.append(r)
    return results


def build_clusters(mentions: Sequence[Mention]) -> dict[str, list[Mention]]:
    """Partition precisely anchored component mentions into hard clusters.

    Defect and InspectionMetric mentions are **not** independently anchored;
    they inherit spatial attributes and cluster membership after their host
    is anchored, through the ``has_defect`` / ``has_metric`` relations
    established during relation extraction (Section 3.3.2).

    ``AuxiliaryEntity`` mentions undergo no spatial anchoring and never join
    a physical cluster.
    """
    clusters: dict[str, list[Mention]] = {}
    by_id = {m.mention_id: m for m in mentions}

    for m in mentions:
        if m.ontology_type == EntityType.STRUCTURAL_COMPONENT.value:
            if m.anchor_state is AnchorState.PRECISE and m.anchor_node:
                m.anchor_cluster = m.anchor_node
                clusters.setdefault(m.anchor_node, []).append(m)
            else:
                m.anchor_cluster = None

    # host inheritance
    for m in mentions:
        if m.ontology_type not in HOST_INHERITING_TYPES:
            continue
        host = by_id.get(m.host_mention_id or "")
        if host is None or host.anchor_cluster is None:
            m.anchor_cluster = None
            continue
        m.anchor_cluster = host.anchor_cluster
        m.anchor_node = host.anchor_node
        m.anchor_state = host.anchor_state
        m.anchor_score = host.anchor_score * 0.9  # confidence penalty
        clusters.setdefault(host.anchor_cluster, []).append(m)

    return clusters


def exception_pool(mentions: Sequence[Mention]) -> list[Mention]:
    """Unresolved high-impact mentions routed to manual verification."""
    return [
        m
        for m in mentions
        if m.high_impact and m.anchor_state is not AnchorState.PRECISE
    ]


def anchoring_distribution(results: Sequence[AnchorResult]) -> dict[str, float]:
    """Share of precise / fuzzy / unanchored — reported in the paper."""
    n = len(results)
    if not n:
        return {"precise": 0.0, "fuzzy": 0.0, "unanchored": 0.0, "total": 0}
    counts = {s.value: 0 for s in AnchorState}
    for r in results:
        counts[r.state.value] += 1
    out = {k: v / n for k, v in counts.items()}
    out["total"] = n
    return out

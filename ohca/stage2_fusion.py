"""OHCA Stage 2 — type-adaptive entity fusion.

Implements Section 3.4.3 and Eq. (13)::

    S_fuse(m_i, m_j) = a*S_sem + b*S_type + g*S_temp + d*S_loc

The coefficients are assigned **per ontology type**:

* ``StructuralComponent`` — lifecycle-stable. Spatial compatibility is
  dominant; temporal compatibility is *not required*.
* ``Defect`` / ``InspectionMetric`` — time-dependent observation states. Host
  consistency and temporal compatibility are **mandatory hard constraints**,
  not weighted terms.
* ``AuxiliaryEntity`` — carries no physical identity; the spatial term is
  omitted and alignment is based on semantic similarity and contextual
  compatibility.

The fusion score is evaluated **only after** the relevant hard constraints
have been satisfied — a high semantic score cannot compensate for conflicting
precise locations or inspection batches. This deliberately reduces
false-positive alignment, because in engineering O&M applications a
false-positive merge is more harmful than retaining duplicate mentions.

Coefficient values below are *defaults for the code*; the values used in the
reported experiments are listed in Supplementary Table S12.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ohca.stage1_anchoring import AnchorState, EntityType, Mention

# --------------------------------------------------------------------------
# Coefficients
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class FusionCoefficients:
    """Coefficients (a, b, g, d) of Eq. (13) for one entity type."""

    alpha: float  # S_sem
    beta: float   # S_type
    gamma: float  # S_temp
    delta: float  # S_loc

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.alpha, self.beta, self.gamma, self.delta)

    def normalised(self) -> FusionCoefficients:
        total = self.alpha + self.beta + self.gamma + self.delta
        if total <= 0:
            return self
        return FusionCoefficients(
            self.alpha / total, self.beta / total,
            self.gamma / total, self.delta / total,
        )


#: Default coefficients. Each row sums to 1.00 so that S_fuse stays in [0, 1].
DEFAULT_COEFFICIENTS: dict[str, FusionCoefficients] = {
    EntityType.STRUCTURAL_COMPONENT.value: FusionCoefficients(0.35, 0.25, 0.00, 0.40),
    EntityType.DEFECT.value: FusionCoefficients(0.25, 0.20, 0.35, 0.20),
    EntityType.INSPECTION_METRIC.value: FusionCoefficients(0.25, 0.20, 0.35, 0.20),
    EntityType.AUXILIARY_ENTITY.value: FusionCoefficients(0.60, 0.40, 0.00, 0.00),
}

#: Entity types for which temporal compatibility is a hard constraint.
TEMPORAL_HARD_CONSTRAINT = frozenset(
    {EntityType.DEFECT.value, EntityType.INSPECTION_METRIC.value}
)

#: Entity types for which host consistency is a hard constraint.
HOST_HARD_CONSTRAINT = frozenset(
    {EntityType.DEFECT.value, EntityType.INSPECTION_METRIC.value}
)

#: Entity types whose fusion requires the same precise physical cluster.
SPATIAL_HARD_CONSTRAINT = frozenset({EntityType.STRUCTURAL_COMPONENT.value})


@dataclass(frozen=True)
class FusionThresholds:
    """Threshold on S_fuse above which two mentions are merged."""

    structural: float = 0.80
    defect: float = 0.80
    metric: float = 0.80
    auxiliary: float = 0.75

    def for_type(self, ontology_type: str) -> float:
        return {
            EntityType.STRUCTURAL_COMPONENT.value: self.structural,
            EntityType.DEFECT.value: self.defect,
            EntityType.INSPECTION_METRIC.value: self.metric,
            EntityType.AUXILIARY_ENTITY.value: self.auxiliary,
        }.get(ontology_type, 0.80)


# --------------------------------------------------------------------------
# Component similarity terms
# --------------------------------------------------------------------------

def s_sem(m_i: Mention, m_j: Mention, similarity: float | None = None) -> float:
    """Semantic similarity S_sem.

    ``similarity`` must be supplied by the caller (embedding cosine, or a
    lexical proxy in tests). If omitted, a deterministic name/description
    overlap proxy is used so that the module stays dependency-free; this
    proxy must not be used for the reported results.
    """
    if similarity is not None:
        return max(0.0, min(1.0, float(similarity)))
    a = set((m_i.name + " " + m_i.description).casefold().split())
    b = set((m_j.name + " " + m_j.description).casefold().split())
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def s_type(m_i: Mention, m_j: Mention) -> float:
    """Ontological type compatibility S_type."""
    return 1.0 if m_i.ontology_type == m_j.ontology_type else 0.0


def s_temp(m_i: Mention, m_j: Mention) -> float:
    """Temporal compatibility S_temp.

    1.0 for an identical normalised timestamp, 0.0 otherwise. The paper keeps
    batch isolation as a hard constraint, so this term never needs to
    interpolate between batches.
    """
    if m_i.timestamp is None or m_j.timestamp is None:
        return 0.0
    return 1.0 if m_i.timestamp == m_j.timestamp else 0.0


def s_loc(m_i: Mention, m_j: Mention) -> float:
    """Spatial compatibility S_loc.

    Precise anchors on the same BPT node give 1.0; two precise anchors on
    different nodes give 0.0 (and are blocked by a hard constraint before
    this term is ever reached); fuzzy anchors give a reduced score.
    """
    if m_i.anchor_node and m_j.anchor_node and m_i.anchor_node == m_j.anchor_node:
        if m_i.anchor_state is AnchorState.PRECISE and m_j.anchor_state is AnchorState.PRECISE:
            return 1.0
        return 0.6
    if m_i.anchor_cluster and m_i.anchor_cluster == m_j.anchor_cluster:
        return 0.6
    return 0.0


# --------------------------------------------------------------------------
# Hard constraints
# --------------------------------------------------------------------------

def hard_constraints_satisfied(m_i: Mention, m_j: Mention) -> tuple[bool, str | None]:
    """Check the hard constraints that gate Eq. (13).

    Returns ``(ok, reason)``. A failing reason is reported so that the
    exception pool and the ablation analysis can attribute blocked merges.
    """
    t = m_i.ontology_type

    if s_type(m_i, m_j) == 0.0:
        return False, "type_mismatch"

    if t in SPATIAL_HARD_CONSTRAINT:
        # Structural components merge only inside one physical cluster.
        if m_i.anchor_state is AnchorState.PRECISE and m_j.anchor_state is AnchorState.PRECISE:
            if m_i.anchor_node != m_j.anchor_node:
                return False, "cross_cluster_merge_blocked"
        elif m_i.anchor_cluster is None or m_i.anchor_cluster != m_j.anchor_cluster:
            return False, "cluster_mismatch"

    if t in HOST_HARD_CONSTRAINT:
        if m_i.anchor_cluster is None or m_i.anchor_cluster != m_j.anchor_cluster:
            return False, "host_mismatch"
        if m_i.host_mention_id != m_j.host_mention_id:
            return False, "host_entity_mismatch"

    if t in TEMPORAL_HARD_CONSTRAINT:
        if m_i.timestamp is None or m_j.timestamp is None:
            return False, "timestamp_missing"
        if m_i.timestamp != m_j.timestamp:
            return False, "batch_isolation"

    return True, None


# --------------------------------------------------------------------------
# Fusion score
# --------------------------------------------------------------------------

def fusion_score(
    m_i: Mention,
    m_j: Mention,
    similarity: float | None = None,
    coefficients: Mapping[str, FusionCoefficients] | None = None,
) -> tuple[float, dict[str, float]]:
    """Eq. (13). Returns ``(score, terms)``.

    The caller must have verified :func:`hard_constraints_satisfied` first;
    this function does not re-check them, so that the score can be inspected
    for diagnostics.
    """
    coefs = (coefficients or DEFAULT_COEFFICIENTS).get(
        m_i.ontology_type, DEFAULT_COEFFICIENTS[EntityType.AUXILIARY_ENTITY.value]
    )
    terms = {
        "S_sem": s_sem(m_i, m_j, similarity),
        "S_type": s_type(m_i, m_j),
        "S_temp": s_temp(m_i, m_j),
        "S_loc": s_loc(m_i, m_j),
    }
    score = (
        coefs.alpha * terms["S_sem"]
        + coefs.beta * terms["S_type"]
        + coefs.gamma * terms["S_temp"]
        + coefs.delta * terms["S_loc"]
    )
    return score, terms


def should_merge(
    m_i: Mention,
    m_j: Mention,
    similarity: float | None = None,
    thresholds: FusionThresholds | None = None,
    coefficients: Mapping[str, FusionCoefficients] | None = None,
) -> tuple[bool, float, str | None]:
    """Decide whether two mentions fuse into one canonical entity."""
    th = thresholds or FusionThresholds()
    ok, reason = hard_constraints_satisfied(m_i, m_j)
    if not ok:
        return False, 0.0, reason
    score, _terms = fusion_score(m_i, m_j, similarity, coefficients)
    if score >= th.for_type(m_i.ontology_type):
        return True, score, None
    return False, score, "below_fusion_threshold"


# --------------------------------------------------------------------------
# Cluster-level fusion
# --------------------------------------------------------------------------

def fuse_within_cluster(
    mentions: Sequence[Mention],
    similarities: Mapping[tuple[str, str], float] | None = None,
    thresholds: FusionThresholds | None = None,
    coefficients: Mapping[str, FusionCoefficients] | None = None,
) -> tuple[list[list[Mention]], list[dict]]:
    """Single-linkage fusion inside one physical cluster.

    Returns ``(groups, blocked)`` where ``groups`` is a list of canonical
    entity groups and ``blocked`` records every pair rejected by a hard
    constraint, with the reason.
    """
    sims = similarities or {}
    n = len(mentions)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    blocked: list[dict] = []
    for i in range(n):
        for j in range(i + 1, n):
            a, b = mentions[i], mentions[j]
            key = (a.mention_id, b.mention_id)
            key_rev = (b.mention_id, a.mention_id)
            sim = sims.get(key, sims.get(key_rev))
            merge, score, reason = should_merge(a, b, sim, thresholds, coefficients)
            if merge:
                union(i, j)
            elif reason not in (None, "below_fusion_threshold"):
                blocked.append(
                    {
                        "a": a.mention_id,
                        "b": b.mention_id,
                        "reason": reason,
                        "score": round(score, 4),
                    }
                )

    groups: dict[int, list[Mention]] = {}
    for i, m in enumerate(mentions):
        groups.setdefault(find(i), []).append(m)
    return list(groups.values()), blocked

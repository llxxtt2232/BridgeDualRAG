"""Dual-stream anchor probing (Section 3.5.2, Eqs. 17-19).

**Semantic stream.** ``Q_sem`` is encoded as a dense vector to retrieve the
top-``K_s`` most relevant MSL nodes in ``T_sem``. Within each activated
subgraph, entity-level routing retains only entities exceeding a similarity
threshold (Eq. 17). This "MSL container recall - local entity routing"
procedure refines document-level relevance into entity-level anchors while
preserving section context.

**Physical stream.** The spatial constraint ``L_Q`` acts as a query-side
candidate and is matched against ``LocCode(v_p)`` of ``T_phy`` nodes via
hierarchical matching, yielding a located node set at three possible
granularities: a direct leaf-node hit, a homogeneous component set, or a
bounded topological neighbourhood. The located nodes then recall associated
entities through ``anchored_to`` edges (Eq. 18). If the temporal constraint
is non-empty, these entities are filtered by target inspection batches.

**Initial anchor set.** ``A_init = A_sem ∪ A_phy`` (Eq. 19). Entities in the
intersection satisfy both semantic relevance and spatial consistency and
therefore receive higher expansion priority; single-stream entities act as
supplementary anchors that also enter the constrained multi-hop expansion.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from bpt.loccode import LocCode, weighted_match_score
from ohca.stage1_anchoring import BPTNode


@dataclass
class RetrievalThresholds:
    """Thresholds for dual-stream probing; see the hyperparameter table."""

    top_k_s: int = 10
    tau_sem: float = 0.60
    level_weights: tuple[float, ...] = (1.0, 0.9, 0.9, 0.8, 1.0, 0.9, 0.6)
    #: minimum Eq. (12) score for a BPT node to be considered located
    tau_loc: float = 0.65


@dataclass
class AnchorSets:
    a_sem: set[str] = field(default_factory=set)
    a_phy: set[str] = field(default_factory=set)
    located_nodes: list[str] = field(default_factory=list)
    granularity: str = "none"   # leaf | component_set | neighbourhood | none

    @property
    def a_init(self) -> set[str]:
        """Eq. (19)."""
        return self.a_sem | self.a_phy

    @property
    def intersection(self) -> set[str]:
        """Entities satisfying both streams; these get higher priority."""
        return self.a_sem & self.a_phy

    def priority(self, entity_id: str) -> int:
        return 2 if entity_id in self.intersection else (1 if entity_id in self.a_init else 0)


def semantic_stream(
    q_sem_vector,
    msl_ids: Sequence[str],
    entity_ids_by_msl: Mapping[str, Sequence[str]],
    entity_vectors: Mapping[str, object],
    thresholds: RetrievalThresholds | None = None,
) -> set[str]:
    """Eq. (17): MSL container recall followed by local entity routing."""
    th = thresholds or RetrievalThresholds()
    scored = []
    for msl_id in msl_ids:
        vec = entity_vectors.get(f"msl::{msl_id}")
        if vec is None:
            continue
        scored.append((msl_id, _cosine(q_sem_vector, vec)))
    scored.sort(key=lambda kv: -kv[1])
    activated = [m for m, _s in scored[: th.top_k_s]]

    anchors: set[str] = set()
    for msl_id in activated:
        for eid in entity_ids_by_msl.get(msl_id, ()):
            vec = entity_vectors.get(eid)
            if vec is None:
                continue
            if _cosine(q_sem_vector, vec) >= th.tau_sem:
                anchors.add(eid)
    return anchors


def physical_stream(
    l_q: LocCode,
    nodes: Sequence[BPTNode],
    anchored_entities: Mapping[str, Sequence[str]],
    thresholds: RetrievalThresholds | None = None,
    batches: set[str] | None = None,
    entity_batches: Mapping[str, str] | None = None,
) -> tuple[set[str], list[str], str]:
    """Eq. (18): locate BPT nodes then recall entities through ``anchored_to``.

    Returns ``(entities, located_node_ids, granularity)``.
    """
    th = thresholds or RetrievalThresholds()
    scored: list[tuple[BPTNode, float, tuple[int, ...]]] = []
    for node in nodes:
        if not node.is_component:
            continue
        score, shared = weighted_match_score(l_q, node.loc_code, th.level_weights)
        if not shared or score < th.tau_loc:
            continue
        scored.append((node, score, shared))
    scored.sort(key=lambda t: (-t[1], t[0].node_id))

    if not scored:
        return set(), [], "none"

    # granularity is determined by how many levels the query resolved
    resolved = l_q.specificity()
    if resolved >= 6:
        granularity = "leaf"
        located = [scored[0][0]]
    elif resolved >= 3:
        granularity = "component_set"
        located = [n for n, _s, _sh in scored]
    else:
        granularity = "neighbourhood"
        located = [n for n, _s, _sh in scored]

    entities: set[str] = set()
    for node in located:
        for eid in anchored_entities.get(node.node_id, ()):
            if batches is not None and entity_batches is not None:
                if entity_batches.get(eid) not in batches:
                    continue
            entities.add(eid)
    return entities, [n.node_id for n in located], granularity


def _cosine(a, b) -> float:
    """Cosine similarity for sequence-like vectors."""
    if a is None or b is None:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0

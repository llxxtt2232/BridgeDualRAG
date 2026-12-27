"""Constrained multi-hop reasoning and topology-aware re-ranking (§3.5.3).

Expansion from the seed set ``A_init`` over ``G_MM`` is governed by three
hard semantic-topological constraints:

* **Spatial Consistency (C_phy)** — all entities along a candidate path reside
  within the target physical cluster or a topologically valid spatial
  neighbourhood defined by the BPT.
* **Temporal Validity (C_temp)** — all observation entities along the path
  fall strictly within the queried time interval or specified inspection
  batch.
* **Ontological Compliance (C_onto)** — every predicate transition strictly
  conforms to the predefined graph schema ``S``, verifying domain-specific
  typing compatibility between connected head and tail entities.

Eq. (20)::

    P_Q = {p | start(p) in A_init, 2 <= |p| <= h,
           C_phy(p, L_Q) and C_temp(p, T_Q) and C_onto(p, S)}

where ``|p|`` is the number of relational hops and ``h`` is the hop limit.

A coarse-to-fine re-ranking scheme then prunes: a bi-encoder computes
query-path dense similarities for high-throughput pruning, and a cross-encoder
evaluates fine-grained relevance on the retained subset (Eq. 21). The top-M
paths form the core reasoning skeleton; atomic evidence linked to them is
gathered (Eq. 22) and re-ranked by the same pipeline to yield the top-N core
evidence set. Eq. (23) returns the paired output ``(P_top_M, E_top_N)``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass


@dataclass
class GraphEdge:
    head: str
    predicate: str
    tail: str
    evidence_id: str | None = None


@dataclass
class MultiHopThresholds:
    """Hop limit and re-ranking depths; see the hyperparameter table."""

    #: h of Eq. (20). The paper fixes h = 3 for all main experiments.
    h: int = 3
    min_hops: int = 2
    top_m: int = 8
    top_n: int = 12


@dataclass
class Path:
    nodes: tuple[str, ...]
    edges: tuple[GraphEdge, ...]

    @property
    def hops(self) -> int:
        return len(self.edges)


def c_phy(path: Path, allowed_clusters: set[str], entity_cluster: Mapping[str, str]) -> bool:
    """Spatial Consistency: every entity inside the target scope."""
    if not allowed_clusters:
        return True
    return all(entity_cluster.get(n) in allowed_clusters for n in path.nodes)


def c_temp(path: Path, allowed_batches: set[str] | None, entity_batch: Mapping[str, str]) -> bool:
    """Temporal Validity: observation entities inside the queried window."""
    if not allowed_batches:
        return True
    for n in path.nodes:
        b = entity_batch.get(n)
        if b is not None and b not in allowed_batches:
            return False
    return True


def c_onto(
    path: Path,
    schema: Mapping[str, set[str]],
    entity_type: Mapping[str, str] | None = None,
) -> bool:
    """Ontological Compliance: every predicate transition matches the schema.

    ``schema`` maps a predicate to the set of ``"HeadType->TailType"`` pairs
    it admits, for example::

        {"has_defect": {"StructuralComponent->Defect"},
         "observed_at": {"Defect->AuxiliaryEntity",
                         "InspectionMetric->AuxiliaryEntity"}}

    ``entity_type`` maps an entity id to its ontology type. When it is
    omitted the typing check is skipped and only predicate existence is
    verified — which is weaker, and must not be used for the reported
    results.
    """
    types = entity_type or {}
    for e in path.edges:
        allowed = schema.get(e.predicate)
        if allowed is None:
            return False
        if not types:
            continue
        head_type = types.get(e.head)
        tail_type = types.get(e.tail)
        if head_type is None or tail_type is None:
            return False
        if f"{head_type}->{tail_type}" not in allowed:
            return False
    return True


def enumerate_paths(
    adjacency: Mapping[str, Sequence[GraphEdge]],
    seeds: Iterable[str],
    thresholds: MultiHopThresholds | None = None,
    allowed_clusters: set[str] | None = None,
    entity_cluster: Mapping[str, str] | None = None,
    allowed_batches: set[str] | None = None,
    entity_batch: Mapping[str, str] | None = None,
    schema: Mapping[str, set[str]] | None = None,
    entity_type: Mapping[str, str] | None = None,
) -> list[Path]:
    """Depth-limited enumeration of constraint-satisfying paths (Eq. 20)."""
    th = thresholds or MultiHopThresholds()
    ec = entity_cluster or {}
    eb = entity_batch or {}
    out: list[Path] = []

    def _walk(start: str, nodes: tuple[str, ...], edges: tuple[GraphEdge, ...]) -> None:
        if len(edges) >= th.min_hops:
            p = Path(nodes, edges)
            if c_phy(p, allowed_clusters or set(), ec) and c_temp(p, allowed_batches, eb):
                if schema is None or c_onto(p, schema, entity_type):
                    out.append(p)
        if len(edges) >= th.h:
            return
        for e in adjacency.get(nodes[-1], ()):
            if e.tail in nodes:           # no cycles
                continue
            _walk(start, nodes + (e.tail,), edges + (e,))

    for s in seeds:
        _walk(s, (s,), ())
    return out


def linearise(path: Path) -> str:
    """``text(p_k)`` of Eq. (21): ordered entities and relations as text."""
    parts = []
    for i, e in enumerate(path.edges):
        parts.append(f"{path.nodes[i]} -[{e.predicate}]-> {e.tail}")
    return " ; ".join(parts)


def rerank_paths(
    paths: Sequence[Path],
    bi_encoder_scores: Mapping[int, float],
    cross_encoder_scores: Mapping[int, float],
    thresholds: MultiHopThresholds | None = None,
) -> list[Path]:
    """Coarse-to-fine: bi-encoder prunes, cross-encoder orders."""
    th = thresholds or MultiHopThresholds()
    coarse = sorted(range(len(paths)), key=lambda i: -bi_encoder_scores.get(i, 0.0))
    keep = coarse[: max(th.top_m * 3, th.top_m)]
    fine = sorted(keep, key=lambda i: -cross_encoder_scores.get(i, 0.0))
    return [paths[i] for i in fine[: th.top_m]]


def gather_evidence(
    paths: Sequence[Path],
    entity_evidence: Mapping[str, Sequence[str]],
    edge_evidence: Mapping[tuple[str, str, str], Sequence[str]],
    thresholds: MultiHopThresholds | None = None,
) -> list[str]:
    """Eq. (22): collect atomic evidence linked to the core paths."""
    th = thresholds or MultiHopThresholds()
    out: list[str] = []
    seen: set[str] = set()
    for p in paths:
        for n in p.nodes:
            for eid in entity_evidence.get(n, ()):
                if eid not in seen:
                    seen.add(eid)
                    out.append(eid)
        for e in p.edges:
            for eid in edge_evidence.get((e.head, e.predicate, e.tail), ()):
                if eid not in seen:
                    seen.add(eid)
                    out.append(eid)
    return out[: max(th.top_n * 3, th.top_n)]

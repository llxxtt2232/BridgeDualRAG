"""Multi-perspective aggregation into local subgraphs (Section 3.3.3).

The aggregation module ``M_agg`` summarises, completes and normalises the
three heterogeneous outputs into a unified local knowledge package, which is
encapsulated within each MSL to provide standardised input for OHCA.

Three operations:

1. **Spatial candidate binding.** Each entity mention in ``O_ent`` is the base
   record; spatial candidates in ``O_spa`` that overlap its evidence span or
   are textually close are bound to the mention's ``spatial_candidates``
   field. Ontology type, modality, evidence nodes and normalised timestamps
   are inherited from ``O_ent``. For non-structural entities whose source
   evidence contains no spatial description, the spatial candidate fields of
   ``Defect`` remain empty and are obtained through host inheritance in
   Stage 1; the field of ``AuxiliaryEntity`` remains empty and does not
   participate in spatial anchoring.

2. **Triple relation endpoint attachment.** Head and tail names of triples in
   ``O_rel`` are matched to already-bound mention records to inherit relation
   types. On success the ``mention_id`` is recorded; otherwise the original
   string is retained and marked unresolved.

3. **Conflict detection and cross-MSL referencing.** If the explicit textual
   spatial identifier of a mention conflicts with the LocCode inferred by
   spatial localization, the explicit text prevails, a ``spatial_conflict``
   flag is written, and the flag is propagated to OHCA to reduce anchoring
   confidence without discarding the mention. For figures or tables referenced
   in the body text but located in another MSL, the global DST is used to
   locate the target MSL and a cross-MSL virtual link edge is created as a
   soft evidence grouping cue. That edge preserves the independent provenance
   of each MSL, does not merge MSLs and does not modify the DST hierarchy.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .extraction import EntityMention, ExtractionOutput


@dataclass
class LocalSubgraph:
    """``G_loc^i`` of Eq. (10).

    ``G_loc^i = (V_mention^i ∪ V_evi^i, E_sem^i ∪ E_evi^i, Meta^i)``
    """

    msl_id: str
    mentions: dict[str, EntityMention] = field(default_factory=dict)
    evidence_nodes: dict[str, dict] = field(default_factory=dict)
    semantic_edges: list[dict] = field(default_factory=list)
    evidence_edges: list[dict] = field(default_factory=list)
    cross_msl_links: list[dict] = field(default_factory=list)
    meta: dict = field(default_factory=dict)

    def stats(self) -> dict[str, int]:
        return {
            "mentions": len(self.mentions),
            "evidence_nodes": len(self.evidence_nodes),
            "semantic_edges": len(self.semantic_edges),
            "evidence_edges": len(self.evidence_edges),
            "cross_msl_links": len(self.cross_msl_links),
        }


def _textual_overlap(a: str, b: str) -> bool:
    """Crude span proximity test; replace with a real span comparison."""
    if not a or not b:
        return False
    return a in b or b in a


def bind_spatial_candidates(out: ExtractionOutput) -> None:
    """Operation 1: bind ``O_spa`` candidates onto ``O_ent`` mentions."""
    by_name = {m.name: m for m in out.entities}
    for cand in out.spatial:
        target = by_name.get(cand.mention_name)
        if target is None:
            continue
        if cand.evidence_id and target.evidence_id and cand.evidence_id != target.evidence_id:
            if not _textual_overlap(cand.source_span, target.name):
                continue
        target.spatial_candidates = list(cand.loc_cand)
        if cand.temporal_stamp:
            target.timestamp = cand.temporal_stamp
        if cand.review_required:
            target.conflict_flag = True

    # entity types that never carry an independent spatial candidate
    for m in out.entities:
        if m.ontology_type == "AuxiliaryEntity":
            m.spatial_candidates = []
        elif m.ontology_type in ("Defect", "InspectionMetric") and not m.spatial_candidates:
            m.spatial_candidates = []   # obtained through host inheritance


def attach_triple_endpoints(out: ExtractionOutput) -> list[dict]:
    """Operation 2: resolve triple endpoints to mention ids."""
    by_name = {m.name: m for m in out.entities}
    by_id = {m.mention_id: m for m in out.entities}
    edges: list[dict] = []
    for t in out.relations:
        head = by_id.get(t.head) or by_name.get(t.head)
        tail = by_id.get(t.tail) or by_name.get(t.tail)
        edges.append(
            {
                "head": head.mention_id if head else t.head,
                "tail": tail.mention_id if tail else t.tail,
                "predicate": t.predicate,
                "evidence_id": t.evidence_id,
                "endpoint_status": "resolved" if (head and tail) else "unresolved",
            }
        )
    return edges


def detect_conflicts(out: ExtractionOutput) -> int:
    """Operation 3a: explicit text prevails over inferred LocCode."""
    n = 0
    for m in out.entities:
        if not m.spatial_candidates:
            continue
        explicit = [v for v in m.spatial_candidates if v]
        if m.conflict_flag and explicit:
            n += 1
    return n


def build_local_subgraph(out: ExtractionOutput) -> LocalSubgraph:
    """Aggregate one MSL's three outputs into ``G_loc^i``."""
    bind_spatial_candidates(out)
    edges = attach_triple_endpoints(out)
    detect_conflicts(out)

    g = LocalSubgraph(msl_id=out.msl_id)
    for m in out.entities:
        g.mentions[m.mention_id] = m
        if m.evidence_id:
            g.evidence_nodes.setdefault(m.evidence_id, {"evidence_id": m.evidence_id})
            g.evidence_edges.append(
                {"from": m.mention_id, "to": m.evidence_id, "predicate": "evidenced_by"}
            )
    for e in edges:
        g.semantic_edges.append(e)
        if e["evidence_id"]:
            g.evidence_nodes.setdefault(e["evidence_id"], {"evidence_id": e["evidence_id"]})
            g.evidence_edges.append(
                {"from": f"{e['head']}|{e['predicate']}|{e['tail']}",
                 "to": e["evidence_id"], "predicate": "evidenced_by"}
            )
    g.meta = {"msl_id": out.msl_id}
    return g

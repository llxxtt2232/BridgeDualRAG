"""OHCA pipeline — Stages 0 to 3 (Section 3.4).

``OHCA`` transforms local mention-level subgraphs into a globally consistent
canonical entity graph. Its core principle is to **first restrict the
alignment scope according to physical affiliation, then perform type-specific
semantic fusion within that scope**. This order mitigates incorrect merging of
semantically similar but physically distinct mentions, and allows both
component identity persistence and state evolution to be represented
simultaneously.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

from ohca.stage0_intra_msl import IntraMSLThresholds, enhance, normalise, should_merge_intra_msl
from ohca.stage1_anchoring import (
    AnchorThresholds,
    AnchorState,
    BPTNode,
    Mention,
    apply_anchoring,
    build_clusters,
    exception_pool,
)
from ohca.stage2_fusion import (
    FusionCoefficients,
    FusionThresholds,
    fuse_within_cluster,
)
from ohca.stage3_verify import VerificationReport, verify


@dataclass
class OHCAResult:
    """Output of a full OHCA run."""

    canonical_groups: list[list[Mention]] = field(default_factory=list)
    blocked_merges: list[dict] = field(default_factory=list)
    exception_pool: list[Mention] = field(default_factory=list)
    verification: VerificationReport | None = None
    clusters: dict[str, list[Mention]] = field(default_factory=dict)

    def stats(self) -> dict:
        return {
            "canonical_entities": len(self.canonical_groups),
            "mentions": sum(len(g) for g in self.canonical_groups),
            "blocked_merges": len(self.blocked_merges),
            "exception_pool": len(self.exception_pool),
            "clusters": len(self.clusters),
            "verified": bool(self.verification and self.verification.ok),
        }


def run_ohca(
    mentions: Sequence[Mention],
    nodes: Sequence[BPTNode],
    similarities: Mapping[tuple[str, str], float] | None = None,
    caption_links: Mapping[tuple[str, str], bool] | None = None,
    anchor_thresholds: AnchorThresholds | None = None,
    intra_thresholds: IntraMSLThresholds | None = None,
    fusion_thresholds: FusionThresholds | None = None,
    coefficients: Mapping[str, FusionCoefficients] | None = None,
    evidence_layer_ids: set[str] | None = None,
) -> OHCAResult:
    """Run Stages 0-3 over a set of mentions.

    Stage 0 merges cross-modal mentions inside each MSL and normalises them.
    Stage 1 anchors mentions to the BPT and builds physical clusters.
    Stage 2 performs type-adaptive fusion inside each cluster.
    Stage 3 verifies the four consistency conditions.
    """
    sims = dict(similarities or {})
    caps = dict(caption_links or {})

    # ---- Stage 0: intra-MSL enhancement and normalisation ----------------
    by_leaf: dict[str | None, list[Mention]] = {}
    for m in mentions:
        by_leaf.setdefault(m.leaf_id, []).append(m)

    stage0: list[Mention] = []
    for _leaf, group in by_leaf.items():
        used = [False] * len(group)
        for i, a in enumerate(group):
            if used[i]:
                continue
            merged = [a]
            used[i] = True
            for j in range(i + 1, len(group)):
                if used[j]:
                    continue
                b = group[j]
                key = (a.mention_id, b.mention_id)
                sim = sims.get(key, sims.get((b.mention_id, a.mention_id), 0.0))
                ok, _reason = should_merge_intra_msl(a, b, sim, intra_thresholds, caps)
                if ok:
                    merged.append(b)
                    used[j] = True
            stage0.extend(enhance(merged))
    for m in stage0:
        normalise(m)

    # ---- Stage 1: anchoring and clustering -------------------------------
    apply_anchoring(stage0, nodes, anchor_thresholds)
    clusters = build_clusters(stage0)

    # ---- Stage 2: type-adaptive fusion within clusters -------------------
    result = OHCAResult(clusters=clusters)
    for _cluster_id, members in clusters.items():
        groups, blocked = fuse_within_cluster(members, sims, fusion_thresholds, coefficients)
        result.canonical_groups.extend(groups)
        result.blocked_merges.extend(blocked)

    # mentions that never entered a cluster
    clustered = {m.mention_id for members in clusters.values() for m in members}
    for m in stage0:
        if m.mention_id not in clustered:
            result.canonical_groups.append([m])

    result.exception_pool = exception_pool(stage0)

    # ---- Stage 3: consistency verification -------------------------------
    if evidence_layer_ids is not None:
        entities = []
        for gi, g in enumerate(result.canonical_groups):
            entities.append(
                {
                    "entity_id": f"canon_{gi}",
                    "ontology_type": g[0].ontology_type,
                    "anchor_nodes": [m.anchor_node for m in g if m.anchor_node],
                    "timestamp": g[0].timestamp,
                    "host_ids": [m.host_mention_id for m in g if m.host_mention_id],
                    "evidence_ids": [e for m in g for e in m.evidence_ids],
                }
            )
        result.verification = verify(entities, [], evidence_layer_ids)

    return result

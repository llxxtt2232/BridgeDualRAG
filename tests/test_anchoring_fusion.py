"""Tests for OHCA Stage 1 (anchoring) and Stage 2 (type-adaptive fusion)."""

from __future__ import annotations

import pytest

from bpt.loccode import LocCode
from ohca.stage1_anchoring import (
    AnchorState,
    AnchorThresholds,
    BPTNode,
    EntityType,
    Mention,
    anchor_mention,
    anchoring_distribution,
    apply_anchoring,
    build_clusters,
    exception_pool,
    score_candidates,
)
from ohca.stage2_fusion import (
    DEFAULT_COEFFICIENTS,
    FusionThresholds,
    fusion_score,
    fuse_within_cluster,
    hard_constraints_satisfied,
    should_merge,
)


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------

def _node(nid: str, code: str) -> BPTNode:
    return BPTNode(node_id=nid, loc_code=LocCode.parse(code))


NODES = [
    _node("n1", "B1/SG/N2/Left/Box/1#/Web"),
    _node("n2", "B1/SG/N2/Right/Box/2#/Web"),
    _node("n3", "B1/SG/N3/Left/Box/1#/Web"),
]


def _mention(mid: str, code: str, t=EntityType.STRUCTURAL_COMPONENT.value, **kw) -> Mention:
    return Mention(mention_id=mid, name=kw.pop("name", mid), ontology_type=t,
                   loc_cand=LocCode.parse(code), **kw)


# --------------------------------------------------------------------------
# Stage 1
# --------------------------------------------------------------------------

def test_exact_match_is_precise():
    m = _mention("m1", "B1/SG/N2/Left/Box/1#/Web")
    r = anchor_mention(m, NODES)
    assert r.state is AnchorState.PRECISE
    assert r.node_id == "n1"
    assert r.score == pytest.approx(1.0)
    # the runner-up n3 differs only at level 3, so the margin is small but
    # still above the 0.05 uniqueness requirement
    assert r.margin == pytest.approx(0.1475, abs=1e-3)


def test_partially_specified_mention_is_renormalised():
    """Eq. (12) renormalises over the levels available to both sides, so a
    mention specifying four levels and matching all four scores 1.0."""
    m = _mention("m2", "B1/SG/N2/Left")
    r = anchor_mention(m, NODES)
    assert r.score == pytest.approx(1.0)
    assert r.node_id == "n1"


def test_conflicting_instance_number_is_fuzzy():
    """One mismatched level out of seven scores below tau_high but above
    tau_low, giving a fuzzy anchor."""
    m = _mention("m2b", "B1/SG/N2/Left/Box/9#/Web")
    r = anchor_mention(m, NODES)
    assert r.state is AnchorState.FUZZY
    assert r.node_id == "n1"
    assert 0.65 <= r.score < 0.88


def test_underspecified_mention_cannot_be_precise():
    """A two-level mention matches every node equally, so the uniqueness
    margin is zero and the mention must not be promoted to a precise anchor.
    This is the safeguard that makes the renormalisation of Eq. (12) safe."""
    m = _mention("m2c", "B1/SG")
    r = anchor_mention(m, NODES)
    assert r.margin == pytest.approx(0.0)
    assert r.state is not AnchorState.PRECISE


def test_low_score_is_unanchored():
    m = _mention("m3", "B9/FD/N9/Right")
    r = anchor_mention(m, NODES)
    assert r.state is AnchorState.UNANCHORED


def test_no_spatial_candidate_is_unanchored():
    m = _mention("m4", "")
    r = anchor_mention(m, NODES)
    assert r.state is AnchorState.UNANCHORED
    assert r.reason == "no_spatial_candidate"


def test_auxiliary_entity_never_anchors():
    m = _mention("m5", "B1/SG/N2/Left/Box/1#/Web",
                 t=EntityType.AUXILIARY_ENTITY.value)
    r = anchor_mention(m, NODES)
    assert r.state is AnchorState.UNANCHORED
    assert r.reason.startswith("type_not_anchorable")


def test_defect_is_not_independently_anchored():
    m = _mention("m6", "B1/SG/N2/Left/Box/1#/Web", t=EntityType.DEFECT.value)
    r = anchor_mention(m, NODES)
    assert r.state is AnchorState.UNANCHORED


def test_single_candidate_has_no_margin_and_cannot_be_precise():
    """The uniqueness-margin requirement needs two candidates to evaluate."""
    m = _mention("m7", "B1/SG/N2/Left/Box/1#/Web")
    r = anchor_mention(m, [NODES[0]])
    assert r.margin is None
    assert r.state is not AnchorState.PRECISE


def test_spatial_conflict_reduces_confidence():
    m = _mention("m8", "B1/SG/N2/Left/Box/1#/Web")
    m.spatial_conflict = True
    r = anchor_mention(m, NODES)
    assert r.score < 1.0


def test_score_candidates_drops_incomparable_nodes():
    m = _mention("m9", "B1")
    scored = score_candidates(m, NODES)
    assert all(shared for _n, _s, shared in scored)


def test_thresholds_are_configurable():
    m = _mention("m10", "B1/SG/N2/Left/Box/1#/Web")
    th = AnchorThresholds(tau_high=0.999, uniqueness_margin=0.5)
    r = anchor_mention(m, NODES, th)
    assert r.state is not AnchorState.PRECISE


def test_apply_anchoring_writes_back():
    ms = [_mention("a", "B1/SG/N2/Left/Box/1#/Web"), _mention("b", "")]
    apply_anchoring(ms, NODES)
    assert ms[0].anchor_state is AnchorState.PRECISE
    assert ms[0].anchor_node == "n1"
    assert ms[1].anchor_state is AnchorState.UNANCHORED


def test_anchoring_distribution():
    ms = [_mention("a", "B1/SG/N2/Left/Box/1#/Web"), _mention("b", "")]
    rs = apply_anchoring(ms, NODES)
    d = anchoring_distribution(rs)
    assert d["total"] == 2
    assert d["precise"] == pytest.approx(0.5)


# --------------------------------------------------------------------------
# Clustering and host inheritance
# --------------------------------------------------------------------------

def test_clusters_partition_by_anchor_node():
    comp = _mention("c1", "B1/SG/N2/Left/Box/1#/Web")
    comp2 = _mention("c2", "B1/SG/N2/Left/Box/1#/Web", name="same girder")
    other = _mention("c3", "B1/SG/N2/Right/Box/2#/Web")
    apply_anchoring([comp, comp2, other], NODES)
    clusters = build_clusters([comp, comp2, other])
    assert set(clusters) == {"n1", "n2"}
    assert len(clusters["n1"]) == 2


def test_defect_inherits_host_cluster():
    host = _mention("h", "B1/SG/N2/Left/Box/1#/Web")
    defect = _mention("d", "", t=EntityType.DEFECT.value)
    defect.host_mention_id = "h"
    apply_anchoring([host, defect], NODES)
    clusters = build_clusters([host, defect])
    assert defect.anchor_cluster == "n1"
    assert defect in clusters["n1"]
    assert defect.anchor_score < host.anchor_score  # confidence penalty


def test_defect_without_anchored_host_is_not_clustered():
    host = _mention("h", "B9/FD/N9/Right")
    defect = _mention("d", "", t=EntityType.DEFECT.value)
    defect.host_mention_id = "h"
    apply_anchoring([host, defect], NODES)
    build_clusters([host, defect])
    assert defect.anchor_cluster is None


def test_exception_pool_collects_high_impact_unresolved():
    ok = _mention("ok", "B1/SG/N2/Left/Box/1#/Web")
    bad = _mention("bad", "B9/FD/N9/Right", high_impact=True)
    low = _mention("low", "B9/FD/N9/Right")
    apply_anchoring([ok, bad, low], NODES)
    pool = exception_pool([ok, bad, low])
    assert [m.mention_id for m in pool] == ["bad"]


# --------------------------------------------------------------------------
# Stage 2 — hard constraints
# --------------------------------------------------------------------------

def test_type_mismatch_blocks_fusion():
    a = _mention("a", "B1/SG/N2/Left/Box/1#/Web")
    b = _mention("b", "B1/SG/N2/Left/Box/1#/Web", t=EntityType.DEFECT.value)
    ok, reason = hard_constraints_satisfied(a, b)
    assert not ok and reason == "type_mismatch"


def test_cross_cluster_merge_blocked_for_components():
    a = _mention("a", "B1/SG/N2/Left/Box/1#/Web")
    b = _mention("b", "B1/SG/N2/Right/Box/2#/Web")
    apply_anchoring([a, b], NODES)
    build_clusters([a, b])
    ok, reason = hard_constraints_satisfied(a, b)
    assert not ok
    assert reason == "cross_cluster_merge_blocked"


def test_batch_isolation_blocks_defect_merge():
    host = _mention("h", "B1/SG/N2/Left/Box/1#/Web")
    d1 = _mention("d1", "", t=EntityType.DEFECT.value, timestamp="2023-03")
    d2 = _mention("d2", "", t=EntityType.DEFECT.value, timestamp="2024-03")
    for d in (d1, d2):
        d.host_mention_id = "h"
    apply_anchoring([host, d1, d2], NODES)
    build_clusters([host, d1, d2])
    ok, reason = hard_constraints_satisfied(d1, d2)
    assert not ok and reason == "batch_isolation"


def test_same_batch_defects_can_merge():
    host = _mention("h", "B1/SG/N2/Left/Box/1#/Web")
    d1 = _mention("d1", "", t=EntityType.DEFECT.value, timestamp="2023-03")
    d2 = _mention("d2", "", t=EntityType.DEFECT.value, timestamp="2023-03")
    for d in (d1, d2):
        d.host_mention_id = "h"
    apply_anchoring([host, d1, d2], NODES)
    build_clusters([host, d1, d2])
    ok, reason = hard_constraints_satisfied(d1, d2)
    assert ok, reason


def test_missing_timestamp_blocks_defect_merge():
    host = _mention("h", "B1/SG/N2/Left/Box/1#/Web")
    d1 = _mention("d1", "", t=EntityType.DEFECT.value, timestamp=None)
    d2 = _mention("d2", "", t=EntityType.DEFECT.value, timestamp="2023-03")
    for d in (d1, d2):
        d.host_mention_id = "h"
    apply_anchoring([host, d1, d2], NODES)
    build_clusters([host, d1, d2])
    ok, reason = hard_constraints_satisfied(d1, d2)
    assert not ok and reason == "timestamp_missing"


def test_host_mismatch_blocks_defect_merge():
    h1 = _mention("h1", "B1/SG/N2/Left/Box/1#/Web")
    h2 = _mention("h2", "B1/SG/N2/Right/Box/2#/Web")
    d1 = _mention("d1", "", t=EntityType.DEFECT.value, timestamp="2023-03")
    d2 = _mention("d2", "", t=EntityType.DEFECT.value, timestamp="2023-03")
    d1.host_mention_id, d2.host_mention_id = "h1", "h2"
    apply_anchoring([h1, h2, d1, d2], NODES)
    build_clusters([h1, h2, d1, d2])
    ok, reason = hard_constraints_satisfied(d1, d2)
    assert not ok and reason == "host_mismatch"


def test_structural_components_do_not_require_temporal_match():
    a = _mention("a", "B1/SG/N2/Left/Box/1#/Web", timestamp="2015-01")
    b = _mention("b", "B1/SG/N2/Left/Box/1#/Web", timestamp="2024-06")
    apply_anchoring([a, b], NODES)
    build_clusters([a, b])
    ok, _ = hard_constraints_satisfied(a, b)
    assert ok


# --------------------------------------------------------------------------
# Stage 2 — Eq. (13)
# --------------------------------------------------------------------------

def test_coefficients_sum_to_one():
    for t, c in DEFAULT_COEFFICIENTS.items():
        assert sum(c.as_tuple()) == pytest.approx(1.0), t


def test_structural_coefficients_omit_temporal():
    c = DEFAULT_COEFFICIENTS[EntityType.STRUCTURAL_COMPONENT.value]
    assert c.gamma == 0.0
    assert c.delta > 0.0


def test_auxiliary_omits_spatial_and_temporal():
    c = DEFAULT_COEFFICIENTS[EntityType.AUXILIARY_ENTITY.value]
    assert c.gamma == 0.0 and c.delta == 0.0


def test_fusion_score_is_bounded():
    a = _mention("a", "B1/SG/N2/Left/Box/1#/Web")
    b = _mention("b", "B1/SG/N2/Left/Box/1#/Web")
    apply_anchoring([a, b], NODES)
    build_clusters([a, b])
    score, terms = fusion_score(a, b, similarity=1.0)
    assert 0.0 <= score <= 1.0
    assert set(terms) == {"S_sem", "S_type", "S_temp", "S_loc"}


def test_high_semantic_score_cannot_override_hard_constraint():
    """A high semantic score must not compensate for a conflicting location."""
    a = _mention("a", "B1/SG/N2/Left/Box/1#/Web", name="crack")
    b = _mention("b", "B1/SG/N2/Right/Box/2#/Web", name="crack")
    apply_anchoring([a, b], NODES)
    build_clusters([a, b])
    merge, score, reason = should_merge(a, b, similarity=1.0)
    assert not merge
    assert reason == "cross_cluster_merge_blocked"
    assert score == 0.0


def test_same_component_merges():
    a = _mention("a", "B1/SG/N2/Left/Box/1#/Web", name="main girder 1")
    b = _mention("b", "B1/SG/N2/Left/Box/1#/Web", name="main girder 1")
    apply_anchoring([a, b], NODES)
    build_clusters([a, b])
    merge, score, reason = should_merge(a, b, similarity=0.95)
    assert merge, (score, reason)
    assert score > 0.8


def test_fuse_within_cluster_groups_and_reports_blocks():
    a = _mention("a", "B1/SG/N2/Left/Box/1#/Web", name="girder 1")
    b = _mention("b", "B1/SG/N2/Left/Box/1#/Web", name="girder 1")
    c = _mention("c", "B1/SG/N2/Left/Box/1#/Web", name="something else")
    apply_anchoring([a, b, c], NODES)
    build_clusters([a, b, c])
    groups, blocked = fuse_within_cluster(
        [a, b, c],
        similarities={("a", "b"): 0.98, ("a", "c"): 0.05, ("b", "c"): 0.05},
    )
    sizes = sorted(len(g) for g in groups)
    assert sizes == [1, 2]
    assert isinstance(blocked, list)


def test_fuse_within_cluster_records_blocked_pairs():
    a = _mention("a", "B1/SG/N2/Left/Box/1#/Web")
    b = _mention("b", "B1/SG/N2/Right/Box/2#/Web")
    apply_anchoring([a, b], NODES)
    build_clusters([a, b])
    groups, blocked = fuse_within_cluster([a, b])
    assert len(groups) == 2
    assert blocked and blocked[0]["reason"] == "cross_cluster_merge_blocked"


def test_fusion_thresholds_per_type():
    th = FusionThresholds()
    assert th.for_type(EntityType.AUXILIARY_ENTITY.value) == 0.75
    assert th.for_type(EntityType.DEFECT.value) == 0.80
    assert th.for_type("Unknown") == 0.80

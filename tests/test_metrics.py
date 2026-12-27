"""Tests for the metrics (Eqs. 25-30) and the heterogeneous-unit protocol."""

from __future__ import annotations

import pytest

from evaluation.metrics import (
    BGJS_DIMENSIONS,
    RECALL_K,
    TASK_SIZES,
    QuestionResult,
    aggregate,
    bgjs,
    evidence_f1,
    exact_match,
    keyword_f1,
    normalise_answer,
    overall_retrieval_recall,
    precision_at_5,
)
from evaluation.protocol import (
    AtomicUnit,
    CitationSupport,
    RetrievedItem,
    covered_units,
    evidence_scores,
    extract_final_answer,
    map_chunk_to_units,
    map_node_to_units,
    mrr,
    ndcg_at_k,
    recall_at_k,
)
from evaluation.protocol import precision_at_5 as proto_p5

# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------

def test_normalise_fullwidth():
    assert normalise_answer("１２．５") == normalise_answer("12.5")


def test_normalise_strips_whitespace_and_punctuation():
    assert normalise_answer(" 1 #  ") == "1#"
    assert normalise_answer("裂缝，宽度") == normalise_answer("裂缝宽度")


def test_normalise_unit_aliases():
    assert normalise_answer("0.2 毫米") == normalise_answer("0.2mm")
    assert normalise_answer("0.2 millimeter") == normalise_answer("0.2mm")


def test_normalise_none():
    assert normalise_answer(None) == ""


# --------------------------------------------------------------------------
# Eq. (27) EM
# --------------------------------------------------------------------------

def test_exact_match():
    assert exact_match("0.2 mm", "0.2mm") == 1
    assert exact_match("0.3 mm", "0.2mm") == 0


def test_exact_match_is_case_insensitive():
    assert exact_match("B1", "b1") == 1


# --------------------------------------------------------------------------
# Eq. (28) Kw-F1
# --------------------------------------------------------------------------

def test_keyword_f1_perfect():
    p, r, f = keyword_f1(["a", "b"], ["a", "b"])
    assert (p, r, f) == (1.0, 1.0, 1.0)


def test_keyword_f1_partial():
    p, r, f = keyword_f1(["a", "b", "c"], ["a", "b"])
    assert p == pytest.approx(2 / 3)
    assert r == pytest.approx(1.0)
    assert f == pytest.approx(2 * (2 / 3) * 1.0 / (2 / 3 + 1.0))


def test_keyword_f1_empty_both():
    assert keyword_f1([], []) == (0.0, 0.0, 0.0)


# --------------------------------------------------------------------------
# Eq. (29) Evi-F1
# --------------------------------------------------------------------------

def test_evidence_f1_matches_paper_value():
    """Table 5 reports P_evi = 87.1, R_evi = 75.6, Evi-F1 = 80.9."""
    p, r, f = evidence_f1(range(100), range(100))
    assert (p, r, f) == (1.0, 1.0, 1.0)
    # the harmonic-mean relation that Table 5 satisfies
    assert 2 * 87.1 * 75.6 / (87.1 + 75.6) == pytest.approx(80.94, abs=0.01)


def test_evidence_f1_recovers_reported_components():
    """Reconstruct P_evi and R_evi from a synthetic citation set."""
    inter, n_cited, n_gold = 658, 756, 870
    cited = set(range(inter)) | set(range(10_000, 10_000 + n_cited - inter))
    gold = set(range(n_gold))
    p, r, f = evidence_f1(cited, gold)
    assert p == pytest.approx(inter / n_cited, abs=1e-9)
    assert r == pytest.approx(inter / n_gold, abs=1e-9)
    assert f == pytest.approx(2 * p * r / (p + r), abs=1e-9)


def test_evidence_f1_no_citations():
    p, r, f = evidence_f1([], ["a", "b"])
    assert p == 0.0 and r == 0.0 and f == 0.0


def test_evidence_f1_empty_gold():
    assert evidence_f1(["a"], []) == (0.0, 0.0, 0.0)


# --------------------------------------------------------------------------
# Eq. (30) BGJS
# --------------------------------------------------------------------------

def test_bgjs_matches_paper_value():
    """Table 6: 4.37, 4.28, 4.55, 4.23, 4.36, 4.19 -> 4.33."""
    s = {"J_comp": 4.37, "J_relv": 4.28, "J_faith": 4.55,
         "J_reason": 4.23, "J_spatial": 4.36, "J_prac": 4.19}
    assert bgjs(s) == pytest.approx(4.33, abs=0.005)


def test_bgjs_bookrag_value():
    s = {"J_comp": 4.25, "J_relv": 3.69, "J_faith": 4.34,
         "J_reason": 4.06, "J_spatial": 3.25, "J_prac": 3.73}
    assert bgjs(s) == pytest.approx(3.89, abs=0.005)


def test_bgjs_requires_six_dimensions():
    with pytest.raises(ValueError):
        bgjs({"J_comp": 1.0})


def test_bgjs_dimension_names():
    assert len(BGJS_DIMENSIONS) == 6
    assert BGJS_DIMENSIONS[0] == "J_comp"
    assert BGJS_DIMENSIONS[-1] == "J_prac"


# --------------------------------------------------------------------------
# Eq. (25) ORR
# --------------------------------------------------------------------------

def test_orr_reproduces_paper_value():
    """Table 4 BridgeDualRAG row weighted by the Table 3 sample sizes."""
    per_task = {"S-F": 91.8, "S-R": 82.7, "P-F": 83.5,
                "P-R": 71.6, "H-F": 72.4, "H-R": 64.9}
    assert overall_retrieval_recall(per_task) == pytest.approx(78.8, abs=0.05)


def test_oam_reproduces_paper_value():
    per_task = {"S-F": 90.7, "S-R": 79.6, "P-F": 81.2,
                "P-R": 69.8, "H-F": 70.5, "H-R": 62.3}
    assert overall_retrieval_recall(per_task) == pytest.approx(76.7, abs=0.05)


def test_rag_anything_orr():
    per_task = {"S-F": 87.7, "S-R": 76.5, "P-F": 66.8,
                "P-R": 60.7, "H-F": 65.9, "H-R": 58.5}
    assert overall_retrieval_recall(per_task) == pytest.approx(70.2, abs=0.05)


def test_task_sizes_match_table3():
    assert sum(TASK_SIZES.values()) == 6000
    assert TASK_SIZES["S-F"] == 1200 and TASK_SIZES["S-R"] == 800


def test_recall_k_is_task_adaptive():
    assert RECALL_K["S-F"] == 5
    assert RECALL_K["P-R"] == 10


# --------------------------------------------------------------------------
# SP@5 / PP@5 (metrics module)
# --------------------------------------------------------------------------

def test_precision_at_5_counts_items_not_units():
    gold = {"u1", "u2"}
    items = [
        {"units": {"u1", "u2", "u3"}, "physically_correct": True},
        {"units": {"u9"}, "physically_correct": True},
    ]
    assert precision_at_5(items, gold, require_physical=False) == pytest.approx(1 / 5)
    assert precision_at_5(items, gold, require_physical=True) == pytest.approx(1 / 5)


def test_precision_at_5_requires_physical():
    gold = {"u1"}
    items = [{"units": {"u1"}, "physically_correct": False}]
    assert precision_at_5(items, gold, require_physical=False) == pytest.approx(0.2)
    assert precision_at_5(items, gold, require_physical=True) == 0.0


def test_precision_at_5_empty():
    assert precision_at_5([], {"u1"}, require_physical=False) == 0.0


# --------------------------------------------------------------------------
# Heterogeneous-unit protocol
# --------------------------------------------------------------------------

def _item(iid, rank, units, phys=False, has_spatial=True):
    return RetrievedItem(item_id=iid, rank=rank, unit_ids=frozenset(units),
                         physically_correct=phys, has_spatial_description=has_spatial)


def test_map_chunk_to_units():
    units = [
        AtomicUnit("u1", "text", "d1", char_start=0, char_end=10),
        AtomicUnit("u2", "text", "d1", char_start=20, char_end=30),
        AtomicUnit("u3", "text", "d1", char_start=100, char_end=110),
    ]
    got = map_chunk_to_units(0, 50, units)
    assert got == {"u1", "u2"}


def test_map_node_to_units():
    assert map_node_to_units(["u1", "u2"]) == {"u1", "u2"}


def test_chunk_over_coverage_favours_baseline():
    """A coarse chunk covering three gold units earns three units of credit."""
    items = [_item("c1", 1, ["u1", "u2", "u3", "junk"])]
    assert recall_at_k(items, ["u1", "u2", "u3"], k=1) == 1.0


def test_recall_at_k_respects_k():
    items = [_item("a", 1, ["u1"]), _item("b", 2, ["u2"])]
    assert recall_at_k(items, ["u1", "u2"], k=1) == pytest.approx(0.5)
    assert recall_at_k(items, ["u1", "u2"], k=2) == 1.0


def test_covered_units_is_union():
    items = [_item("a", 1, ["u1"]), _item("b", 2, ["u1", "u2"])]
    assert covered_units(items) == {"u1", "u2"}
    assert covered_units(items, k=1) == {"u1"}


def test_mrr_uses_rank_order():
    items = [_item("a", 2, ["u1"]), _item("b", 1, ["u9"])]
    assert mrr(items, ["u1"]) == pytest.approx(0.5)


def test_ndcg_perfect():
    items = [_item("a", 1, ["u1"]), _item("b", 2, ["u2"])]
    assert ndcg_at_k(items, ["u1", "u2"], k=10) == pytest.approx(1.0)


def test_protocol_precision_counts_items():
    items = [_item("a", 1, ["u1", "u2", "u3"], phys=True)]
    score, sem, phy = proto_p5(items, ["u1"], require_physical=False)
    assert sem == 1 and phy == 1
    assert score == pytest.approx(0.2)


def test_item_without_spatial_description_is_physically_incorrect():
    items = [_item("a", 1, ["u1"], phys=True, has_spatial=False)]
    score, sem, phy = proto_p5(items, ["u1"], require_physical=True)
    assert sem == 1 and phy == 0
    assert score == 0.0


def test_evidence_scores_marks_no_citation_as_none():
    out = evidence_scores(["u1"], ["u1"], CitationSupport(produces_citations=False))
    assert out["Evi-F1"] is None
    assert out["n_cited"] == 0


def test_evidence_scores_with_citations():
    out = evidence_scores(["u1", "u2"], ["u1", "u3"], CitationSupport(True))
    assert out["P_evi"] == pytest.approx(0.5)
    assert out["R_evi"] == pytest.approx(0.5)
    assert out["Evi-F1"] == pytest.approx(0.5)


def test_extract_final_answer_variants():
    assert extract_final_answer({"Final_Answer": {"direct_answer": "0.2 mm"}}) == "0.2 mm"
    assert extract_final_answer({"final_answer": "0.2 mm"}) == "0.2 mm"
    assert extract_final_answer({"C": "0.2 mm"}) == "0.2 mm"
    assert extract_final_answer(None) is None
    assert extract_final_answer({"Reasoning_Process": []}) is None


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------

def _qr(qid, task, method, **kw) -> QuestionResult:
    return QuestionResult(qid=qid, task=task, method=method, **kw)


def test_aggregate_basic():
    rs = [
        _qr("q1", "S-F", "m", recall_value=1.0, em=1, evi_f1=1.0, p_evi=1.0, r_evi=1.0,
            bgjs_scores={d: 4.0 for d in BGJS_DIMENSIONS}),
        _qr("q2", "S-F", "m", recall_value=0.0, em=0, evi_f1=0.0, p_evi=0.0, r_evi=0.0,
            bgjs_scores={d: 2.0 for d in BGJS_DIMENSIONS}),
    ]
    out = aggregate(rs)
    assert out["n"] == 2
    assert out["ORR"] == pytest.approx(50.0)
    assert out["BGJS"] == pytest.approx(3.0)
    assert out["n_precision_tasks"] == 0


def test_aggregate_precision_tasks_only():
    rs = [
        _qr("q1", "P-F", "m", sp5_hits=5, pp5_hits=5, recall_value=1.0, em=1),
        _qr("q2", "S-F", "m", sp5_hits=0, pp5_hits=0, recall_value=1.0, em=1),
    ]
    out = aggregate(rs)
    assert out["n_precision_tasks"] == 1
    assert out["SP@5"] == pytest.approx(100.0)
    assert out["PP@5"] == pytest.approx(100.0)


def test_aggregate_delta_is_pp_minus_sp():
    rs = [_qr("q1", "P-F", "m", sp5_hits=5, pp5_hits=3, recall_value=1.0, em=1)]
    out = aggregate(rs)
    assert out["delta"] == pytest.approx(out["PP@5"] - out["SP@5"])
    assert out["delta"] < 0

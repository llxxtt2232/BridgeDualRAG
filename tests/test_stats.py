"""Tests for the statistical testing protocol (Section 4.1.5).

The discordant-pair counts and sample sizes below are synthetic self-check
inputs for the estimators, not the reported evaluation values.
"""

from __future__ import annotations

import pytest

from evaluation.stats import (
    bootstrap_mean,
    holm_bonferroni,
    icc_2_1,
    icc_2_k,
    icc_ci,
    mcnemar_exact_p,
    paired_bootstrap,
    paired_bootstrap_p,
    paired_proportion,
    paired_table,
    stratified_bootstrap_weighted,
)

# --------------------------------------------------------------------------
# McNemar
# --------------------------------------------------------------------------

def test_mcnemar_symmetric_is_one():
    assert mcnemar_exact_p(10, 10) == pytest.approx(1.0)


def test_mcnemar_no_discordance_is_one():
    assert mcnemar_exact_p(0, 0) == 1.0


def test_mcnemar_extreme_is_small():
    assert mcnemar_exact_p(60, 0) < 1e-10


def test_mcnemar_matches_reference_values():
    """Reference discordant-pair counts for McNemar's exact test."""
    assert mcnemar_exact_p(225, 69) < 1e-19
    assert mcnemar_exact_p(60, 42) > 0.05      # an illustrative non-significant case
    assert mcnemar_exact_p(75, 46) < 0.05


def test_paired_proportion_delta():
    r = paired_proportion(225, 69, 1200)
    assert r["delta"] == pytest.approx(13.0 / 100, abs=1e-9)
    assert r["b"] == 225 and r["c"] == 69


def test_paired_proportion_interval_excludes_zero_for_large_effect():
    r = paired_proportion(225, 69, 1200)
    assert r["lo"] > 0.0


def test_paired_proportion_interval_includes_zero_for_small_effect():
    """Illustrative non-significant paired-proportion case."""
    r = paired_proportion(60, 42, 1200)
    assert r["lo"] < 0.0 < r["hi"]


def test_paired_proportion_zero_n():
    r = paired_proportion(0, 0, 0)
    assert r["delta"] == 0.0 and r["p"] == 1.0


# --------------------------------------------------------------------------
# Bootstrap
# --------------------------------------------------------------------------

def test_bootstrap_mean_brackets_point():
    vals = [0.0, 1.0] * 50
    r = bootstrap_mean(vals, n_resamples=2000)
    assert r.lo <= r.point <= r.hi
    assert r.point == pytest.approx(0.5)


def test_bootstrap_mean_empty():
    r = bootstrap_mean([])
    assert r.point == 0.0 and r.n_resamples == 0


def test_paired_bootstrap_detects_shift():
    a = [1.0] * 100
    b = [0.0] * 100
    r = paired_bootstrap(a, b, n_resamples=2000)
    assert r.point == pytest.approx(1.0)
    assert r.lo > 0.9


def test_paired_bootstrap_null():
    a = [0.5, 0.6, 0.4, 0.55, 0.45] * 20
    b = list(a)
    r = paired_bootstrap(a, b, n_resamples=1000)
    assert r.point == pytest.approx(0.0)
    assert r.lo <= 0.0 <= r.hi


def test_paired_bootstrap_length_mismatch():
    with pytest.raises(ValueError):
        paired_bootstrap([1.0], [1.0, 2.0])


def test_paired_bootstrap_p_under_null():
    a = [0.5, 0.6, 0.4, 0.55, 0.45] * 20
    p = paired_bootstrap_p(a, list(a), n_resamples=1000)
    assert p > 0.5


def test_paired_bootstrap_p_under_shift():
    p = paired_bootstrap_p([1.0] * 60, [0.0] * 60, n_resamples=1000)
    assert p < 0.01


def test_stratified_bootstrap_weighted():
    per_task = {"S-F": [0.9] * 20, "S-R": [0.8] * 20}
    sizes = {"S-F": 1200, "S-R": 800}
    r = stratified_bootstrap_weighted(per_task, sizes, n_resamples=500)
    expected = (1200 * 0.9 + 800 * 0.8) / 2000
    assert r.point == pytest.approx(expected)


def test_stratified_bootstrap_uses_task_weights():
    """The aggregate must follow the sample sizes, not the task counts."""
    per_task = {"A": [1.0], "B": [0.0]}
    sizes = {"A": 900, "B": 100}
    r = stratified_bootstrap_weighted(per_task, sizes, n_resamples=200)
    assert r.point == pytest.approx(0.9)


# --------------------------------------------------------------------------
# Holm-Bonferroni
# --------------------------------------------------------------------------

def test_holm_monotone_and_bounded():
    ps = [0.001, 0.02, 0.04, 0.5]
    adj = holm_bonferroni(ps)
    assert all(0.0 <= p <= 1.0 for p in adj)
    assert adj[0] <= adj[1] <= adj[2] <= adj[3]


def test_holm_known_values():
    ps = [0.01, 0.04, 0.03, 0.005]
    adj = holm_bonferroni(ps)
    # step-down: sorted 0.005 (x4), 0.01 (x3), 0.03 (x2), 0.04 (x1),
    # then enforced monotone by a running maximum
    assert adj[3] == pytest.approx(0.02)          # 0.005 * 4
    assert adj[0] == pytest.approx(0.03)          # 0.01  * 3
    assert adj[2] == pytest.approx(0.06)          # 0.03  * 2
    assert adj[1] == pytest.approx(0.06)          # max(0.06, 0.04*1)


def test_holm_empty():
    assert holm_bonferroni([]) == []


def test_holm_matches_paper_table():
    """Twelve task-level paired comparisons, one non-significant."""
    ps = [9.18e-02, 1.06e-02, 1.85e-20, 1.79e-07, 5.03e-06, 3.43e-04,
          1.58e-02, 5.17e-03, 1.12e-18, 4.59e-09, 2.53e-05, 1.74e-03]
    adj = holm_bonferroni(ps)
    assert adj[0] > 0.05                       # S-F Recall@5 stays non-significant
    assert all(p < 0.05 for p in adj[1:])


def test_paired_table_attaches_flags():
    rows = [{"label": "a", "p": 0.001}, {"label": "b", "p": 0.4}]
    out = paired_table(rows)
    assert out[0]["significant"] is True
    assert out[1]["significant"] is False
    assert "p_holm" in out[0]


# --------------------------------------------------------------------------
# ICC
# --------------------------------------------------------------------------

def test_icc_perfect_agreement():
    ratings = [[1.0, 1.0, 1.0], [2.0, 2.0, 2.0], [3.0, 3.0, 3.0], [4.0, 4.0, 4.0]]
    assert icc_2_1(ratings) == pytest.approx(1.0)
    assert icc_2_k(ratings) == pytest.approx(1.0)


def test_icc_2_k_exceeds_icc_2_1():
    ratings = [[1.0, 1.2, 0.9], [2.0, 2.3, 1.8], [3.0, 2.8, 3.1], [4.0, 4.2, 3.9]]
    assert icc_2_k(ratings) > icc_2_1(ratings)


def test_icc_k_1_relationship():
    """ICC(2,k) = k*ICC(2,1) / (1 + (k-1)*ICC(2,1))."""
    ratings = [[1.0, 1.2, 0.9], [2.0, 2.3, 1.8], [3.0, 2.8, 3.1], [4.0, 4.2, 3.9]]
    s = icc_2_1(ratings)
    k = 3
    assert icc_2_k(ratings) == pytest.approx(k * s / (1 + (k - 1) * s))


def test_icc_degenerate_inputs():
    import math
    assert math.isnan(icc_2_1([[1.0]]))
    assert math.isnan(icc_2_1([[1.0, 2.0]]))
    assert math.isnan(icc_2_k([[1.0]]))


def test_icc_ci_brackets_point():
    lo, hi = icc_ci(0.87, n=1188, k=3)
    assert 0.0 < lo < 0.87 < hi < 1.0


def test_icc_ci_matches_paper_value():
    """The reported ICC(2,1) = 0.87, 95% CI [0.858, 0.881]."""
    lo, hi = icc_ci(0.87, n=1188, k=3)
    assert lo == pytest.approx(0.858, abs=0.002)
    assert hi == pytest.approx(0.881, abs=0.002)


def test_icc_ci_narrows_with_more_subjects():
    lo1, hi1 = icc_ci(0.87, n=100, k=3)
    lo2, hi2 = icc_ci(0.87, n=2000, k=3)
    assert (hi1 - lo1) > (hi2 - lo2)


def test_icc_ci_invalid_inputs():
    import math
    lo, hi = icc_ci(0.87, n=2, k=3)
    assert math.isnan(lo) and math.isnan(hi)
    lo, hi = icc_ci(1.0, n=100, k=3)
    assert math.isnan(lo) and math.isnan(hi)
    lo, hi = icc_ci(0.87, n=100, k=1)
    assert math.isnan(lo) and math.isnan(hi)

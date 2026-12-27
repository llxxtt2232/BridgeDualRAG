"""Statistical testing protocol (Section 4.1.5).

Because all methods are evaluated on the same questions, comparisons are made
with **paired** procedures:

* **McNemar's exact test** for per-question binary outcomes (EM, and the hit
  indicators underlying Recall@K).
* **Paired bootstrap** for continuous per-question scores (Kw-F1, MRR,
  NDCG@10, SP@5, PP@5).
* **Stratified bootstrap** for the aggregated metrics (ORR, OAM), resampling
  within task categories and re-aggregating with the sample-size weights of
  Table 3 inside each resample, so that the interval reflects the same
  weighting as the point estimate.

Within each table, p-values are adjusted with the Holm-Bonferroni procedure
across the comparisons reported. Differences that do not survive correction
are described as not significant rather than as improvements.

The module is dependency-free (standard library only) so that the
supplementary statistical code runs in a bare environment.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

# --------------------------------------------------------------------------
# Incomplete beta / F distribution (for ICC confidence intervals)
# --------------------------------------------------------------------------

def _betacf(a: float, b: float, x: float) -> float:
    maxit, eps, fpmin = 500, 3.0e-14, 1.0e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, maxit + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def f_cdf(f: float, d1: float, d2: float) -> float:
    if f <= 0.0:
        return 0.0
    return betainc(d1 / 2.0, d2 / 2.0, d1 * f / (d1 * f + d2))


def f_quantile(p: float, d1: float, d2: float) -> float:
    """Quantile of the F distribution by bisection."""
    lo, hi = 0.0, 1.0e4
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if f_cdf(mid, d1, d2) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


# --------------------------------------------------------------------------
# McNemar
# --------------------------------------------------------------------------

def mcnemar_exact_p(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value.

    ``b`` = questions where method A is correct and B is wrong;
    ``c`` = questions where A is wrong and B is correct.
    """
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1))
    return min(1.0, 2.0 * tail / (2.0 ** n))


def paired_proportion(
    b: int,
    c: int,
    n: int,
    confidence: float = 0.95,
) -> dict[str, float]:
    """Paired difference in proportions with a Wald interval on the paired SE.

    .. math::

        \\Delta = \\frac{b - c}{n}, \\qquad
        \\mathrm{Var}(\\Delta) = \\frac{(b+c)/n - \\Delta^2}{n}
    """
    if n <= 0:
        return {"delta": 0.0, "se": 0.0, "lo": 0.0, "hi": 0.0, "p": 1.0}
    d = (b - c) / n
    var = ((b + c) / n - d * d) / n
    se = math.sqrt(max(var, 0.0))
    z = 1.959963984540054 if confidence == 0.95 else 2.5758293035489004
    return {
        "delta": d,
        "se": se,
        "lo": d - z * se,
        "hi": d + z * se,
        "p": mcnemar_exact_p(b, c),
        "b": b,
        "c": c,
        "n": n,
    }


# --------------------------------------------------------------------------
# Bootstrap
# --------------------------------------------------------------------------

@dataclass
class BootstrapResult:
    point: float
    lo: float
    hi: float
    se: float
    n_resamples: int

    def as_dict(self, scale: float = 1.0) -> dict[str, float]:
        return {
            "point": self.point * scale,
            "lo": self.lo * scale,
            "hi": self.hi * scale,
            "se": self.se * scale,
            "n_resamples": self.n_resamples,
        }


def _percentile(sorted_vals: Sequence[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = q * (len(sorted_vals) - 1)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return sorted_vals[lo]
    frac = idx - lo
    return sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac


def bootstrap_mean(
    values: Sequence[float],
    n_resamples: int = 10000,
    confidence: float = 0.95,
    seed: int = 42,
) -> BootstrapResult:
    """Non-parametric bootstrap interval for a mean (percentile method)."""
    n = len(values)
    if n == 0:
        return BootstrapResult(0.0, 0.0, 0.0, 0.0, 0)
    rng = random.Random(seed)
    point = sum(values) / n
    means = []
    for _ in range(n_resamples):
        s = 0.0
        for _ in range(n):
            s += values[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    alpha = (1.0 - confidence) / 2.0
    lo = _percentile(means, alpha)
    hi = _percentile(means, 1.0 - alpha)
    m = sum(means) / len(means)
    se = math.sqrt(sum((x - m) ** 2 for x in means) / max(1, len(means) - 1))
    return BootstrapResult(point, lo, hi, se, n_resamples)


def paired_bootstrap(
    a: Sequence[float],
    b: Sequence[float],
    n_resamples: int = 10000,
    confidence: float = 0.95,
    seed: int = 42,
) -> BootstrapResult:
    """Paired bootstrap interval for ``mean(a) - mean(b)``."""
    if len(a) != len(b):
        raise ValueError("paired bootstrap needs equal-length sequences")
    n = len(a)
    if n == 0:
        return BootstrapResult(0.0, 0.0, 0.0, 0.0, 0)
    diffs = [x - y for x, y in zip(a, b, strict=False)]
    point = sum(diffs) / n
    rng = random.Random(seed)
    means = []
    for _ in range(n_resamples):
        s = 0.0
        for _ in range(n):
            s += diffs[rng.randrange(n)]
        means.append(s / n)
    means.sort()
    alpha = (1.0 - confidence) / 2.0
    lo = _percentile(means, alpha)
    hi = _percentile(means, 1.0 - alpha)
    m = sum(means) / len(means)
    se = math.sqrt(sum((x - m) ** 2 for x in means) / max(1, len(means) - 1))
    return BootstrapResult(point, lo, hi, se, n_resamples)


def paired_bootstrap_p(a: Sequence[float], b: Sequence[float],
                       n_resamples: int = 10000, seed: int = 42) -> float:
    """Two-sided paired bootstrap p-value for ``mean(a) - mean(b) = 0``.

    Uses the standard shift-to-null bootstrap: the observed mean difference is
    removed, resamples are drawn under the null, and the p-value is the
    proportion of null resamples at least as extreme as the observed shift.
    """
    if len(a) != len(b) or not a:
        return 1.0
    diffs = [x - y for x, y in zip(a, b, strict=False)]
    n = len(diffs)
    obs = sum(diffs) / n
    centred = [d - obs for d in diffs]
    rng = random.Random(seed)
    extreme = 0
    for _ in range(n_resamples):
        s = 0.0
        for _ in range(n):
            s += centred[rng.randrange(n)]
        if abs(s / n) >= abs(obs):
            extreme += 1
    return (extreme + 1) / (n_resamples + 1)


def stratified_bootstrap_weighted(
    per_task_values: Mapping[str, Sequence[float]],
    sizes: Mapping[str, int],
    n_resamples: int = 10000,
    confidence: float = 0.95,
    seed: int = 42,
) -> BootstrapResult:
    """Stratified bootstrap for a sample-weighted aggregate (ORR, OAM).

    Resamples within each task category and re-aggregates with the sample-size
    weights inside every resample, so the interval reflects the same
    weighting as the point estimate.
    """
    tasks = [t for t in per_task_values if per_task_values[t]]
    if not tasks:
        return BootstrapResult(0.0, 0.0, 0.0, 0.0, 0)
    total_w = sum(sizes[t] for t in tasks)
    point = sum(sizes[t] * (sum(per_task_values[t]) / len(per_task_values[t]))
                for t in tasks) / total_w

    rng = random.Random(seed)
    stats = []
    for _ in range(n_resamples):
        num = 0.0
        for t in tasks:
            vals = per_task_values[t]
            n = len(vals)
            s = 0.0
            for _ in range(n):
                s += vals[rng.randrange(n)]
            num += sizes[t] * (s / n)
        stats.append(num / total_w)
    stats.sort()
    alpha = (1.0 - confidence) / 2.0
    lo = _percentile(stats, alpha)
    hi = _percentile(stats, 1.0 - alpha)
    m = sum(stats) / len(stats)
    se = math.sqrt(sum((x - m) ** 2 for x in stats) / max(1, len(stats) - 1))
    return BootstrapResult(point, lo, hi, se, n_resamples)


# --------------------------------------------------------------------------
# Multiple-comparison correction
# --------------------------------------------------------------------------

def holm_bonferroni(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values, in the input order."""
    m = len(p_values)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, p_values[idx] * (m - rank))
        running = max(running, val)
        adjusted[idx] = running
    return adjusted


# --------------------------------------------------------------------------
# ICC
# --------------------------------------------------------------------------

def icc_2_1(ratings: Sequence[Sequence[float]]) -> float:
    """ICC(2,1): two-way random effects, absolute agreement, single measure.

    ``ratings[i][j]`` is the score of subject ``i`` by rater ``j``.
    """
    n = len(ratings)
    if n < 2:
        return float("nan")
    k = len(ratings[0])
    if k < 2:
        return float("nan")

    grand = sum(sum(r) for r in ratings) / (n * k)
    row_means = [sum(r) / k for r in ratings]
    col_means = [sum(ratings[i][j] for i in range(n)) / n for j in range(k)]

    ssr = k * sum((rm - grand) ** 2 for rm in row_means)
    ssc = n * sum((cm - grand) ** 2 for cm in col_means)
    sst = sum((x - grand) ** 2 for r in ratings for x in r)
    sse = sst - ssr - ssc

    msr = ssr / (n - 1)
    msc = ssc / (k - 1)
    mse = sse / ((n - 1) * (k - 1))

    denom = msr + (k - 1) * mse + k * (msc - mse) / n
    return (msr - mse) / denom if denom else float("nan")


def icc_2_k(ratings: Sequence[Sequence[float]]) -> float:
    """ICC(2,k): two-way random effects, absolute agreement, average measures."""
    n = len(ratings)
    if n < 2:
        return float("nan")
    k = len(ratings[0])
    single = icc_2_1(ratings)
    if math.isnan(single):
        return float("nan")
    return k * single / (1.0 + (k - 1) * single)


def icc_ci(
    icc: float,
    n: int,
    k: int,
    confidence: float = 0.95,
) -> tuple[float, float]:
    """F-distribution confidence interval for ICC(2,1) / ICC(2,k).

    Uses the standard F-based construction: with
    ``F = (1 + (k-1)*ICC) / (1 - ICC)`` and degrees of freedom
    ``(n-1, (k-1)(n-1))``, the bounds are
    ``(F_L - 1)/(F_L + k - 1)`` and ``(F_U - 1)/(F_U + k - 1)``.
    """
    if not (0.0 < icc < 1.0) or n < 3 or k < 2:
        return (float("nan"), float("nan"))
    alpha = (1.0 - confidence) / 2.0
    f_stat = (1.0 + (k - 1) * icc) / (1.0 - icc)
    d1, d2 = n - 1, (k - 1) * (n - 1)
    f_lo = f_stat / f_quantile(1.0 - alpha, d1, d2)
    f_hi = f_stat * f_quantile(1.0 - alpha, d2, d1)
    lo = (f_lo - 1.0) / (f_lo + k - 1.0)
    hi = (f_hi - 1.0) / (f_hi + k - 1.0)
    return (max(0.0, lo), min(1.0, hi))


# --------------------------------------------------------------------------
# Convenience
# --------------------------------------------------------------------------

def paired_table(
    rows: Sequence[dict],
    p_key: str = "p",
    name_key: str = "label",
    alpha: float = 0.05,
) -> list[dict]:
    """Attach Holm-adjusted p-values and a significance flag to a table."""
    ps = [float(r[p_key]) for r in rows]
    adj = holm_bonferroni(ps)
    out = []
    for r, pa in zip(rows, adj, strict=False):
        d = dict(r)
        d["p_holm"] = pa
        d["significant"] = pa < alpha
        out.append(d)
    return out

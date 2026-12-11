"""BGJS — Bridge Generation Judge Score (Section 4.1.3(3), Eq. 30).

A split-evaluation scheme is employed:

* the three text-oriented dimensions (``J_comp``, ``J_relv``, ``J_faith``) are
  scored by an LLM judge, with each sample evaluated independently three
  times and the mean adopted to reduce variance;
* the remaining three domain-specific dimensions (``J_reason``, ``J_spatial``,
  ``J_prac``) are manually scored by bridge-maintenance engineers.

Samples are distributed in round-robin mode, and a 20% random subset is
cross-reviewed by all three experts, yielding an intraclass correlation
coefficient reported as **ICC(2,k)** — two-way random effects, absolute
agreement, average measures.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from evaluation.metrics import BGJS_DIMENSIONS, EXPERT_DIMENSIONS, LLM_JUDGE_DIMENSIONS, bgjs

JUDGE_PROMPT = Path(__file__).resolve().parent.parent / "mmkg" / "prompts_zh" / "06_llm_judge.txt"


@dataclass
class JudgeSample:
    qid: str
    method: str
    query: str
    evidence_list: str
    answer: str
    #: set by the LLM judge, one entry per repeat
    llm_scores: list[dict[str, float]] = field(default_factory=list)
    #: set by the engineers; may hold one or three raters
    expert_scores: list[dict[str, float]] = field(default_factory=list)

    def llm_mean(self) -> dict[str, float]:
        """Mean over the three independent LLM evaluations."""
        if not self.llm_scores:
            return {}
        out: dict[str, float] = {}
        for d in LLM_JUDGE_DIMENSIONS:
            vals = [float(s[d]) for s in self.llm_scores if d in s]
            out[d] = sum(vals) / len(vals) if vals else 0.0
        return out

    def expert_mean(self) -> dict[str, float]:
        if not self.expert_scores:
            return {}
        out: dict[str, float] = {}
        for d in EXPERT_DIMENSIONS:
            vals = [float(s[d]) for s in self.expert_scores if d in s]
            out[d] = sum(vals) / len(vals) if vals else 0.0
        return out

    def combined(self) -> dict[str, float]:
        merged = {}
        merged.update(self.llm_mean())
        merged.update(self.expert_mean())
        return merged

    def score(self) -> float:
        c = self.combined()
        if len(c) != 6:
            raise ValueError(f"sample {self.qid}: incomplete dimension set {sorted(c)}")
        return bgjs(c)


def round_robin_assign(n_samples: int, n_raters: int) -> list[int]:
    """Assign each sample to one rater in round-robin mode."""
    return [i % n_raters for i in range(n_samples)]


def cross_review_subset(n_samples: int, fraction: float = 0.20, seed: int = 20261211) -> list[int]:
    """Indices of the random subset cross-reviewed by all raters."""
    rng = random.Random(seed)
    k = round(n_samples * fraction)
    return sorted(rng.sample(range(n_samples), k))


def blinded_order(n_samples: int, seed: int = 20261211) -> list[int]:
    """Shuffled presentation order, so that method identity cannot be inferred
    from position."""
    rng = random.Random(seed)
    order = list(range(n_samples))
    rng.shuffle(order)
    return order


def icc_from_samples(
    samples: Sequence[JudgeSample],
    dimensions: Sequence[str] = EXPERT_DIMENSIONS,
) -> dict[str, float]:
    """ICC(2,k) over the cross-reviewed subset, per dimension and averaged.

    A sample contributes only when at least two raters scored it, which is
    the case exactly for the cross-reviewed subset.
    """
    from evaluation.stats import icc_2_k

    per_dim: dict[str, float] = {}
    n_used = 0
    for d in dimensions:
        matrix = [
            [float(r[d]) for r in s.expert_scores]
            for s in samples
            if len(s.expert_scores) >= 2 and all(d in r for r in s.expert_scores)
        ]
        if len(matrix) < 2:
            continue
        n_used = max(n_used, len(matrix))
        per_dim[d] = icc_2_k(matrix)

    values = [v for v in per_dim.values() if v == v]  # drop NaN
    return {
        "per_dimension": per_dim,
        "mean": sum(values) / len(values) if values else float("nan"),
        "n_cross_reviewed": n_used,
        "form": "ICC(2,k)",
    }

"""Evaluation metrics — Eqs. (25)–(30) and the retrieval-stage measures.

All metrics are pure functions over per-question records, so that the same
code can score BridgeDualRAG and any baseline. The scoring protocol that maps
a baseline's coarse retrieval units onto atomic gold evidence is implemented
in :mod:`evaluation.protocol`.

===  =========================  ==========================================
Eq.  Metric                     Definition
===  =========================  ==========================================
(25) ORR                        sample-weighted mean of per-task Recall@K
(26) MRR                        mean reciprocal rank of the first relevant item
--   NDCG@10                    normalised discounted cumulative gain
--   SP@5 / PP@5                semantic / physical precision over top-5 items
(27) EM                         exact match after normalisation
(28) Kw-F1                      keyword precision / recall / F1
--   OAM                        sample-weighted mean of EM and Kw-F1
(29) P_evi / R_evi / Evi-F1     cited-evidence precision / recall / F1
(30) BGJS                       unweighted mean of six 1-5 Likert dimensions
===  =========================  ==========================================
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Task taxonomy (Table 3)
# --------------------------------------------------------------------------

TASK_SIZES: dict[str, int] = {
    "S-F": 1200, "S-R": 800,
    "P-F": 1200, "P-R": 800,
    "H-F": 1200, "H-R": 800,
}

FACTUAL_TASKS = frozenset({"S-F", "P-F", "H-F"})
REASONING_TASKS = frozenset({"S-R", "P-R", "H-R"})
SEMANTIC_TASKS = frozenset({"S-F", "S-R"})
PHYSICAL_TASKS = frozenset({"P-F", "P-R"})
HYBRID_TASKS = frozenset({"H-F", "H-R"})

#: SP@5 and PP@5 are evaluated only on Physical and Hybrid queries, because
#: Semantic queries do not involve physical entity anchoring (Section 4.1.3).
PRECISION_TASKS = PHYSICAL_TASKS | HYBRID_TASKS

#: Task-adaptive Recall@K: Recall@5 for factual tasks with high evidence
#: concentration, Recall@10 for reasoning tasks requiring cross-chapter and
#: cross-modal aggregation (Section 4.1.3(1)).
RECALL_K = {t: (5 if t in FACTUAL_TASKS else 10) for t in TASK_SIZES}


# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------

_NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")
_UNIT_ALIASES = {
    "mm": "mm", "毫米": "mm", "millimetre": "mm", "millimeter": "mm",
    "cm": "cm", "厘米": "cm", "m": "m", "米": "m", "metre": "m", "meter": "m",
    "kN": "kn", "kn": "kn", "千牛": "kn",
    "mpa": "mpa", "兆帕": "mpa",
    "m2": "m2", "m²": "m2", "平方米": "m2",
    "%": "%", "percent": "%",
}


def normalise_answer(text: str | None) -> str:
    """Normalise an answer string before exact-match comparison.

    Handles units, numerals, identifiers, full-width / half-width characters
    and whitespace, as required by Section 4.1.3(2)i.
    """
    if text is None:
        return ""
    s = str(text)
    # full-width -> half-width
    out = []
    for ch in s:
        code = ord(ch)
        if 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        elif code == 0x3000:
            out.append(" ")
        else:
            out.append(ch)
    s = "".join(out)
    s = s.casefold()
    s = s.replace("＃", "#").replace("＃", "#")
    s = re.sub(r"[\s]+", "", s)
    s = re.sub(r"[，,；;。.、]", "", s)
    # normalise unit aliases
    for alias, canonical in sorted(_UNIT_ALIASES.items(), key=lambda kv: -len(kv[0])):
        s = s.replace(alias.casefold(), canonical)
    # normalise decimal separator inside numbers
    s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    return s


def normalise_number_token(tok: str) -> str:
    """Canonical form of a numeric token: strip trailing zeros."""
    try:
        v = float(tok.replace(",", "."))
    except ValueError:
        return tok
    if v == int(v):
        return str(int(v))
    return f"{v:.6f}".rstrip("0").rstrip(".")


# --------------------------------------------------------------------------
# Retrieval metrics
# --------------------------------------------------------------------------

def recall_at_k(retrieved: Sequence[str], gold: Iterable[str], k: int) -> float:
    """Fraction of gold evidence units covered by the top-k retrieved items.

    ``retrieved`` holds the *mapped* atomic units of each retrieved item in
    rank order, already flattened by :mod:`evaluation.protocol`; see that
    module for how a chunk or graph node is mapped onto atomic units.
    """
    gold_set = set(gold)
    if not gold_set:
        return 0.0
    covered: set[str] = set()
    for item in list(retrieved)[:k]:
        covered |= set(item) if isinstance(item, (set, frozenset, list, tuple)) else {item}
    return len(covered & gold_set) / len(gold_set)


def mrr(retrieved: Sequence[str], gold: Iterable[str]) -> float:
    """Eq. (26): reciprocal rank of the first relevant item."""
    gold_set = set(gold)
    if not gold_set:
        return 0.0
    for i, item in enumerate(retrieved, start=1):
        units = set(item) if isinstance(item, (set, frozenset, list, tuple)) else {item}
        if units & gold_set:
            return 1.0 / i
    return 0.0


def ndcg_at_k(retrieved: Sequence[str], gold: Iterable[str], k: int = 10) -> float:
    """NDCG@k with binary relevance."""
    gold_set = set(gold)
    if not gold_set:
        return 0.0
    dcg = 0.0
    for i, item in enumerate(list(retrieved)[:k], start=1):
        units = set(item) if isinstance(item, (set, frozenset, list, tuple)) else {item}
        rel = 1.0 if units & gold_set else 0.0
        dcg += rel / math.log2(i + 1)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(gold_set), k) + 1))
    return dcg / ideal if ideal else 0.0


def precision_at_5(
    items: Sequence[Mapping[str, object]],
    gold: Iterable[str],
    require_physical: bool,
) -> float:
    """SP@5 / PP@5 over the top-5 *items* (not atomic units).

    An item counts as semantically relevant when its mapped atomic set
    intersects the gold evidence set. It counts as physically correct when, in
    addition, the spatial description in its source text matches the target
    component under the document-level criterion of Section 4.1.1.1.

    An item that carries no spatial description at all is scored as
    physically incorrect — a deliberately conservative rule that
    disadvantages the baselines, as stated in the paper.
    """
    gold_set = set(gold)
    top = list(items)[:5]
    if not top:
        return 0.0
    hits = 0
    for it in top:
        units = set(it.get("units", ()))  # type: ignore[arg-type]
        if not (units & gold_set):
            continue
        if require_physical and not bool(it.get("physically_correct", False)):
            continue
        hits += 1
    return hits / 5.0


# --------------------------------------------------------------------------
# Generation metrics
# --------------------------------------------------------------------------

def exact_match(predicted: str | None, gold: str | None) -> int:
    """Eq. (27): token-level exact match after normalisation.

    Computed on the **final-answer field only** (the C component of
    Eq. (24)), not on the reasoning process or the evidence list; those are
    scored separately by Evi-F1 and by the BGJS dimensions.
    """
    return int(normalise_answer(predicted) == normalise_answer(gold))


def keyword_f1(
    pred_keywords: Iterable[str],
    gold_keywords: Iterable[str],
) -> tuple[float, float, float]:
    """Eq. (28): keyword precision, recall and F1.

    Keyword sets are produced by the same procedure on both sides (jieba
    segmentation with a bridge-domain dictionary, part-of-speech filtering,
    and normalisation of case, punctuation and full-width digits). The gold
    keyword set is fixed at annotation time and stored with the question, so
    scoring does not depend on the generator's own phrasing.
    """
    p = set(k.casefold() for k in pred_keywords)
    g = set(k.casefold() for k in gold_keywords)
    if not p and not g:
        return 0.0, 0.0, 0.0
    inter = len(p & g)
    prec = inter / len(p) if p else 0.0
    rec = inter / len(g) if g else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return prec, rec, f1


def evidence_f1(
    cited: Iterable[str],
    gold: Iterable[str],
) -> tuple[float, float, float]:
    """Eq. (29): cited-evidence precision, recall and F1."""
    c = set(cited)
    g = set(gold)
    if not g:
        return 0.0, 0.0, 0.0
    inter = len(c & g)
    prec = inter / len(c) if c else 0.0
    rec = inter / len(g)
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    return prec, rec, f1


# --------------------------------------------------------------------------
# BGJS
# --------------------------------------------------------------------------

BGJS_DIMENSIONS = ("J_comp", "J_relv", "J_faith", "J_reason", "J_spatial", "J_prac")

#: The first three text-oriented dimensions are scored by the LLM judge; the
#: remaining three domain-specific dimensions are scored by engineers.
LLM_JUDGE_DIMENSIONS = BGJS_DIMENSIONS[:3]
EXPERT_DIMENSIONS = BGJS_DIMENSIONS[3:]


def bgjs(scores: Mapping[str, float]) -> float:
    """Eq. (30): unweighted mean of the six 1-5 Likert dimensions."""
    missing = [d for d in BGJS_DIMENSIONS if d not in scores]
    if missing:
        raise ValueError(
            f"BGJS needs all 6 dimensions; missing {missing}. "
            f"Expected exactly {list(BGJS_DIMENSIONS)}."
        )
    vals = [float(scores[d]) for d in BGJS_DIMENSIONS]
    return sum(vals) / 6.0


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------

@dataclass
class PerTaskScore:
    task: str
    n: int
    value: float


def overall_retrieval_recall(per_task: Mapping[str, float], sizes: Mapping[str, int] | None = None) -> float:
    """Eq. (25): ORR, the sample-weighted mean of per-task Recall@K."""
    sz = sizes or TASK_SIZES
    num = sum(sz[t] * per_task[t] for t in per_task if t in sz)
    den = sum(sz[t] for t in per_task if t in sz)
    return num / den if den else 0.0


def overall_answer_matching(per_task: Mapping[str, float], sizes: Mapping[str, int] | None = None) -> float:
    """OAM, the sample-weighted mean of EM (factual) and Kw-F1 (reasoning)."""
    return overall_retrieval_recall(per_task, sizes)


def weighted_mean(values: Mapping[str, float], sizes: Mapping[str, int]) -> float:
    num = sum(sizes[t] * values[t] for t in values if t in sizes)
    den = sum(sizes[t] for t in values if t in sizes)
    return num / den if den else 0.0


# --------------------------------------------------------------------------
# Per-question record
# --------------------------------------------------------------------------

@dataclass
class QuestionResult:
    """One question's scores, the unit of the paired statistical tests."""

    qid: str
    task: str
    method: str

    # retrieval
    recall_hit: int = 0                 # 1 if all gold units covered at K
    recall_value: float = 0.0
    mrr_value: float = 0.0
    ndcg_value: float = 0.0
    sp5_hits: int = 0
    pp5_hits: int = 0

    # generation
    em: int | None = None               # factual tasks only
    kw_f1: float | None = None          # reasoning tasks only
    p_evi: float | None = None
    r_evi: float | None = None
    evi_f1: float | None = None

    # judge
    bgjs_scores: dict[str, float] = field(default_factory=dict)

    @property
    def is_factual(self) -> bool:
        return self.task in FACTUAL_TASKS

    @property
    def is_precision_task(self) -> bool:
        return self.task in PRECISION_TASKS

    def generation_value(self) -> float | None:
        """The generation score used in OAM: EM for factual, Kw-F1 for reasoning."""
        return float(self.em) if self.is_factual else self.kw_f1


def aggregate(
    results: Sequence[QuestionResult],
    sizes: Mapping[str, int] | None = None,
) -> dict[str, object]:
    """Aggregate per-question records into the reported table row."""
    sz = sizes or TASK_SIZES
    by_task: dict[str, list[QuestionResult]] = {}
    for r in results:
        by_task.setdefault(r.task, []).append(r)

    recall_by_task: dict[str, float] = {}
    gen_by_task: dict[str, float] = {}
    for t, rs in by_task.items():
        recall_by_task[t] = 100.0 * sum(r.recall_value for r in rs) / len(rs)
        gv = [r.generation_value() for r in rs if r.generation_value() is not None]
        if gv:
            gen_by_task[t] = 100.0 * sum(gv) / len(gv)

    prec = [r for r in results if r.is_precision_task]
    n_prec = len(prec)
    sp5 = 100.0 * sum(r.sp5_hits for r in prec) / (5 * n_prec) if n_prec else 0.0
    pp5 = 100.0 * sum(r.pp5_hits for r in prec) / (5 * n_prec) if n_prec else 0.0

    evi = [r for r in results if r.evi_f1 is not None]
    evi_f1 = 100.0 * sum(r.evi_f1 for r in evi) / len(evi) if evi else 0.0
    p_evi = 100.0 * sum(r.p_evi for r in evi) / len(evi) if evi else 0.0
    r_evi = 100.0 * sum(r.r_evi for r in evi) / len(evi) if evi else 0.0

    bg = [r for r in results if len(r.bgjs_scores) == 6]
    bgjs_mean = sum(bgjs(r.bgjs_scores) for r in bg) / len(bg) if bg else 0.0

    return {
        "n": len(results),
        "recall_by_task": recall_by_task,
        "generation_by_task": gen_by_task,
        "ORR": overall_retrieval_recall(recall_by_task, sz),
        "OAM": overall_answer_matching(gen_by_task, sz) if gen_by_task else 0.0,
        "SP@5": sp5,
        "PP@5": pp5,
        "delta": pp5 - sp5,
        "MRR": sum(r.mrr_value for r in results) / len(results) if results else 0.0,
        "NDCG@10": sum(r.ndcg_value for r in results) / len(results) if results else 0.0,
        "P_evi": p_evi,
        "R_evi": r_evi,
        "Evi-F1": evi_f1,
        "BGJS": bgjs_mean,
        "n_precision_tasks": n_prec,
        "n_evi": len(evi),
        "n_bgjs": len(bg),
    }

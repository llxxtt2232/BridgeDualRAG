"""Scoring protocol across heterogeneous retrieval units (Section 4.1.3(4)).

Gold evidence is atomic — a sentence, a table cell, an image region — whereas
several baselines return chunks or graph nodes. To keep the comparison fair,
all methods are scored under a single mapping rule.

**Mapping rule.** Each returned item is mapped to the set of atomic evidence
units it contains, using the provenance pointers produced by the shared layout
parser: a chunk maps to the units whose provenance ranges fall inside it, and
a graph node maps to the units bound to it through its provenance. A retrieved
item is credited as a hit for a gold unit **if and only if** its mapped set
contains that unit.

**This rule is favourable to chunk-based baselines**, since a coarse chunk can
over-cover but never under-cover. The paper states this explicitly.

**SP@5 / PP@5** are computed over the top-5 *items* rather than the top-5
atomic units, so that a method returning one item covering many units is not
penalised. An item is semantically relevant if its mapped set intersects the
gold evidence set, and physically correct if the spatial description in its
source text matches the target component under the document-level criterion
of Section 4.1.1.1. Items carrying no spatial description are scored as
physically incorrect — a conservative rule that disadvantages the baselines.

**Evi-F1** is reported only for methods that produce citations; methods
without citation output are marked ``n/a`` rather than assigned a structurally
zero score.

**EM** is computed on the final-answer field only (the C component of
Eq. (24)) after normalisation; the reasoning and evidence fields are scored
separately by Evi-F1 and by the BGJS dimensions.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Provenance
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class AtomicUnit:
    """An atomic evidence unit in the source documents (Section 3.3.1)."""

    unit_id: str
    modality: str                 # text | table | image
    document: str
    page: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    spatial_description: str | None = None   # as written in the source record

    def in_range(self, start: int, end: int) -> bool:
        if self.char_start is None or self.char_end is None:
            return False
        return self.char_start >= start and self.char_end <= end


@dataclass(frozen=True)
class RetrievedItem:
    """One item returned by a retrieval method.

    ``unit_ids`` is the *mapped* atomic set. For a method that already returns
    atomic evidence, it holds the unit itself; for a chunk-based method it
    holds every unit whose provenance range falls inside the chunk; for a
    graph node it holds the units bound to the node.
    """

    item_id: str
    rank: int
    unit_ids: frozenset[str] = field(default_factory=frozenset)
    #: whether the item's source text carries a spatial description that
    #: matches the target component under the document-level criterion.
    physically_correct: bool = False
    has_spatial_description: bool = False


def map_chunk_to_units(
    chunk_char_start: int,
    chunk_char_end: int,
    units: Iterable[AtomicUnit],
) -> frozenset[str]:
    """Map a chunk onto the atomic units whose provenance falls inside it."""
    return frozenset(
        u.unit_id for u in units if u.in_range(chunk_char_start, chunk_char_end)
    )


def map_node_to_units(bound_unit_ids: Iterable[str]) -> frozenset[str]:
    """Map a graph or tree node onto the units bound through its provenance."""
    return frozenset(bound_unit_ids)


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

def covered_units(items: Sequence[RetrievedItem], k: int | None = None) -> set[str]:
    """Union of the mapped sets of the top-k items."""
    top = list(items) if k is None else list(items)[:k]
    out: set[str] = set()
    for it in top:
        out |= set(it.unit_ids)
    return out


def recall_at_k(items: Sequence[RetrievedItem], gold: Iterable[str], k: int) -> float:
    """Fraction of gold units covered by the union of the top-k mapped sets."""
    gold_set = set(gold)
    if not gold_set:
        return 0.0
    return len(covered_units(items, k) & gold_set) / len(gold_set)


def first_relevant_rank(items: Sequence[RetrievedItem], gold: Iterable[str]) -> int | None:
    gold_set = set(gold)
    for it in sorted(items, key=lambda x: x.rank):
        if set(it.unit_ids) & gold_set:
            return it.rank
    return None


def mrr(items: Sequence[RetrievedItem], gold: Iterable[str]) -> float:
    r = first_relevant_rank(items, gold)
    return 1.0 / r if r else 0.0


def ndcg_at_k(items: Sequence[RetrievedItem], gold: Iterable[str], k: int = 10) -> float:
    import math

    gold_set = set(gold)
    if not gold_set:
        return 0.0
    top = sorted(items, key=lambda x: x.rank)[:k]
    dcg = 0.0
    for i, it in enumerate(top, start=1):
        rel = 1.0 if set(it.unit_ids) & gold_set else 0.0
        dcg += rel / math.log2(i + 1)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(gold_set), k) + 1))
    return dcg / ideal if ideal else 0.0


def precision_at_5(
    items: Sequence[RetrievedItem],
    gold: Iterable[str],
    require_physical: bool,
) -> tuple[float, int, int]:
    """SP@5 or PP@5 over the top-5 *items*.

    Returns ``(score, semantically_relevant_hits, physically_correct_hits)``.
    An item with no spatial description is scored as physically incorrect.
    """
    gold_set = set(gold)
    top = sorted(items, key=lambda x: x.rank)[:5]
    sem = 0
    phy = 0
    for it in top:
        if not (set(it.unit_ids) & gold_set):
            continue
        sem += 1
        if it.has_spatial_description and it.physically_correct:
            phy += 1
    denom = 5.0
    score = (phy if require_physical else sem) / denom
    return score, sem, phy


# --------------------------------------------------------------------------
# Citation handling
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class CitationSupport:
    """Whether a method produces citations at all."""

    produces_citations: bool


def evidence_scores(
    cited: Iterable[str] | None,
    gold: Iterable[str],
    support: CitationSupport,
) -> dict[str, float | None]:
    """P_evi / R_evi / Evi-F1, or ``None`` when the method cites nothing.

    A structurally zero score is **not** reported as a comparable
    measurement; the paper marks such methods ``n/a`` in Table 5.
    """
    if not support.produces_citations:
        return {"P_evi": None, "R_evi": None, "Evi-F1": None, "n_cited": 0}
    c = set(cited or ())
    g = set(gold)
    if not g:
        return {"P_evi": None, "R_evi": None, "Evi-F1": None, "n_cited": len(c)}
    inter = len(c & g)
    p = inter / len(c) if c else 0.0
    r = inter / len(g)
    f1 = (2 * p * r / (p + r)) if (p + r) else 0.0
    return {"P_evi": p, "R_evi": r, "Evi-F1": f1, "n_cited": len(c)}


# --------------------------------------------------------------------------
# Answer extraction for EM
# --------------------------------------------------------------------------

def extract_final_answer(structured: Mapping[str, object] | None) -> str | None:
    """Pull the final-answer field out of a three-part structured answer.

    Eq. (24) defines ``A = (R, C, L)``. EM is computed on ``C`` only. For a
    baseline that produces a free-form string, the caller should pass the
    answer string itself, which is then normalised the same way.
    """
    if structured is None:
        return None
    for key in ("Final_Answer", "final_answer", "C", "answer"):
        if key in structured:
            val = structured[key]
            if isinstance(val, Mapping):
                for sub in ("direct_answer", "answer", "value"):
                    if sub in val:
                        return str(val[sub])
                return None
            return str(val)
    return None


def score_question(
    items: Sequence[RetrievedItem],
    gold_units: Iterable[str],
    task: str,
    recall_k: int,
    produces_citations: bool = True,
    cited_units: Iterable[str] | None = None,
) -> dict[str, float | int | None]:
    """Score one question under the unified protocol."""
    from evaluation.metrics import PRECISION_TASKS

    out: dict[str, float | int | None] = {}
    out["recall"] = recall_at_k(items, gold_units, recall_k)
    out["mrr"] = mrr(items, gold_units)
    out["ndcg@10"] = ndcg_at_k(items, gold_units, 10)

    if task in PRECISION_TASKS:
        sp, sem, phy = precision_at_5(items, gold_units, require_physical=False)
        pp, _sem2, phy2 = precision_at_5(items, gold_units, require_physical=True)
        out["SP@5"] = sp
        out["PP@5"] = pp
        out["sp5_hits"] = sem
        out["pp5_hits"] = phy2
    else:
        out["SP@5"] = None
        out["PP@5"] = None
        out["sp5_hits"] = 0
        out["pp5_hits"] = 0

    ev = evidence_scores(cited_units, gold_units, CitationSupport(produces_citations))
    out.update(ev)
    return out

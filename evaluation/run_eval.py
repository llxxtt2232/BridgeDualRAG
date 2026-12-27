"""End-to-end evaluation entry point.

Reads per-question result records, scores them under the unified protocol,
aggregates into the reported table row, and runs the statistical tests.

Input format (JSONL, one record per question per method)::

    {"qid": "q0001", "task": "P-F", "method": "BridgeDualRAG",
     "retrieved": [{"item_id": "i1", "rank": 1, "units": ["u1","u2"],
                    "has_spatial_description": true, "physically_correct": true}],
     "gold_units": ["u1"],
     "answer": "0.2 mm", "gold_answer": "0.2mm",
     "pred_keywords": [...], "gold_keywords": [...],
     "cited_units": ["u1"], "produces_citations": true}

Usage::

    python -m evaluation.run_eval results.jsonl --out table.json
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from evaluation.metrics import (
    RECALL_K,
    QuestionResult,
    aggregate,
    evidence_f1,
    exact_match,
    keyword_f1,
)
from evaluation.protocol import RetrievedItem, mrr, ndcg_at_k, precision_at_5, recall_at_k
from evaluation.stats import holm_bonferroni, paired_proportion


def score_record(rec: dict[str, Any]) -> QuestionResult:
    """Score one per-question record under the unified protocol."""
    task = rec["task"]
    items = [
        RetrievedItem(
            item_id=str(it.get("item_id", i)),
            rank=int(it.get("rank", i + 1)),
            unit_ids=frozenset(it.get("units", ())),
            physically_correct=bool(it.get("physically_correct", False)),
            has_spatial_description=bool(it.get("has_spatial_description", False)),
        )
        for i, it in enumerate(rec.get("retrieved", []))
    ]
    gold = list(rec.get("gold_units", ()))
    k = RECALL_K.get(task, 10)

    out = QuestionResult(qid=rec["qid"], task=task, method=rec.get("method", "?"))
    out.recall_value = recall_at_k(items, gold, k)
    out.mrr_value = mrr(items, gold)
    out.ndcg_value = ndcg_at_k(items, gold, 10)

    from evaluation.metrics import PRECISION_TASKS
    if task in PRECISION_TASKS:
        _sp, sem, _phy = precision_at_5(items, gold, require_physical=False)
        _pp, _s2, phy = precision_at_5(items, gold, require_physical=True)
        out.sp5_hits = sem
        out.pp5_hits = phy

    if rec.get("produces_citations", True):
        p, r, f = evidence_f1(rec.get("cited_units", ()), gold)
        out.p_evi, out.r_evi, out.evi_f1 = p, r, f

    if task.endswith("-F"):
        out.em = exact_match(rec.get("answer"), rec.get("gold_answer"))
    else:
        _p, _r, f = keyword_f1(rec.get("pred_keywords", ()), rec.get("gold_keywords", ()))
        out.kw_f1 = f

    if rec.get("bgjs_scores"):
        out.bgjs_scores = dict(rec["bgjs_scores"])
    return out


def load_jsonl(path: str | Path) -> list[dict]:
    out = []
    with Path(path).open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def paired_tests(
    records_a: list[dict],
    records_b: list[dict],
    tasks: Iterable[str] | None = None,
) -> list[dict]:
    """McNemar tests per task, with Holm correction across tasks."""
    by_qid_b = {r["qid"]: r for r in records_b}
    rows: list[dict] = []
    task_list = list(tasks) if tasks else sorted({r["task"] for r in records_a})
    for task in task_list:
        b = c = n = 0
        for ra in records_a:
            if ra["task"] != task:
                continue
            rb = by_qid_b.get(ra["qid"])
            if rb is None:
                continue
            sa = score_record(ra)
            sb = score_record(rb)
            hit_a = sa.recall_value >= 0.999
            hit_b = sb.recall_value >= 0.999
            n += 1
            if hit_a and not hit_b:
                b += 1
            elif hit_b and not hit_a:
                c += 1
        if n == 0:
            continue
        r = paired_proportion(b, c, n)
        rows.append({"task": task, "n": n, "b": b, "c": c,
                     "delta": r["delta"], "lo": r["lo"], "hi": r["hi"], "p": r["p"]})
    ps = [row["p"] for row in rows]
    for row, pa in zip(rows, holm_bonferroni(ps), strict=False):
        row["p_holm"] = pa
        row["significant"] = pa < 0.05
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Score per-question results.")
    ap.add_argument("results", help="JSONL of per-question records")
    ap.add_argument("--baseline", default=None,
                    help="JSONL of the strongest baseline, for paired tests")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    records = load_jsonl(args.results)
    results = [score_record(r) for r in records]
    table = aggregate(results)

    payload: dict[str, Any] = {"aggregate": table}
    if args.baseline:
        payload["paired"] = paired_tests(records, load_jsonl(args.baseline))

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

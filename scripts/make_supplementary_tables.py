#!/usr/bin/env python3
"""Emit the supplementary statistical tables from per-question outputs.

    python scripts/make_supplementary_tables.py ours.jsonl baseline.jsonl \
        --out supplementary/

Produces:
  * Table S1 — run-to-run variance across seeds
  * Table S2 — paired tests with Holm correction
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation.run_eval import load_jsonl, paired_tests, score_record  # noqa: E402
from evaluation.stats import holm_bonferroni  # noqa: E402


def seed_table(records: list[dict], seeds: list[str]) -> dict:
    """Table S1: mean and standard deviation across seeds."""
    from evaluation.metrics import aggregate

    by_seed: dict[str, list[dict]] = {}
    for r in records:
        by_seed.setdefault(str(r.get("seed", "default")), []).append(r)

    rows: dict[str, dict] = {}
    for seed, recs in by_seed.items():
        agg = aggregate([score_record(r) for r in recs])
        for key in ("ORR", "SP@5", "PP@5", "OAM", "Evi-F1", "BGJS"):
            rows.setdefault(key, {})[seed] = agg.get(key)

    out = {}
    for key, per_seed in rows.items():
        vals = [v for v in per_seed.values() if v is not None]
        if not vals:
            continue
        mean = sum(vals) / len(vals)
        sd = (sum((v - mean) ** 2 for v in vals) / (len(vals) - 1)) ** 0.5 if len(vals) > 1 else 0.0
        out[key] = {"per_seed": per_seed, "mean": mean, "sd": sd, "n_seeds": len(vals)}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("ours")
    ap.add_argument("baseline")
    ap.add_argument("--out", default="supplementary")
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ours = load_jsonl(args.ours)
    base = load_jsonl(args.baseline)

    s1 = seed_table(ours, [])
    (out / "TableS1_seed_variance.json").write_text(
        json.dumps(s1, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {out / 'TableS1_seed_variance.json'}")

    s2 = paired_tests(ours, base)
    (out / "TableS2_paired_tests.json").write_text(
        json.dumps(s2, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {out / 'TableS2_paired_tests.json'}")
    for row in s2:
        flag = "significant" if row["significant"] else "NOT significant"
        print(f"  {row['task']}: delta={row['delta']:+.4f} "
              f"CI=[{row['lo']:+.4f},{row['hi']:+.4f}] p_holm={row['p_holm']:.3e} {flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

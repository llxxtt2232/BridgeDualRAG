#!/usr/bin/env python3
"""Offline knowledge construction (Phase I of Section 3.1.2).

    python scripts/build_knowledge_base.py --config configs/default.yaml \
        --bridge configs/bridges.example.yaml --out runs/kb/B1

Steps: dual-tree parsing -> MSL decomposition -> three-task decoupled
extraction -> local subgraph aggregation -> OHCA Stage 0-3.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bpt.build_bpt import build_bpt, save_report  # noqa: E402
from dst.tree import build_dst  # noqa: E402
from dst.layout_parse import load_parsed  # noqa: E402
from mmkg.subgraph import build_local_subgraph  # noqa: E402
from ohca.pipeline import run_ohca  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--bridge", required=True, help="per-bridge YAML")
    ap.add_argument("--parsed", default=None, help="directory of parsed documents")
    ap.add_argument("--ifc", default=None, help="IFC 4.3 model")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    if args.ifc:
        bridge_id = Path(args.ifc).stem
        tree, report = build_bpt(args.ifc, bridge_id)
        save_report(report, out / "bpt_report.json")
        print(f"BPT: {tree.stats()}")
        print(f"mapping: {report['mapping']}")

    if args.parsed:
        docs = [load_parsed(p) for p in sorted(Path(args.parsed).glob("*.json"))]
        dst = build_dst(docs)
        (out / "dst_stats.json").write_text(
            json.dumps(dst.stats(), indent=2), encoding="utf-8"
        )
        print(f"DST: {dst.stats()}")

    print(f"\noutputs written to {out}")
    print("Next: run extraction (needs an LLM client) and then OHCA.")
    print("See docs/reproduction.md for the full sequence.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

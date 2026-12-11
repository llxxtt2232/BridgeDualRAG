"""End-to-end BPT construction from an IFC 4.3 model (Section 3.2.2)."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .ifc_extract import extract_elements
from .loccode import LocCode
from .psi_mapping import PsiMapper
from .topology import BridgePhysicalTree, derive_lateral_relations
from ohca.stage1_anchoring import BPTNode


def build_bpt(
    ifc_path: str,
    bridge_id: str,
    rules_path: str | Path | None = None,
    alignment_point=(0.0, 0.0, 0.0),
    alignment_dir=(1.0, 0.0, 0.0),
    deck_z: float = 0.0,
    ground_z: float = -20.0,
    system_map: dict[str, tuple[str, str]] | None = None,
) -> tuple[BridgePhysicalTree, dict[str, Any]]:
    """Extract, map and reorganise an IFC model into a Bridge Physical Tree.

    Returns ``(tree, report)`` where ``report`` carries the mapping summary
    and the exception pool, which is what the paper reports as the mapping
    accuracy and the manual-verification cost.
    """
    mapper = PsiMapper(rules_path) if rules_path else PsiMapper()
    elements = extract_elements(
        ifc_path, alignment_point, alignment_dir, deck_z, ground_z, system_map
    )
    results = mapper.map_all(elements)
    summary = mapper.summarise(results)

    tree = BridgePhysicalTree()
    bboxes: dict[str, Any] = {}
    exception_pool: list[dict] = []

    for el, res in zip(elements, results):
        if res.aggregate_into_system:
            continue
        if res.review_required or res.category is None:
            exception_pool.append(
                {"global_id": el.global_id, "ifc_type": el.ifc_type,
                 "reason": res.reason, "rule_id": res.rule_id}
            )
            continue
        system_code, _, category = res.category.partition(":")
        code = LocCode.from_sequence(
            [bridge_id, system_code, None, res.side, category, None, None]
        )
        tree.add_node(BPTNode(node_id=el.global_id, loc_code=code, is_component=True))
        if el.bbox is not None:
            bboxes[el.global_id] = el.bbox

    for rel in derive_lateral_relations(tree.components(), bboxes):
        tree.add_lateral(rel)

    report = {
        "bridge_id": bridge_id,
        "ifc_path": str(ifc_path),
        "mapping": summary,
        "exception_pool_size": len(exception_pool),
        "exception_pool": exception_pool,
        "tree": tree.stats(),
    }
    return tree, report


def save_report(report: dict[str, Any], path: str | Path) -> None:
    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2),
                          encoding="utf-8")


if __name__ == "__main__":  # pragma: no cover
    import argparse

    ap = argparse.ArgumentParser(description="Build a BPT from an IFC model.")
    ap.add_argument("ifc")
    ap.add_argument("--bridge-id", required=True)
    ap.add_argument("--report", default=None)
    args = ap.parse_args()

    _tree, _report = build_bpt(args.ifc, args.bridge_id)
    print(json.dumps(_report["mapping"], ensure_ascii=False, indent=2))
    print(json.dumps(_report["tree"], indent=2))
    if args.report:
        save_report(_report, args.report)

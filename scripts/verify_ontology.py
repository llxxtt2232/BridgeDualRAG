#!/usr/bin/env python3
"""Verify the ontology and the Psi rule set.

    python scripts/verify_ontology.py

Exits non-zero if any invariant fails. Run this in CI and before a release.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bpt.psi_mapping import validate_rules  # noqa: E402
from bpt.psi_rules_check import covered_ifc_types, load_spec  # noqa: E402
from ontology import source as S  # noqa: E402
from ontology.build_ontology import check_counts  # noqa: E402


def main() -> int:
    ok = True

    problems = check_counts()
    if problems:
        print("FAIL ontology counts:")
        for p in problems:
            print(f"  - {p}")
        ok = False
    else:
        print(f"OK   ontology: {len(S.TOP_LEVEL_CLASSES)} classes / "
              f"{len(S.STRUCTURAL_SYSTEMS)} systems / "
              f"{len(S.all_categories())} categories")

    spec = load_spec()
    known = {c["id"] for c in S.all_categories()}
    bad = validate_rules(spec, known)
    if bad:
        print("FAIL rule targets:")
        for b in bad:
            print(f"  - {b}")
        ok = False
    else:
        print(f"OK   Psi rules: {len(spec['rules'])} rules, all targets exist")

    types = covered_ifc_types(spec)
    print(f"OK   Psi covers {len(types)} IFC entity types")

    print("\nAll checks passed." if ok else "\nChecks FAILED.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Run the test suite without requiring pytest.

    python run_tests.py            # run everything
    python run_tests.py -q         # quiet
    python run_tests.py psi stats  # only modules whose name contains a filter

If pytest is installed you can equally run ``pytest``; the tests are written
in pytest style and use the real package when available.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from tests import _pytest_shim  # noqa: E402

_pytest_shim.install(force=True)

MODULES = [
    "tests.test_ontology",
    "tests.test_psi_mapping",
    "tests.test_loccode",
    "tests.test_anchoring_fusion",
    "tests.test_metrics",
    "tests.test_stats",
]


def main(argv: list[str]) -> int:
    verbose = "-q" not in argv
    filters = [a for a in argv if not a.startswith("-")]
    total_p = total_f = total_s = 0
    for name in MODULES:
        if filters and not any(f in name for f in filters):
            continue
        print(f"\n=== {name} ===")
        try:
            mod = importlib.import_module(name)
        except ModuleNotFoundError as e:
            print(f"  SKIP module ({e})")
            continue
        p, f, s = _pytest_shim.run_module(mod, verbose=verbose)
        total_p += p
        total_f += f
        total_s += s
    print(f"\n{'='*60}")
    print(f"passed={total_p}  failed={total_f}  skipped={total_s}")
    return 1 if total_f else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

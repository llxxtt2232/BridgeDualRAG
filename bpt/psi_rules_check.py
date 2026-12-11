"""Helpers for inspecting the Psi rule set without instantiating a mapper."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "psi_rules.json"


def load_spec(path: str | Path = DEFAULT_RULES_PATH) -> dict[str, Any]:
    """Load the raw rule-set JSON."""
    with Path(path).open(encoding="utf-8") as fh:
        return json.load(fh)


def rule_ids(spec: dict[str, Any] | None = None) -> list[str]:
    return [r["id"] for r in (spec or load_spec()).get("rules", [])]


def rules_for_type(ifc_type: str, spec: dict[str, Any] | None = None) -> list[dict]:
    """Every rule whose ``ifc_type`` condition admits ``ifc_type``."""
    out = []
    for r in (spec or load_spec()).get("rules", []):
        wanted = (r.get("when") or {}).get("ifc_type")
        if wanted is None:
            out.append(r)
        elif isinstance(wanted, str):
            if wanted.casefold() == ifc_type.casefold():
                out.append(r)
        elif any(str(w).casefold() == ifc_type.casefold() for w in wanted):
            out.append(r)
    return out


def covered_ifc_types(spec: dict[str, Any] | None = None) -> set[str]:
    types: set[str] = set()
    for r in (spec or load_spec()).get("rules", []):
        wanted = (r.get("when") or {}).get("ifc_type")
        if wanted is None:
            continue
        if isinstance(wanted, str):
            types.add(wanted)
        else:
            types.update(str(w) for w in wanted)
    return types

"""Build the O_B ontology artefacts from :mod:`ontology.source`.

Usage::

    python -m ontology.build_ontology            # write O_B.ttl + O_B.json
    python -m ontology.build_ontology --check    # assert counts only
    python -m ontology.build_ontology --out DIR  # write elsewhere

The emitted Turtle file is an OWL 2 DL ontology. It is deliberately written
without a dependency on ``rdflib`` so that the supplementary material can be
regenerated in a bare Python environment; the output is plain, hand-checkable
Turtle. Validate it with::

    pip install rdflib && python -c "import rdflib;g=rdflib.Graph();\
g.parse('ontology/O_B.ttl',format='turtle');print(len(g))"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import source as S

HERE = Path(__file__).resolve().parent

BASE = "https://bridgedualrag.org/ontology/O_B#"
PREFIXES = {
    "ob": BASE,
    "owl": "http://www.w3.org/2002/07/owl#",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
}


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

def check_counts() -> list[str]:
    """Return a list of problems; empty means the ontology is consistent."""
    problems: list[str] = []

    n_top = len(S.TOP_LEVEL_CLASSES)
    if n_top != S.EXPECTED_COUNTS["top_level_classes"]:
        problems.append(f"top-level classes: {n_top} != {S.EXPECTED_COUNTS['top_level_classes']}")

    n_sys = len(S.STRUCTURAL_SYSTEMS)
    if n_sys != S.EXPECTED_COUNTS["structural_systems"]:
        problems.append(f"structural systems: {n_sys} != {S.EXPECTED_COUNTS['structural_systems']}")

    cats = S.all_categories()
    n_cat = len(cats)
    if n_cat != S.EXPECTED_COUNTS["component_categories"]:
        problems.append(
            f"component categories: {n_cat} != {S.EXPECTED_COUNTS['component_categories']}"
        )

    # per-system counts
    per: dict[str, int] = {}
    for c in cats:
        per[c["system"]] = per.get(c["system"], 0) + 1
    for code, expected in S.EXPECTED_PER_SYSTEM.items():
        got = per.get(code, 0)
        if got != expected:
            problems.append(f"system {code}: {got} categories != expected {expected}")
    for code in per:
        if code not in S.EXPECTED_PER_SYSTEM:
            problems.append(f"system {code}: present in data but not in EXPECTED_PER_SYSTEM")

    if sum(S.EXPECTED_PER_SYSTEM.values()) != S.EXPECTED_COUNTS["component_categories"]:
        problems.append("EXPECTED_PER_SYSTEM does not sum to the total category count")

    # duplicate identifiers / duplicate names within a system
    ids = [c["id"] for c in cats]
    if len(ids) != len(set(ids)):
        dup = sorted({i for i in ids if ids.count(i) > 1})
        problems.append(f"duplicate category ids: {dup[:5]}")

    for code, raw_list in S.COMPONENT_CATEGORIES.items():
        names = [S.parse_category(r)[1] for r in raw_list]
        if len(names) != len(set(names)):
            dup = sorted({n for n in names if names.count(n) > 1})
            problems.append(f"system {code}: duplicate English names {dup[:5]}")

    # every system referenced by categories must be declared
    declared = {s[0] for s in S.STRUCTURAL_SYSTEMS}
    for code in S.COMPONENT_CATEGORIES:
        if code not in declared:
            problems.append(f"system {code} used by categories but not declared")

    # every system must have categories
    for code in declared:
        if not S.COMPONENT_CATEGORIES.get(code):
            problems.append(f"system {code} declared but has no categories")

    # group references
    groups = {g[0] for g in S.SYSTEM_GROUPS}
    for code, _zh, _en, group in S.STRUCTURAL_SYSTEMS:
        if group not in groups:
            problems.append(f"system {code}: unknown group {group}")

    # relation predicate uniqueness across categories
    seen: dict[str, str] = {}
    for cat, rels in S.RELATIONS.items():
        for pred, _zh, _sig in rels:
            if pred in seen:
                problems.append(f"predicate {pred} declared twice ({seen[pred]}, {cat})")
            seen[pred] = cat

    return problems


# --------------------------------------------------------------------------
# JSON artefact
# --------------------------------------------------------------------------

def build_json() -> dict:
    cats = S.all_categories()
    return {
        "ontology": "O_B",
        "title": "Bridge operation and maintenance domain ontology",
        "base": BASE,
        "counts": {
            "top_level_classes": len(S.TOP_LEVEL_CLASSES),
            "structural_systems": len(S.STRUCTURAL_SYSTEMS),
            "component_categories": len(cats),
            "subelements": len(S.SUBELEMENTS),
            "defect_types": len(S.DEFECT_TYPES),
            "metric_types": len(S.METRIC_TYPES),
            "auxiliary_types": len(S.AUXILIARY_TYPES),
            "relations": sum(len(v) for v in S.RELATIONS.values()),
        },
        "top_level_classes": [
            {"id": i, "zh": zh, "comment": cm} for i, zh, cm in S.TOP_LEVEL_CLASSES
        ],
        "system_groups": [{"id": i, "zh": zh} for i, zh in S.SYSTEM_GROUPS],
        "structural_systems": [
            {"code": c, "zh": zh, "en": en, "group": g,
             "n_categories": len(S.COMPONENT_CATEGORIES.get(c, []))}
            for c, zh, en, g in S.STRUCTURAL_SYSTEMS
        ],
        "component_categories": cats,
        "subelements": [{"id": i, "zh": zh} for i, zh in S.SUBELEMENTS],
        "defect_types": [{"id": i, "zh": zh} for i, zh in S.DEFECT_TYPES],
        "metric_types": [{"id": i, "zh": zh, "unit": u} for i, zh, u in S.METRIC_TYPES],
        "auxiliary_types": [{"id": i, "zh": zh} for i, zh in S.AUXILIARY_TYPES],
        "carriageway_sides": [{"id": i, "zh": zh} for i, zh in S.CARRIAGEWAY_SIDES],
        "side_null_tolerance_m": S.SIDE_NULL_TOLERANCE_M,
        "relations": {
            cat: [{"predicate": p, "zh": zh, "signature": sig} for p, zh, sig in rels]
            for cat, rels in S.RELATIONS.items()
        },
    }


# --------------------------------------------------------------------------
# Turtle artefact
# --------------------------------------------------------------------------

def _lit(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def _local(name: str) -> str:
    """Turn an identifier into a Turtle local name."""
    return name.replace(":", "_").replace("-", "_").replace(".", "_")


def build_ttl() -> str:
    L: list[str] = []
    a = L.append

    a("# O_B — Bridge operation and maintenance domain ontology")
    a("# BridgeDualRAG: BIM-Grounded Dual-Tree Multimodal Retrieval-Augmented Generation for Resolving Semantic–Physical Identity Mismatch in Bridge O&M")
    a("# Generated by ontology/build_ontology.py — do not edit by hand.")
    a("# Counts: 4 top-level classes / 15 structural systems / 378 component categories")
    a("")
    for p, uri in PREFIXES.items():
        a(f"@prefix {p}: <{uri}> .")
    a("")
    a("ob: <https://bridgedualrag.org/ontology/O_B> a owl:Ontology ;")
    a(f"    rdfs:label {_lit('Bridge O&M domain ontology')} ;")
    _ontology_comment = (
        "Domain ontology for bridge operation and maintenance. "
        "Defines the type vocabulary used by entity reconnaissance, "
        "the class and relation constraints consulted by the rule-based "
        "mapping function Psi (Eq. 5) and by the type-adaptive fusion "
        "(Eq. 13), and the graph schema S that bounds multi-hop "
        "expansion (Eq. 20)."
    )
    a(f"    rdfs:comment {_lit(_ontology_comment)} .")
    a("")

    # --- top-level classes ---
    a("# ---------------------------------------------------------------- top-level")
    for cid, zh, comment in S.TOP_LEVEL_CLASSES:
        a(f"ob:{_local(cid)} a owl:Class ;")
        a(f"    rdfs:label {_lit(zh)}@zh ;")
        a(f"    rdfs:label {_lit(cid)}@en ;")
        a(f"    rdfs:comment {_lit(comment)} .")
    a("")

    # --- system groups ---
    a("# ------------------------------------------------------------ system groups")
    for gid, zh in S.SYSTEM_GROUPS:
        a(f"ob:group_{_local(gid)} a owl:Class ;")
        a("    rdfs:subClassOf ob:StructuralComponent ;")
        a(f"    rdfs:label {_lit(zh)}@zh ;")
        a(f"    rdfs:label {_lit(gid)}@en .")
    a("")

    # --- systems ---
    a("# ------------------------------------------------------- structural systems")
    for code, zh, en, group in S.STRUCTURAL_SYSTEMS:
        n = len(S.COMPONENT_CATEGORIES.get(code, []))
        a(f"ob:system_{code} a owl:Class ;")
        a(f"    rdfs:subClassOf ob:group_{_local(group)} ;")
        a(f"    rdfs:label {_lit(zh)}@zh ;")
        a(f"    rdfs:label {_lit(en)}@en ;")
        a(f"    ob:systemCode {_lit(code)} ;")
        a(f"    ob:categoryCount {n} .")
    a("")

    # --- component categories ---
    a("# ---------------------------------------------------- component categories")
    a(f"# {len(S.all_categories())} categories; these are the level-5 values of the LocCode.")
    for c in S.all_categories():
        a(f"ob:cat_{_local(c['id'])} a owl:Class ;")
        a(f"    rdfs:subClassOf ob:system_{c['system']} ;")
        a(f"    rdfs:label {_lit(c['zh'])}@zh ;")
        a(f"    rdfs:label {_lit(c['en'])}@en ;")
        a(f"    ob:categoryId {_lit(c['id'])} ;")
        a(f"    ob:systemCode {_lit(c['system'])} .")
    a("")

    # --- subelements ---
    a("# ------------------------------- sub-elements (level 7 position vocabulary)")
    a("ob:SubElement a owl:Class .")
    for sid, zh in S.SUBELEMENTS:
        a(f"ob:sub_{_local(sid)} a owl:Class ;")
        a("    rdfs:subClassOf ob:SubElement ;")
        a(f"    rdfs:label {_lit(zh)}@zh ;")
        a(f"    rdfs:label {_lit(sid)}@en .")
    a("")

    # --- defect / metric / auxiliary ---
    a("# ----------------------------------------------------- defect vocabulary")
    for did, zh in S.DEFECT_TYPES:
        a(f"ob:defect_{_local(did)} a owl:Class ;")
        a("    rdfs:subClassOf ob:Defect ;")
        a(f"    rdfs:label {_lit(zh)}@zh ;")
        a(f"    rdfs:label {_lit(did)}@en .")
    a("")
    a("# ----------------------------------------------------- metric vocabulary")
    for mid, zh, unit in S.METRIC_TYPES:
        a(f"ob:metric_{_local(mid)} a owl:Class ;")
        a("    rdfs:subClassOf ob:InspectionMetric ;")
        a(f"    rdfs:label {_lit(zh)}@zh ;")
        a(f"    rdfs:label {_lit(mid)}@en ;")
        a(f"    ob:unit {_lit(unit)} .")
    a("")
    a("# --------------------------------------------------- auxiliary vocabulary")
    for aid, zh in S.AUXILIARY_TYPES:
        a(f"ob:aux_{_local(aid)} a owl:Class ;")
        a("    rdfs:subClassOf ob:AuxiliaryEntity ;")
        a(f"    rdfs:label {_lit(zh)}@zh ;")
        a(f"    rdfs:label {_lit(aid)}@en .")
    a("")

    # --- carriageway sides ---
    a("# ------------------------------------- carriageway side (level 4 vocabulary)")
    a("ob:CarriagewaySide a owl:Class .")
    for sid, zh in S.CARRIAGEWAY_SIDES:
        a(f"ob:side_{_local(sid)} a owl:Class ;")
        a("    rdfs:subClassOf ob:CarriagewaySide ;")
        a(f"    rdfs:label {_lit(zh)}@zh ;")
        a(f"    rdfs:label {_lit(sid)}@en .")
    a(f"ob:sideNullToleranceM {_lit(str(S.SIDE_NULL_TOLERANCE_M))} .")
    a("")

    # --- relations ---
    a("# -------------------------------------------------------------- relations")
    a("ob:Relation a owl:Class .")
    for cat, rels in S.RELATIONS.items():
        a(f"# {cat}")
        for pred, zh, sig in rels:
            a(f"ob:rel_{_local(pred)} a owl:ObjectProperty ;")
            a("    rdfs:subPropertyOf ob:relation ;")
            a(f"    rdfs:label {_lit(zh)}@zh ;")
            a(f"    rdfs:label {_lit(pred)}@en ;")
            a(f"    rdfs:comment {_lit(sig)} ;")
            a(f"    ob:relationCategory {_lit(cat)} .")
    a("ob:relation a owl:ObjectProperty .")
    a("")

    # --- annotation properties used above ---
    a("# -------------------------------------------------- annotation properties")
    for p in ("systemCode", "categoryId", "categoryCount", "unit",
              "relationCategory", "sideNullToleranceM"):
        a(f"ob:{p} a owl:AnnotationProperty .")
    a("")
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the O_B ontology artefacts.")
    ap.add_argument("--check", action="store_true", help="validate counts and exit")
    ap.add_argument("--out", type=Path, default=HERE, help="output directory")
    args = ap.parse_args(argv)

    problems = check_counts()
    if problems:
        print("ONTOLOGY CHECK FAILED", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print("ontology check passed:")
    for k, v in S.EXPECTED_COUNTS.items():
        print(f"  {k}: {v}")
    for code, n in S.EXPECTED_PER_SYSTEM.items():
        print(f"    {code}: {n}")

    if args.check:
        return 0

    args.out.mkdir(parents=True, exist_ok=True)
    ttl_path = args.out / "O_B.ttl"
    json_path = args.out / "O_B.json"
    ttl_path.write_text(build_ttl(), encoding="utf-8")
    json_path.write_text(json.dumps(build_json(), ensure_ascii=False, indent=2),
                         encoding="utf-8")
    print(f"wrote {ttl_path} ({ttl_path.stat().st_size} bytes)")
    print(f"wrote {json_path} ({json_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

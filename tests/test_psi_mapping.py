"""Tests for the ontology and the rule-based mapping function Psi."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bpt.psi_mapping import IfcElement, PsiMapper, validate_rules
from bpt.psi_rules_check import load_spec
from ontology import source as S
from ontology.build_ontology import build_json, build_ttl, check_counts


# --------------------------------------------------------------------------
# Ontology structure
# --------------------------------------------------------------------------

def test_ontology_counts():
    assert check_counts() == []
    assert len(S.TOP_LEVEL_CLASSES) == 4
    assert len(S.STRUCTURAL_SYSTEMS) == 15
    assert len(S.all_categories()) == 378


@pytest.mark.parametrize("code,expected", sorted(S.EXPECTED_PER_SYSTEM.items()))
def test_per_system_counts(code, expected):
    assert len(S.COMPONENT_CATEGORIES[code]) == expected


def test_per_system_sums_to_total():
    assert sum(S.EXPECTED_PER_SYSTEM.values()) == 378


def test_category_ids_unique():
    ids = [c["id"] for c in S.all_categories()]
    assert len(ids) == len(set(ids))


def test_every_system_has_categories():
    for code, _zh, _en, _group in S.STRUCTURAL_SYSTEMS:
        assert S.COMPONENT_CATEGORIES.get(code), f"system {code} has no categories"


def test_builders_run():
    js = build_json()
    assert js["counts"]["component_categories"] == 378
    ttl = build_ttl()
    assert ttl.count("a owl:Class") > 378
    assert "@prefix ob:" in ttl


def test_relations_are_unique():
    preds = [p for rels in S.RELATIONS.values() for p, _zh, _sig in rels]
    assert len(preds) == len(set(preds))


def test_cause_and_aggravate_are_causal():
    """Appendix B.1 originally put ``cause`` under Maintenance and omitted
    ``aggravate``; the revision moves both to the causal category."""
    causal = {p for p, _zh, _sig in S.RELATIONS["causal"]}
    maint = {p for p, _zh, _sig in S.RELATIONS["specification_maintenance"]}
    assert "cause" in causal and "aggravate" in causal
    assert "cause" not in maint


def test_replaced_at_relation_present():
    """Added in revision for Reviewer 3, Methods 8 (replaced components)."""
    preds = {p for rels in S.RELATIONS.values() for p, _zh, _sig in rels}
    assert "replaced_at" in preds


# --------------------------------------------------------------------------
# Psi rule set
# --------------------------------------------------------------------------

def test_rule_targets_exist_in_ontology():
    spec = load_spec()
    known = {c["id"] for c in S.all_categories()}
    assert validate_rules(spec, known) == []


def test_rule_ids_unique():
    spec = load_spec()
    ids = [r["id"] for r in spec["rules"]]
    assert len(ids) == len(set(ids))


# --------------------------------------------------------------------------
# Worked example: IfcBeam -> main girder / cross beam / cap beam
# --------------------------------------------------------------------------

def _beam(**kw) -> IfcElement:
    base = dict(
        global_id="2O2Fr$t4X7Zf8NOew3FLOH",
        ifc_type="IfcBeam",
        predefined_type="GIRDER",
        system_group="superstructure",
        system="SG",
        axis="parallel",
        elevation="deck_zone",
        lateral_offset_m=6.0,
    )
    base.update(kw)
    return IfcElement(**base)


def test_ifcbeam_main_girder():
    """Reviewer 2's worked example: IfcBeam classified as a main girder."""
    m = PsiMapper()
    el = _beam(properties={"Pset_BeamCommon.SectionForm": "steel_box_single_cell"})
    r = m.map(el)
    assert r.category == "SG:steel_box_girder_single_cell"
    assert r.rule_id == "R0001"
    assert r.resolved
    assert r.side == "left"


def test_ifcbeam_cross_beam():
    """Same entity type and containment, but a transverse axis."""
    m = PsiMapper()
    el = _beam(predefined_type=None, axis="transverse", system="DP")
    r = m.map(el)
    assert r.category == "DP:diaphragm_intermediate_cross_beam"
    assert r.rule_id == "R0007"


def test_ifcbeam_cap_beam():
    """Substructure containment with the elevation below the deck."""
    m = PsiMapper()
    el = _beam(
        predefined_type=None,
        system_group="substructure",
        system="PA",
        axis="transverse",
        elevation="below_deck",
    )
    r = m.map(el)
    assert r.category == "PA:pier_pile_cap_beam"
    assert r.rule_id == "R0008"


def test_ifcbeam_unresolved_section_goes_to_exception_pool():
    """No section form -> the category is NOT guessed from semantics."""
    m = PsiMapper()
    r = m.map(_beam())
    assert r.category is None
    assert r.review_required
    assert r.reason == "section_form_unresolved"


def test_ifcbeam_userdefined_never_resolves():
    m = PsiMapper()
    el = _beam(predefined_type="USERDEFINED",
               properties={"Pset_BeamCommon.SectionForm": "steel_box_single_cell"})
    r = m.map(el)
    assert r.category is None
    assert r.review_required
    assert r.reason == "predefined_type_userdefined"


def test_no_rule_matched_goes_to_exception_pool():
    m = PsiMapper()
    el = IfcElement(global_id="x", ifc_type="IfcBuildingElementProxy")
    r = m.map(el)
    assert r.category is None
    assert r.review_required
    assert r.reason == "no_rule_matched"


def test_ifcbridgepart_aggregates_into_system():
    m = PsiMapper()
    r = m.map(IfcElement(global_id="x", ifc_type="IfcBridgePart"))
    assert r.aggregate_into_system
    assert not r.review_required
    assert r.category is None


# --------------------------------------------------------------------------
# Level 4 (carriageway side)
# --------------------------------------------------------------------------

@pytest.mark.parametrize("offset,expected", [
    (6.0, "left"),
    (-6.0, "right"),
    (0.2, None),
    (0.0, None),
    (-0.5, None),
])
def test_side_derivation(offset, expected):
    m = PsiMapper()
    el = _beam(lateral_offset_m=offset,
               properties={"Pset_BeamCommon.SectionForm": "steel_box_single_cell"})
    assert m.map(el).side == expected


def test_side_unavailable_when_offset_missing():
    m = PsiMapper()
    el = _beam(lateral_offset_m=None,
               properties={"Pset_BeamCommon.SectionForm": "steel_box_single_cell"})
    side, reason = m.derive_side(el)
    assert side is None
    assert reason == "lateral_offset_unavailable"


def test_side_tolerance_is_configurable():
    m = PsiMapper(side_null_tolerance_m=3.0)
    el = _beam(lateral_offset_m=2.0)
    assert m.derive_side(el)[0] is None


# --------------------------------------------------------------------------
# Reporting
# --------------------------------------------------------------------------

def test_summarise_counts():
    m = PsiMapper()
    els = [
        _beam(properties={"Pset_BeamCommon.SectionForm": "steel_box_single_cell"}),
        _beam(global_id="b", predefined_type="USERDEFINED"),
        IfcElement(global_id="c", ifc_type="IfcBridgePart"),
    ]
    s = m.summarise(m.map_all(els))
    assert s["total"] == 3
    assert s["resolved"] == 1
    assert s["review_required"] == 1
    assert s["aggregated_into_system"] == 1
    assert "predefined_type_userdefined" in s["review_reasons"]


def test_property_lookup_is_case_insensitive():
    m = PsiMapper()
    el = _beam(properties={"pset_beamcommon.sectionform": "steel_box_single_cell"})
    assert m.map(el).category == "SG:steel_box_girder_single_cell"


def test_rule_table_is_serialisable():
    m = PsiMapper()
    json.dumps(m.rule_table())

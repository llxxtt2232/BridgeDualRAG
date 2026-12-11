"""Thin ontology tests; the bulk live in test_psi_mapping.py."""

from __future__ import annotations

from ontology import source as S
from ontology.build_ontology import build_json, build_ttl, check_counts


def test_check_counts_clean():
    assert check_counts() == []


def test_counts():
    assert len(S.TOP_LEVEL_CLASSES) == 4
    assert len(S.STRUCTURAL_SYSTEMS) == 15
    assert len(S.all_categories()) == 378


def test_all_categories_have_both_languages():
    for c in S.all_categories():
        assert c["zh"] and c["en"]
        assert c["id"].startswith(c["system"] + ":")


def test_json_artefact_is_complete():
    js = build_json()
    assert js["counts"]["component_categories"] == 378
    assert len(js["component_categories"]) == 378
    assert len(js["structural_systems"]) == 15
    assert js["side_null_tolerance_m"] == S.SIDE_NULL_TOLERANCE_M


def test_ttl_artefact_declares_ontology():
    ttl = build_ttl()
    assert "a owl:Ontology" in ttl
    assert "ob:StructuralComponent a owl:Class" in ttl
    assert "ob:rel_replaced_at" in ttl


def test_metric_units_present():
    for _id, _zh, unit in S.METRIC_TYPES:
        assert unit

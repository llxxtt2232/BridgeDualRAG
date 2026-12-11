"""Tests for the seven-level LocCode and Eq. (12)."""

from __future__ import annotations

import pytest

from bpt.loccode import (
    DEFAULT_LEVEL_WEIGHTS,
    N_LEVELS,
    LocCode,
    uniqueness_margin,
    weighted_match_score,
)


def test_requires_seven_levels():
    with pytest.raises(ValueError):
        LocCode(("a", "b"))


def test_from_sequence_pads_with_nulls():
    lc = LocCode.from_sequence(["B1", "SG"])
    assert len(lc.levels) == N_LEVELS
    assert lc.bridge == "B1"
    assert lc.system == "SG"
    assert lc.segment is None
    assert lc.specificity() == 2


def test_parse():
    lc = LocCode.parse("B1/SG/N2/Left/Steel-box-girder/1#/Top Plate")
    assert lc.bridge == "B1"
    assert lc.subelement == "Top Plate"
    assert lc.specificity() == 7


def test_null_tokens_normalised():
    lc = LocCode.from_sequence(["B1", "null", "-", "N/A", "未知"])
    assert lc.levels[1:5] == (None, None, None, None)


def test_empty():
    assert LocCode().is_empty()
    assert LocCode().specificity() == 0


def test_shared_levels_is_intersection():
    a = LocCode.from_sequence(["B1", "SG", None, "Left"])
    b = LocCode.from_sequence(["B1", "SG", "N2", None])
    assert a.shared_levels(b) == (0, 1)


def test_level_match_ignores_case_and_punctuation():
    a = LocCode.from_sequence(["B1", None, None, None, None, "1#"])
    b = LocCode.from_sequence(["b1", None, None, None, None, "1"])
    assert a.level_match(b, 0)
    assert a.level_match(b, 5)


def test_conflicts_with():
    a = LocCode.from_sequence(["B1", "SG", "N2"])
    b = LocCode.from_sequence(["B1", "SG", "N3"])
    assert a.conflicts_with(b) == (2,)
    assert not a.matches(b)


def test_filled_prefix_inheritance():
    mention = LocCode.from_sequence([None, None, "N2", "Left"])
    context = LocCode.from_sequence(["B1", "SG", None, None])
    merged = mention.filled(context)
    assert merged.bridge == "B1"
    assert merged.system == "SG"
    assert merged.segment == "N2"


def test_with_level():
    lc = LocCode.from_sequence(["B1"]).with_level(5, "3#")
    assert lc.instance == "3#"
    with pytest.raises(IndexError):
        lc.with_level(9, "x")


def test_roundtrip_dict():
    lc = LocCode.parse("B1/SG/N2/Left/Box/1#/Web")
    assert LocCode.from_dict(lc.to_dict()) == lc


# --------------------------------------------------------------------------
# Eq. (12)
# --------------------------------------------------------------------------

def test_perfect_match_scores_one():
    a = LocCode.parse("B1/SG/N2/Left/Box/1#/Web")
    score, shared = weighted_match_score(a, a)
    assert score == 1.0
    assert len(shared) == 7


def test_no_shared_levels_is_not_comparable():
    a = LocCode.from_sequence(["B1"])
    b = LocCode.from_sequence([None, "SG"])
    score, shared = weighted_match_score(a, b)
    assert score == 0.0
    assert shared == ()


def test_partial_match_renormalises():
    """A partially specified mention is scored over the levels available to
    both sides, so a two-level match out of two shared levels is 1.0."""
    a = LocCode.from_sequence(["B1", "SG"])
    b = LocCode.from_sequence(["B1", "SG", "N2", "Left", "Box", "1#", "Web"])
    score, shared = weighted_match_score(a, b)
    assert shared == (0, 1)
    assert score == 1.0


def test_weights_change_score():
    a = LocCode.from_sequence(["B1", "SG", "N2"])
    b = LocCode.from_sequence(["B1", "SG", "N9"])
    s_default, _ = weighted_match_score(a, b)
    s_skewed, _ = weighted_match_score(a, b, weights=(0.0, 0.0, 1.0, 1, 1, 1, 1))
    assert s_default > s_skewed
    assert s_skewed == 0.0


def test_weight_length_validated():
    a = LocCode.from_sequence(["B1"])
    with pytest.raises(ValueError):
        weighted_match_score(a, a, weights=(1.0, 1.0))


def test_default_weights_length():
    assert len(DEFAULT_LEVEL_WEIGHTS) == N_LEVELS


# --------------------------------------------------------------------------
# Uniqueness margin
# --------------------------------------------------------------------------

def test_uniqueness_margin():
    assert uniqueness_margin([0.9, 0.5, 0.2]) == pytest.approx(0.4)
    assert uniqueness_margin([0.9]) is None
    assert uniqueness_margin([]) is None

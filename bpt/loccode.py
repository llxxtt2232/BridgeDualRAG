"""Seven-level Spatial Location Code (LocCode).

Implements Eq. (8) of the paper::

    LocCode(v_p) = [l^p_1, l^p_2, l^p_3, l^p_4, l^p_5, l^p_6, l^p_7]

with the levels

===  ==========================  ==========================================
lvl  meaning                     example
===  ==========================  ==========================================
1    bridge identifier           ``SusBridge001``
2    structural system           ``Girder-system``
3    structural segment / span   ``N2 girder segment``
4    carriageway side            ``Left carriageway``
5    component type              ``Steel-box-girder``
6    instance number             ``1#``
7    sub-element / sub-location  ``Top Plate``
===  ==========================  ==========================================

Missing levels are filled with ``None`` so that the format is identical
across documents and inspection batches (Section 3.2.2(3)). A level that
cannot be resolved is *not* inferred from semantic similarity alone; the
mention is flagged for exception-based manual verification instead.

The weighted hierarchical matching of Eq. (12) lives in
:mod:`ohca.stage1_anchoring`; this module only provides the level-wise
primitives it needs.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace

N_LEVELS = 7

LEVEL_NAMES = (
    "bridge",
    "system",
    "segment",
    "side",
    "component_type",
    "instance",
    "subelement",
)

#: Default level weights w_k of Eq. (12). These are *examples*: the values
#: used in the reported experiments are listed in Supplementary
#: Table S12 and should be read from configuration, not hard-coded here.
DEFAULT_LEVEL_WEIGHTS: tuple[float, ...] = (1.0, 0.9, 0.9, 0.8, 1.0, 0.9, 0.6)

_NULL_TOKENS = frozenset({"", "-", "null", "none", "n/a", "na", "unknown", "未知", "无"})


def _norm(value: str | None) -> str | None:
    """Normalise a level value; return ``None`` for null-ish tokens."""
    if value is None:
        return None
    s = str(value).strip()
    if s.lower() in _NULL_TOKENS:
        return None
    return s


def _norm_key(value: str | None) -> str | None:
    """Normalised comparison key: case-folded, punctuation-insensitive."""
    s = _norm(value)
    if s is None:
        return None
    s = s.casefold()
    s = re.sub(r"[\s_\-]+", "", s)
    s = re.sub(r"[#＃]", "", s)
    s = re.sub(r"[()（）\[\]【】]", "", s)
    return s


@dataclass(frozen=True, slots=True)
class LocCode:
    """A seven-level location code.

    ``levels`` always has length :data:`N_LEVELS`; use :meth:`from_sequence`
    or :meth:`parse` to build one from shorter input.
    """

    levels: tuple[str | None, ...] = field(default=(None,) * N_LEVELS)

    def __post_init__(self) -> None:
        if len(self.levels) != N_LEVELS:
            raise ValueError(f"LocCode needs exactly {N_LEVELS} levels, got {len(self.levels)}")
        object.__setattr__(self, "levels", tuple(_norm(v) for v in self.levels))

    # ---- construction ---------------------------------------------------

    @classmethod
    def from_sequence(cls, values: Sequence[str | None] | None) -> LocCode:
        """Build from a sequence, padding short input with nulls."""
        vals = list(values or [])
        if len(vals) > N_LEVELS:
            raise ValueError(f"too many levels: {len(vals)} > {N_LEVELS}")
        vals += [None] * (N_LEVELS - len(vals))
        return cls(tuple(vals))

    @classmethod
    def parse(cls, text: str | None, sep: str = "/") -> LocCode:
        """Parse ``"a/b/c"`` style text; missing levels become null."""
        if text is None:
            return cls()
        return cls.from_sequence(text.split(sep))

    def with_level(self, index: int, value: str | None) -> LocCode:
        """Return a copy with one level replaced (0-based ``index``)."""
        if not 0 <= index < N_LEVELS:
            raise IndexError(f"level index out of range: {index}")
        lv = list(self.levels)
        lv[index] = value
        return replace(self, levels=tuple(lv))

    def filled(self, other: LocCode) -> LocCode:
        """Return a copy where null levels are taken from ``other``.

        Used for prefix inheritance in query intent decoupling
        (Section 3.5.1): an implicit higher-level coordinate such as the
        bridge identifier is completed from query context or session
        metadata.
        """
        lv = [a if a is not None else b for a, b in zip(self.levels, other.levels, strict=False)]
        return replace(self, levels=tuple(lv))

    # ---- inspection -----------------------------------------------------

    @property
    def bridge(self) -> str | None:
        return self.levels[0]

    @property
    def system(self) -> str | None:
        return self.levels[1]

    @property
    def segment(self) -> str | None:
        return self.levels[2]

    @property
    def side(self) -> str | None:
        return self.levels[3]

    @property
    def component_type(self) -> str | None:
        return self.levels[4]

    @property
    def instance(self) -> str | None:
        return self.levels[5]

    @property
    def subelement(self) -> str | None:
        return self.levels[6]

    def available_levels(self) -> tuple[int, ...]:
        """Indices of non-null levels (0-based)."""
        return tuple(i for i, v in enumerate(self.levels) if v is not None)

    def is_empty(self) -> bool:
        return all(v is None for v in self.levels)

    def specificity(self) -> int:
        """Number of resolved levels; 0 means entirely unspecified."""
        return len(self.available_levels())

    # ---- comparison -----------------------------------------------------

    def shared_levels(self, other: LocCode) -> tuple[int, ...]:
        """Ω_ip of Eq. (12): levels available on *both* sides."""
        return tuple(
            i
            for i in range(N_LEVELS)
            if _norm_key(self.levels[i]) is not None
            and _norm_key(other.levels[i]) is not None
        )

    def level_match(self, other: LocCode, index: int) -> bool:
        """Indicator I(l̂_ik = l^p_k) of Eq. (12) at one level."""
        a, b = _norm_key(self.levels[index]), _norm_key(other.levels[index])
        return a is not None and b is not None and a == b

    def matches(self, other: LocCode, levels: Iterable[int] | None = None) -> bool:
        """True if every level in ``levels`` (default: shared) matches."""
        idx = tuple(self.shared_levels(other)) if levels is None else tuple(levels)
        if not idx:
            return False
        return all(self.level_match(other, i) for i in idx)

    def conflicts_with(self, other: LocCode) -> tuple[int, ...]:
        """Levels present on both sides but with different values."""
        return tuple(
            i
            for i in self.shared_levels(other)
            if not self.level_match(other, i)
        )

    # ---- serialisation --------------------------------------------------

    def to_list(self) -> list[str | None]:
        return list(self.levels)

    def to_string(self, sep: str = "/", null: str = "") -> str:
        return sep.join("" if v is None else v for v in self.levels)

    def to_dict(self) -> dict[str, str | None]:
        return {name: v for name, v in zip(LEVEL_NAMES, self.levels, strict=False)}

    @classmethod
    def from_dict(cls, data: dict[str, str | None]) -> LocCode:
        return cls(tuple(data.get(name) for name in LEVEL_NAMES))

    def __str__(self) -> str:  # pragma: no cover - convenience only
        return f"LocCode({self.to_string() or '<empty>'})"


def weighted_match_score(
    candidate: LocCode,
    node: LocCode,
    weights: Sequence[float] = DEFAULT_LEVEL_WEIGHTS,
) -> tuple[float, tuple[int, ...]]:
    """Eq. (12): weighted hierarchical matching score.

    .. math::

        S_{loc}(m_i, v_p) =
        \\frac{\\sum_{k \\in \\Omega_{ip}} w_k \\, I(\\hat l_{ik} = l^p_k)}
             {\\sum_{k \\in \\Omega_{ip}} w_k}

    The score is renormalised over the levels available to *both* sides, so
    partially specified mentions and degraded BPT nodes containing null
    levels can both be evaluated.

    Returns ``(score, shared_levels)``. When the two codes share no level
    the score is ``0.0`` and ``shared_levels`` is empty — the caller must
    treat that case as "not comparable" rather than as a confident
    non-match.
    """
    if len(weights) != N_LEVELS:
        raise ValueError(f"weights must have {N_LEVELS} entries, got {len(weights)}")
    shared = candidate.shared_levels(node)
    if not shared:
        return 0.0, ()
    num = sum(weights[k] for k in shared if candidate.level_match(node, k))
    den = sum(weights[k] for k in shared)
    return (num / den if den else 0.0), shared


def uniqueness_margin(scores: Sequence[float]) -> float | None:
    """Gap between the best and the second-best candidate score.

    Returns ``None`` when fewer than two candidates are available, in which
    case the uniqueness-margin requirement of Section 3.4.2 cannot be
    evaluated and the mention must not be promoted to a precise anchor.
    """
    vals = sorted((s for s in scores), reverse=True)
    if len(vals) < 2:
        return None
    return vals[0] - vals[1]

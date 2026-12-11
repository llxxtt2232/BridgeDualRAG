"""Rule-based mapping function Psi of Eq. (5).

.. math::

    c_p = \\Psi(e_{IFC}, \\mathcal{O}_B)

Psi is **rule-based, not learned**. It is implemented as an ordered decision
list over four attribute groups read from the IFC instance (Section
3.2.2(2) of the paper):

===  ==============  ====================================================
grp  name            content
===  ==============  ====================================================
A1   type            entity name, ``PredefinedType``, ``ObjectType``
A2   containment     spatial containment path from ``IfcRelContainedInSpatialStructure``
                     and ``IfcRelAggregates``
A3   geometry        axis-aligned bounding box, elevation relative to the
                     deck, lateral offset from the alignment, principal axis
A4   property sets   ``Pset_*Common`` and custom O&M property sets
===  ==============  ====================================================

The rule set lives in ``psi_rules.json`` so that it can be released as
supplementary material and inspected independently of the code.

Worked example (the one Reviewer 2 asked for) — an ``IfcBeam`` classified as
a main girder:

* **IFC attributes read**: ``IfcBeam.PredefinedType`` (``GIRDER``), the
  containing ``IfcBridgePart`` (superstructure / girder system), the principal
  axis direction relative to the alignment (parallel), and
  ``Pset_BeamCommon.SectionForm``.
* **Ontology class consulted**: ``StructuralComponent`` and its subclass
  ``SG:*`` (main girder system).
* **Ontology relation consulted**: ``part_of``, which determines the target
  BPT level-2 system node.
* **Where the rule is implemented**: ``psi_rules.json`` rules ``R0001``–``R0006``
  (main girder, by section form), ``R0007`` (cross beam), ``R0008`` (cap
  beam), evaluated by :meth:`PsiMapper.map`.

An instance matched by no rule is routed to the exception pool. In particular
an ``IfcBeam`` whose ``PredefinedType`` is ``USERDEFINED``, or whose section
form cannot be resolved, is **not** guessed from semantic similarity.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

HERE = Path(__file__).resolve().parent
DEFAULT_RULES_PATH = HERE / "psi_rules.json"

AXIS_VALUES = ("parallel", "transverse", "vertical", "any")
ELEVATION_VALUES = ("above_deck", "deck_zone", "below_deck", "ground", "any")


# --------------------------------------------------------------------------
# Input representation
# --------------------------------------------------------------------------

@dataclass
class IfcElement:
    """The four attribute groups of an IFC instance, as read by IfcOpenShell.

    This is a plain data holder so that Psi can be unit-tested without an IFC
    file. :mod:`bpt.ifc_extract` fills it from a real model.
    """

    global_id: str
    ifc_type: str

    # A1 — type
    predefined_type: str | None = None
    object_type: str | None = None

    # A2 — containment
    system_group: str | None = None          # superstructure / substructure / ...
    system: str | None = None                # SG / DS / DP / PA / FD / BR / ...
    containment_path: tuple[str, ...] = ()

    # A3 — geometry
    axis: str | None = None                  # parallel / transverse / vertical
    elevation: str | None = None             # above_deck / deck_zone / below_deck / ground
    lateral_offset_m: float | None = None    # + = left of the alignment
    longitudinal_m: float | None = None
    bbox: tuple[float, float, float, float, float, float] | None = None

    # A4 — property sets, flattened as "Pset.Name.Property": "value"
    properties: dict[str, str] = field(default_factory=dict)

    def get(self, key: str) -> str | None:
        """Case-insensitive property lookup."""
        if key in self.properties:
            return self.properties[key]
        low = key.casefold()
        for k, v in self.properties.items():
            if k.casefold() == low:
                return v
        return None


# --------------------------------------------------------------------------
# Output representation
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class MappingResult:
    """Outcome of applying Psi to one IFC instance."""

    global_id: str
    category: str | None
    rule_id: str | None
    review_required: bool
    reason: str | None = None
    aggregate_into_system: bool = False
    side: str | None = None

    @property
    def resolved(self) -> bool:
        return self.category is not None and not self.review_required

    def to_dict(self) -> dict[str, Any]:
        return {
            "global_id": self.global_id,
            "category": self.category,
            "rule_id": self.rule_id,
            "review_required": self.review_required,
            "reason": self.reason,
            "aggregate_into_system": self.aggregate_into_system,
            "side": self.side,
        }


# --------------------------------------------------------------------------
# Rule engine
# --------------------------------------------------------------------------

def _as_list(value: Any) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value]


def _eq_ci(a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return False
    return a.strip().casefold() == b.strip().casefold()


class PsiMapper:
    """Ordered-decision-list implementation of Psi.

    Parameters
    ----------
    rules_path:
        Path to the rule set. Defaults to the bundled ``psi_rules.json``.
    side_null_tolerance_m:
        Tolerance on the lateral offset for level-4 (carriageway side)
        derivation. ``None`` reads the value from the rule file.
    """

    def __init__(
        self,
        rules_path: str | Path = DEFAULT_RULES_PATH,
        side_null_tolerance_m: float | None = None,
    ) -> None:
        self.rules_path = Path(rules_path)
        with self.rules_path.open(encoding="utf-8") as fh:
            self.spec: dict[str, Any] = json.load(fh)

        self.rules: list[dict[str, Any]] = list(self.spec.get("rules", []))
        if not self.rules:
            raise ValueError(f"no rules found in {self.rules_path}")

        side_cfg = self.spec.get("side_rules", {})
        self.side_null_tolerance_m = (
            side_null_tolerance_m
            if side_null_tolerance_m is not None
            else float(side_cfg.get("null_tolerance_m", 0.5))
        )
        self._rule_ids = [r["id"] for r in self.rules]
        if len(self._rule_ids) != len(set(self._rule_ids)):
            raise ValueError("duplicate rule ids in the rule set")

    # ---- condition evaluation -------------------------------------------

    @staticmethod
    def _match_ifc_type(cond: Mapping[str, Any], el: IfcElement) -> bool:
        wanted = _as_list(cond.get("ifc_type"))
        if wanted is None:
            return True
        return any(_eq_ci(el.ifc_type, w) for w in wanted)

    @staticmethod
    def _match_predefined(cond: Mapping[str, Any], el: IfcElement) -> bool:
        wanted = _as_list(cond.get("predefined_type"))
        if wanted is None:
            return True
        if el.predefined_type is None:
            return False
        return any(_eq_ci(el.predefined_type, w) for w in wanted)

    @staticmethod
    def _match_system_group(cond: Mapping[str, Any], el: IfcElement) -> bool:
        wanted = _as_list(cond.get("system_group"))
        if wanted is None:
            return True
        if el.system_group is None:
            return False
        return any(_eq_ci(el.system_group, w) for w in wanted)

    @staticmethod
    def _match_system(cond: Mapping[str, Any], el: IfcElement) -> bool:
        wanted = _as_list(cond.get("system"))
        if wanted is None:
            return True
        if el.system is None:
            return False
        return any(_eq_ci(el.system, w) for w in wanted)

    @staticmethod
    def _match_axis(cond: Mapping[str, Any], el: IfcElement) -> bool:
        wanted = cond.get("axis")
        if wanted is None or str(wanted).casefold() == "any":
            return True
        return _eq_ci(el.axis, str(wanted))

    @staticmethod
    def _match_elevation(cond: Mapping[str, Any], el: IfcElement) -> bool:
        wanted = _as_list(cond.get("elevation"))
        if wanted is None:
            return True
        if el.elevation is None:
            return False
        return any(_eq_ci(el.elevation, w) for w in wanted)

    @staticmethod
    def _match_properties(cond: Mapping[str, Any], el: IfcElement) -> bool:
        # every listed property must equal the given value
        for key, value in (cond.get("has_property") or {}).items():
            got = el.get(key)
            if got is None or not _eq_ci(got, str(value)):
                return False
        # every listed property must be present with one of the given values
        for key, values in (cond.get("has_property_any") or {}).items():
            got = el.get(key)
            if got is None:
                return False
            if not any(_eq_ci(got, str(v)) for v in _as_list(values) or []):
                return False
        return True

    def _rule_matches(self, rule: Mapping[str, Any], el: IfcElement) -> bool:
        cond = rule.get("when") or {}
        return (
            self._match_ifc_type(cond, el)
            and self._match_predefined(cond, el)
            and self._match_system_group(cond, el)
            and self._match_system(cond, el)
            and self._match_axis(cond, el)
            and self._match_elevation(cond, el)
            and self._match_properties(cond, el)
        )

    # ---- level 4: carriageway side --------------------------------------

    def derive_side(self, el: IfcElement) -> tuple[str | None, str | None]:
        """Derive LocCode level 4 from the lateral offset.

        Returns ``(side, reason)``. ``side`` is ``None`` when the level cannot
        be resolved, in which case the element must be routed to the exception
        pool rather than assigned a side by semantic similarity.
        """
        if el.lateral_offset_m is None:
            return None, "lateral_offset_unavailable"
        off = el.lateral_offset_m
        if abs(off) <= self.side_null_tolerance_m:
            return None, "within_centreline_tolerance"
        return ("left" if off > 0 else "right"), None

    # ---- main entry point ------------------------------------------------

    def map(self, el: IfcElement) -> MappingResult:
        """Apply Psi to one IFC instance."""
        for rule in self.rules:
            if not self._rule_matches(rule, el):
                continue
            then = rule.get("then") or {}
            side, side_reason = self.derive_side(el)
            review = bool(then.get("review_required", False))
            reason = then.get("reason")
            if review and reason is None:
                reason = side_reason or "review_required_by_rule"
            return MappingResult(
                global_id=el.global_id,
                category=then.get("category"),
                rule_id=rule["id"],
                review_required=review,
                reason=reason,
                aggregate_into_system=bool(then.get("aggregate_into_system", False)),
                side=side,
            )

        return MappingResult(
            global_id=el.global_id,
            category=None,
            rule_id=None,
            review_required=True,
            reason="no_rule_matched",
            side=self.derive_side(el)[0],
        )

    def map_all(self, elements: Iterable[IfcElement]) -> list[MappingResult]:
        return [self.map(e) for e in elements]

    # ---- reporting ------------------------------------------------------

    def summarise(self, results: Sequence[MappingResult]) -> dict[str, Any]:
        """Counts used for the accuracy and exception-pool reporting."""
        n = len(results)
        resolved = sum(1 for r in results if r.resolved)
        review = sum(1 for r in results if r.review_required)
        aggregated = sum(1 for r in results if r.aggregate_into_system)
        reasons: dict[str, int] = {}
        for r in results:
            if r.review_required and r.reason:
                reasons[r.reason] = reasons.get(r.reason, 0) + 1
        return {
            "total": n,
            "resolved": resolved,
            "review_required": review,
            "aggregated_into_system": aggregated,
            "resolution_rate": (resolved / n) if n else 0.0,
            "review_reasons": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
        }

    def rule_table(self) -> list[dict[str, Any]]:
        """Flattened rule list, for release as supplementary material."""
        out = []
        for r in self.rules:
            then = r.get("then") or {}
            out.append(
                {
                    "id": r["id"],
                    "note": r.get("note", ""),
                    "when": r.get("when", {}),
                    "category": then.get("category"),
                    "review_required": bool(then.get("review_required", False)),
                    "reason": then.get("reason"),
                }
            )
        return out


# --------------------------------------------------------------------------
# Convenience
# --------------------------------------------------------------------------

def load_mapper(path: str | Path = DEFAULT_RULES_PATH, **kw: Any) -> PsiMapper:
    return PsiMapper(path, **kw)


def validate_rules(spec: Mapping[str, Any], known_categories: Iterable[str]) -> list[str]:
    """Check that every rule's target category exists in the ontology."""
    known = set(known_categories)
    problems: list[str] = []
    for r in spec.get("rules", []):
        cat = (r.get("then") or {}).get("category")
        if cat is not None and cat not in known:
            problems.append(f"{r['id']}: unknown category {cat!r}")
    return problems

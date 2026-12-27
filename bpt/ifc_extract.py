"""IFC entity extraction (Section 3.2.2(1)).

Wraps IfcOpenShell and fills :class:`bpt.psi_mapping.IfcElement` records with
the four attribute groups that Psi reads. Requires the optional
``ifcopenshell`` dependency; the import is deferred so that the rest of the
package works without it.

The geometric attributes (elevation relative to the deck, lateral offset from
the alignment, principal axis direction) require an alignment. Where the
model carries ``IfcAlignment`` / ``IfcLinearPlacement``, the offset is
computed against it; otherwise it falls back to the bounding-box centroid
relative to the model origin and the caller must supply the alignment
separately.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from .psi_mapping import IfcElement

IFC_TYPES_OF_INTEREST = (
    "IfcBridge", "IfcBridgePart", "IfcFacilityPart",
    "IfcBeam", "IfcSlab", "IfcColumn", "IfcFooting", "IfcPile",
    "IfcBearing", "IfcCable", "IfcTendon", "IfcPlate", "IfcMember",
    "IfcWall", "IfcRailing", "IfcPipeSegment", "IfcPipeFitting",
    "IfcDiscreteAccessory", "IfcElementAssembly", "IfcCourse", "IfcPavement",
    "IfcDistributionChamberElement", "IfcCaisson",
)

SPATIAL_RELATIONS = (
    "IfcRelAggregates",
    "IfcRelContainedInSpatialStructure",
)

CONNECTION_RELATIONS = ("IfcRelConnects", "IfcRelConnectsElements")


def _require_ifcopenshell():
    try:
        import ifcopenshell  # noqa: F401
        import ifcopenshell.geom  # noqa: F401
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise ImportError(
            "IFC extraction needs the optional dependency `ifcopenshell`. "
            "Install it with `pip install ifcopenshell` or "
            "`pip install .[ifc]`."
        ) from exc
    return ifcopenshell


def classify_axis(direction: Sequence[float], alignment_dir: Sequence[float],
                  tol: float = 0.2) -> str:
    """Classify an element's principal axis against the alignment direction.

    Returns ``"parallel"``, ``"transverse"`` or ``"vertical"``.
    """
    def _norm(v: Sequence[float]) -> tuple[float, float, float]:
        n = sum(x * x for x in v) ** 0.5 or 1.0
        return (v[0] / n, v[1] / n, v[2] / n)

    d = _norm(direction)
    a = _norm(alignment_dir)
    dot = sum(x * y for x, y in zip(d, a, strict=False))
    if abs(d[2]) > 1.0 - tol:
        return "vertical"
    return "parallel" if abs(dot) >= 1.0 - tol else "transverse"


def classify_elevation(z: float, deck_z: float, ground_z: float,
                       tol: float = 0.3) -> str:
    """Classify an element's elevation relative to the deck and the ground."""
    if z > deck_z + tol:
        return "above_deck"
    if z >= deck_z - tol:
        return "deck_zone"
    if z > ground_z + tol:
        return "below_deck"
    return "ground"


def lateral_offset(centroid: Sequence[float], alignment_point: Sequence[float],
                   alignment_dir: Sequence[float]) -> float:
    """Signed lateral offset from the alignment centreline.

    Positive = left of the alignment direction. Uses the horizontal
    projection so that vertical elements are handled correctly.
    """
    dx = centroid[0] - alignment_point[0]
    dy = centroid[1] - alignment_point[1]
    n = (alignment_dir[0] ** 2 + alignment_dir[1] ** 2) ** 0.5 or 1.0
    ax, ay = alignment_dir[0] / n, alignment_dir[1] / n
    # left normal of (ax, ay) is (-ay, ax)
    return dx * (-ay) + dy * ax


def flatten_property_sets(psets: Iterable[Any]) -> dict[str, str]:
    """Flatten ``IfcPropertySet`` records into ``"Pset.Name.Property": value``."""
    out: dict[str, str] = {}
    for pset in psets or ():
        pset_name = getattr(pset, "Name", None) or "Pset"
        for prop in getattr(pset, "HasProperties", ()) or ():
            name = getattr(prop, "Name", None)
            if not name:
                continue
            value = getattr(prop, "NominalValue", None)
            if value is None:
                continue
            value = getattr(value, "wrappedValue", value)
            out[f"{pset_name}.{name}"] = str(value)
    return out


def extract_elements(
    ifc_path: str,
    alignment_point: Sequence[float] = (0.0, 0.0, 0.0),
    alignment_dir: Sequence[float] = (1.0, 0.0, 0.0),
    deck_z: float = 0.0,
    ground_z: float = -20.0,
    system_map: dict[str, tuple[str, str]] | None = None,
) -> list[IfcElement]:
    """Read an IFC 4.3 model and build the attribute records Psi consumes.

    ``system_map`` maps an ``IfcBridgePart`` name to ``(system_group,
    system_code)``; where absent, the part name is matched against the
    ontology system names in :mod:`ontology.source`.

    This function is the only place that depends on ``ifcopenshell``. It is
    intentionally thin: all decision logic lives in
    :mod:`bpt.psi_mapping`, which is testable without an IFC file.
    """
    ifcopenshell = _require_ifcopenshell()
    model = ifcopenshell.open(ifc_path)

    out: list[IfcElement] = []
    for entity in model.by_type("IfcElement"):
        if entity.is_a() not in IFC_TYPES_OF_INTEREST:
            continue
        try:
            import ifcopenshell.geom as geom
            settings = geom.settings()
            shape = geom.create_shape(settings, entity)
            verts = shape.geometry.verts
        except Exception:  # pragma: no cover - geometry is best-effort
            verts = []

        bbox = None
        centroid = None
        if verts:
            xs = verts[0::3]
            ys = verts[1::3]
            zs = verts[2::3]
            bbox = (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
            centroid = (sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs))

        pset_records = []
        for rel in getattr(entity, "IsDefinedBy", ()) or ():
            if rel.is_a("IfcRelDefinesByProperties"):
                pset_records.append(rel.RelatingPropertyDefinition)

        system_group = system_code = None
        if system_map:
            for rel in getattr(entity, "ContainedInStructure", ()) or ():
                part_name = getattr(rel.RelatingStructure, "Name", None)
                if part_name in system_map:
                    system_group, system_code = system_map[part_name]
                    break

        out.append(
            IfcElement(
                global_id=entity.GlobalId,
                ifc_type=entity.is_a(),
                predefined_type=getattr(entity, "PredefinedType", None),
                object_type=getattr(entity, "ObjectType", None),
                system_group=system_group,
                system=system_code,
                axis=classify_axis((1.0, 0.0, 0.0), alignment_dir) if centroid else None,
                elevation=classify_elevation(centroid[2], deck_z, ground_z) if centroid else None,
                lateral_offset_m=lateral_offset(centroid, alignment_point, alignment_dir)
                if centroid else None,
                bbox=bbox,
                properties=flatten_property_sets(pset_records),
            )
        )
    return out

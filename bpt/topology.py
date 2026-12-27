"""Bridge Physical Tree construction (Section 3.2.2(3)).

The reorganised BPT is defined by Eq. (6)::

    T_phy = (V_P, E_P)

where ``E_P`` comprises two categories of edges:

(i)  **vertical compositional relations** representing hierarchical
     composition and affiliation;
(ii) **lateral spatial relations** such as ``adjacent_to`` and
     ``supported_by`` between sibling nodes.

Lateral relations are derived automatically from IFC geometric and
topological information — bounding-box contact or proximity, connection
entities (``IfcRelConnects``), and support-point locations — and are used
**only for local neighbourhood reasoning**, never for cross-cluster merging.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from ohca.stage1_anchoring import BPTNode

from .loccode import LocCode

#: Hierarchy of Eq. (7).
LEVEL_HIERARCHY = (
    "Bridge", "System", "StructuralSegment", "Side",
    "ComponentType", "Instance", "SubElement",
)


@dataclass
class LateralRelation:
    """A lateral spatial relation between sibling BPT nodes."""

    source: str
    target: str
    predicate: str          # adjacent_to | supported_by
    evidence: str = ""      # bounding_box_contact | proximity | IfcRelConnects | support_point


@dataclass
class BridgePhysicalTree:
    """``T_phy = (V_P, E_P)``."""

    nodes: dict[str, BPTNode] = field(default_factory=dict)
    vertical_edges: list[tuple[str, str]] = field(default_factory=list)
    lateral_edges: list[LateralRelation] = field(default_factory=list)

    # ---- construction ---------------------------------------------------

    def add_node(self, node: BPTNode) -> None:
        self.nodes[node.node_id] = node
        if node.parent:
            self.vertical_edges.append((node.parent, node.node_id))

    def add_lateral(self, rel: LateralRelation) -> None:
        self.lateral_edges.append(rel)

    # ---- queries --------------------------------------------------------

    def components(self) -> list[BPTNode]:
        return [n for n in self.nodes.values() if n.is_component]

    def children(self, node_id: str) -> list[BPTNode]:
        return [n for n in self.nodes.values() if n.parent == node_id]

    def neighbourhood(self, node_id: str) -> set[str]:
        """Nodes reachable through lateral relations.

        Used for local neighbourhood reasoning only. Lateral relations
        delimit reasoning neighbourhoods but **do not override component
        identity boundaries**; they may support relation links between
        clusters without affecting cluster classification or intra-cluster
        alignment (Section 3.4.2).
        """
        out: set[str] = set()
        for r in self.lateral_edges:
            if r.source == node_id:
                out.add(r.target)
            elif r.target == node_id:
                out.add(r.source)
        return out

    def by_loc_code(self, code: LocCode) -> BPTNode | None:
        for n in self.nodes.values():
            if n.loc_code == code:
                return n
        return None

    def stats(self) -> dict[str, int]:
        return {
            "nodes": len(self.nodes),
            "components": len(self.components()),
            "vertical_edges": len(self.vertical_edges),
            "lateral_edges": len(self.lateral_edges),
        }


# --------------------------------------------------------------------------
# Lateral relation derivation
# --------------------------------------------------------------------------

def bbox_contact(a: Sequence[float], b: Sequence[float], tol: float = 0.05) -> bool:
    """True when two axis-aligned bounding boxes touch or overlap within ``tol``."""
    if len(a) != 6 or len(b) != 6:
        return False
    return (
        a[0] - tol <= b[3] and b[0] - tol <= a[3]
        and a[1] - tol <= b[4] and b[1] - tol <= a[4]
        and a[2] - tol <= b[5] and b[2] - tol <= a[5]
    )


def bbox_distance(a: Sequence[float], b: Sequence[float]) -> float:
    """Euclidean separation between two axis-aligned bounding boxes."""
    if len(a) != 6 or len(b) != 6:
        return float("inf")
    gaps = [
        max(0.0, a[0] - b[3], b[0] - a[3]),
        max(0.0, a[1] - b[4], b[1] - a[4]),
        max(0.0, a[2] - b[5], b[2] - a[5]),
    ]
    return sum(g * g for g in gaps) ** 0.5


def derive_lateral_relations(
    nodes: Iterable[BPTNode],
    bboxes: dict[str, Sequence[float]],
    connections: Iterable[tuple[str, str]] = (),
    proximity_m: float = 0.5,
    contact_tol_m: float = 0.05,
) -> list[LateralRelation]:
    """Derive ``adjacent_to`` / ``supported_by`` from geometry and connections.

    ``connections`` holds ``(source_id, target_id)`` pairs taken from
    ``IfcRelConnects`` and ``IfcRelConnectsElements``.
    """
    node_list = list(nodes)
    out: list[LateralRelation] = []

    explicit = {frozenset(p) for p in connections}
    for a in node_list:
        for b in node_list:
            if a.node_id >= b.node_id:
                continue
            pair = frozenset((a.node_id, b.node_id))
            if pair in explicit:
                out.append(LateralRelation(a.node_id, b.node_id, "adjacent_to",
                                           "IfcRelConnects"))
                continue
            ba, bb = bboxes.get(a.node_id), bboxes.get(b.node_id)
            if ba is None or bb is None:
                continue
            if bbox_contact(ba, bb, contact_tol_m):
                out.append(LateralRelation(a.node_id, b.node_id, "adjacent_to",
                                           "bounding_box_contact"))
            elif bbox_distance(ba, bb) <= proximity_m:
                out.append(LateralRelation(a.node_id, b.node_id, "adjacent_to",
                                           "proximity"))
    return out

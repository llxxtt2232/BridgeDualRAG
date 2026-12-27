"""Multimodal evidence layer ``E_evi`` (Section 3.1.1, §3.4.4).

Each evidence node uniquely corresponds to one atomic unit in the source
documents, carries complete provenance metadata and resource pointers, and
provides supporting evidence for entities. The layer is kept **separate** from
the entity graph ``G_MM``: atomic evidence entities are not merged by OHCA.

Immutability: evidence units are never merged or overwritten. Entity alignment
may merge mentions into canonical entities, but the associated source evidence
stays intact.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from dst.msl import AtomicUnit


@dataclass
class EvidenceLayer:
    """``E_evi = {e_1, e_2, ..., e_M}``."""

    nodes: dict[str, AtomicUnit] = field(default_factory=dict)

    def add(self, unit: AtomicUnit) -> None:
        if unit.unit_id in self.nodes:
            existing = self.nodes[unit.unit_id]
            if existing != unit:
                raise ValueError(
                    f"evidence node {unit.unit_id} already exists with different "
                    "content; evidence units are immutable"
                )
            return
        self.nodes[unit.unit_id] = unit

    def extend(self, units: Iterable[AtomicUnit]) -> None:
        for u in units:
            self.add(u)

    def get(self, unit_id: str) -> AtomicUnit | None:
        return self.nodes.get(unit_id)

    def by_modality(self, modality: str) -> list[AtomicUnit]:
        return [u for u in self.nodes.values() if u.modality == modality]

    def stats(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for u in self.nodes.values():
            counts[u.modality] = counts.get(u.modality, 0) + 1
        return {"total": len(self.nodes), **counts}


def verify_evidence_closure(
    entity_evidence_map: dict[str, list[str]],
    layer: EvidenceLayer,
) -> list[str]:
    """Consistency condition (4) of Section 3.4.4.

    Every canonical entity and every semantic relation retained in ``E_R``
    must be traceable through ``M_evid`` and ``M_prov`` to at least one atomic
    evidence node and one source MSL node.

    Returns the list of entity ids that violate the condition.
    """
    violations: list[str] = []
    for entity_id, evi_ids in entity_evidence_map.items():
        if not evi_ids:
            violations.append(entity_id)
            continue
        if not any(e in layer.nodes for e in evi_ids):
            violations.append(entity_id)
    return violations

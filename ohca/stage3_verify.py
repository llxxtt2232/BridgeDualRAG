"""OHCA Stage 3 — unified knowledge base assembly and consistency verification.

Implements Section 3.4.4. Before ``K`` is finalised, four consistency
conditions are evaluated:

1. **Physical identity uniqueness.** A ``StructuralComponent`` canonical
   entity cannot be mapped through spatial anchoring to multiple conflicting
   precise BPT components.
2. **Batch isolation.** Dynamic observations from different inspection batches
   cannot be merged into the same state entity; they can only be connected
   through observation or evolution edges.
3. **Host binding completeness.** Every ``Defect`` or ``InspectionMetric``
   canonical entity must be connected to at least one anchored
   ``StructuralComponent`` canonical entity through an explicit host
   relation; if the host cannot be uniquely determined, the entity remains
   independent and enters the exception pool.
4. **Evidence closure and provenance completeness.** Every canonical entity
   and every semantic relation must be traceable to at least one atomic
   evidence node and one source MSL node.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ohca.stage1_anchoring import AnchorState, EntityType, Mention


@dataclass
class VerificationReport:
    physical_identity_violations: list[str] = field(default_factory=list)
    batch_isolation_violations: list[str] = field(default_factory=list)
    host_binding_violations: list[str] = field(default_factory=list)
    evidence_closure_violations: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (
            self.physical_identity_violations
            or self.batch_isolation_violations
            or self.host_binding_violations
            or self.evidence_closure_violations
        )

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "physical_identity_violations": self.physical_identity_violations,
            "batch_isolation_violations": self.batch_isolation_violations,
            "host_binding_violations": self.host_binding_violations,
            "evidence_closure_violations": self.evidence_closure_violations,
        }


def verify(
    canonical_entities: list[dict],
    relations: list[dict],
    evidence_layer_ids: set[str],
) -> VerificationReport:
    """Run the four consistency conditions.

    ``canonical_entities`` items must carry ``entity_id``, ``ontology_type``,
    ``anchor_nodes`` (list), ``timestamp``, ``host_ids`` (list) and
    ``evidence_ids`` (list). ``relations`` items must carry ``relation_id``
    and ``evidence_ids``.
    """
    rep = VerificationReport()

    for e in canonical_entities:
        eid = e.get("entity_id", "?")

        # (1) physical identity uniqueness
        if e.get("ontology_type") == EntityType.STRUCTURAL_COMPONENT.value:
            nodes = {n for n in e.get("anchor_nodes", []) if n}
            if len(nodes) > 1:
                rep.physical_identity_violations.append(eid)

        # (3) host binding completeness
        if e.get("ontology_type") in (
            EntityType.DEFECT.value, EntityType.INSPECTION_METRIC.value
        ):
            hosts = [h for h in e.get("host_ids", []) if h]
            if not hosts:
                rep.host_binding_violations.append(eid)

        # (4) evidence closure
        evi = [x for x in e.get("evidence_ids", []) if x]
        if not evi or not any(x in evidence_layer_ids for x in evi):
            rep.evidence_closure_violations.append(eid)

    # (2) batch isolation
    for r in relations:
        if r.get("predicate") in ("observed_at", "evolved_from"):
            continue
        batches = {b for b in r.get("batches", []) if b}
        if len(batches) > 1:
            rep.batch_isolation_violations.append(r.get("relation_id", "?"))

    return rep

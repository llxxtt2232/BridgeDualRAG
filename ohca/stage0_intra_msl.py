"""OHCA Stage 0 — intra-MSL multimodal enhancement and mention normalisation.

Implements Section 3.4.1.

**Intra-MSL multimodal enhancement.** Mentions from a single modality are
often incomplete: text provides structural location but lacks visual state;
images provide visual evidence but are difficult to assign to a component;
tables provide values and batches but lack contextual descriptions. Within the
same MSL, explicit text-figure/table correspondences usually exist.

Association is determined **hierarchically by priority**:

1. if an image or table has an established correspondence with a textual
   mention through a figure caption, table caption, or explicit reference in
   the body text, this explicit association is adopted directly **without
   relying on semantic similarity**;
2. when explicit association is absent, semantic similarity and ontology type
   consistency are used: two mentions with the same ontology type whose
   semantic embedding cosine similarity exceeds ``theta_intra`` are judged to
   be cross-modal or synonymous expressions of the same entity.

During enhancement all source evidence labels are retained, the name is taken
from the most complete original expression, and descriptions are merged from
all sources.

**Mention normalisation** produces Eq. (11)::

    m_i = <name_i, type_i, desc_i, LocCand_i, tau_i, e_i, leaf_i>

Spatial candidates are defined according to ontology type: for
``StructuralComponent`` they come from source evidence, MSL context or the
spatial localization subtask; for ``Defect`` and ``InspectionMetric`` they are
inherited after host component anchoring and are not independently inferred;
for ``AuxiliaryEntity`` they are empty and no spatial anchoring is performed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from bpt.loccode import LocCode
from ohca.stage1_anchoring import EntityType, Mention


@dataclass
class IntraMSLThresholds:
    """Thresholds for Stage 0."""

    #: theta_intra of Section 3.4.1; selected on the validation set.
    theta_intra: float = 0.85


def explicit_association(
    a: Mention,
    b: Mention,
    caption_links: Mapping[tuple[str, str], bool],
) -> bool:
    """True when a caption or explicit body reference links two mentions."""
    return bool(caption_links.get((a.mention_id, b.mention_id))) or bool(
        caption_links.get((b.mention_id, a.mention_id))
    )


def should_merge_intra_msl(
    a: Mention,
    b: Mention,
    similarity: float,
    thresholds: IntraMSLThresholds | None = None,
    caption_links: Mapping[tuple[str, str], bool] | None = None,
) -> tuple[bool, str | None]:
    """Decide whether two mentions in the same MSL are the same entity.

    Returns ``(merge, reason)``. Explicit association takes priority over
    semantic similarity.
    """
    th = thresholds or IntraMSLThresholds()
    if a.ontology_type != b.ontology_type:
        return False, "type_mismatch"
    if caption_links and explicit_association(a, b, caption_links):
        return True, "explicit_caption_reference"
    if similarity >= th.theta_intra:
        return True, "semantic_similarity"
    return False, "below_theta_intra"


def enhance(mentions: Sequence[Mention]) -> list[Mention]:
    """Merge the attributes of a group of mentions into one.

    All source evidence labels are retained; the name is taken from the most
    complete original expression; descriptions are merged from all sources;
    spatial candidates and temporal state are inherited and completed.
    """
    if not mentions:
        return []
    base = mentions[0]
    names = sorted((m.name for m in mentions), key=len, reverse=True)
    merged_desc = " ".join(dict.fromkeys(m.description for m in mentions if m.description))
    evidence = tuple(dict.fromkeys(e for m in mentions for e in m.evidence_ids))
    timestamps = [m.timestamp for m in mentions if m.timestamp]

    loc = base.loc_cand
    for m in mentions[1:]:
        if loc.is_empty() and not m.loc_cand.is_empty():
            loc = m.loc_cand
        elif m.loc_cand.specificity() > loc.specificity():
            loc = m.loc_cand

    return [
        Mention(
            mention_id=base.mention_id,
            name=names[0] if names else base.name,
            ontology_type=base.ontology_type,
            description=merged_desc,
            loc_cand=loc,
            timestamp=timestamps[0] if timestamps else None,
            evidence_ids=evidence,
            leaf_id=base.leaf_id,
            spatial_conflict=any(m.spatial_conflict for m in mentions),
            host_mention_id=base.host_mention_id,
        )
    ]


def normalise(mention: Mention) -> Mention:
    """Apply the ontology-type rule for spatial candidates (Eq. 11)."""
    t = mention.ontology_type
    if t == EntityType.AUXILIARY_ENTITY.value:
        mention.loc_cand = LocCode()
    elif t in (EntityType.DEFECT.value, EntityType.INSPECTION_METRIC.value):
        # inherited after host anchoring, not independently inferred
        if not mention.host_mention_id:
            mention.loc_cand = LocCode()
    return mention

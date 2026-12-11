"""Multi-task decoupled parallel extraction (Section 3.3.2).

Knowledge extraction is decomposed into three clearly bounded subtasks that
all take the enriched MSL context ``MSL_i^aug`` (Eq. 9) as their sole input:

1. **Entity reconnaissance** — combine an LLM with the domain ontology to
   capture and classify domain entities *without* performing spatial parsing
   or relation determination. Ensures entity recall.
2. **Spatial localization** — parse spatial topology and resolve coreference
   *within the document*, outputting only structured spatial descriptions.
   Improves spatial coverage.
3. **Relation extraction** — extract engineering semantic relations between
   entities *without* entity type determination or spatial path parsing.
   Provides local semantic connectivity.

Performing these tasks simultaneously in a single prompt causes attention
competition and leads to entity omission, spatial path mismatch or relation
hallucination; a serial pipeline propagates local errors and weakens conflict
detection and type-dependent spatial inheritance. The decoupling is the point.

Prompts live in ``mmkg/prompts_zh/``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from dst.msl import MSL

PROMPT_DIR = Path(__file__).resolve().parent / "prompts_zh"

ENTITY_PROMPT = PROMPT_DIR / "01_entity_reconnaissance.txt"
SPATIAL_PROMPT = PROMPT_DIR / "02_spatial_localization.txt"
RELATION_PROMPT = PROMPT_DIR / "03_relation_extraction.txt"


class LLMClient(Protocol):
    """Minimal interface a chat model must satisfy."""

    def complete(self, system: str, user: str) -> str:  # pragma: no cover
        ...


@dataclass
class EntityMention:
    """One row of the entity reconnaissance output ``O_ent``."""

    mention_id: str
    name: str
    ontology_type: str
    description: str = ""
    modality: str = "text"
    evidence_id: str = ""
    spatial_candidates: list[str | None] = field(default_factory=list)
    timestamp: str | None = None
    conflict_flag: bool = False
    host_mention_id: str | None = None
    leaf_id: str | None = None


@dataclass
class SpatialCandidate:
    """One row of the spatial localization output ``O_spa``."""

    mention_name: str
    loc_cand: list[str | None]
    temporal_stamp: str | None = None
    source_span: str = ""
    evidence_id: str = ""
    review_required: bool = False


@dataclass
class RelationTriple:
    """One row of the relation extraction output ``O_rel``."""

    head: str
    predicate: str
    tail: str
    evidence_id: str = ""
    endpoint_status: str = "resolved"


@dataclass
class ExtractionOutput:
    """The three decoupled outputs for one MSL."""

    msl_id: str
    entities: list[EntityMention] = field(default_factory=list)
    spatial: list[SpatialCandidate] = field(default_factory=list)
    relations: list[RelationTriple] = field(default_factory=list)


def load_prompt(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _parse_json_array(raw: str) -> list[dict[str, Any]]:
    """Parse a JSON array from a model response, tolerating code fences."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1:
        return []
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return []


def extract_msl(
    msl: MSL,
    client: LLMClient,
    entity_prompt: str | None = None,
    spatial_prompt: str | None = None,
    relation_prompt: str | None = None,
) -> ExtractionOutput:
    """Run the three subtasks on one MSL.

    The three calls are independent — they share only ``MSL_i^aug`` — which is
    what "decoupled parallel" means. A caller may run them concurrently.
    """
    ctx = msl.augmented_context()
    user = json.dumps(ctx, ensure_ascii=False)

    ent_rows = _parse_json_array(
        client.complete(entity_prompt or load_prompt(ENTITY_PROMPT), user)
    )
    entities = [
        EntityMention(
            mention_id=r.get("mention_id", ""),
            name=r.get("name", ""),
            ontology_type=r.get("ontology_type", ""),
            description=r.get("description", ""),
            modality=r.get("modality", "text"),
            evidence_id=r.get("evidence_id", ""),
            leaf_id=msl.msl_id,
        )
        for r in ent_rows
    ]

    spa_user = json.dumps(
        {"path": ctx["path"], "neighbour": ctx["neighbour"], "content": ctx["units"]},
        ensure_ascii=False,
    )
    spa_rows = _parse_json_array(
        client.complete(spatial_prompt or load_prompt(SPATIAL_PROMPT), spa_user)
    )
    spatial = [
        SpatialCandidate(
            mention_name=r.get("mention_name", ""),
            loc_cand=list(r.get("loc_cand", [])) or [None] * 7,
            temporal_stamp=r.get("temporal_stamp"),
            source_span=r.get("source_span", ""),
            evidence_id=r.get("evidence_id", ""),
            review_required=bool(r.get("review_required", False)),
        )
        for r in spa_rows
    ]

    rel_user = json.dumps(
        {"extracted_entities": [e.mention_id for e in entities], "content": ctx["units"]},
        ensure_ascii=False,
    )
    rel_rows = _parse_json_array(
        client.complete(relation_prompt or load_prompt(RELATION_PROMPT), rel_user)
    )
    relations = [
        RelationTriple(
            head=r.get("head", ""),
            predicate=r.get("predicate", ""),
            tail=r.get("tail", ""),
            evidence_id=r.get("evidence_id", ""),
        )
        for r in rel_rows
    ]

    return ExtractionOutput(msl_id=msl.msl_id, entities=entities,
                            spatial=spatial, relations=relations)


def extract_all(msls: list[MSL], client: LLMClient) -> list[ExtractionOutput]:
    return [extract_msl(m, client) for m in msls]

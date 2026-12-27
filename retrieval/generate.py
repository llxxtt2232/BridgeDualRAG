"""Traceable multimodal generation (Section 3.5.4, Eq. 24).

The generator is constrained to produce a three-part output::

    A = (R, C, L) <- LLM_Generator(Prompt, Q, (P_top_M, E_top_N))

* ``R`` — reasoning process, a stepwise evidence-based logical chain;
* ``C`` — final answer, an explicit engineering judgement or numerical
  conclusion;
* ``L`` — evidence list, itemised citations with document name, section, page,
  figure or table number, and BPT component identifier.

Two verifiable constraints are enforced via system prompts:

1. for every reasoning step in ``R`` there must exist an evidence node in
   ``E_top`` such that the step cites that evidence;
2. for every citation in ``L`` there must exist an evidence node in ``E_top``
   such that the metadata of the citation matches the metadata of the node.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PROMPT = Path(__file__).resolve().parent.parent / "mmkg" / "prompts_zh" / "05_traceable_generation.txt"


@dataclass
class GeneratedAnswer:
    reasoning: list[dict] = field(default_factory=list)
    final_answer: dict = field(default_factory=dict)
    evidence_list: list[dict] = field(default_factory=list)
    raw: str = ""

    @property
    def direct_answer(self) -> str | None:
        return self.final_answer.get("direct_answer")


def parse_answer(raw: str) -> GeneratedAnswer:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        return GeneratedAnswer(raw=raw)
    try:
        payload = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return GeneratedAnswer(raw=raw)
    return GeneratedAnswer(
        reasoning=list(payload.get("Reasoning_Process", [])),
        final_answer=dict(payload.get("Final_Answer", {})),
        evidence_list=list(payload.get("Evidence_List", [])),
        raw=raw,
    )


def verify_attribution(
    answer: GeneratedAnswer,
    evidence_metadata: Mapping[str, Mapping[str, Any]],
) -> list[str]:
    """Enforce the two attribution invariants.

    Returns a list of violations; empty means the answer is fully traceable.
    """
    problems: list[str] = []

    for i, step in enumerate(answer.reasoning):
        cited = step.get("cited_evidence", [])
        if not cited:
            problems.append(f"reasoning step {i + 1}: no evidence cited")
            continue
        for eid in cited:
            if eid not in evidence_metadata:
                problems.append(f"reasoning step {i + 1}: unknown evidence {eid}")

    for i, cit in enumerate(answer.evidence_list):
        eid = cit.get("evidence_id")
        meta = evidence_metadata.get(eid) if eid else None
        if meta is None:
            problems.append(f"citation {i + 1}: unknown evidence {eid}")
            continue
        for key in ("source_doc", "page", "figure_or_table"):
            if key in cit and key in meta and cit[key] != meta[key]:
                problems.append(
                    f"citation {i + 1}: {key} mismatch "
                    f"({cit[key]!r} vs {meta[key]!r})"
                )
    return problems


def build_prompt(query: str, paths_text: str, evidence_block: str) -> tuple[str, str]:
    """Return ``(system, user)`` for the generation call."""
    system = PROMPT.read_text(encoding="utf-8")
    user = json.dumps(
        {"query": query, "P_top": paths_text, "E_top": evidence_block},
        ensure_ascii=False,
    )
    return system, user

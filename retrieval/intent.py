"""Query intent decoupling (Section 3.5.1, Eq. 16).

``F_decouple(Q) -> (Q_sem, Q_phy)``

``Q_sem`` encodes engineering concepts, target attributes and task type for
semantic-stream retrieval. ``Q_phy`` is obtained by extracting and structuring
physical entity information — component identifiers, spatial locations,
temporal ranges — and consists of a spatial constraint ``L_Q`` and a temporal
constraint ``T_Q``.

``L_Q`` is normalised to the seven-level LocCode format. Explicit spatial
descriptions such as "Span 2, left carriageway, Girder 1#, web" are mapped to
the standard seven-tuple; missing levels are set to null. Implicit higher-level
coordinates, such as the bridge identifier, are completed by **prefix
inheritance** from the query context or session metadata.

``T_Q`` is normalised to a time point, interval, relative window or
inspection-batch sequence. Explicit dates are parsed directly; relative
expressions such as "the last three inspections" are resolved against batch
metadata into an ordered set of inspection timestamps.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from bpt.loccode import LocCode

PROMPT = Path(__file__).resolve().parent.parent / "mmkg" / "prompts_zh" / "04_query_intent_decoupling.txt"


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str:  # pragma: no cover
        ...


@dataclass
class SemanticIntent:
    task_type: str = "Fact-oriented"
    engineering_concepts: list[str] = field(default_factory=list)
    target_attributes: list[str] = field(default_factory=list)


@dataclass
class StructuralIntent:
    loc_query: LocCode = field(default_factory=LocCode)
    temporal: str | None = None
    temporal_kind: str | None = None   # point | interval | relative_window | batch_sequence


@dataclass
class DecoupledQuery:
    raw: str
    semantic: SemanticIntent = field(default_factory=SemanticIntent)
    physical: StructuralIntent = field(default_factory=StructuralIntent)


_RELATIVE = re.compile(r"(最近|过去|前)\s*(\d+)\s*(次|个|年|月|天)")
_EXPLICIT_DATE = re.compile(r"(\d{4})\s*[年\-/]\s*(\d{1,2})")


def parse_temporal(text: str | None) -> tuple[str | None, str | None]:
    """Classify and normalise a temporal expression.

    Returns ``(normalised, kind)``. Relative windows are resolved against
    batch metadata by the caller; here they are only classified.
    """
    if not text:
        return None, None
    s = text.strip()
    m = _EXPLICIT_DATE.search(s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}", "point"
    m = _RELATIVE.search(s)
    if m:
        return f"last_{m.group(2)}_{m.group(3)}", "relative_window"
    if "至" in s or "~" in s or "-" in s:
        return s, "interval"
    return s, "point"


def decouple(
    query: str,
    client: LLMClient | None = None,
    session_context: LocCode | None = None,
) -> DecoupledQuery:
    """Decouple a query into semantic and structural intents.

    When a client is supplied the prompt in ``mmkg/prompts_zh`` is used;
    otherwise a deterministic rule-based fallback is applied, which is
    sufficient for testing but must not be used for the reported results.
    """
    out = DecoupledQuery(raw=query)

    if client is not None:
        raw = client.complete(PROMPT.read_text(encoding="utf-8"), query)
        text = raw.strip()
        if text.startswith("```"):
            text = text.split("```", 2)[1]
            if text.startswith("json"):
                text = text[4:]
        start, end = text.find("{"), text.rfind("}")
        payload: dict[str, Any] = json.loads(text[start:end + 1]) if start != -1 else {}
        qs = payload.get("Q_sem", {})
        qp = payload.get("Q_phy", {})
        out.semantic = SemanticIntent(
            task_type=qs.get("task_type", "Fact-oriented"),
            engineering_concepts=list(qs.get("engineering_concepts", [])),
            target_attributes=list(qs.get("target_attributes", [])),
        )
        out.physical = StructuralIntent(
            loc_query=LocCode.from_sequence(qp.get("L_Q", [])),
            temporal=qp.get("T_Q"),
            temporal_kind=parse_temporal(qp.get("T_Q"))[1],
        )
    else:
        t, kind = parse_temporal(query)
        out.physical.temporal = t
        out.physical.temporal_kind = kind

    # prefix inheritance from session context
    if session_context is not None:
        out.physical.loc_query = out.physical.loc_query.filled(session_context)

    return out

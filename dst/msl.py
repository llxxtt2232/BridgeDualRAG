"""Multimodal Semantic Leaf and atomic evidence units (Section 3.3.1).

Each MSL is formalised by Eq. (4)::

    MSL_i = {(c_k, type_k, meta_k, nu^evi_k)}

where ``c_k`` is the raw content, ``type_k`` is one of
``{text, image, table}``, ``meta_k`` is provenance metadata and
``nu^evi_k`` is a globally unique evidence node identifier.

Atomic units are defined as the smallest independently traceable source
element capable of supporting an engineering claim:

* a **textual** unit is a semantically complete sentence, list item or
  field-level record;
* a **tabular** unit comprises a single data cell together with the row
  header, column header and table identifier required to interpret it;
* an **image** unit consists of an image, or an annotated region thereof,
  together with its caption and figure identifier.

Evidence units remain **immutable** throughout the knowledge construction
pipeline. Subsequent entity alignment may merge mentions into canonical
entities, but it does not merge or overwrite the associated source evidence.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Iterable, Sequence


@dataclass(frozen=True)
class AtomicUnit:
    """One atomic evidence unit."""

    unit_id: str
    modality: str                 # text | table | image
    content: str
    document: str
    msl_id: str
    page: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    row_header: str | None = None
    col_header: str | None = None
    table_id: str | None = None
    figure_id: str | None = None
    caption: str | None = None
    spatial_description: str | None = None

    def provenance(self) -> dict:
        """Complete provenance metadata carried by an evidence node."""
        return {
            "unit_id": self.unit_id,
            "modality": self.modality,
            "document": self.document,
            "msl_id": self.msl_id,
            "page": self.page,
            "table_id": self.table_id,
            "figure_id": self.figure_id,
            "row_header": self.row_header,
            "col_header": self.col_header,
        }


@dataclass
class MSL:
    """A Multimodal Semantic Leaf."""

    msl_id: str
    document: str
    chapter_path: tuple[str, ...] = ()
    sibling_titles: tuple[str, ...] = ()
    units: list[AtomicUnit] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def add(self, unit: AtomicUnit) -> None:
        self.units.append(unit)

    def augmented_context(self) -> dict:
        """Eq. (9): ``MSL_i^aug = [Path, Neighbor, {(c_k^sem, id_k)}, Meta]``.

        The complete ancestor path is prepended and sibling-section titles are
        appended as global spatial prior information.
        """
        return {
            "path": self.chapter_path,
            "neighbour": self.sibling_titles,
            "units": [(u.content, u.unit_id) for u in self.units],
            "meta": self.metadata,
        }

    def text_units(self) -> list[AtomicUnit]:
        return [u for u in self.units if u.modality == "text"]

    def table_units(self) -> list[AtomicUnit]:
        return [u for u in self.units if u.modality == "table"]

    def image_units(self) -> list[AtomicUnit]:
        return [u for u in self.units if u.modality == "image"]


def make_unit_id(document: str, msl_id: str, index: int, content: str) -> str:
    """Deterministic, globally unique evidence node identifier."""
    digest = hashlib.sha1(
        f"{document}|{msl_id}|{index}|{content}".encode("utf-8")
    ).hexdigest()[:12]
    return f"evi_{digest}"


def split_sentences(text: str) -> list[str]:
    """Split text into semantically complete sentences.

    Handles Chinese and Western terminators. A list item or field-level
    record counts as one unit.
    """
    import re

    parts = re.split(r"(?<=[。！？；.!?;])\s*|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


def decompose_table(
    rows: Sequence[Sequence[str]],
    table_id: str,
    document: str,
    msl_id: str,
    page: int | None = None,
) -> list[AtomicUnit]:
    """Decompose a table into cell-level atomic units.

    Each cell keeps the row header, column header and table identifier
    required to interpret it.
    """
    if not rows:
        return []
    header = list(rows[0])
    out: list[AtomicUnit] = []
    for r, row in enumerate(rows[1:], start=1):
        row_header = str(row[0]) if row else ""
        for c, cell in enumerate(row[1:], start=1):
            col_header = str(header[c]) if c < len(header) else ""
            content = f"{row_header} | {col_header} | {cell}"
            out.append(
                AtomicUnit(
                    unit_id=make_unit_id(document, msl_id, r * 1000 + c, content),
                    modality="table",
                    content=str(cell),
                    document=document,
                    msl_id=msl_id,
                    page=page,
                    row_header=row_header,
                    col_header=col_header,
                    table_id=table_id,
                )
            )
    return out


def decompose_text(
    text: str,
    document: str,
    msl_id: str,
    page: int | None = None,
    offset: int = 0,
) -> list[AtomicUnit]:
    """Decompose a text block into sentence-level atomic units."""
    out: list[AtomicUnit] = []
    cursor = offset
    for i, sent in enumerate(split_sentences(text)):
        start = cursor
        end = cursor + len(sent)
        cursor = end
        out.append(
            AtomicUnit(
                unit_id=make_unit_id(document, msl_id, i, sent),
                modality="text",
                content=sent,
                document=document,
                msl_id=msl_id,
                page=page,
                char_start=start,
                char_end=end,
            )
        )
    return out

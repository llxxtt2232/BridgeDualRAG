"""Layout parsing interface (Section 3.2.1).

The paper uses DeepSeek-OCR-2 as the multimodal parser. This module defines
the interface and the shared-provenance contract; the concrete parser is
pluggable, because a replicator may not have access to the same model.

**Shared provenance contract.** All methods under comparison must consume the
*same* parsing output (Section 4.1.4). The parser therefore writes its output
once, and every method reads it. This is what makes the comparison isolate
architecture rather than parsing quality.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .tree import HeadingNode, ParsedDocument


class LayoutParser(Protocol):
    """Any parser that produces a :class:`ParsedDocument`."""

    def parse(self, pdf_path: str) -> ParsedDocument:  # pragma: no cover
        ...


@dataclass
class DeepSeekOCRParser:
    """DeepSeek-OCR-2 wrapper.

    Requires the optional LLM client dependency and a running endpoint.
    """

    endpoint: str = ""
    model: str = "deepseek-ocr-2"

    def parse(self, pdf_path: str) -> ParsedDocument:  # pragma: no cover
        raise NotImplementedError(
            "Wire this to the DeepSeek-OCR-2 endpoint used in the paper. "
            "The output contract is ParsedDocument: headings with levels, "
            "paragraphs, tables (as row lists), images with captions, and a "
            "reading order."
        )


def save_parsed(doc: ParsedDocument, path: str | Path) -> None:
    """Serialise a parsed document so every method reads identical input."""
    payload: dict[str, Any] = {
        "document": doc.document,
        "headings": [
            {"node_id": h.node_id, "title": h.title, "level": h.level,
             "page": h.page, "parent": h.parent, "is_msl": h.is_msl}
            for h in doc.headings
        ],
        "paragraphs": doc.paragraphs,
        "tables": doc.tables,
        "images": doc.images,
        "reading_order": doc.reading_order,
    }
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                          encoding="utf-8")


def load_parsed(path: str | Path) -> ParsedDocument:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    doc = ParsedDocument(
        document=payload["document"],
        paragraphs=payload.get("paragraphs", []),
        tables=payload.get("tables", []),
        images=payload.get("images", []),
        reading_order=payload.get("reading_order", []),
    )
    for h in payload.get("headings", []):
        doc.headings.append(
            HeadingNode(
                node_id=h["node_id"], title=h["title"], level=h["level"],
                document=payload["document"], page=h.get("page"),
                parent=h.get("parent"), is_msl=h.get("is_msl", False),
            )
        )
    return doc

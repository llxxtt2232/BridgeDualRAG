"""Document Semantic Tree (Section 3.2.1).

``T_sem = (V_D, E_D)`` encodes the
``document -> chapter -> section -> subsection`` narrative hierarchy. Nodes
in ``V_D`` correspond to section headings and edges in ``E_D`` represent
parent-child containment relations. Leaf nodes that carry substantive
engineering content are designated Multimodal Semantic Leaves (MSLs).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Iterator


@dataclass
class HeadingNode:
    """A node of ``V_D``."""

    node_id: str
    title: str
    level: int
    document: str
    page: int | None = None
    parent: str | None = None
    is_msl: bool = False

    def path(self, by_id: dict[str, "HeadingNode"]) -> tuple[str, ...]:
        """Ancestor path, used as a spatial prior during extraction."""
        out: list[str] = []
        cur: HeadingNode | None = self
        while cur is not None:
            out.append(cur.title)
            cur = by_id.get(cur.parent) if cur.parent else None
        return tuple(reversed(out))


@dataclass
class DocumentSemanticTree:
    """``T_sem = (V_D, E_D)``."""

    nodes: dict[str, HeadingNode] = field(default_factory=dict)
    edges: list[tuple[str, str]] = field(default_factory=list)

    def add(self, node: HeadingNode) -> None:
        self.nodes[node.node_id] = node
        if node.parent:
            self.edges.append((node.parent, node.node_id))

    def msls(self) -> list[HeadingNode]:
        return [n for n in self.nodes.values() if n.is_msl]

    def children(self, node_id: str) -> list[HeadingNode]:
        return [n for n in self.nodes.values() if n.parent == node_id]

    def sibling_titles(self, node_id: str) -> tuple[str, ...]:
        """Titles of sibling sections — a spatial prior for extraction."""
        node = self.nodes.get(node_id)
        if node is None or node.parent is None:
            return ()
        return tuple(
            n.title for n in self.children(node.parent) if n.node_id != node_id
        )

    def chapter_path(self, node_id: str) -> tuple[str, ...]:
        node = self.nodes.get(node_id)
        return node.path(self.nodes) if node else ()

    def stats(self) -> dict[str, int]:
        return {
            "nodes": len(self.nodes),
            "edges": len(self.edges),
            "msls": len(self.msls()),
        }


@dataclass
class ParsedDocument:
    """Output of the multimodal parsing operator Phi of Eq. (2).

    ``Phi(D_i) = {H_i, P_i, T_i, I_i, L_i}``
    """

    document: str
    headings: list[HeadingNode] = field(default_factory=list)
    paragraphs: list[dict] = field(default_factory=list)
    tables: list[dict] = field(default_factory=list)
    images: list[dict] = field(default_factory=list)
    reading_order: list[str] = field(default_factory=list)


def build_dst(parsed: Iterable[ParsedDocument]) -> DocumentSemanticTree:
    """Build a DST top-down from parsed documents."""
    tree = DocumentSemanticTree()
    for doc in parsed:
        stack: list[HeadingNode] = []
        for h in doc.headings:
            while stack and stack[-1].level >= h.level:
                stack.pop()
            h.parent = stack[-1].node_id if stack else None
            tree.add(h)
            stack.append(h)
    return tree

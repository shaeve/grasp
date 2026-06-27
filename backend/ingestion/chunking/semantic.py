"""Heading-respecting semantic chunker (Phase 2, Decision Ledger #2).

Walks the DocTree and groups each section's own text by its nearest chapter
(level-1) heading, then within a chapter:

  - MERGE short sections (< min_tokens) with following same-chapter sections up
    to target_tokens, so tiny subsections don't become tiny chunks;
  - emit a substantial section (>= min_tokens, <= target_tokens) as its own chunk;
  - SPLIT a long section (> target_tokens) on paragraph boundaries first, then on
    sentence boundaries, never cutting inside a fenced code block, table, or list,
    applying `overlap` tokens between adjacent pieces of that section only.

It deliberately processes every section's own text (not just leaves): in a
Docling tree a chapter's key facts often live in the chapter's own paragraph,
above its subsections, so a leaves-only walk would drop them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ingestion.chunking.base import ENCODER, Chunk, ChunkConfig, Chunker, count_tokens
from ingestion.parsers.base import DocTree, Section

_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_LIST_LINE = re.compile(r"^\s*([-*+]|\d+[.)])\s+")


@dataclass
class _Unit:
    text: str
    heading: str
    level: int
    section_path: list[str] = field(default_factory=list)
    page_start: int = 1
    page_end: int = 1
    chapter_key: str | None = None


def _flatten(
    sections: list[Section],
    path: list[str] | None = None,
    chapter: str | None = None,
) -> list[_Unit]:
    """Reading-order units, each tagged with its nearest level-1 heading."""
    path = path or []
    units: list[_Unit] = []
    for s in sections:
        spath = path + [s.heading] if s.heading else path
        ch = s.heading if (s.level == 1 and s.heading) else chapter
        text = s.text.strip()
        if text:
            units.append(
                _Unit(text, s.heading, s.level, spath, s.page_start, s.page_end, ch)
            )
        units.extend(_flatten(s.children, spath, ch))
    return units


def _common_prefix(paths: list[list[str]]) -> list[str]:
    if not paths:
        return []
    prefix = list(paths[0])
    for p in paths[1:]:
        prefix = [a for a, b in zip(prefix, p, strict=False) if a == b]
    return prefix


def _is_atomic_paragraph(para: str) -> bool:
    lines = [ln for ln in para.split("\n") if ln.strip()]
    if len(lines) >= 2 and sum("|" in ln for ln in lines) >= 0.6 * len(lines):
        return True  # table
    return bool(lines) and all(_LIST_LINE.match(ln) for ln in lines)  # list


def _segment_blocks(text: str) -> list[tuple[str, bool]]:
    """Split into (block, is_atomic). Fenced code blocks, tables and lists are
    atomic (never sentence-split)."""
    lines = text.split("\n")
    blocks: list[tuple[str, bool]] = []
    buf: list[str] = []

    def flush_para() -> None:
        para = "\n".join(buf).strip()
        buf.clear()
        if para:
            blocks.append((para, _is_atomic_paragraph(para)))

    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("```"):
            flush_para()
            fence = [lines[i]]
            i += 1
            while i < len(lines):
                fence.append(lines[i])
                closed = lines[i].lstrip().startswith("```")
                i += 1
                if closed:
                    break
            blocks.append(("\n".join(fence), True))
            continue
        if lines[i].strip() == "":
            flush_para()
        else:
            buf.append(lines[i])
        i += 1
    flush_para()
    return blocks


def _split_sentences(text: str, target: int) -> list[str]:
    pieces: list[str] = []
    cur: list[str] = []
    cur_tok = 0
    for sent in _SENTENCE.split(text):
        st = count_tokens(sent)
        if cur and cur_tok + st > target:
            pieces.append(" ".join(cur))
            cur, cur_tok = [], 0
        cur.append(sent)
        cur_tok += st
    if cur:
        pieces.append(" ".join(cur))
    return pieces


def _tail_tokens(text: str, n: int) -> str:
    toks = ENCODER.encode(text)
    return ENCODER.decode(toks[-n:]) if len(toks) > n else ""


def _pack(pieces: list[str], config: ChunkConfig) -> list[str]:
    """Greedily pack pieces into <= target chunks with token overlap between
    adjacent chunks."""
    target, overlap = config.target_tokens, config.overlap
    chunks: list[str] = []
    cur: list[str] = []
    cur_tok = 0
    for p in pieces:
        pt = count_tokens(p)
        if cur and cur_tok + pt > target:
            joined = "\n\n".join(cur)
            chunks.append(joined)
            seed = _tail_tokens(joined, overlap) if overlap > 0 else ""
            cur = [seed] if seed else []
            cur_tok = count_tokens(seed) if seed else 0
        cur.append(p)
        cur_tok += pt
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def _split_long(text: str, config: ChunkConfig) -> list[str]:
    pieces: list[str] = []
    for block, atomic in _segment_blocks(text):
        if atomic or count_tokens(block) <= config.target_tokens:
            pieces.append(block)
        else:
            pieces.extend(_split_sentences(block, config.target_tokens))
    return _pack(pieces, config)


class SemanticChunker(Chunker):
    name = "semantic"

    def chunk(self, doc_tree: DocTree, config: ChunkConfig) -> list[Chunk]:
        units = _flatten(doc_tree.sections)
        chunks: list[Chunk] = []
        for group in self._group_by_chapter(units):
            chunks.extend(self._chunk_group(group, config))
        return chunks

    @staticmethod
    def _group_by_chapter(units: list[_Unit]) -> list[list[_Unit]]:
        groups: list[list[_Unit]] = []
        current: list[_Unit] = []
        key: object = object()  # sentinel
        for u in units:
            if u.chapter_key != key:
                if current:
                    groups.append(current)
                current = []
                key = u.chapter_key
            current.append(u)
        if current:
            groups.append(current)
        return groups

    def _chunk_group(self, units: list[_Unit], config: ChunkConfig) -> list[Chunk]:
        chunks: list[Chunk] = []
        buffer: list[_Unit] = []
        buf_tok = 0

        def flush() -> None:
            nonlocal buffer, buf_tok
            if buffer:
                chunks.append(self._merge(buffer))
                buffer, buf_tok = [], 0

        for u in units:
            ut = count_tokens(u.text)
            if ut > config.target_tokens:
                flush()
                for piece in _split_long(u.text, config):
                    chunks.append(self._make(piece, [u]))
                continue
            if ut >= config.min_tokens:
                flush()
                chunks.append(self._merge([u]))
                continue
            if buffer and buf_tok + ut > config.target_tokens:
                flush()
            buffer.append(u)
            buf_tok += ut
        flush()
        return chunks

    @staticmethod
    def _make(text: str, units: list[_Unit]) -> Chunk:
        u0 = units[0]
        return Chunk(
            text=text,
            heading=u0.heading,
            level=u0.level,
            section_path=u0.section_path,
            page_start=u0.page_start,
            page_end=u0.page_end,
            token_count=count_tokens(text),
            strategy="semantic",
        )

    @staticmethod
    def _merge(units: list[_Unit]) -> Chunk:
        text = "\n\n".join(u.text for u in units)
        heading = units[0].chapter_key or units[0].heading
        return Chunk(
            text=text,
            heading=heading,
            level=min(u.level for u in units),
            section_path=_common_prefix([u.section_path for u in units]),
            page_start=min(u.page_start for u in units),
            page_end=max(u.page_end for u in units),
            token_count=count_tokens(text),
            strategy="semantic",
        )

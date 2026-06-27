"""Parity: FixedChunker reproduces the Phase 1 chunk_doctree output exactly.

`_phase1_reference` is a verbatim copy of the Phase 1
`ingestion/chunking.py:chunk_doctree` algorithm. The test asserts the refactored
`FixedChunker` matches it field-for-field, so the package move is behavior-safe.
"""

from ingestion.chunking import ChunkConfig
from ingestion.chunking.base import ENCODER
from ingestion.chunking.fixed import FixedChunker
from ingestion.parsers.base import DocTree, Section, walk


def _phase1_reference(tree: DocTree, target_tokens: int, overlap: int):
    step = max(1, target_tokens - overlap)
    out = []
    for section, path in walk(tree.sections):
        text = section.text.strip()
        if not text:
            continue
        tokens = ENCODER.encode(text)
        n = len(tokens)
        i = 0
        while i < n:
            window = tokens[i : i + target_tokens]
            if i > 0 and len(window) <= overlap:
                break
            body = ENCODER.decode(window).strip()
            if body:
                out.append(
                    (body, section.heading, section.level, path,
                     section.page_start, section.page_end, len(window))
                )
            if i + target_tokens >= n:
                break
            i += step
    return out


def _build_tree() -> DocTree:
    long_text = " ".join(f"word{i}" for i in range(1500))  # forces splitting
    sub = Section(heading="Sub", level=2, page_start=2, page_end=4, text=long_text)
    short = Section(
        heading="Short", level=1, page_start=1, page_end=1,
        text="a few words only", children=[sub],
    )
    other = Section(
        heading="Other", level=1, page_start=5, page_end=5,
        text="another short body here please",
    )
    empty = Section(heading="Empty", level=1, page_start=6, page_end=6, text="   ")
    return DocTree(sections=[short, other, empty])


def test_fixed_chunker_matches_phase1_reference():
    tree = _build_tree()
    for target, overlap in [(512, 64), (256, 0), (128, 32)]:
        got = FixedChunker().chunk(tree, ChunkConfig(target_tokens=target, overlap=overlap))
        expected = _phase1_reference(tree, target, overlap)
        assert len(got) == len(expected)
        for c, e in zip(got, expected, strict=True):
            assert (
                c.text, c.heading, c.level, c.section_path,
                c.page_start, c.page_end, c.token_count,
            ) == e
            assert c.strategy == "fixed"

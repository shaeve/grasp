"""Unit tests for the semantic chunker: merge, split, overlap, atomic blocks."""

from ingestion.chunking import ChunkConfig
from ingestion.chunking.base import ENCODER
from ingestion.chunking.fixed import FixedChunker
from ingestion.chunking.semantic import SemanticChunker
from ingestion.parsers.base import DocTree, Section


def _semantic(tree: DocTree, **kw) -> list:
    cfg = ChunkConfig(**{"target_tokens": 512, "overlap": 64, "min_tokens": 128, **kw})
    return SemanticChunker().chunk(tree, cfg)


def _tail(text: str, n: int) -> str:
    toks = ENCODER.encode(text)
    return ENCODER.decode(toks[-n:]) if len(toks) > n else ""


def test_merges_short_sections_within_chapter():
    sub = Section(
        heading="The Amber Current", level=2, page_start=2, page_end=2,
        text="The amber current moves at three knots in summer.",
    )
    ch = Section(
        heading="Chapter 1: Sea", level=1, page_start=1, page_end=2,
        text="The Veltrine Sea is 412 fathoms deep.", children=[sub],
    )
    chunks = _semantic(DocTree(sections=[ch]))
    assert len(chunks) == 1
    assert "412 fathoms" in chunks[0].text
    assert "three knots" in chunks[0].text  # merged across the section boundary
    assert chunks[0].strategy == "semantic"
    assert chunks[0].section_path == ["Chapter 1: Sea"]
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 2


def test_does_not_merge_across_chapters():
    c1 = Section(heading="Chapter 1", level=1, page_start=1, page_end=1, text="alpha alpha alpha")
    c2 = Section(heading="Chapter 2", level=1, page_start=2, page_end=2, text="beta beta beta")
    chunks = _semantic(DocTree(sections=[c1, c2]))
    assert len(chunks) == 2
    assert "alpha" in chunks[0].text and "beta" not in chunks[0].text


def test_splits_long_section_with_overlap():
    paras = "\n\n".join(" ".join(f"word{i}" for i in range(60)) for _ in range(10))
    s = Section(heading="Long", level=1, page_start=1, page_end=5, text=paras)
    chunks = _semantic(DocTree(sections=[s]), target_tokens=120, overlap=20, min_tokens=10)
    assert len(chunks) >= 2
    assert all(c.page_start == 1 and c.page_end == 5 for c in chunks)
    # overlap: each chunk after the first begins with the previous chunk's tail
    seed = _tail(chunks[0].text, 20)
    assert seed and chunks[1].text.startswith(seed)


def test_zero_overlap_has_no_shared_seed():
    paras = "\n\n".join(" ".join(f"tok{i}" for i in range(60)) for _ in range(8))
    s = Section(heading="Long", level=1, page_start=1, page_end=1, text=paras)
    chunks = _semantic(DocTree(sections=[s]), target_tokens=120, overlap=0, min_tokens=10)
    assert len(chunks) >= 2
    seed = _tail(chunks[0].text, 20)
    assert not chunks[1].text.startswith(seed)


def test_never_splits_code_block():
    code = "```\n" + "\n".join(f"line_{i} = compute({i})" for i in range(80)) + "\n```"
    s = Section(heading="Code", level=1, page_start=1, page_end=1, text=code)
    chunks = _semantic(DocTree(sections=[s]), target_tokens=50, overlap=0, min_tokens=10)
    code_chunks = [c for c in chunks if "```" in c.text]
    assert len(code_chunks) == 1  # the whole fenced block stays together
    assert code_chunks[0].text.count("```") == 2
    assert "line_0 = compute(0)" in code_chunks[0].text
    assert "line_79 = compute(79)" in code_chunks[0].text


def test_semantic_fewer_chunks_than_fixed_on_nested_tree():
    secs = []
    for n in range(1, 5):
        sub = Section(
            heading=f"Sub {n}", level=2, page_start=n, page_end=n,
            text=f"subsection {n} body text here",
        )
        secs.append(Section(
            heading=f"Chapter {n}", level=1, page_start=n, page_end=n,
            text=f"chapter {n} body text here", children=[sub],
        ))
    tree = DocTree(sections=secs)
    cfg = ChunkConfig(target_tokens=512, overlap=64, min_tokens=128)
    assert len(FixedChunker().chunk(tree, cfg)) == 8  # one chunk per section
    semantic = SemanticChunker().chunk(tree, cfg)
    assert len(semantic) == 4  # merged per chapter
    assert all(c.strategy == "semantic" for c in semantic)

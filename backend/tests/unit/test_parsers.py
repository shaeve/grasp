"""Unit tests for the base DocTree/walk helpers and the txt parser."""

from ingestion.parsers import DocTree, Section, TxtParser, walk


def test_txt_parser_returns_single_section(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("hello world\n\nsecond line", encoding="utf-8")
    tree = TxtParser().parse(str(p))
    assert isinstance(tree, DocTree)
    assert len(tree.sections) == 1
    section = tree.sections[0]
    assert section.text == "hello world\n\nsecond line"
    assert section.page_start == 1
    assert section.page_end == 1
    assert section.children == []


def test_walk_yields_nested_heading_paths():
    leaf = Section(heading="Backpropagation", level=2, page_start=3, page_end=4, text="x")
    chapter = Section(
        heading="Ch3", level=1, page_start=1, page_end=4, text="", children=[leaf]
    )
    tree = DocTree(sections=[chapter])

    paths = [path for _section, path in walk(tree.sections)]
    assert ["Ch3"] in paths
    assert ["Ch3", "Backpropagation"] in paths

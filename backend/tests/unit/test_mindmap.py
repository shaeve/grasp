"""Unit tests for MindmapEngine and the SQLite mindmap storage.

No `import main` — the engine takes an injected completion callable and the
store takes a tmp db_path.
"""
from mindmap_engine import MindmapEngine
from stores.sqlite_store import SQLiteStore

CH = [{"text": "Saltglass hulls are forged from fused sea-glass."}]
BOOK = {"book_summary": {"title": "B"}, "chapters": [{"number": 1, "title": "A"}]}


def _eng(fn):  # fn(content) -> reply
    return MindmapEngine(completion=lambda messages, **k: fn(messages[0]["content"]))


def test_extract_concepts_slugs_and_tags_chapter():
    eng = _eng(lambda c: '[{"label":"Saltglass Hull"},{"label":"Sea Glass"}]')
    out = eng.extract_concepts("B", 1, "A", CH, k=4)
    assert out == [
        {"id": "saltglass-hull", "label": "Saltglass Hull", "chapter": 1},
        {"id": "sea-glass", "label": "Sea Glass", "chapter": 1},
    ]


def test_extract_empty_chunks_returns_empty():
    calls = []
    eng = MindmapEngine(completion=lambda *a, **k: calls.append(1) or "[]")
    assert eng.extract_concepts("B", 1, "A", []) == []
    assert calls == []


def test_connect_keeps_only_edges_between_known_ids():
    concepts = [
        {"id": "a", "label": "A", "chapter": 1},
        {"id": "b", "label": "B", "chapter": 1},
    ]
    eng = _eng(
        lambda c: '[{"source":"a","target":"b","label":"rel"},'
        '{"source":"a","target":"zzz","label":"x"}]'
    )
    assert eng.connect("B", concepts) == [
        {"source": "a", "target": "b", "label": "rel"}
    ]


def test_connect_under_two_concepts_returns_empty():
    eng = _eng(lambda c: "[]")
    assert eng.connect("B", [{"id": "a", "label": "A", "chapter": 1}]) == []


def test_extract_and_connect_request_a_generous_token_budget():
    """Reasoning models spend the budget on hidden reasoning before content; a
    tight max_tokens returns an empty string and silently drops concepts/edges.
    Pin a floor so the budget can't regress (found in live smoke)."""
    seen = []
    eng = MindmapEngine(
        completion=lambda messages, **k: seen.append(k.get("max_tokens")) or "[]"
    )
    eng.extract_concepts("B", 1, "A", [{"text": "x"}], k=4)
    eng.connect("B", [{"id": "a", "label": "A", "chapter": 1}, {"id": "b", "label": "B", "chapter": 1}])
    assert all(mt is not None and mt >= 1200 for mt in seen), seen


def test_generate_builds_graph():
    def fn(content):
        return (
            '[{"source":"saltglass-hull","target":"sea-glass","label":"forged from"}]'
            if "relationship" in content.lower()
            else '[{"label":"Saltglass Hull"},{"label":"Sea Glass"}]'
        )

    g = MindmapEngine(
        completion=lambda messages, **k: fn(messages[0]["content"])
    ).generate(BOOK, lambda ch: CH)
    assert {n["id"] for n in g["nodes"]} == {"saltglass-hull", "sea-glass"}
    assert g["edges"] == [
        {"source": "saltglass-hull", "target": "sea-glass", "label": "forged from"}
    ]
    assert g["source_chapters"] == [1]


def test_generate_connect_failure_keeps_nodes():
    def fn(content):
        if "relationship" in content.lower():
            raise RuntimeError("boom")
        return '[{"label":"X"},{"label":"Y"}]'

    g = MindmapEngine(
        completion=lambda messages, **k: fn(messages[0]["content"])
    ).generate(BOOK, lambda ch: CH)
    assert len(g["nodes"]) == 2
    assert g["edges"] == []
    assert g["warnings"]


def test_generate_no_concepts_is_empty_graph():
    g = MindmapEngine(completion=lambda *a, **k: "[]").generate(BOOK, lambda ch: CH)
    assert g["nodes"] == []
    assert g["edges"] == []


def test_mindmap_store_roundtrip(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    s.put_mindmap("bk", {"nodes": [], "edges": []})
    assert s.get_mindmap("bk") == {"nodes": [], "edges": []}
    assert s.get_mindmap("no") is None
    assert s.delete_mindmap_for_book("bk") == 1
    assert s.get_mindmap("bk") is None

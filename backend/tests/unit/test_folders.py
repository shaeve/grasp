"""Folder storage, retrieval merge, and folder-notes assembly (no `main` import)."""
from folder_notes import build_folder_notes
from stores.sqlite_store import SQLiteStore


# ---- Task 1: folder storage -----------------------------------------------

def test_create_and_list(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    f = s.create_folder("Thermo")
    assert f["name"] == "Thermo" and f["id"]
    assert [x["id"] for x in s.list_folders()] == [f["id"]]


def test_membership_idempotent_and_get(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    f = s.create_folder("F")
    s.add_folder_member(f["id"], "b1")
    s.add_folder_member(f["id"], "b1")
    s.add_folder_member(f["id"], "b2")
    assert sorted(s.get_folder(f["id"])["book_ids"]) == ["b1", "b2"]
    s.remove_folder_member(f["id"], "b1")
    assert s.get_folder(f["id"])["book_ids"] == ["b2"]


def test_get_unknown_folder_is_none(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    assert s.get_folder("nope") is None


def test_remove_book_from_all_folders(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    a = s.create_folder("A")
    b = s.create_folder("B")
    s.add_folder_member(a["id"], "x")
    s.add_folder_member(b["id"], "x")
    s.remove_book_from_all_folders("x")
    assert s.get_folder(a["id"])["book_ids"] == []
    assert s.get_folder(b["id"])["book_ids"] == []


def test_delete_folder_removes_members_and_notes(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    f = s.create_folder("F")
    s.add_folder_member(f["id"], "b1")
    s.put_folder_notes(f["id"], {"ok": 1})
    s.delete_folder(f["id"])
    assert s.get_folder(f["id"]) is None
    assert s.get_folder_notes(f["id"]) is None


def test_folder_notes_roundtrip(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    f = s.create_folder("F")
    s.put_folder_notes(f["id"], {"name": "F", "sources": []})
    assert s.get_folder_notes(f["id"]) == {"name": "F", "sources": []}


# ---- Task 3: folder retrieval merge ---------------------------------------

def test_query_folder_merges_members(monkeypatch):
    from retrieval.service import RetrievalServiceV2

    svc = RetrievalServiceV2.__new__(RetrievalServiceV2)
    svc.settings = type("S", (), {"final_k": 8, "rerank_enabled": False})()

    def fake_query(book_id, query, k=None, **kw):
        return [{"text": book_id, "metadata": {"book_title": book_id}}]

    # query_folder fans out via the internal _query_impl (so a folder query
    # records one retrieval event, not one per member); patch that.
    monkeypatch.setattr(svc, "_query_impl", fake_query)
    out = svc.query_folder(["a", "b"], "q", k=8)
    assert {c["text"] for c in out} == {"a", "b"}


def test_query_folder_empty_members():
    from retrieval.service import RetrievalServiceV2

    svc = RetrievalServiceV2.__new__(RetrievalServiceV2)
    svc.settings = type("S", (), {"final_k": 8, "rerank_enabled": False})()
    assert svc.query_folder([], "q", k=8) == []


# ---- Task 4: folder notes assembly ----------------------------------------

def _notes_stub(book):
    if book["book_id"] == "b":
        return {"sections": [], "key_terms": [], "hook": "", "warnings": []}
    return {
        "sections": [{"chapter": 1, "markdown": "## x"}],
        "key_terms": [{"term": "t", "definition": "d"}],
        "hook": "h",
        "warnings": [],
    }


def test_build_folder_notes_includes_each_source_and_warns_on_empty():
    books = [
        {"book_id": "a", "book_summary": {"title": "A"}},
        {"book_id": "b", "book_summary": {"title": "B"}},
    ]
    out = build_folder_notes("F", books, _notes_stub)
    assert out["name"] == "F"
    assert [s["title"] for s in out["sources"]] == ["A"]  # B skipped (no sections)
    assert out["warnings"]  # B warned


def test_build_folder_notes_empty_folder():
    out = build_folder_notes("F", [], _notes_stub)
    assert out == {"name": "F", "sources": [], "warnings": []}


def test_build_folder_notes_survives_a_raising_source():
    """A source whose note generation raises is skipped with a warning, not a crash."""
    books = [
        {"book_id": "ok", "book_summary": {"title": "OK"}},
        {"book_id": "boom", "book_summary": {"title": "Boom"}},
    ]

    def make(book):
        if book["book_id"] == "boom":
            raise RuntimeError("all chapters failed")
        return {"sections": [{"chapter": 1, "markdown": "## x"}], "key_terms": [], "hook": ""}

    out = build_folder_notes("F", books, make)
    assert [s["title"] for s in out["sources"]] == ["OK"]
    assert any("Boom" in w for w in out["warnings"])

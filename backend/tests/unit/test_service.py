"""Unit tests for IngestionServiceV2 orchestration + legacy fallback.

A fake legacy service is injected so these tests never touch Chroma, the
embedder, or docling.
"""

from ingestion.parsers.base import DocTree
from ingestion.service import IngestionServiceV2


class _FakeLegacy:
    def __init__(self):
        self.books_meta: dict = {}
        self.saved = False
        self.ingest_called = False
        self._find = None
        self._exists = False

    def _file_sha256(self, path):
        return "hash123"

    def _find_book_by_hash(self, h):
        return self._find

    def _collection_exists(self, name):
        return self._exists

    def _save_meta(self):
        self.saved = True

    def ingest(self, path, original_name=""):
        self.ingest_called = True
        meta = {"book_id": "legacy1", "collection": "c"}
        self.books_meta["legacy1"] = meta
        return meta


def _v2_with_fake() -> IngestionServiceV2:
    v2 = IngestionServiceV2.__new__(IngestionServiceV2)
    v2.legacy = _FakeLegacy()
    return v2


def _boom(*args, **kwargs):
    raise RuntimeError("boom")


def test_parse_txt_uses_txt_parser(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("hello world", encoding="utf-8")
    name, tree = _v2_with_fake()._parse(str(p), ".txt")
    assert name == "txt"
    assert isinstance(tree, DocTree)


def test_ingest_falls_back_to_legacy_on_error(tmp_path, monkeypatch):
    p = tmp_path / "a.txt"
    p.write_text("hello", encoding="utf-8")
    v2 = _v2_with_fake()
    monkeypatch.setattr(v2, "_ingest_v2", _boom)  # force new pipeline to fail
    meta = v2.ingest(str(p))
    assert v2.legacy.ingest_called is True
    assert meta["parser"] == "legacy"
    assert v2.legacy.saved is True


def test_ingest_dedup_hit_returns_existing(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("hello", encoding="utf-8")
    v2 = _v2_with_fake()
    existing = {"book_id": "b1", "collection": "col"}
    v2.legacy._find = existing
    v2.legacy._exists = True
    assert v2.ingest(str(p)) is existing

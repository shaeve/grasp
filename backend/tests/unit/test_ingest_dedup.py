"""Unit tests for content-hash dedup in IngestionService.

These build the service via __new__ to skip the heavy __init__ (model load,
Chroma client) and exercise only the dedup helpers and the short-circuit path.
"""

import hashlib

from ingest import IngestionService


def _bare_service() -> IngestionService:
    return IngestionService.__new__(IngestionService)


class _FakeCollection:
    pass


class _FakeClient:
    def __init__(self, existing_names):
        self._names = set(existing_names)

    def get_collection(self, name):
        if name in self._names:
            return _FakeCollection()
        raise ValueError(f"collection {name!r} does not exist")


def test_file_sha256_matches_stdlib(tmp_path):
    p = tmp_path / "x.txt"
    p.write_bytes(b"hello world")
    svc = _bare_service()
    assert svc._file_sha256(str(p)) == hashlib.sha256(b"hello world").hexdigest()


def test_find_book_by_hash():
    svc = _bare_service()
    svc.books_meta = {
        "abc": {"book_id": "abc", "content_hash": "deadbeef"},
        "def": {"book_id": "def"},  # legacy entry without a hash
    }
    assert svc._find_book_by_hash("deadbeef")["book_id"] == "abc"
    assert svc._find_book_by_hash("nope") is None


def test_collection_exists():
    svc = _bare_service()
    svc.client = _FakeClient(["book_x_abc"])
    assert svc._collection_exists("book_x_abc") is True
    assert svc._collection_exists("missing") is False
    assert svc._collection_exists("") is False


def test_ingest_dedup_short_circuits(tmp_path):
    data = b"some book content"
    p = tmp_path / "book.txt"
    p.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()

    existing = {
        "book_id": "abc",
        "collection": "book_x_abc",
        "content_hash": digest,
        "status": "ready",
    }
    svc = _bare_service()
    svc.books_meta = {"abc": existing}
    svc.client = _FakeClient(["book_x_abc"])

    # Same bytes + live collection -> returns existing meta without re-ingesting.
    assert svc.ingest(str(p)) is existing

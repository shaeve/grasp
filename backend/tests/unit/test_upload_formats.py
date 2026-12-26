"""Tests for the /upload format gate and Docling PPTX enablement.

Env is pointed at a throwaway dir BEFORE importing `main`, so the app's Chroma
client and state DB are fresh and isolated (no pollution of real data, no lock
contention with a running dev server).
"""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="upload-formats-")
os.environ["CHROMA_PERSIST_DIR"] = _TMP
os.environ["STATE_DB_PATH"] = os.path.join(_TMP, "state.sqlite3")
os.environ["UPLOAD_DIR"] = os.path.join(_TMP, "uploads")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402


@pytest.fixture
def client():
    return TestClient(main.app)


def test_docling_converter_allows_pptx():
    from docling.datamodel.base_models import InputFormat

    from ingestion.parsers.docling import DoclingParser

    conv = DoclingParser()._converter(do_ocr=False)
    assert InputFormat.PPTX in conv.allowed_formats


def test_pptx_passes_upload_gate(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "ingest", lambda *a, **k: {"book_id": "x"})
    r = client.post(
        "/upload",
        files={
            "file": (
                "deck.pptx",
                b"x",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            )
        },
    )
    assert r.status_code == 200
    assert r.json()["book_id"] == "x"


def test_doc_rejected_with_convert_message(client):
    r = client.post(
        "/upload", files={"file": ("old.doc", b"x", "application/msword")}
    )
    assert r.status_code == 400
    assert "convert" in r.json()["detail"].lower()


def test_ppt_rejected_with_convert_message(client):
    r = client.post(
        "/upload",
        files={"file": ("old.ppt", b"x", "application/vnd.ms-powerpoint")},
    )
    assert r.status_code == 400
    assert "convert" in r.json()["detail"].lower()


def test_unknown_ext_rejected_generically(client):
    r = client.post(
        "/upload", files={"file": ("f.xyz", b"x", "application/octet-stream")}
    )
    assert r.status_code == 400
    assert "unsupported" in r.json()["detail"].lower()

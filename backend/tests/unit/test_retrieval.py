"""Unit tests for the Phase 3 retrieval package: BM25, RRF, rerank, service."""

from retrieval.base import Hit
from retrieval.bm25 import BM25Index, BM25Store, tokenize
from retrieval.hybrid import fuse, reciprocal_rank_fusion
from retrieval.rerank import CrossEncoderReranker


# ---- bm25 -------------------------------------------------------------------
def _index() -> BM25Index:
    return BM25Index(
        chunk_ids=["chunk_0", "chunk_1", "chunk_2"],
        texts=[
            "The Veltrine Sea reaches 412 fathoms at the Hollow of Sef.",
            "Hulls are laid from silverpine and sealed with amberwax.",
            "The moon Pell completes a full cycle every nineteen nights.",
        ],
        metadatas=[{"chapter_number": 1}, {"chapter_number": 2}, {"chapter_number": 3}],
    )


def test_tokenize_lowercases_and_splits_alphanumeric():
    assert tokenize("Hello, WORLD-42!") == ["hello", "world", "42"]


def test_bm25_ranks_lexical_match_first():
    hits = _index().search("silverpine amberwax", top_n=3)
    assert hits[0].chunk_id == "chunk_1"
    assert hits[0].score > 0


def test_bm25_returns_empty_for_empty_index():
    assert BM25Index([], [], []).search("anything", 5) == []


def test_bm25_store_roundtrip_and_cache(tmp_path):
    store = BM25Store(tmp_path / "bm25.sqlite")
    assert store.get("bookA") is None
    store.put("bookA", _index())
    # fresh store on the same file (simulates a process restart)
    reopened = BM25Store(tmp_path / "bm25.sqlite")
    loaded = reopened.get("bookA")
    assert loaded is not None
    assert len(loaded) == 3
    assert loaded.search("nineteen nights", 1)[0].chunk_id == "chunk_2"


def test_bm25_store_put_overwrites_on_reingest(tmp_path):
    store = BM25Store(tmp_path / "bm25.sqlite")
    store.put("bookA", _index())
    store.put("bookA", BM25Index(["c9"], ["totally new content"], [{}]))
    reloaded = BM25Store(tmp_path / "bm25.sqlite").get("bookA")
    assert reloaded is not None
    assert reloaded.chunk_ids == ["c9"]


# ---- RRF --------------------------------------------------------------------
def test_rrf_math_matches_formula():
    scores = reciprocal_rank_fusion([["a", "b"], ["b", "a"]], k=60)
    # 'a': 1/61 + 1/62 ; 'b': 1/62 + 1/61  -> equal
    assert scores["a"] == scores["b"]
    assert abs(scores["a"] - (1 / 61 + 1 / 62)) < 1e-12


def test_rrf_rewards_agreement_across_branches():
    # 'x' is top in both branches, 'y' only in one -> x must outrank y
    scores = reciprocal_rank_fusion([["x", "y"], ["x", "z"]], k=60)
    assert scores["x"] > scores["y"] > 0
    assert scores["x"] > scores["z"]


def test_fuse_dedupes_and_orders_by_rrf():
    v = [Hit("a", "text a", {}, 0.9), Hit("b", "text b", {}, 0.5)]
    b = [Hit("b", "text b", {}, 7.0), Hit("c", "text c", {}, 3.0)]
    fused = fuse(v, b, rrf_k=60, top_n=10)
    ids = [h.chunk_id for h in fused]
    assert sorted(ids) == ["a", "b", "c"]  # unique
    assert ids[0] == "b"  # appears in both branches -> highest RRF
    assert all(h.text for h in fused)  # payload carried through


# ---- rerank (mocked cross-encoder) -----------------------------------------
class _FakeCE:
    """Scores by position of a marker word so ordering is deterministic."""

    def predict(self, pairs):
        return [10.0 if "GOLD" in text else 0.1 for _q, text in pairs]


def test_rerank_orders_by_cross_encoder_score(monkeypatch):
    import retrieval.rerank as rr

    monkeypatch.setattr(rr, "get_cross_encoder", lambda name: _FakeCE())
    hits = [
        Hit("c0", "irrelevant filler", {}, 0.9),
        Hit("c1", "the GOLD passage", {}, 0.1),
    ]
    out = CrossEncoderReranker("fake").rerank("q", hits, top_k=2)
    assert [h.chunk_id for h in out] == ["c1", "c0"]  # reranker overrides vector order
    assert out[0].score == 10.0


def test_rerank_empty_input_returns_empty():
    assert CrossEncoderReranker("fake").rerank("q", [], top_k=5) == []


# ---- Hit shape (back-compat with /chat + /quiz call sites) ------------------
def test_hit_as_chunk_keeps_legacy_keys():
    chunk = Hit("c1", "body", {"chapter_number": 2}, 0.42).as_chunk()
    assert chunk["id"] == "c1"
    assert chunk["text"] == "body"
    assert chunk["metadata"]["chapter_number"] == 2
    assert chunk["score"] == 0.42

"""Unit tests for the experiments/shared helpers (metrics, dataset, run_logger)."""

import json
import warnings

import pytest
from shared import dataset, metrics, run_logger


def test_recall_hit_precision_mrr():
    ranked = ["irrelevant text", "the depth is 412 fathoms here", "more filler"]
    assert metrics.recall_at_k(ranked, ["412 fathoms"], 5) == 1.0
    assert metrics.recall_at_k(ranked, ["412 fathoms", "nineteen nights"], 5) == 0.5
    assert metrics.hit_at_k(ranked, ["412 fathoms"], 1) == 0.0  # relevant is rank 2
    assert metrics.hit_at_k(ranked, ["412 fathoms"], 2) == 1.0
    assert metrics.mrr(ranked, ["412 fathoms"]) == 0.5  # 1/2
    assert metrics.precision_at_k(ranked, ["412 fathoms"], 3) == round(1 / 3, 4)


def test_percentile_nearest_rank():
    vals = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert metrics.percentile(vals, 50) == 30.0
    assert metrics.percentile(vals, 95) == 50.0


def test_load_dataset_v2_and_in_scope():
    qs = dataset.load_dataset(expected_version="v2")
    assert len(qs) == 30
    assert len(dataset.in_scope(qs)) == 26  # excludes 4 out-of-scope


def test_log_run_appends_aligned_row(tmp_path):
    csv_path = tmp_path / "results.csv"
    csv_path.write_text(
        "timestamp,git_sha,dataset_version,experiment,model,recall_at_5,notes\n",
        encoding="utf-8",
    )
    run_logger.log_run(
        "embedding", {"model": "minilm", "vector_dim": 384},
        {"recall_at_5": 0.7, "mrr": 0.6}, "baseline", csv_path,
    )
    lines = csv_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert "minilm" in lines[1]
    assert "0.7" in lines[1]


def test_log_run_stamps_live_dataset_version(tmp_path):
    """dataset_version comes from the VERSION file, not a hardcoded literal."""
    row = run_logger.log_run(
        "embedding", {"model": "minilm"}, {"recall_at_5": 0.7},
        "baseline", tmp_path / "results.csv",
    )
    assert row["dataset_version"] == dataset.dataset_version()


def test_log_run_emits_lossless_config_json(tmp_path):
    """config_json round-trips the config even for keys with no CSV column."""
    config = {"strategy": "hybrid", "rerank": False, "unlisted_knob": 7}
    row = run_logger.log_run(
        "retrieval", config, {"mrr": 0.9}, "baseline", tmp_path / "results.csv",
    )
    assert json.loads(row["config_json"]) == config


# --- C2: config-sanity assertions (dotenv-bug hardening) ---

def test_require_env_raises_on_missing_key(monkeypatch):
    monkeypatch.delenv("ATB_DEFINITELY_UNSET", raising=False)
    with pytest.raises(RuntimeError, match="ATB_DEFINITELY_UNSET"):
        run_logger.require_env("ATB_DEFINITELY_UNSET")


def test_require_env_passes_when_set(monkeypatch):
    monkeypatch.setenv("ATB_PRESENT", "x")
    run_logger.require_env("ATB_PRESENT")  # must not raise


def test_require_env_treats_empty_string_as_missing(monkeypatch):
    """The dotenv bug left GROQ_API_KEY as "" — empty must count as missing."""
    monkeypatch.setenv("ATB_EMPTY", "")
    with pytest.raises(RuntimeError, match="ATB_EMPTY"):
        run_logger.require_env("ATB_EMPTY")


def test_log_run_warns_on_all_defaults_non_baseline(tmp_path):
    with pytest.warns(run_logger.ConfigSanityWarning, match="all-defaults"):
        run_logger.log_run(
            "retrieval", {"strategy": "hybrid", "rerank": False, "rewrite": False},
            {"mrr": 0.9}, "hybrid_plus_rewrite", tmp_path / "r.csv",
        )


def test_log_run_silent_for_baseline_and_for_enabled_toggles(tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("error", run_logger.ConfigSanityWarning)
        # named as a control -> all-defaults is expected
        run_logger.log_run(
            "retrieval", {"rerank": False, "rewrite": False},
            {"mrr": 0.9}, "baseline_hybrid", tmp_path / "r.csv",
        )
        # a toggle is actually on -> config clearly reached the code path
        run_logger.log_run(
            "retrieval", {"rerank": False, "rewrite": True},
            {"mrr": 0.9}, "hybrid_plus_rewrite", tmp_path / "r.csv",
        )
        # no boolean knobs at all (e.g. the embedding sweep) -> nothing to judge
        run_logger.log_run(
            "embedding", {"model": "minilm"},
            {"mrr": 0.9}, "bge-large", tmp_path / "r.csv",
        )


# --- C3: discriminative-metric warning (ceiling problem) ---

def _log(csv_path, notes, **metrics):
    return run_logger.log_run(
        "retrieval", {"strategy": "hybrid"}, metrics, notes, csv_path,
        primary_metrics=["recall_at_5", "mrr", "latency_p50_ms"],
    )


def test_saturated_primary_metric_warns(tmp_path):
    """Recall@5 pinned at 1.0 across configs is the Phase 3 ceiling problem."""
    csv_path = tmp_path / "r.csv"
    _log(csv_path, "baseline", recall_at_5=1.0, mrr=0.9519, latency_p50_ms=33.0)
    with pytest.warns(run_logger.MetricVarianceWarning, match="recall_at_5"):
        _log(csv_path, "control", recall_at_5=1.0, mrr=0.9551, latency_p50_ms=42.0)


def test_discriminating_metric_does_not_warn(tmp_path):
    """MRR moved 3.2pp across the same two rows, so it must stay unflagged."""
    csv_path = tmp_path / "r.csv"
    _log(csv_path, "baseline", recall_at_5=1.0, mrr=0.9519, latency_p50_ms=33.0)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _log(csv_path, "control", recall_at_5=1.0, mrr=0.9839, latency_p50_ms=42.0)
    flagged = {
        str(w.message).split("'")[1]
        for w in caught
        if issubclass(w.category, run_logger.MetricVarianceWarning)
    }
    assert flagged == {"recall_at_5"}  # mrr moved; latency is not a rate


def test_single_row_never_warns(tmp_path):
    """One config cannot demonstrate saturation."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", run_logger.MetricVarianceWarning)
        _log(tmp_path / "r.csv", "baseline", recall_at_5=1.0, mrr=0.95)


def test_no_warning_without_declared_primary_metrics(tmp_path):
    """The check is opt-in — undeclared metrics are never judged."""
    csv_path = tmp_path / "r.csv"
    with warnings.catch_warnings():
        warnings.simplefilter("error", run_logger.MetricVarianceWarning)
        for note in ("baseline", "control"):
            run_logger.log_run(
                "retrieval", {"strategy": "hybrid"}, {"recall_at_5": 1.0},
                note, csv_path,
            )


# --- C4: per-category breakdown helpers ---

# Two factual questions (gold at rank 1 and rank 2) and one paraphrased miss.
CATEGORY_FIXTURE = [
    {
        "category": "factual", "gold_evidence": ["412 fathoms"],
        "ranked_texts": ["the depth is 412 fathoms", "filler"],
    },
    {
        "category": "factual", "gold_evidence": ["nineteen nights"],
        "ranked_texts": ["filler", "it lasted nineteen nights"],
    },
    {
        "category": "paraphrased", "gold_evidence": ["tidal drift"],
        "ranked_texts": ["filler", "more filler"],
    },
]


def test_per_category_recall():
    got = metrics.per_category_recall(CATEGORY_FIXTURE, 5)
    assert got == {"factual": 1.0, "paraphrased": 0.0}


def test_per_category_recall_respects_k():
    """At k=1 only the rank-1 hit counts, halving factual recall."""
    assert metrics.per_category_recall(CATEGORY_FIXTURE, 1)["factual"] == 0.5


def test_per_category_mrr_discriminates_where_recall_saturates():
    """Both factual questions hit within k=5, but MRR still separates 1/1 from 1/2."""
    assert metrics.per_category_recall(CATEGORY_FIXTURE, 5)["factual"] == 1.0
    assert metrics.per_category_mrr(CATEGORY_FIXTURE)["factual"] == 0.75  # (1 + 0.5)/2
    assert metrics.per_category_mrr(CATEGORY_FIXTURE)["paraphrased"] == 0.0


def test_per_category_skips_out_of_scope_records():
    """Out-of-scope questions have no gold and would score a vacuous 1.0."""
    with_oos = [
        *CATEGORY_FIXTURE,
        {"category": "out_of_scope", "gold_evidence": [], "ranked_texts": ["x"]},
    ]
    assert "out_of_scope" not in metrics.per_category_recall(with_oos, 5)

"""Unit tests for the experiments/shared helpers (metrics, dataset, run_logger)."""

import json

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
        "retrieval", config, {"mrr": 0.9}, "n", tmp_path / "results.csv",
    )
    assert json.loads(row["config_json"]) == config

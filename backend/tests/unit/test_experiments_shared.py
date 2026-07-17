"""Unit tests for the experiments/shared helpers (metrics, dataset, run_logger)."""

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

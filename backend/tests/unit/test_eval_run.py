"""Unit tests for the eval harness CLI/CSV helpers (no LLM, no ingestion)."""

import json

from tests.eval import run


def test_parse_args_defaults(monkeypatch):
    monkeypatch.setattr("sys.argv", ["run.py"])
    args = run._parse_args()
    assert args.chunking == "semantic"
    assert args.target_tokens == 512
    assert args.overlap == 64
    assert args.min_tokens == 128
    assert args.sweep_csv is None
    assert args.no_llm is False
    assert args.check_thresholds is None


def test_parse_args_gate_flags(monkeypatch):
    monkeypatch.setattr(
        "sys.argv", ["run.py", "--no-llm", "--check-thresholds", "t.json"]
    )
    args = run._parse_args()
    assert args.no_llm is True
    assert args.check_thresholds == "t.json"


def test_load_thresholds(tmp_path):
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"min_recall_at_5": 0.8}), encoding="utf-8")
    assert run.load_thresholds(p) == {"min_recall_at_5": 0.8}


def test_check_thresholds_pass():
    assert run.check_thresholds({"recall_at_5": 0.9}, {"min_recall_at_5": 0.8}) == []


def test_check_thresholds_fail_names_metric():
    failures = run.check_thresholds({"recall_at_5": 0.5}, {"min_recall_at_5": 0.8})
    assert len(failures) == 1
    msg = failures[0]
    assert "recall_at_5" in msg and "0.8" in msg and "0.5" in msg


def test_check_thresholds_ignores_absent_and_none():
    agg = {"recall_at_5": 0.95, "faithfulness_proxy": None}
    thr = {"min_recall_at_5": 0.8, "min_faithfulness_proxy": 0.9}
    assert run.check_thresholds(agg, thr) == []


def test_parse_args_overrides(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        ["run.py", "--chunking", "fixed", "--target-tokens", "768",
         "--overlap", "0", "--min-tokens", "64"],
    )
    args = run._parse_args()
    assert args.chunking == "fixed"
    assert (args.target_tokens, args.overlap, args.min_tokens) == (768, 0, 64)


def test_append_sweep_csv_writes_header_once(tmp_path):
    csv_path = tmp_path / "sweep.csv"
    row = {k: "x" for k in run.CSV_FIELDS}
    run._append_sweep_csv(str(csv_path), "ts1", row)
    run._append_sweep_csv(str(csv_path), "ts2", row)
    lines = csv_path.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0].split(",")[0] == "timestamp"  # header written once
    assert len(lines) == 3  # header + 2 data rows

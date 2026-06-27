"""Unit tests for the eval harness CLI/CSV helpers (no LLM, no ingestion)."""

from tests.eval import run


def test_parse_args_defaults(monkeypatch):
    monkeypatch.setattr("sys.argv", ["run.py"])
    args = run._parse_args()
    assert args.chunking == "semantic"
    assert args.target_tokens == 512
    assert args.overlap == 64
    assert args.min_tokens == 128
    assert args.sweep_csv is None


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

"""CLI end-to-end tests."""

from __future__ import annotations

import json
from pathlib import Path

from bond_engine.cli import run_cli


def test_cli_sample_bond(tmp_path: Path) -> None:
    sample = Path(__file__).resolve().parent.parent / "data" / "sample_bond.json"
    out_file = tmp_path / "out.json"
    code = run_cli(["--input", str(sample), "--output", str(out_file)])
    assert code == 0
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["clean_price"] == "974.69"
    assert data["dirty_price"] == "974.69"
    assert data["accrued_interest"] == "0.00"
    assert len(data["cash_flows"]) == 3


def test_cli_bad_input_returns_nonzero(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('{"face_value": -100}', encoding="utf-8")
    code = run_cli(["--input", str(bad)])
    assert code == 2

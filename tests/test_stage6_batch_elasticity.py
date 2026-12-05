"""Stage 6 tests: batch pricing (serial vs parallel determinism) and log-log elasticity."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import json
from pathlib import Path

import pytest

from bond_engine.batch import parse_batch_input, price_batch
from bond_engine.cli import run_cli
from bond_engine.elasticity import DemandObservation, estimate_elasticity, parse_elasticity_input
from bond_engine.models import BondInput, ValidationError


def test_batch_serial_and_parallel_byte_identical() -> None:
    bonds = [
        BondInput(
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0.08"),
            frequency=2,
            settlement_date=date(2026, 1, 1),
            maturity_date=date(2026 + (i % 5) + 1, 1, 1),
            yield_rate=Decimal("0.06") + Decimal(i) * Decimal("0.002"),
        )
        for i in range(12)
    ]
    serial_json = json.dumps([r.to_dict() for r in price_batch(bonds, workers=1)], sort_keys=True)
    parallel_json = json.dumps([r.to_dict() for r in price_batch(bonds, workers=2)], sort_keys=True)
    assert serial_json == parallel_json


def test_batch_validation_errors() -> None:
    with pytest.raises(ValidationError, match="at least one"):
        parse_batch_input([])
    with pytest.raises(ValidationError, match="Unknown batch field"):
        parse_batch_input({"bonds": [], "extra": 1})


def test_cli_batch_subcommand(tmp_path: Path) -> None:
    sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_batch.json"
    out_serial = tmp_path / "serial.json"
    out_par = tmp_path / "par.json"

    assert run_cli(["batch", "--input", str(sample_path), "--output", str(out_serial), "--workers", "1"]) == 0
    assert run_cli(["batch", "--input", str(sample_path), "--output", str(out_par), "--workers", "2"]) == 0

    text_serial = out_serial.read_text(encoding="utf-8")
    text_par = out_par.read_text(encoding="utf-8")
    assert text_serial == text_par

    data = json.loads(text_serial)
    assert data["count"] == 2
    assert data["results"][0]["clean_price"] == "974.687053"
    assert data["results"][1]["yield"] == "0.090000"


def test_elasticity_exact_power_law_log_log() -> None:
    # Exact Q = 1000 * P^(-2) -> elasticity = -2.0, SE = 0.0, R^2 = 1.0
    obs = [
        DemandObservation(Decimal("10"), Decimal("10")),
        DemandObservation(Decimal("20"), Decimal("2.5")),
        DemandObservation(Decimal("40"), Decimal("0.625")),
    ]
    res = estimate_elasticity(obs)
    assert abs(res.elasticity - Decimal("-2")) < Decimal("1e-12")
    assert abs(res.standard_error) < Decimal("1e-12")
    assert abs(res.r_squared - Decimal("1")) < Decimal("1e-12")
    assert res.n_observations == 3


def test_elasticity_validation_errors() -> None:
    # Fewer than 3 pairs
    with pytest.raises(ValidationError, match="at least 3"):
        estimate_elasticity([
            DemandObservation(Decimal("10"), Decimal("100")),
            DemandObservation(Decimal("20"), Decimal("50")),
        ])
    # Identical prices
    with pytest.raises(ValidationError, match="differing prices"):
        estimate_elasticity([
            DemandObservation(Decimal("10"), Decimal("100")),
            DemandObservation(Decimal("10"), Decimal("95")),
            DemandObservation(Decimal("10"), Decimal("90")),
        ])
    # Non-positive price/quantity
    with pytest.raises(ValidationError, match="> 0"):
        DemandObservation(Decimal("0"), Decimal("100"))
    with pytest.raises(ValidationError, match="> 0"):
        DemandObservation(Decimal("10"), Decimal("-5"))
    # Unknown field
    with pytest.raises(ValidationError, match="Unknown elasticity field"):
        parse_elasticity_input({"observations": [], "bad": 1})


def test_cli_elasticity_sample_data(tmp_path: Path) -> None:
    sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_elasticity.json"
    out_file = tmp_path / "elasticity.json"
    code = run_cli(["elasticity", "--input", str(sample_path), "--output", str(out_file)])
    assert code == 0
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["n_observations"] == 4
    assert Decimal(data["elasticity"]) < Decimal("0")
    assert Decimal(data["standard_error"]) > Decimal("0")


def test_batch_mixed_types_serial_vs_parallel_4_workers() -> None:
    from bond_engine.models import AmortisationEvent, ZeroCurvePoint

    bonds = [
        # Bullet yield
        BondInput(
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0.08"),
            frequency=2,
            settlement_date=date(2026, 1, 1),
            maturity_date=date(2029, 1, 1),
            yield_rate=Decimal("0.07"),
        ),
        # Clean price YTM solve
        BondInput(
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0.08"),
            frequency=1,
            settlement_date=date(2026, 1, 1),
            maturity_date=date(2029, 1, 1),
            clean_price=Decimal("974.687053"),
        ),
        # Zero curve
        BondInput(
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0.06"),
            frequency=2,
            settlement_date=date(2026, 1, 1),
            maturity_date=date(2028, 1, 1),
            zero_curve=(
                ZeroCurvePoint(Decimal("1"), Decimal("0.05")),
                ZeroCurvePoint(Decimal("2"), Decimal("0.06")),
            ),
        ),
        # Amortising
        BondInput(
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0.10"),
            frequency=1,
            settlement_date=date(2026, 1, 1),
            maturity_date=date(2028, 1, 1),
            yield_rate=Decimal("0.10"),
            amortisation=(
                AmortisationEvent(date(2027, 1, 1), Decimal("500")),
                AmortisationEvent(date(2028, 1, 1), Decimal("500")),
            ),
        ),
    ] * 3
    s = json.dumps([r.to_dict() for r in price_batch(bonds, workers=1)], sort_keys=True)
    p = json.dumps([r.to_dict() for r in price_batch(bonds, workers=4)], sort_keys=True)
    assert s == p


def test_batch_invalid_workers_and_elasticity_horizontal_demand(tmp_path: Path) -> None:
    sample_batch = Path(__file__).resolve().parent.parent / "data" / "sample_batch.json"
    assert run_cli(["batch", "--input", str(sample_batch), "--workers", "0"]) == 2

    # Horizontal demand (constant quantity, differing prices) -> elasticity = 0, SE = 0, R^2 = 1
    res = estimate_elasticity([
        DemandObservation(Decimal("10"), Decimal("50")),
        DemandObservation(Decimal("20"), Decimal("50")),
        DemandObservation(Decimal("30"), Decimal("50")),
    ])
    assert res.elasticity == Decimal("0")
    assert res.standard_error == Decimal("0")
    assert res.r_squared == Decimal("1")

    bad_el = tmp_path / "bad_el.json"
    bad_el.write_text('[{"price": "10", "quantity": "20"}]', encoding="utf-8")
    assert run_cli(["elasticity", "--input", str(bad_el)]) == 2

"""Stage 5 tests: zero curves, linear interpolation, bootstrapping, and amortising bonds."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
import json
from pathlib import Path

import pytest

from bond_engine.bootstrap import bootstrap_zero_curve, parse_bootstrap_input
from bond_engine.cli import run_cli
from bond_engine.curve import ZeroCurve
from bond_engine.models import AmortisationEvent, BondInput, ValidationError, ZeroCurvePoint
from bond_engine.pricing import price_bond


def test_zero_curve_linear_interpolation_and_flat_extrapolation() -> None:
    curve = ZeroCurve(
        points=(
            ZeroCurvePoint(Decimal("3.0"), Decimal("0.06")),
            ZeroCurvePoint(Decimal("1.0"), Decimal("0.04")),
        ),
        compounding="CONTINUOUS",
    )
    # Flat extrapolation below min and above max
    assert curve.rate_at(Decimal("0.5")) == Decimal("0.04")
    assert curve.rate_at(Decimal("5.0")) == Decimal("0.06")
    # Linear interpolation at midpoint
    assert curve.rate_at(Decimal("2.0")) == Decimal("0.05")


def test_price_bond_with_zero_curve() -> None:
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2029, 1, 1),
        day_count="ACT/365F",
        compounding="PERIODIC",
        compounding_frequency=1,
        zero_curve=(
            ZeroCurvePoint(Decimal("1.0"), Decimal("0.05")),
            ZeroCurvePoint(Decimal("2.0"), Decimal("0.06")),
            ZeroCurvePoint(Decimal("3.0"), Decimal("0.07")),
        ),
    )
    res = price_bond(bond)
    assert len(res.cash_flows) == 3
    assert res.accrued_interest == Decimal("0")
    assert res.dirty_price == res.clean_price
    assert res.dv01 > Decimal("0")
    assert res.macaulay_duration > Decimal("2.5")


def test_amortising_bond_coupons_accrue_on_outstanding_principal() -> None:
    # 1000 face, 10% annual coupon, 2 years: 500 repaid at Y1, 500 at Y2.
    # Y1 CF = 100 + 500 = 600; Y2 CF = 50 + 500 = 550.
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.10"),
        frequency=1,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.10"),
        amortisation=(
            AmortisationEvent(date(2027, 1, 1), Decimal("500")),
            AmortisationEvent(date(2028, 1, 1), Decimal("500")),
        ),
    )
    res = price_bond(bond)
    assert [f"{cf.amount:.2f}" for cf in res.cash_flows] == ["600.00", "550.00"]
    # Par coupon on amortising bond priced at yield == coupon_rate equals 1000.00
    assert abs(res.clean_price - Decimal("1000")) < Decimal("1e-12")


def test_amortising_bond_mid_period_after_first_repayment() -> None:
    # After 2027-01-01 repayment of 400, outstanding principal is 600.
    # Settling 2027-07-01 (0.5y into year 2 under 30/360) -> accrued = 600 * 0.10 * 0.5 = 30.
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.10"),
        frequency=1,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2027, 7, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.08"),
        day_count="30/360_BOND_BASIS",
        amortisation=(
            AmortisationEvent(date(2027, 1, 1), Decimal("400")),
            AmortisationEvent(date(2028, 1, 1), Decimal("600")),
        ),
    )
    res = price_bond(bond)
    assert res.accrued_interest == Decimal("30")
    assert len(res.cash_flows) == 1
    assert res.cash_flows[0].amount == Decimal("660")


def test_amortisation_non_coupon_date_rejected() -> None:
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.10"),
        frequency=1,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.10"),
        amortisation=(
            AmortisationEvent(date(2027, 6, 15), Decimal("400")),
            AmortisationEvent(date(2028, 1, 1), Decimal("600")),
        ),
    )
    with pytest.raises(ValidationError, match="not a coupon date"):
        price_bond(bond)


def test_amortisation_without_issue_date_and_past_repayment_rejected() -> None:
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.10"),
        frequency=1,
        settlement_date=date(2027, 7, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.08"),
        amortisation=(
            AmortisationEvent(date(2027, 1, 1), Decimal("400")),
            AmortisationEvent(date(2028, 1, 1), Decimal("600")),
        ),
    )
    with pytest.raises(ValidationError, match="issue_date"):
        price_bond(bond)


def test_bootstrap_roundtrip_reproduces_all_input_prices() -> None:
    sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_bootstrap.json"
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    # Reverse instrument order to verify shortest-first sorting
    payload["instruments"] = list(reversed(payload["instruments"]))

    settle, comp, comp_freq, instruments = parse_bootstrap_input(payload)
    boot = bootstrap_zero_curve(settle, comp, comp_freq, instruments)

    assert len(boot.zero_curve) == 3
    assert boot.zero_curve[0].tenor_years < boot.zero_curve[1].tenor_years < boot.zero_curve[2].tenor_years

    # Re-price every instrument using the bootstrapped curve
    for inst in instruments:
        repriced = price_bond(
            BondInput(
                face_value=inst.face_value,
                coupon_rate=inst.coupon_rate,
                frequency=inst.frequency,
                settlement_date=settle,
                maturity_date=inst.maturity_date,
                day_count=inst.day_count,
                compounding=comp,
                compounding_frequency=comp_freq,
                zero_curve=boot.zero_curve,
            )
        )
        assert inst.clean_price is not None
        assert abs(repriced.clean_price - inst.clean_price) < Decimal("1e-10")


def test_bootstrap_duplicate_maturity_rejected() -> None:
    payload = {
        "settlement_date": "2026-01-01",
        "compounding": "CONTINUOUS",
        "instruments": [
            {
                "maturity_date": "2027-01-01",
                "face_value": "1000",
                "coupon_rate": "0.04",
                "frequency": 2,
                "day_count": "ACT/365F",
                "clean_price": "995.00",
            },
            {
                "maturity_date": "2027-01-01",
                "face_value": "1000",
                "coupon_rate": "0.05",
                "frequency": 2,
                "day_count": "ACT/365F",
                "clean_price": "1000.00",
            },
        ],
    }
    with pytest.raises(ValidationError, match="Duplicate maturity_date"):
        parse_bootstrap_input(payload)


def test_cli_bootstrap_subcommand(tmp_path: Path) -> None:
    sample_path = Path(__file__).resolve().parent.parent / "data" / "sample_bootstrap.json"
    out_file = tmp_path / "curve.json"
    code = run_cli(["bootstrap", "--input", str(sample_path), "--output", str(out_file)])
    assert code == 0
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["compounding"] == "CONTINUOUS"
    assert len(data["zero_curve"]) == 3


def test_bootstrap_periodic_with_zero_coupon_and_determinism() -> None:
    payload = {
        "settlement_date": "2026-01-01",
        "compounding": "PERIODIC",
        "compounding_frequency": 2,
        "instruments": [
            {
                "maturity_date": "2026-07-01",
                "face_value": "1000",
                "coupon_rate": "0",
                "frequency": 0,
                "day_count": "ACT/365F",
                "clean_price": "980.00",
            },
            {
                "maturity_date": "2027-01-01",
                "face_value": "1000",
                "coupon_rate": "0.045",
                "frequency": 2,
                "day_count": "ACT/365F",
                "clean_price": "998.00",
            },
        ],
    }
    settle, comp, comp_freq, instruments = parse_bootstrap_input(payload)
    b1 = bootstrap_zero_curve(settle, comp, comp_freq, instruments)
    b2 = bootstrap_zero_curve(settle, comp, comp_freq, instruments)
    assert json.dumps(b1.to_dict(), sort_keys=True) == json.dumps(b2.to_dict(), sort_keys=True)

    for inst in instruments:
        repriced = price_bond(
            BondInput(
                face_value=inst.face_value,
                coupon_rate=inst.coupon_rate,
                frequency=inst.frequency,
                settlement_date=settle,
                maturity_date=inst.maturity_date,
                day_count=inst.day_count,
                compounding=comp,
                compounding_frequency=comp_freq,
                zero_curve=b1.zero_curve,
            )
        )
        assert inst.clean_price is not None
        assert abs(repriced.clean_price - inst.clean_price) < Decimal("1e-10")


def test_amortising_bond_ytm_solve_and_zero_curve_pricing() -> None:
    amort = (
        AmortisationEvent(date(2027, 1, 1), Decimal("500")),
        AmortisationEvent(date(2028, 1, 1), Decimal("500")),
    )
    bond_p = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.10"),
        frequency=1,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2028, 1, 1),
        clean_price=Decimal("1000.00"),
        amortisation=amort,
    )
    res_ytm = price_bond(bond_p)
    assert res_ytm.solved_yield is not None
    assert abs(res_ytm.solved_yield - Decimal("0.10")) < Decimal("1e-10")

    bond_zc = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.10"),
        frequency=1,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2028, 1, 1),
        zero_curve=(
            ZeroCurvePoint(Decimal("1.0"), Decimal("0.08")),
            ZeroCurvePoint(Decimal("2.0"), Decimal("0.09")),
        ),
        amortisation=amort,
    )
    res_zc = price_bond(bond_zc)
    assert res_zc.clean_price > Decimal("1000")


def test_zero_curve_and_amortisation_validation_errors() -> None:
    with pytest.raises(ValidationError, match="tenor_years"):
        ZeroCurvePoint(Decimal("0"), Decimal("0.05"))
    with pytest.raises(ValidationError, match="Duplicate"):
        ZeroCurve(
            points=(
                ZeroCurvePoint(Decimal("1"), Decimal("0.04")),
                ZeroCurvePoint(Decimal("1"), Decimal("0.05")),
            )
        )
    with pytest.raises(ValidationError, match="zero-coupon"):
        BondInput(
            face_value=Decimal("1000"),
            coupon_rate=Decimal("0"),
            frequency=0,
            settlement_date=date(2026, 1, 1),
            maturity_date=date(2028, 1, 1),
            yield_rate=Decimal("0.05"),
            compounding_frequency=1,
            amortisation=(AmortisationEvent(date(2028, 1, 1), Decimal("1000")),),
        )

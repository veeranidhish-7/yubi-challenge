"""Stage 4 tests: YTM solver, Macaulay/modified duration, convexity, DV01, and QuantLib."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path

from hypothesis import given, settings, strategies as st
import pytest
import QuantLib as ql

from bond_engine.cli import run_cli
from bond_engine.models import BondInput, ValidationError
from bond_engine.pricing import price_bond, price_bond_from_yield


def test_known_duration_answer_stage4() -> None:
    # Section 5: Face 1000, 8%, 3 years, yield 9% -> Macaulay ~2.780, modified ~2.551
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2029, 1, 1),
        yield_rate=Decimal("0.09"),
        compounding="PERIODIC",
        compounding_frequency=1,
    )
    res = price_bond_from_yield(bond)
    assert f"{res.macaulay_duration:.3f}" == "2.780"
    assert f"{res.modified_duration:.3f}" == "2.551"
    assert res.convexity > Decimal("0")
    assert res.dv01 > Decimal("0")
    # First-order check: DV01 ~= modified_duration * dirty_price * 1e-4
    approx_dv01 = res.modified_duration * res.dirty_price * Decimal("0.0001")
    assert abs(res.dv01 - approx_dv01) < Decimal("1e-4")


def test_continuous_compounding_macaulay_equals_modified() -> None:
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        frequency=2,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2030, 1, 1),
        yield_rate=Decimal("0.07"),
        compounding="CONTINUOUS",
    )
    res = price_bond_from_yield(bond)
    assert res.macaulay_duration == res.modified_duration


@pytest.mark.parametrize(
    "clean_price,expected_yield",
    [
        ("974.687053", "0.090000"),
        ("1000.000000", "0.080000"),
        ("1026.243172", "0.070000"),
    ],
)
def test_ytm_solver_known_answers(clean_price: str, expected_yield: str) -> None:
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2029, 1, 1),
        clean_price=Decimal(clean_price),
        compounding="PERIODIC",
        compounding_frequency=1,
    )
    res = price_bond(bond)
    assert res.solved_yield is not None
    assert f"{res.solved_yield:.6f}" == expected_yield


def test_ytm_solver_negative_yield_and_zero_coupon() -> None:
    # 8% 3y bond priced at 1280 (> 1240 undiscounted sum) implies negative yield.
    neg_bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2029, 1, 1),
        clean_price=Decimal("1280"),
        compounding="PERIODIC",
        compounding_frequency=1,
    )
    res_neg = price_bond(neg_bond)
    assert res_neg.solved_yield is not None
    assert res_neg.solved_yield < Decimal("0")
    assert abs(res_neg.clean_price - Decimal("1280")) < Decimal("1e-10")

    # Zero-coupon 2y priced at 826.446281 -> 10%
    zcb = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        frequency=0,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2028, 1, 1),
        clean_price=Decimal("826.446281"),
        compounding="PERIODIC",
        compounding_frequency=1,
    )
    res_zcb = price_bond(zcb)
    assert res_zcb.solved_yield is not None
    assert f"{res_zcb.solved_yield:.6f}" == "0.100000"


def test_cli_clean_price_outputs_yield(tmp_path: Path) -> None:
    in_file = tmp_path / "price_in.json"
    out_file = tmp_path / "price_out.json"
    in_file.write_text(
        json.dumps(
            {
                "face_value": "1000",
                "coupon_rate": "0.08",
                "frequency": 1,
                "settlement_date": "2026-01-01",
                "maturity_date": "2029-01-01",
                "clean_price": "974.687053",
            }
        ),
        encoding="utf-8",
    )
    code = run_cli(["price", "--input", str(in_file), "--output", str(out_file)])
    assert code == 0
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["yield"] == "0.090000"
    assert data["macaulay_duration"] == "2.780316"
    assert data["modified_duration"] == "2.550748"


@settings(max_examples=50)
@given(
    face=st.decimals(min_value="100", max_value="10000", places=2, allow_nan=False, allow_infinity=False),
    coupon=st.decimals(min_value="0.00", max_value="0.15", places=4, allow_nan=False, allow_infinity=False),
    freq=st.sampled_from([1, 2, 4]),
    days_after_issue=st.integers(min_value=0, max_value=180),
    y=st.decimals(min_value="0.005", max_value="0.20", places=4, allow_nan=False, allow_infinity=False),
    comp=st.sampled_from(["PERIODIC", "CONTINUOUS"]),
)
def test_price_yield_price_roundtrip_property(
    face: Decimal,
    coupon: Decimal,
    freq: int,
    days_after_issue: int,
    y: Decimal,
    comp: str,
) -> None:
    issue = date(2026, 1, 1)
    settlement = issue + timedelta(days=days_after_issue)
    maturity = date(2030, 1, 1)

    b_y = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        issue_date=issue,
        settlement_date=settlement,
        maturity_date=maturity,
        yield_rate=y,
        day_count="ACT/ACT_ICMA",
        compounding=comp,
        compounding_frequency=freq if comp == "PERIODIC" else None,
    )
    priced = price_bond(b_y)

    b_p = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        issue_date=issue,
        settlement_date=settlement,
        maturity_date=maturity,
        clean_price=priced.clean_price,
        day_count="ACT/ACT_ICMA",
        compounding=comp,
        compounding_frequency=freq if comp == "PERIODIC" else None,
    )
    solved = price_bond(b_p)
    assert solved.solved_yield is not None
    assert abs(solved.solved_yield - y) < Decimal("1e-11")
    assert abs(solved.clean_price - priced.clean_price) < Decimal("1e-10")


def test_quantlib_crosscheck_duration_convexity_and_ytm() -> None:
    face = Decimal("1000")
    coupon = Decimal("0.08")
    y = Decimal("0.09")
    freq = 2

    bond = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 4, 10),
        maturity_date=date(2030, 1, 1),
        yield_rate=y,
        day_count="ACT/ACT_ICMA",
        compounding="PERIODIC",
        compounding_frequency=freq,
    )
    res = price_bond(bond)

    ql_issue = ql.Date(1, 1, 2026)
    ql_settle = ql.Date(10, 4, 2026)
    ql_mat = ql.Date(1, 1, 2030)
    ql.Settings.instance().evaluationDate = ql_settle
    sched = ql.Schedule(
        ql_issue,
        ql_mat,
        ql.Period(ql.Semiannual),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        False,
    )
    ql_dc = ql.ActualActual(ql.ActualActual.ISMA, sched)
    ql_bond = ql.FixedRateBond(0, float(face), sched, [float(coupon)], ql_dc)
    ir = ql.InterestRate(float(y), ql_dc, ql.Compounded, ql.Semiannual)

    ql_mac = Decimal(str(ql.BondFunctions.duration(ql_bond, ir, ql.Duration.Macaulay, ql_settle)))
    ql_mod = Decimal(str(ql.BondFunctions.duration(ql_bond, ir, ql.Duration.Modified, ql_settle)))
    ql_conv = Decimal(str(ql.BondFunctions.convexity(ql_bond, ir, ql_settle)))

    assert abs(res.macaulay_duration - ql_mac) < Decimal("1e-8")
    assert abs(res.modified_duration - ql_mod) < Decimal("1e-8")
    assert abs(res.convexity - ql_conv) < Decimal("1e-6")

    # Cross-check YTM solve against QuantLib bondYield
    ql_clean = float(res.clean_price / (face / Decimal("100")))
    ql_ytm = Decimal(
        str(
            ql_bond.bondYield(
                ql.BondPrice(ql_clean, ql.BondPrice.Clean),
                ql_dc,
                ql.Compounded,
                ql.Semiannual,
                ql_settle,
                1e-12,
            )
        )
    )
    bond_solve = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 4, 10),
        maturity_date=date(2030, 1, 1),
        clean_price=res.clean_price,
        day_count="ACT/ACT_ICMA",
        compounding="PERIODIC",
        compounding_frequency=freq,
    )
    solved_res = price_bond(bond_solve)
    assert solved_res.solved_yield is not None
    assert abs(solved_res.solved_yield - ql_ytm) < Decimal("1e-8")


def test_dv01_matches_central_difference_definition() -> None:
    base = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.07"),
        frequency=2,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 4, 10),
        maturity_date=date(2031, 1, 1),
        yield_rate=Decimal("0.065"),
        day_count="ACT/ACT_ICMA",
    )
    down = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.07"),
        frequency=2,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 4, 10),
        maturity_date=date(2031, 1, 1),
        yield_rate=Decimal("0.0649"),
        day_count="ACT/ACT_ICMA",
    )
    up = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.07"),
        frequency=2,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 4, 10),
        maturity_date=date(2031, 1, 1),
        yield_rate=Decimal("0.0651"),
        day_count="ACT/ACT_ICMA",
    )
    res = price_bond(base)
    expected_dv01 = (price_bond(down).dirty_price - price_bond(up).dirty_price) / Decimal("2")
    assert abs(res.dv01 - expected_dv01) < Decimal("1e-20")


def test_solver_bisection_fallback_and_validation() -> None:
    from bond_engine.solver import solve_ytm

    # Extreme low clean_price (deep discount) forces Newton overshoot / bracket expansion
    deep_discount = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.05"),
        frequency=1,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2036, 1, 1),
        clean_price=Decimal("10.00"),
    )
    res = price_bond(deep_discount)
    assert res.solved_yield is not None
    assert abs(res.clean_price - Decimal("10.00")) < Decimal("1e-10")

    # Artificial zero-derivative function forces bisection fallback on every step
    root = solve_ytm(
        price_and_deriv_fn=lambda x: (Decimal("10") - x, Decimal("0")),
        target_dirty_price=Decimal("7.5"),
        compounding="CONTINUOUS",
        compounding_frequency=None,
        initial_guess=Decimal("0.1"),
    )
    assert abs(root - Decimal("2.5")) < Decimal("1e-12")

    with pytest.raises(ValidationError, match="> 0"):
        solve_ytm(
            price_and_deriv_fn=lambda x: (Decimal("10") - x, Decimal("-1")),
            target_dirty_price=Decimal("0"),
            compounding="CONTINUOUS",
            compounding_frequency=None,
            initial_guess=Decimal("0.1"),
        )

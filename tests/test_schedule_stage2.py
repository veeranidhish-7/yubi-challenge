"""Stage 2 tests: cash-flow schedules, stubs, end-of-month rules, and business-day conventions."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from hypothesis import given, strategies as st
import pytest

from bond_engine.models import BondInput
from bond_engine.pricing import price_bond_from_yield
from bond_engine.schedule import adjust_date, generate_schedule, is_business_day, is_month_end


def test_regular_semiannual_schedule() -> None:
    sched = generate_schedule(
        issue_date=date(2026, 1, 15),
        maturity_date=date(2027, 7, 15),
        frequency=2,
    )
    assert len(sched) == 3
    assert [(p.accrual_start, p.accrual_end, p.is_stub) for p in sched] == [
        (date(2026, 1, 15), date(2026, 7, 15), False),
        (date(2026, 7, 15), date(2027, 1, 15), False),
        (date(2027, 1, 15), date(2027, 7, 15), False),
    ]


def test_short_first_stub_generated_backward() -> None:
    sched = generate_schedule(
        issue_date=date(2026, 3, 10),
        maturity_date=date(2028, 1, 15),
        frequency=1,
    )
    assert len(sched) == 2
    assert sched[0].accrual_start == date(2026, 3, 10)
    assert sched[0].accrual_end == date(2027, 1, 15)
    assert sched[0].is_stub is True
    assert sched[1].accrual_start == date(2027, 1, 15)
    assert sched[1].accrual_end == date(2028, 1, 15)
    assert sched[1].is_stub is False


def test_end_of_month_snapping_across_months_and_leap_year() -> None:
    # Apr 30 -> Oct 31 -> Apr 30 (snaps to 31st in Oct, 28th/29th in Feb)
    sched = generate_schedule(
        issue_date=date(2026, 2, 28),
        maturity_date=date(2028, 2, 29),
        frequency=2,
    )
    assert [p.accrual_end for p in sched] == [
        date(2026, 8, 31),
        date(2027, 2, 28),
        date(2027, 8, 31),
        date(2028, 2, 29),
    ]
    assert all(not p.is_stub for p in sched)
    assert all(is_month_end(p.accrual_end) for p in sched)


def test_business_day_conventions_and_holidays() -> None:
    # 2026-01-03 is Saturday, 2026-01-04 is Sunday, 2026-01-05 is Monday
    sat = date(2026, 1, 3)
    assert adjust_date(sat, "UNADJUSTED", ()) == sat
    assert adjust_date(sat, "FOLLOWING", ()) == date(2026, 1, 5)
    assert adjust_date(sat, "PRECEDING", ()) == date(2026, 1, 2)
    assert adjust_date(sat, "FOLLOWING", {date(2026, 1, 5)}) == date(2026, 1, 6)

    # Month-end Saturday: 2026-01-31 is Saturday -> FOLLOWING is 2026-02-02 (next month),
    # so MODIFIED_FOLLOWING rolls back to Friday 2026-01-30.
    jan_31 = date(2026, 1, 31)
    assert adjust_date(jan_31, "FOLLOWING", ()) == date(2026, 2, 2)
    assert adjust_date(jan_31, "MODIFIED_FOLLOWING", ()) == date(2026, 1, 30)


def test_business_day_adjustment_moves_payment_date_only() -> None:
    # 2027-01-31 is Sunday -> MODIFIED_FOLLOWING -> 2027-01-29 (Friday)
    sched = generate_schedule(
        issue_date=date(2026, 1, 31),
        maturity_date=date(2028, 1, 31),
        frequency=1,
        business_day_convention="MODIFIED_FOLLOWING",
    )
    assert sched[0].accrual_end == date(2027, 1, 31)
    assert sched[0].payment_date == date(2027, 1, 29)
    # Next period still accrues from unadjusted 2027-01-31
    assert sched[1].accrual_start == date(2027, 1, 31)
    assert sched[1].accrual_end == date(2028, 1, 31)
    assert sched[1].payment_date == date(2028, 1, 31)


def test_coupon_paid_on_settlement_date_excluded_in_pricing() -> None:
    # Issue 2026-01-01, settlement 2027-01-01, maturity 2029-01-01:
    # 2027-01-01 coupon is excluded; 2 remaining coupons (2028-01-01, 2029-01-01).
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2027, 1, 1),
        maturity_date=date(2029, 1, 1),
        yield_rate=Decimal("0.08"),
    )
    result = price_bond_from_yield(bond)
    assert len(result.cash_flows) == 2
    assert [cf.date for cf in result.cash_flows] == [date(2028, 1, 1), date(2029, 1, 1)]
    assert f"{result.clean_price:.2f}" == "1000.00"


@given(
    issue=st.dates(min_value=date(2020, 1, 1), max_value=date(2026, 12, 31)),
    months_to_mat=st.integers(min_value=1, max_value=120),
    freq=st.sampled_from([1, 2, 4, 12]),
    bdc=st.sampled_from(["FOLLOWING", "MODIFIED_FOLLOWING", "PRECEDING"]),
)
def test_schedule_invariants_property(
    issue: date, months_to_mat: int, freq: int, bdc: str
) -> None:
    # Construct maturity >= issue + 1 month
    total_m = issue.year * 12 + (issue.month - 1) + months_to_mat
    mat_year, mat_month = total_m // 12, (total_m % 12) + 1
    mat_day = min(issue.day, 28)
    maturity = date(mat_year, mat_month, mat_day)

    holidays = frozenset({date(2025, 1, 1), date(2026, 12, 25)})
    sched = generate_schedule(
        issue_date=issue,
        maturity_date=maturity,
        frequency=freq,
        business_day_convention=bdc,
        holidays=holidays,
    )
    assert len(sched) >= 1
    for i, p in enumerate(sched):
        assert p.accrual_start < p.accrual_end
        assert is_business_day(p.payment_date, holidays)
        if i > 0:
            assert sched[i - 1].accrual_end == p.accrual_start
            assert p.is_stub is False


def test_continuous_compounding_coupon_and_zero_coupon() -> None:
    # Zero coupon, 2 years, 10% continuous -> 1000 * exp(-0.2) = 818.730753
    zcb = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        frequency=0,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.10"),
        compounding="CONTINUOUS",
    )
    res_zcb = price_bond_from_yield(zcb)
    assert f"{res_zcb.clean_price:.6f}" == "818.730753"

    # Annual 8% coupon, 2 years, 10% continuous
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.10"),
        compounding="CONTINUOUS",
    )
    res = price_bond_from_yield(bond)
    # 80*exp(-0.1) + 1080*exp(-0.2) = 72.386993 + 884.229213 = 956.616207
    assert f"{res.clean_price:.6f}" == "956.616207"


def test_compounding_frequency_different_from_coupon_frequency() -> None:
    # Annual 8% coupon, 2 years, 8% yield compounded semiannually (m=2)
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        settlement_date=date(2026, 1, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.08"),
        compounding="PERIODIC",
        compounding_frequency=2,
    )
    res = price_bond_from_yield(bond)
    # 80/(1.04^2) + 1080/(1.04^4) = 73.964497 + 923.188526 = 997.153023
    assert f"{res.clean_price:.6f}" == "997.153023"


def test_quantlib_crosscheck_regular_fixed_coupon_bonds() -> None:
    import QuantLib as ql

    cases = [
        (Decimal("1000"), Decimal("0.08"), 1, 3, Decimal("0.09")),
        (Decimal("1000"), Decimal("0.06"), 2, 5, Decimal("0.075")),
        (Decimal("5000"), Decimal("0.045"), 4, 4, Decimal("0.05")),
    ]
    ql_freq_map = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly}
    max_diff = Decimal("0")

    for face, coupon, freq, years, y in cases:
        bond = BondInput(
            face_value=face,
            coupon_rate=coupon,
            frequency=freq,
            issue_date=date(2026, 1, 1),
            settlement_date=date(2026, 1, 1),
            maturity_date=date(2026 + years, 1, 1),
            yield_rate=y,
            day_count="30/360_BOND_BASIS",
            business_day_convention="UNADJUSTED",
            compounding="PERIODIC",
            compounding_frequency=freq,
        )
        our_price = price_bond_from_yield(bond).clean_price

        ql_settle = ql.Date(1, 1, 2026)
        ql_mat = ql.Date(1, 1, 2026 + years)
        ql.Settings.instance().evaluationDate = ql_settle
        schedule = ql.Schedule(
            ql_settle,
            ql_mat,
            ql.Period(ql_freq_map[freq]),
            ql.NullCalendar(),
            ql.Unadjusted,
            ql.Unadjusted,
            ql.DateGeneration.Backward,
            False,
        )
        ql_bond = ql.FixedRateBond(
            0,
            float(face),
            schedule,
            [float(coupon)],
            ql.Thirty360(ql.Thirty360.BondBasis),
        )
        ql_price = Decimal(
            str(
                ql_bond.cleanPrice(
                    float(y),
                    ql.Thirty360(ql.Thirty360.BondBasis),
                    ql.Compounded,
                    ql_freq_map[freq],
                )
            )
        ) * (face / Decimal("100"))
        diff = abs(our_price - ql_price)
        max_diff = max(max_diff, diff)
        assert diff < Decimal("1e-8"), f"Diff {diff} too large for {bond}"

    assert max_diff < Decimal("1e-8")


def test_omitting_issue_date_derives_previous_regular_coupon() -> None:
    sched = generate_schedule(
        maturity_date=date(2028, 1, 15),
        frequency=1,
        settlement_date=date(2026, 3, 10),
    )
    assert sched[0].accrual_start == date(2026, 1, 15)
    assert sched[0].accrual_end == date(2027, 1, 15)
    assert sched[0].is_stub is False

    # Mid-period pricing without issue_date must match pricing with regular issue_date
    no_issue = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        settlement_date=date(2026, 7, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.08"),
    )
    with_issue = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 7, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.08"),
    )
    r1 = price_bond_from_yield(no_issue)
    r2 = price_bond_from_yield(with_issue)
    assert r1.accrued_interest == Decimal("40")
    assert r1.clean_price == r2.clean_price
    assert r1.dirty_price == r2.dirty_price

    # Zero-coupon without issue_date remains unchanged
    zcb = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        frequency=0,
        settlement_date=date(2026, 7, 1),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.10"),
        compounding="PERIODIC",
        compounding_frequency=1,
    )
    res_zcb = price_bond_from_yield(zcb)
    assert res_zcb.accrued_interest == Decimal("0")
    assert len(res_zcb.cash_flows) == 1

"""Stage 3 tests: day-count conventions, accrued interest, and QuantLib cross-checks."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given, strategies as st
import pytest
import QuantLib as ql

from bond_engine.day_count import year_fraction
from bond_engine.models import BondInput, ValidationError
from bond_engine.pricing import price_bond_from_yield
from bond_engine.schedule import is_month_end


def test_known_day_count_answers_jan1_to_jul1_2026() -> None:
    d1 = date(2026, 1, 1)
    d2 = date(2026, 7, 1)
    assert year_fraction(d1, d2, "30/360_BOND_BASIS") == Decimal("0.5")
    assert year_fraction(d1, d2, "ACT/365F") == Decimal("181") / Decimal("365")
    assert year_fraction(d1, d2, "ACT/360") == Decimal("181") / Decimal("360")
    assert year_fraction(d1, d2, "ACT/ACT_ICMA", frequency=2, ref_start=d1, ref_end=d2) == Decimal("0.5")


def test_30_360_bond_basis_31st_day_rules() -> None:
    # d1=31 -> 30, d2=31 -> 30 => 60/360
    assert year_fraction(date(2026, 1, 31), date(2026, 3, 31), "30/360_BOND_BASIS") == Decimal("60") / Decimal("360")
    # d1=30, d2=31 -> d2 becomes 30 => 60/360
    assert year_fraction(date(2026, 1, 30), date(2026, 3, 31), "30/360_BOND_BASIS") == Decimal("60") / Decimal("360")
    # d1=29, d2=31 -> d2 stays 31 => 62/360
    assert year_fraction(date(2026, 1, 29), date(2026, 3, 31), "30/360_BOND_BASIS") == Decimal("62") / Decimal("360")


def test_day_count_end_before_start_rejected() -> None:
    with pytest.raises(ValidationError):
        year_fraction(date(2026, 7, 1), date(2026, 1, 1), "ACT/365F")


@given(
    face=st.decimals(min_value="100", max_value="10000", places=2, allow_nan=False, allow_infinity=False),
    coupon=st.decimals(min_value="0.00", max_value="0.15", places=4, allow_nan=False, allow_infinity=False),
    freq=st.sampled_from([1, 2, 4, 12]),
    days_after_issue=st.integers(min_value=0, max_value=360),
    y=st.decimals(min_value="0.01", max_value="0.20", places=4, allow_nan=False, allow_infinity=False),
    dc=st.sampled_from(["30/360_BOND_BASIS", "ACT/365F", "ACT/360", "ACT/ACT_ICMA"]),
)
def test_dirty_equals_clean_plus_accrued_property(
    face: Decimal,
    coupon: Decimal,
    freq: int,
    days_after_issue: int,
    y: Decimal,
    dc: str,
) -> None:
    issue = date(2026, 1, 1)
    settlement = issue + timedelta(days=days_after_issue)
    maturity = date(2029, 1, 1)
    bond = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        issue_date=issue,
        settlement_date=settlement,
        maturity_date=maturity,
        yield_rate=y,
        day_count=dc,
    )
    res = price_bond_from_yield(bond)
    assert abs(res.dirty_price - (res.clean_price + res.accrued_interest)) < Decimal("1e-20")


@pytest.mark.parametrize(
    "dc,ql_dc_factory",
    [
        ("30/360_BOND_BASIS", lambda _s: ql.Thirty360(ql.Thirty360.BondBasis)),
        ("ACT/365F", lambda _s: ql.Actual365Fixed()),
        ("ACT/360", lambda _s: ql.Actual360()),
        ("ACT/ACT_ICMA", lambda s: ql.ActualActual(ql.ActualActual.ISMA, s)),
    ],
)
@pytest.mark.parametrize(
    "issue,settlement,maturity,freq,has_stub",
    [
        (date(2026, 1, 1), date(2026, 4, 10), date(2029, 1, 1), 2, False),
        (date(2026, 2, 15), date(2026, 5, 20), date(2028, 7, 15), 2, True),  # short first stub + mid-period
        (date(2025, 11, 30), date(2026, 3, 15), date(2028, 11, 30), 4, False),  # EOM + quarterly
    ],
)
def test_quantlib_crosscheck_accrued_and_prices(
    dc: str,
    ql_dc_factory: object,
    issue: date,
    settlement: date,
    maturity: date,
    freq: int,
    has_stub: bool,
) -> None:
    face = Decimal("1000")
    coupon = Decimal("0.075")
    y = Decimal("0.0825")

    bond = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        issue_date=issue,
        settlement_date=settlement,
        maturity_date=maturity,
        yield_rate=y,
        day_count=dc,
        business_day_convention="UNADJUSTED",
        compounding="PERIODIC",
        compounding_frequency=freq,
    )
    res = price_bond_from_yield(bond)

    ql_freq_map = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly, 12: ql.Monthly}
    ql_issue = ql.Date(issue.day, issue.month, issue.year)
    ql_settle = ql.Date(settlement.day, settlement.month, settlement.year)
    ql_mat = ql.Date(maturity.day, maturity.month, maturity.year)
    ql.Settings.instance().evaluationDate = ql_settle

    sched = ql.Schedule(
        ql_issue,
        ql_mat,
        ql.Period(ql_freq_map[freq]),
        ql.NullCalendar(),
        ql.Unadjusted,
        ql.Unadjusted,
        ql.DateGeneration.Backward,
        is_month_end(maturity),
    )
    ql_dc = ql_dc_factory(sched)  # type: ignore[operator]
    ql_bond = ql.FixedRateBond(0, float(face), sched, [float(coupon)], ql_dc)

    ql_accrued = Decimal(str(ql_bond.accruedAmount(ql_settle))) * (face / Decimal("100"))
    assert abs(res.accrued_interest - ql_accrued) < Decimal("1e-8")

    # For ACT/ACT_ICMA (including short stubs) and non-EOM 30/360_BOND_BASIS regular periods,
    # Section 11's "fraction of current period remaining + whole periods" matches QuantLib.
    # For ACT/365F, ACT/360, EOM 30/360, or non-ICMA stubs, QuantLib discounts using cumulative
    # day-count yearFraction(settle, cf_date) rather than (remaining/total + idx)/freq.
    if dc == "ACT/ACT_ICMA" or (not has_stub and dc == "30/360_BOND_BASIS" and not is_month_end(maturity)):
        ql_clean = Decimal(
            str(ql_bond.cleanPrice(float(y), ql_dc, ql.Compounded, ql_freq_map[freq], ql_settle))
        ) * (face / Decimal("100"))
        ql_dirty = Decimal(
            str(ql_bond.dirtyPrice(float(y), ql_dc, ql.Compounded, ql_freq_map[freq], ql_settle))
        ) * (face / Decimal("100"))
        assert abs(res.clean_price - ql_clean) < Decimal("1e-8")
        assert abs(res.dirty_price - ql_dirty) < Decimal("1e-8")


def test_zero_coupon_act_act_icma_mid_year_settlement() -> None:
    # 2026-04-10 to 2028-01-01 with notional annual period (2026-01-01 to 2027-01-01):
    # remaining days in 2026 = 266, ref days = 365 -> t_years = 1 + 266/365
    zcb = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        frequency=0,
        settlement_date=date(2026, 4, 10),
        maturity_date=date(2028, 1, 1),
        yield_rate=Decimal("0.10"),
        day_count="ACT/ACT_ICMA",
        compounding="PERIODIC",
        compounding_frequency=1,
    )
    res = price_bond_from_yield(zcb)
    expected_t = Decimal("1") + Decimal("266") / Decimal("365")
    assert abs(res.cash_flows[0].day_count_fraction - expected_t) < Decimal("1e-12")
    expected_price = Decimal("1000") * (Decimal("1.10") ** (-expected_t))
    assert abs(res.clean_price - expected_price) < Decimal("1e-12")


def test_act_act_icma_validation_errors() -> None:
    with pytest.raises(ValidationError, match="positive coupon frequency"):
        year_fraction(date(2026, 1, 1), date(2026, 7, 1), "ACT/ACT_ICMA", frequency=0)
    with pytest.raises(ValidationError, match="reference period"):
        year_fraction(
            date(2026, 1, 1),
            date(2026, 7, 1),
            "ACT/ACT_ICMA",
            frequency=2,
            ref_start=date(2026, 7, 1),
            ref_end=date(2026, 1, 1),
        )


def test_settlement_between_accrual_end_and_rolled_payment_date() -> None:
    # 2027-01-02 is Saturday -> FOLLOWING rolls payment_date to Monday 2027-01-04.
    # Settling on Sunday 2027-01-03 means the 2027-01-02 period is fully accrued (w=0).
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.08"),
        frequency=1,
        issue_date=date(2026, 1, 2),
        settlement_date=date(2027, 1, 3),
        maturity_date=date(2028, 1, 2),
        yield_rate=Decimal("0.08"),
        day_count="ACT/365F",
        business_day_convention="FOLLOWING",
    )
    res = price_bond_from_yield(bond)
    assert res.accrued_interest == Decimal("80")
    assert res.dirty_price == res.clean_price + res.accrued_interest


def test_short_first_stub_settled_on_issue_date_matches_quantlib() -> None:
    issue = date(2026, 3, 15)
    settlement = date(2026, 3, 15)
    maturity = date(2028, 7, 15)
    freq = 2
    face = Decimal("1000")
    coupon = Decimal("0.06")
    y = Decimal("0.07")

    bond = BondInput(
        face_value=face,
        coupon_rate=coupon,
        frequency=freq,
        issue_date=issue,
        settlement_date=settlement,
        maturity_date=maturity,
        yield_rate=y,
        day_count="ACT/ACT_ICMA",
        compounding="PERIODIC",
        compounding_frequency=freq,
    )
    res = price_bond_from_yield(bond)
    assert res.accrued_interest == Decimal("0")

    ql_settle = ql.Date(15, 3, 2026)
    ql_mat = ql.Date(15, 7, 2028)
    ql.Settings.instance().evaluationDate = ql_settle
    sched = ql.Schedule(
        ql_settle,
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
    ql_clean = Decimal(str(ql_bond.cleanPrice(float(y), ql_dc, ql.Compounded, ql.Semiannual, ql_settle))) * (
        face / Decimal("100")
    )
    assert abs(res.clean_price - ql_clean) < Decimal("1e-8")


def test_monthly_bond_with_holidays_and_modified_following() -> None:
    bond = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        frequency=12,
        issue_date=date(2026, 1, 31),
        settlement_date=date(2026, 2, 15),
        maturity_date=date(2026, 6, 30),
        yield_rate=Decimal("0.06"),
        day_count="ACT/ACT_ICMA",
        business_day_convention="MODIFIED_FOLLOWING",
        holidays=(date(2026, 5, 29),),
    )
    res = price_bond_from_yield(bond)
    assert len(res.cash_flows) == 5
    # 2026-05-31 is Sunday -> FOLLOWING is 2026-06-01 (next month), so MODIFIED_FOLLOWING rolls back
    # to 2026-05-29 (holiday) -> rolls back further to Thursday 2026-05-28.
    assert res.cash_flows[3].date == date(2026, 5, 28)
    assert res.dirty_price == res.clean_price + res.accrued_interest

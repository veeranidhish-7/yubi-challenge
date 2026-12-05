"""Stage 7 tests: 1000-bond QuantLib cross-check and edge-case sweep."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import random

import QuantLib as ql

from bond_engine.models import BondInput
from bond_engine.pricing import price_bond
from bond_engine.schedule import is_month_end


def test_1000_random_bonds_crosscheck_against_quantlib() -> None:
    """Cross-check 1000 random bonds (varying face, coupon, freq, stubs, EOM, mid-period) vs QuantLib."""
    rng = random.Random(42)
    ql_freq_map = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly, 12: ql.Monthly}

    max_clean_diff = Decimal("0")
    max_dirty_diff = Decimal("0")
    max_accrued_diff = Decimal("0")
    max_ytm_diff = Decimal("0")

    for i in range(1000):
        face = Decimal(rng.choice(["100", "500", "1000", "2500", "10000"]))
        coupon = Decimal(f"{rng.randint(0, 1500) / 10000:.4f}")
        freq = rng.choice([1, 2, 4, 12])
        y = Decimal(f"{rng.randint(50, 1800) / 10000:.4f}")

        # Mix regular, short-stub, and EOM schedules
        if i % 4 == 0:
            issue = date(2024, 2, 29)
            maturity = date(2024 + rng.randint(2, 8), 2, 28)
            if maturity.year % 4 == 0:
                maturity = date(maturity.year, 2, 29)
        elif i % 4 == 1:
            issue = date(2025, 1, 1) + timedelta(days=rng.randint(1, 25))
            maturity = date(2026 + rng.randint(1, 7), rng.randint(1, 12), 15)
        else:
            m0 = rng.randint(1, 12)
            d0 = rng.randint(1, 28)
            issue = date(2025, m0, d0)
            maturity = date(2026 + rng.randint(1, 7), m0, d0)

        span_days = (maturity - issue).days
        settlement = issue + timedelta(days=rng.randint(0, max(1, span_days - 2)))
        if settlement >= maturity:
            settlement = maturity - timedelta(days=1)

        dc = "ACT/ACT_ICMA"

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
        res = price_bond(bond)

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
        ql_dc = ql.ActualActual(ql.ActualActual.ISMA, sched)
        ql_bond = ql.FixedRateBond(0, float(face), sched, [float(coupon)], ql_dc)
        scale = face / Decimal("100")

        ql_accrued = Decimal(str(ql_bond.accruedAmount(ql_settle))) * scale
        ql_clean = Decimal(
            str(ql_bond.cleanPrice(float(y), ql_dc, ql.Compounded, ql_freq_map[freq], ql_settle))
        ) * scale
        ql_dirty = Decimal(
            str(ql_bond.dirtyPrice(float(y), ql_dc, ql.Compounded, ql_freq_map[freq], ql_settle))
        ) * scale

        max_accrued_diff = max(max_accrued_diff, abs(res.accrued_interest - ql_accrued))
        max_clean_diff = max(max_clean_diff, abs(res.clean_price - ql_clean))
        max_dirty_diff = max(max_dirty_diff, abs(res.dirty_price - ql_dirty))

        # Also cross-check YTM solve on every 10th bond (100 bonds)
        if i % 10 == 0 and res.clean_price > Decimal("0"):
            bond_p = BondInput(
                face_value=face,
                coupon_rate=coupon,
                frequency=freq,
                issue_date=issue,
                settlement_date=settlement,
                maturity_date=maturity,
                clean_price=res.clean_price,
                day_count=dc,
                business_day_convention="UNADJUSTED",
                compounding="PERIODIC",
                compounding_frequency=freq,
            )
            solved = price_bond(bond_p)
            assert solved.solved_yield is not None
            ql_ytm = Decimal(
                str(
                    ql_bond.bondYield(
                        ql.BondPrice(float(res.clean_price / scale), ql.BondPrice.Clean),
                        ql_dc,
                        ql.Compounded,
                        ql_freq_map[freq],
                        ql_settle,
                        1e-12,
                    )
                )
            )
            max_ytm_diff = max(max_ytm_diff, abs(solved.solved_yield - ql_ytm))

    assert max_accrued_diff < Decimal("1e-7"), f"max_accrued_diff={max_accrued_diff}"
    assert max_clean_diff < Decimal("1e-7"), f"max_clean_diff={max_clean_diff}"
    assert max_dirty_diff < Decimal("1e-7"), f"max_dirty_diff={max_dirty_diff}"
    assert max_ytm_diff < Decimal("1e-7"), f"max_ytm_diff={max_ytm_diff}"


def test_edge_cases_one_day_to_maturity_leap_day_and_zero_yield() -> None:
    # 1 day before maturity
    one_day = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0.06"),
        frequency=2,
        issue_date=date(2026, 1, 1),
        settlement_date=date(2026, 6, 30),
        maturity_date=date(2026, 7, 1),
        yield_rate=Decimal("0.05"),
        day_count="ACT/365F",
    )
    res_1d = price_bond(one_day)
    assert res_1d.dirty_price == res_1d.clean_price + res_1d.accrued_interest
    assert len(res_1d.cash_flows) == 1

    # Leap-day 2028-02-29 maturity
    leap = BondInput(
        face_value=Decimal("1000"),
        coupon_rate=Decimal("0"),
        frequency=0,
        settlement_date=date(2028, 2, 29),
        maturity_date=date(2029, 2, 28),
        clean_price=Decimal("1000"),
        compounding="PERIODIC",
        compounding_frequency=1,
    )
    res_leap = price_bond(leap)
    assert res_leap.solved_yield is not None
    assert abs(res_leap.solved_yield) < Decimal("1e-12")


def test_random_bonds_30_360_and_act_conventions_against_quantlib() -> None:
    """Cross-check 30/360_BOND_BASIS (prices + accrued) and ACT/365F, ACT/360 (accrued) vs QuantLib."""
    rng = random.Random(101)
    ql_freq_map = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly, 12: ql.Monthly}

    max_accrued_diff = Decimal("0")
    max_clean_diff = Decimal("0")
    max_dirty_diff = Decimal("0")

    for i in range(300):
        face = Decimal(rng.choice(["100", "500", "1000", "5000"]))
        coupon = Decimal(f"{rng.randint(100, 1200) / 10000:.4f}")
        freq = rng.choice([1, 2, 4, 12])
        y = Decimal(f"{rng.randint(100, 1500) / 10000:.4f}")
        dc = ("30/360_BOND_BASIS", "ACT/365F", "ACT/360")[i % 3]

        m0 = rng.randint(1, 12)
        d0 = rng.randint(1, 28)
        issue = date(2025, m0, d0)
        maturity = date(2027 + rng.randint(0, 5), m0, d0)
        span_days = (maturity - issue).days
        settlement = issue + timedelta(days=rng.randint(0, span_days - 2))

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
        res = price_bond(bond)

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
            False,
        )
        if dc == "30/360_BOND_BASIS":
            ql_dc = ql.Thirty360(ql.Thirty360.BondBasis)
        elif dc == "ACT/365F":
            ql_dc = ql.Actual365Fixed()
        else:
            ql_dc = ql.Actual360()

        ql_bond = ql.FixedRateBond(0, float(face), sched, [float(coupon)], ql_dc)
        scale = face / Decimal("100")

        ql_accrued = Decimal(str(ql_bond.accruedAmount(ql_settle))) * scale
        max_accrued_diff = max(max_accrued_diff, abs(res.accrued_interest - ql_accrued))

        if dc == "30/360_BOND_BASIS" and settlement.day != 31:
            ql_clean = Decimal(
                str(ql_bond.cleanPrice(float(y), ql_dc, ql.Compounded, ql_freq_map[freq], ql_settle))
            ) * scale
            ql_dirty = Decimal(
                str(ql_bond.dirtyPrice(float(y), ql_dc, ql.Compounded, ql_freq_map[freq], ql_settle))
            ) * scale
            max_clean_diff = max(max_clean_diff, abs(res.clean_price - ql_clean))
            max_dirty_diff = max(max_dirty_diff, abs(res.dirty_price - ql_dirty))

    assert max_accrued_diff < Decimal("1e-7"), f"max_accrued_diff={max_accrued_diff}"
    assert max_clean_diff < Decimal("1e-7"), f"max_clean_diff={max_clean_diff}"
    assert max_dirty_diff < Decimal("1e-7"), f"max_dirty_diff={max_dirty_diff}"

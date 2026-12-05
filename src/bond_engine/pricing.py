"""Fixed-coupon and zero-coupon bond pricing from yield (Stage 1: coupon-date settlement)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, localcontext

from bond_engine.models import BondInput, CashFlowRow, PricingResult, ValidationError


def _add_months(d: date, months: int) -> date:
    """Add exact calendar months to a date, clamping day to month end if needed."""
    total_months = (d.year * 12 + (d.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    is_leap = (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)
    days_in_month = (31, 29 if is_leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]
    day = min(d.day, days_in_month)
    return date(year, month, day)


def _whole_period_count(settlement: date, maturity: date, period_frequency: int) -> int:
    """Return number of whole periods between settlement and maturity.

    Stage 1 supports settlement on coupon dates (whole periods) only.
    """
    step_months = 12 // period_frequency
    total_months = (maturity.year - settlement.year) * 12 + (maturity.month - settlement.month)
    if total_months <= 0 or total_months % step_months != 0 or maturity.day != settlement.day:
        raise ValidationError(
            "Stage 1 supports only settlement on coupon dates (whole periods between "
            f"settlement_date and maturity_date; got {settlement} to {maturity} "
            f"with period frequency={period_frequency})."
        )
    return total_months // step_months


def _discount_factor(
    yield_rate: Decimal,
    t_years: Decimal,
    compounding: str,
    compounding_frequency: int | None,
) -> Decimal:
    """Compute discount factor with full Decimal precision."""
    if compounding == "PERIODIC":
        assert compounding_frequency is not None
        m = Decimal(compounding_frequency)
        return (Decimal("1") + yield_rate / m) ** (-m * t_years)
    return (-yield_rate * t_years).exp()


def price_bond_from_yield(bond: BondInput) -> PricingResult:
    """Price a fixed-coupon or zero-coupon bullet bond from yield (Stage 1)."""
    with localcontext() as ctx:
        ctx.prec = 28

        rows: list[CashFlowRow] = []
        dirty_price_raw = Decimal("0")

        if bond.frequency == 0:
            # Zero-coupon bond: single cash flow at maturity.
            period_freq = bond.compounding_frequency if bond.compounding_frequency is not None else 1
            n_periods = _whole_period_count(bond.settlement_date, bond.maturity_date, period_freq)
            t_years = Decimal(n_periods) / Decimal(period_freq)
            df = _discount_factor(bond.yield_rate, t_years, bond.compounding, bond.compounding_frequency)
            pv = bond.face_value * df
            dirty_price_raw = pv
            rows.append(
                CashFlowRow(
                    date=bond.maturity_date,
                    amount=bond.face_value,
                    discount_factor=df,
                    present_value=pv,
                )
            )
        else:
            n_periods = _whole_period_count(bond.settlement_date, bond.maturity_date, bond.frequency)
            step_months = 12 // bond.frequency
            freq_dec = Decimal(bond.frequency)
            coupon_amount = (bond.face_value * bond.coupon_rate) / freq_dec

            for k in range(1, n_periods + 1):
                cf_date = _add_months(bond.settlement_date, k * step_months)
                amount = coupon_amount + (bond.face_value if k == n_periods else Decimal("0"))
                t_years = Decimal(k) / freq_dec
                df = _discount_factor(bond.yield_rate, t_years, bond.compounding, bond.compounding_frequency)
                pv = amount * df
                dirty_price_raw += pv
                rows.append(
                    CashFlowRow(
                        date=cf_date,
                        amount=amount,
                        discount_factor=df,
                        present_value=pv,
                    )
                )

    # Settlement on a coupon date: clean_price == dirty_price (no intermediate rounding).
    return PricingResult(
        clean_price=dirty_price_raw,
        dirty_price=dirty_price_raw,
        compounding=bond.compounding,
        compounding_frequency=bond.compounding_frequency,
        cash_flows=tuple(rows),
    )

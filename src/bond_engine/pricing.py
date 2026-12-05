"""Fixed-coupon bond pricing from yield (Stage 1: whole periods)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext

from bond_engine.models import BondInput, CashFlowRow, PricingResult, ValidationError

MONEY_QUANT = Decimal("0.01")


def _add_months(d: date, months: int) -> date:
    """Add exact calendar months to a date, clamping day to month end if needed."""
    total_months = (d.year * 12 + (d.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    # Days per month (leap-year aware)
    is_leap = (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)
    days_in_month = (31, 29 if is_leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]
    day = min(d.day, days_in_month)
    return date(year, month, day)


def _whole_period_count(settlement: date, maturity: date, frequency: int) -> int:
    """Return number of whole coupon periods between settlement and maturity.

    Stage 1 supports whole periods only; stubs/irregular periods are deferred to Stage 2.
    """
    step_months = 12 // frequency
    total_months = (maturity.year - settlement.year) * 12 + (maturity.month - settlement.month)
    if total_months <= 0 or total_months % step_months != 0 or maturity.day != settlement.day:
        raise ValidationError(
            "Stage 1 only supports whole coupon periods between settlement_date and maturity_date "
            f"(got {settlement} to {maturity} with frequency={frequency})."
        )
    return total_months // step_months


def price_bond_from_yield(bond: BondInput) -> PricingResult:
    """Price a fixed-coupon (or zero-coupon) bond from yield over whole periods."""
    n_periods = _whole_period_count(bond.settlement_date, bond.maturity_date, bond.frequency)
    step_months = 12 // bond.frequency

    with localcontext() as ctx:
        ctx.prec = 28

        freq_dec = Decimal(bond.frequency)
        coupon_amount = (bond.face_value * bond.coupon_rate) / freq_dec
        period_dcf = Decimal("1") / freq_dec

        rows: list[CashFlowRow] = []
        dirty_price_raw = Decimal("0")

        for k in range(1, n_periods + 1):
            cf_date = _add_months(bond.settlement_date, k * step_months)
            amount = coupon_amount + (bond.face_value if k == n_periods else Decimal("0"))

            if bond.compounding == "periodic":
                period_yield = bond.yield_rate / freq_dec
                df = (Decimal("1") + period_yield) ** Decimal(-k)
            elif bond.compounding == "annual":
                t_years = Decimal(k) / freq_dec
                df = (Decimal("1") + bond.yield_rate) ** (-t_years)
            else:  # continuous
                t_years = Decimal(k) / freq_dec
                df = (-bond.yield_rate * t_years).exp()

            pv = amount * df
            dirty_price_raw += pv
            rows.append(
                CashFlowRow(
                    date=cf_date,
                    amount=amount,
                    day_count_fraction=period_dcf,
                    discount_factor=df,
                    present_value=pv,
                )
            )

        # Whole-period settlement on a coupon date has zero accrued interest.
        accrued = Decimal("0.00")
        dirty_price = dirty_price_raw.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        clean_price = (dirty_price_raw - accrued).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    return PricingResult(
        clean_price=clean_price,
        dirty_price=dirty_price,
        accrued_interest=accrued,
        compounding=bond.compounding,
        cash_flows=tuple(rows),
    )

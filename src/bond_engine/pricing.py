"""Fixed-coupon and zero-coupon bond pricing from yield (Stage 2: schedule integration)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, localcontext

from bond_engine.models import BondInput, CashFlowRow, PricingResult, ValidationError
from bond_engine.schedule import generate_schedule, is_month_end


def _whole_period_count_zero_coupon(settlement: date, maturity: date, period_frequency: int) -> int:
    """Return number of whole compounding periods between settlement and maturity for zero-coupon bonds."""
    step_months = 12 // period_frequency
    total_months = (maturity.year - settlement.year) * 12 + (maturity.month - settlement.month)
    same_anchor = maturity.day == settlement.day or (is_month_end(maturity) and is_month_end(settlement))
    if total_months <= 0 or total_months % step_months != 0 or not same_anchor:
        raise ValidationError(
            "Stage 2 supports only whole periods between settlement_date and maturity_date "
            f"for zero-coupon pricing (got {settlement} to {maturity} with period frequency={period_frequency})."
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
    """Price a fixed-coupon or zero-coupon bullet bond from yield using the generated schedule."""
    schedule = generate_schedule(
        maturity_date=bond.maturity_date,
        frequency=bond.frequency,
        issue_date=bond.issue_date,
        settlement_date=bond.settlement_date,
        business_day_convention=bond.business_day_convention,
        holidays=bond.holidays,
    )
    future_periods = [
        p for p in schedule if p.accrual_end > bond.settlement_date and p.payment_date > bond.settlement_date
    ]
    if not future_periods:
        raise ValidationError("No future cash flows remain after settlement_date.")

    with localcontext() as ctx:
        ctx.prec = 28

        rows: list[CashFlowRow] = []
        dirty_price_raw = Decimal("0")

        if bond.frequency == 0:
            period_freq = bond.compounding_frequency if bond.compounding_frequency is not None else 1
            n_periods = _whole_period_count_zero_coupon(bond.settlement_date, bond.maturity_date, period_freq)
            t_years = Decimal(n_periods) / Decimal(period_freq)
            df = _discount_factor(bond.yield_rate, t_years, bond.compounding, bond.compounding_frequency)
            pv = bond.face_value * df
            dirty_price_raw = pv
            rows.append(
                CashFlowRow(
                    date=future_periods[0].payment_date,
                    amount=bond.face_value,
                    discount_factor=df,
                    present_value=pv,
                )
            )
        else:
            if future_periods[0].accrual_start != bond.settlement_date:
                raise ValidationError(
                    "Pricing with mid-period settlement requires Stage 3 day-count and accrued interest "
                    f"(settlement_date={bond.settlement_date}, period start={future_periods[0].accrual_start})."
                )
            if any(p.is_stub for p in future_periods):
                raise ValidationError(
                    "Pricing a stub coupon period requires Stage 3 day-count fractions."
                )

            freq_dec = Decimal(bond.frequency)
            coupon_amount = (bond.face_value * bond.coupon_rate) / freq_dec
            n_periods = len(future_periods)

            for k, period in enumerate(future_periods, start=1):
                amount = coupon_amount + (bond.face_value if k == n_periods else Decimal("0"))
                t_years = Decimal(k) / freq_dec
                df = _discount_factor(bond.yield_rate, t_years, bond.compounding, bond.compounding_frequency)
                pv = amount * df
                dirty_price_raw += pv
                rows.append(
                    CashFlowRow(
                        date=period.payment_date,
                        amount=amount,
                        discount_factor=df,
                        present_value=pv,
                    )
                )

    return PricingResult(
        clean_price=dirty_price_raw,
        dirty_price=dirty_price_raw,
        compounding=bond.compounding,
        compounding_frequency=bond.compounding_frequency,
        cash_flows=tuple(rows),
    )

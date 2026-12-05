"""Fixed-coupon and zero-coupon bond pricing from yield (Stage 3: day counts & accrued interest)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, localcontext

from bond_engine.day_count import year_fraction
from bond_engine.models import BondInput, CashFlowRow, PricingResult, ValidationError
from bond_engine.schedule import SchedulePeriod, generate_schedule, is_month_end, subtract_months


def _reference_period(period: SchedulePeriod, frequency: int, maturity_date: date) -> tuple[date, date]:
    """Return the ICMA reference period (ref_start, ref_end) for a schedule period."""
    if not period.is_stub:
        return period.accrual_start, period.accrual_end
    eom = is_month_end(maturity_date)
    ref_start = subtract_months(period.accrual_end, 12 // frequency, eom=eom)
    return ref_start, period.accrual_end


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
    """Price a fixed-coupon or zero-coupon bullet bond from yield with day counts and accrued interest."""
    schedule = generate_schedule(
        maturity_date=bond.maturity_date,
        frequency=bond.frequency,
        issue_date=bond.issue_date,
        settlement_date=bond.settlement_date,
        business_day_convention=bond.business_day_convention,
        holidays=bond.holidays,
    )
    future_periods = [p for p in schedule if p.payment_date > bond.settlement_date]
    if not future_periods:
        raise ValidationError("No future cash flows remain after settlement_date.")

    with localcontext() as ctx:
        ctx.prec = 28

        rows: list[CashFlowRow] = []
        dirty_price_raw = Decimal("0")

        if bond.frequency == 0:
            accrued = Decimal("0")
            if bond.day_count == "ACT/ACT_ICMA":
                notional_freq = bond.compounding_frequency if bond.compounding_frequency is not None else 1
                notional_sched = generate_schedule(
                    maturity_date=bond.maturity_date,
                    frequency=notional_freq,
                    issue_date=bond.settlement_date,
                    settlement_date=bond.settlement_date,
                )
                first_p = notional_sched[0]
                ref_s, ref_e = _reference_period(first_p, notional_freq, bond.maturity_date)
                rem = year_fraction(
                    bond.settlement_date, first_p.accrual_end, "ACT/ACT_ICMA", notional_freq, ref_s, ref_e
                )
                tot = year_fraction(
                    first_p.accrual_start, first_p.accrual_end, "ACT/ACT_ICMA", notional_freq, ref_s, ref_e
                )
                t_years = (rem / tot + Decimal(len(notional_sched) - 1)) / Decimal(notional_freq)
            else:
                t_years = year_fraction(bond.settlement_date, bond.maturity_date, bond.day_count)

            df = _discount_factor(bond.yield_rate, t_years, bond.compounding, bond.compounding_frequency)
            pv = bond.face_value * df
            dirty_price_raw = pv
            rows.append(
                CashFlowRow(
                    date=future_periods[0].payment_date,
                    amount=bond.face_value,
                    day_count_fraction=t_years,
                    discount_factor=df,
                    present_value=pv,
                )
            )
        else:
            current = future_periods[0]
            ref_s0, ref_e0 = _reference_period(current, bond.frequency, bond.maturity_date)

            if bond.settlement_date <= current.accrual_start:
                accrued = Decimal("0")
                w = Decimal("1")
            elif bond.settlement_date >= current.accrual_end:
                # Settlement between accrual_end and a rolled payment_date: full coupon accrued, 0 remaining.
                full_dcf = year_fraction(
                    current.accrual_start,
                    current.accrual_end,
                    bond.day_count,
                    bond.frequency,
                    ref_s0,
                    ref_e0,
                )
                accrued = bond.face_value * bond.coupon_rate * full_dcf
                w = Decimal("0")
            else:
                accrued_dcf = year_fraction(
                    current.accrual_start,
                    bond.settlement_date,
                    bond.day_count,
                    bond.frequency,
                    ref_s0,
                    ref_e0,
                )
                accrued = bond.face_value * bond.coupon_rate * accrued_dcf

                total_dcf = year_fraction(
                    current.accrual_start,
                    current.accrual_end,
                    bond.day_count,
                    bond.frequency,
                    ref_s0,
                    ref_e0,
                )
                remaining_dcf = year_fraction(
                    bond.settlement_date,
                    current.accrual_end,
                    bond.day_count,
                    bond.frequency,
                    ref_s0,
                    ref_e0,
                )
                w = remaining_dcf / total_dcf

            freq_dec = Decimal(bond.frequency)
            n_periods = len(future_periods)

            for idx, period in enumerate(future_periods):
                ref_s, ref_e = _reference_period(period, bond.frequency, bond.maturity_date)
                period_dcf = year_fraction(
                    period.accrual_start,
                    period.accrual_end,
                    bond.day_count,
                    bond.frequency,
                    ref_s,
                    ref_e,
                )
                coupon_amount = bond.face_value * bond.coupon_rate * period_dcf
                amount = coupon_amount + (bond.face_value if idx == n_periods - 1 else Decimal("0"))
                t_years = (w + Decimal(idx)) / freq_dec
                df = _discount_factor(bond.yield_rate, t_years, bond.compounding, bond.compounding_frequency)
                pv = amount * df
                dirty_price_raw += pv
                rows.append(
                    CashFlowRow(
                        date=period.payment_date,
                        amount=amount,
                        day_count_fraction=period_dcf,
                        discount_factor=df,
                        present_value=pv,
                    )
                )

        clean_price_raw = dirty_price_raw - accrued

    return PricingResult(
        clean_price=clean_price_raw,
        dirty_price=dirty_price_raw,
        accrued_interest=accrued,
        compounding=bond.compounding,
        compounding_frequency=bond.compounding_frequency,
        cash_flows=tuple(rows),
    )

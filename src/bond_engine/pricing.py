"""Fixed-coupon, zero-coupon, and amortising bond pricing with yield or zero curve (Stage 5)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, localcontext

from bond_engine.curve import ZeroCurve
from bond_engine.day_count import year_fraction
from bond_engine.models import BondInput, CashFlowRow, PricingResult, ValidationError
from bond_engine.schedule import SchedulePeriod, generate_schedule, is_month_end, subtract_months
from bond_engine.solver import solve_ytm

ONE_BP = Decimal("0.0001")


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


def _build_cash_flow_plan(
    bond: BondInput,
) -> tuple[Decimal, list[tuple[date, Decimal, Decimal, Decimal]]]:
    """Build (accrued_interest, [(payment_date, amount, period_dcf, t_years), ...])."""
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

    plan: list[tuple[date, Decimal, Decimal, Decimal]] = []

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
            tot = year_fraction(ref_s, ref_e, "ACT/ACT_ICMA", notional_freq, ref_s, ref_e)
            t_years = (rem / tot + Decimal(len(notional_sched) - 1)) / Decimal(notional_freq)
        else:
            t_years = year_fraction(bond.settlement_date, bond.maturity_date, bond.day_count)
        plan.append((future_periods[0].payment_date, bond.face_value, t_years, t_years))
        return accrued, plan

    # Validate amortisation dates against schedule coupon dates (accrual_end).
    amort_map: dict[date, Decimal] = {}
    if bond.amortisation is not None:
        if bond.issue_date is None:
            for event in bond.amortisation:
                if event.date <= bond.settlement_date:
                    raise ValidationError(
                        "'issue_date' is required for amortising bonds with amortisation dates "
                        "on or before settlement_date."
                    )
        coupon_dates = {p.accrual_end for p in schedule}
        for event in bond.amortisation:
            if event.date not in coupon_dates:
                raise ValidationError(
                    f"Amortisation date {event.date} is not a coupon date in the bond schedule."
                )
            amort_map[event.date] = event.principal

    # Compute outstanding principal at start of future_periods[0] after any past amortisations.
    outstanding = bond.face_value
    for p in schedule:
        if p.payment_date <= bond.settlement_date:
            outstanding -= amort_map.get(p.accrual_end, Decimal("0"))

    if outstanding <= Decimal("0"):
        raise ValidationError("Remaining principal after settlement_date must be > 0.")

    current = future_periods[0]
    ref_s0, ref_e0 = _reference_period(current, bond.frequency, bond.maturity_date)

    if bond.settlement_date <= current.accrual_start and not current.is_stub:
        accrued = Decimal("0")
        w = Decimal("1")
    elif bond.settlement_date >= current.accrual_end:
        full_dcf = year_fraction(
            current.accrual_start,
            current.accrual_end,
            bond.day_count,
            bond.frequency,
            ref_s0,
            ref_e0,
        )
        accrued = outstanding * bond.coupon_rate * full_dcf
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
        accrued = outstanding * bond.coupon_rate * accrued_dcf

        total_dcf = year_fraction(
            ref_s0,
            ref_e0,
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
        coupon_amount = outstanding * bond.coupon_rate * period_dcf
        if bond.amortisation is not None:
            principal_amount = amort_map.get(period.accrual_end, Decimal("0"))
        else:
            principal_amount = bond.face_value if idx == n_periods - 1 else Decimal("0")

        amount = coupon_amount + principal_amount
        outstanding -= principal_amount
        t_years = (w + Decimal(idx)) / freq_dec
        plan.append((period.payment_date, amount, period_dcf, t_years))

    return accrued, plan


def _dirty_price_for_yield(
    plan: list[tuple[date, Decimal, Decimal, Decimal]],
    yield_rate: Decimal,
    compounding: str,
    compounding_frequency: int | None,
) -> Decimal:
    """Compute dirty price for a prebuilt cash-flow plan at yield_rate."""
    total = Decimal("0")
    for _, amount, _, t_years in plan:
        df = _discount_factor(yield_rate, t_years, compounding, compounding_frequency)
        total += amount * df
    return total


def _dirty_price_and_deriv(
    plan: list[tuple[date, Decimal, Decimal, Decimal]],
    yield_rate: Decimal,
    compounding: str,
    compounding_frequency: int | None,
) -> tuple[Decimal, Decimal]:
    """Compute (dirty_price, dP/dy) for Newton-Raphson YTM solving."""
    dirty = Decimal("0")
    weighted_t = Decimal("0")
    for _, amount, _, t_years in plan:
        df = _discount_factor(yield_rate, t_years, compounding, compounding_frequency)
        pv = amount * df
        dirty += pv
        weighted_t += t_years * pv

    if compounding == "PERIODIC":
        assert compounding_frequency is not None
        m = Decimal(compounding_frequency)
        dp_dy = -weighted_t / (Decimal("1") + yield_rate / m)
    else:
        dp_dy = -weighted_t
    return dirty, dp_dy


def _evaluate_at_yield(
    bond: BondInput,
    accrued: Decimal,
    plan: list[tuple[date, Decimal, Decimal, Decimal]],
    y: Decimal,
    solved_yield: Decimal | None,
) -> PricingResult:
    """Compute full PricingResult (prices, cash flows, duration, convexity, DV01) at yield y."""
    rows: list[CashFlowRow] = []
    dirty_price_raw = Decimal("0")
    weighted_t = Decimal("0")
    weighted_conv = Decimal("0")

    m = Decimal(bond.compounding_frequency) if bond.compounding == "PERIODIC" and bond.compounding_frequency else None

    for pay_date, amount, period_dcf, t_years in plan:
        df = _discount_factor(y, t_years, bond.compounding, bond.compounding_frequency)
        pv = amount * df
        dirty_price_raw += pv
        weighted_t += t_years * pv
        if m is not None:
            weighted_conv += t_years * (t_years + Decimal("1") / m) * pv
        else:
            weighted_conv += (t_years * t_years) * pv
        rows.append(
            CashFlowRow(
                date=pay_date,
                amount=amount,
                day_count_fraction=period_dcf,
                discount_factor=df,
                present_value=pv,
            )
        )

    if dirty_price_raw <= Decimal("0") or not dirty_price_raw.is_finite():
        raise ValidationError("Discounted bond present value underflowed or is non-positive.")

    clean_price_raw = dirty_price_raw - accrued
    macaulay_dur = weighted_t / dirty_price_raw

    if m is not None:
        one_plus_r = Decimal("1") + y / m
        modified_dur = macaulay_dur / one_plus_r
        convexity = weighted_conv / (dirty_price_raw * one_plus_r * one_plus_r)
    else:
        modified_dur = macaulay_dur
        convexity = weighted_conv / dirty_price_raw

    y_down = y - ONE_BP
    y_up = y + ONE_BP
    if m is not None and y_down <= -m:
        p_cur = dirty_price_raw
        p_up = _dirty_price_for_yield(plan, y_up, bond.compounding, bond.compounding_frequency)
        dv01 = p_cur - p_up
    else:
        p_down = _dirty_price_for_yield(plan, y_down, bond.compounding, bond.compounding_frequency)
        p_up = _dirty_price_for_yield(plan, y_up, bond.compounding, bond.compounding_frequency)
        dv01 = (p_down - p_up) / Decimal("2")

    return PricingResult(
        clean_price=clean_price_raw,
        dirty_price=dirty_price_raw,
        accrued_interest=accrued,
        macaulay_duration=macaulay_dur,
        modified_duration=modified_dur,
        convexity=convexity,
        dv01=dv01,
        compounding=bond.compounding,
        compounding_frequency=bond.compounding_frequency,
        cash_flows=tuple(rows),
        solved_yield=solved_yield,
    )


def _evaluate_on_zero_curve(
    bond: BondInput,
    accrued: Decimal,
    plan: list[tuple[date, Decimal, Decimal, Decimal]],
    curve: ZeroCurve,
) -> PricingResult:
    """Compute PricingResult by discounting each cash flow on a ZeroCurve (ACT/365F from settlement)."""
    rows: list[CashFlowRow] = []
    dirty_price_raw = Decimal("0")
    weighted_t = Decimal("0")
    dirty_down = Decimal("0")
    dirty_up = Decimal("0")

    m = Decimal(curve.compounding_frequency) if curve.compounding == "PERIODIC" and curve.compounding_frequency else None
    min_rate = min(p.rate for p in curve.points)
    can_shift_down = not (m is not None and min_rate - ONE_BP <= -m)

    for pay_date, amount, period_dcf, _ in plan:
        t_act = year_fraction(bond.settlement_date, pay_date, "ACT/365F")
        df = curve.discount_factor_at_time(t_act)
        pv = amount * df
        dirty_price_raw += pv
        weighted_t += t_act * pv
        if can_shift_down:
            dirty_down += amount * curve.discount_factor_at_time(t_act, rate_shift=-ONE_BP)
        dirty_up += amount * curve.discount_factor_at_time(t_act, rate_shift=ONE_BP)
        rows.append(
            CashFlowRow(
                date=pay_date,
                amount=amount,
                day_count_fraction=period_dcf,
                discount_factor=df,
                present_value=pv,
            )
        )

    if dirty_price_raw <= Decimal("0") or not dirty_price_raw.is_finite():
        raise ValidationError("Discounted bond present value underflowed or is non-positive.")

    clean_price_raw = dirty_price_raw - accrued
    macaulay_dur = weighted_t / dirty_price_raw

    if not can_shift_down:
        dv01 = dirty_price_raw - dirty_up
        modified_dur = dv01 / (dirty_price_raw * ONE_BP)
        convexity = Decimal("0")
    else:
        dv01 = (dirty_down - dirty_up) / Decimal("2")
        modified_dur = (dirty_down - dirty_up) / (Decimal("2") * dirty_price_raw * ONE_BP)
        convexity = (dirty_down + dirty_up - Decimal("2") * dirty_price_raw) / (
            dirty_price_raw * ONE_BP * ONE_BP
        )

    return PricingResult(
        clean_price=clean_price_raw,
        dirty_price=dirty_price_raw,
        accrued_interest=accrued,
        macaulay_duration=macaulay_dur,
        modified_duration=modified_dur,
        convexity=convexity,
        dv01=dv01,
        compounding=bond.compounding,
        compounding_frequency=bond.compounding_frequency,
        cash_flows=tuple(rows),
        solved_yield=None,
    )


def price_bond_from_yield(bond: BondInput) -> PricingResult:
    """Price a bond given bond.yield_rate (raises ValidationError if yield_rate is None)."""
    if bond.yield_rate is None:
        raise ValidationError("'yield_rate' is required for price_bond_from_yield; use price_bond().")
    try:
        with localcontext() as ctx:
            ctx.prec = 28
            accrued, plan = _build_cash_flow_plan(bond)
            return _evaluate_at_yield(bond, accrued, plan, bond.yield_rate, solved_yield=None)
    except ValidationError:
        raise
    except (ArithmeticError, ValueError) as exc:
        raise ValidationError(f"Numeric overflow or invalid arithmetic during pricing: {exc}") from exc


def price_bond(bond: BondInput) -> PricingResult:
    """Price a bond from yield, clean_price (YTM solve), or zero_curve."""
    try:
        with localcontext() as ctx:
            ctx.prec = 28
            accrued, plan = _build_cash_flow_plan(bond)
            if bond.yield_rate is not None:
                return _evaluate_at_yield(bond, accrued, plan, bond.yield_rate, solved_yield=None)

            if bond.zero_curve is not None:
                curve = ZeroCurve(
                    points=bond.zero_curve,
                    compounding=bond.compounding,
                    compounding_frequency=bond.compounding_frequency,
                )
                return _evaluate_on_zero_curve(bond, accrued, plan, curve)

            assert bond.clean_price is not None
            target_dirty = bond.clean_price + accrued
            initial_guess = bond.coupon_rate if bond.coupon_rate > Decimal("0") else Decimal("0.05")
            solved_y = solve_ytm(
                price_and_deriv_fn=lambda y: _dirty_price_and_deriv(
                    plan, y, bond.compounding, bond.compounding_frequency
                ),
                target_dirty_price=target_dirty,
                compounding=bond.compounding,
                compounding_frequency=bond.compounding_frequency,
                initial_guess=initial_guess,
            )
            return _evaluate_at_yield(bond, accrued, plan, solved_y, solved_yield=solved_y)
    except ValidationError:
        raise
    except (ArithmeticError, ValueError) as exc:
        raise ValidationError(f"Numeric overflow or invalid arithmetic during pricing: {exc}") from exc

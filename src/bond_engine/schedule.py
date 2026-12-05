"""Cash-flow schedule generation, stubs, end-of-month rules, and business-day adjustments."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

from bond_engine.models import ValidationError


def _days_in_month(year: int, month: int) -> int:
    """Return the number of calendar days in (year, month)."""
    is_leap = (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)
    return (31, 29 if is_leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


def is_month_end(d: date) -> bool:
    """Return True if d is the last calendar day of its month."""
    return d.day == _days_in_month(d.year, d.month)


def subtract_months(d: date, months: int, eom: bool = False) -> date:
    """Subtract calendar months from d, snapping to month-end if eom is True."""
    total_months = (d.year * 12 + (d.month - 1)) - months
    year = total_months // 12
    month = (total_months % 12) + 1
    dim = _days_in_month(year, month)
    day = dim if eom else min(d.day, dim)
    return date(year, month, day)


def is_business_day(d: date, holidays: frozenset[date]) -> bool:
    """Return True if d is not a weekend (Sat/Sun) and not in holidays."""
    return d.weekday() < 5 and d not in holidays


def adjust_date(d: date, convention: str, holidays: frozenset[date] | Iterable[date]) -> date:
    """Adjust a date according to the specified business-day convention."""
    holiday_set = holidays if isinstance(holidays, frozenset) else frozenset(holidays)

    if convention == "UNADJUSTED":
        return d

    if convention == "FOLLOWING":
        curr = d
        while not is_business_day(curr, holiday_set):
            curr += timedelta(days=1)
        return curr

    if convention == "PRECEDING":
        curr = d
        while not is_business_day(curr, holiday_set):
            curr -= timedelta(days=1)
        return curr

    if convention == "MODIFIED_FOLLOWING":
        curr = d
        while not is_business_day(curr, holiday_set):
            curr += timedelta(days=1)
        if curr.month != d.month:
            curr = d
            while not is_business_day(curr, holiday_set):
                curr -= timedelta(days=1)
        return curr

    raise ValidationError(f"Unknown business_day_convention: {convention!r}.")


@dataclass(frozen=True)
class SchedulePeriod:
    """Single accrual and payment period in a bond schedule."""

    accrual_start: date
    accrual_end: date
    payment_date: date
    is_stub: bool


def generate_schedule(
    maturity_date: date,
    frequency: int,
    issue_date: date | None = None,
    settlement_date: date | None = None,
    business_day_convention: str = "UNADJUSTED",
    holidays: Iterable[date] = (),
) -> tuple[SchedulePeriod, ...]:
    """Generate unadjusted accrual periods backward from maturity with adjusted payment dates.

    - Default stub rule: short first stub when issue_date does not fall on the backward grid.
    - If maturity_date is month-end, all unadjusted coupon dates snap to month-end.
    - Business-day adjustment moves payment_date only, not accrual_start/accrual_end.
    """
    start_anchor = issue_date if issue_date is not None else settlement_date
    if start_anchor is None:
        raise ValidationError("Either 'issue_date' or 'settlement_date' is required to generate a schedule.")
    if start_anchor >= maturity_date:
        raise ValidationError(
            f"Schedule start ({start_anchor}) must be strictly before maturity_date ({maturity_date})."
        )

    holiday_set = frozenset(holidays)

    if frequency == 0:
        pay_date = adjust_date(maturity_date, business_day_convention, holiday_set)
        return (
            SchedulePeriod(
                accrual_start=start_anchor,
                accrual_end=maturity_date,
                payment_date=pay_date,
                is_stub=False,
            ),
        )

    step_months = 12 // frequency
    eom = is_month_end(maturity_date)

    # Build unadjusted grid backward from maturity_date.
    grid_dates: list[date] = [maturity_date]
    k = 1
    while True:
        prev_date = subtract_months(maturity_date, k * step_months, eom=eom)
        if prev_date <= start_anchor:
            break
        grid_dates.append(prev_date)
        k += 1

    # Reverse into chronological order: [first_regular_or_maturity, ..., maturity_date]
    grid_dates.reverse()

    periods: list[SchedulePeriod] = []
    # First period: from expected_prev (when issue_date is omitted) or issue_date to grid_dates[0].
    expected_prev = subtract_months(maturity_date, k * step_months, eom=eom)
    if issue_date is None:
        first_start = expected_prev
        first_is_stub = False
    else:
        first_start = issue_date
        first_is_stub = issue_date != expected_prev

    periods.append(
        SchedulePeriod(
            accrual_start=first_start,
            accrual_end=grid_dates[0],
            payment_date=adjust_date(grid_dates[0], business_day_convention, holiday_set),
            is_stub=first_is_stub,
        )
    )

    for idx in range(len(grid_dates) - 1):
        a_start = grid_dates[idx]
        a_end = grid_dates[idx + 1]
        periods.append(
            SchedulePeriod(
                accrual_start=a_start,
                accrual_end=a_end,
                payment_date=adjust_date(a_end, business_day_convention, holiday_set),
                is_stub=False,
            )
        )

    return tuple(periods)

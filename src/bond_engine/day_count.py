"""Day-count convention calculations (30/360_BOND_BASIS, ACT/365F, ACT/360, ACT/ACT_ICMA)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from bond_engine.models import ValidationError


def year_fraction(
    start_date: date,
    end_date: date,
    convention: str,
    frequency: int = 1,
    ref_start: date | None = None,
    ref_end: date | None = None,
) -> Decimal:
    """Compute the year fraction between start_date and end_date under the given day-count convention.

    All divisions use full Decimal precision in the caller's active localcontext.
    """
    if end_date < start_date:
        raise ValidationError(
            f"end_date ({end_date}) cannot be before start_date ({start_date})."
        )
    if end_date == start_date:
        return Decimal("0")

    if convention == "30/360_BOND_BASIS":
        d1 = min(start_date.day, 30)
        d2 = 30 if (end_date.day == 31 and d1 == 30) else end_date.day
        days_360 = (
            (end_date.year - start_date.year) * 360
            + (end_date.month - start_date.month) * 30
            + (d2 - d1)
        )
        return Decimal(days_360) / Decimal("360")

    actual_days = Decimal((end_date - start_date).days)

    if convention == "ACT/365F":
        return actual_days / Decimal("365")

    if convention == "ACT/360":
        return actual_days / Decimal("360")

    if convention == "ACT/ACT_ICMA":
        r_start = ref_start if ref_start is not None else start_date
        r_end = ref_end if ref_end is not None else end_date
        ref_days = (r_end - r_start).days
        if ref_days <= 0:
            raise ValidationError("ACT/ACT_ICMA reference period must have positive length.")
        if frequency <= 0:
            raise ValidationError("ACT/ACT_ICMA requires positive coupon frequency.")
        return actual_days / (Decimal(frequency) * Decimal(ref_days))

    raise ValidationError(f"Unknown day_count convention: {convention!r}.")

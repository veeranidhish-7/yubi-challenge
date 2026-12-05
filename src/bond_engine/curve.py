"""Zero curve representation, linear interpolation, flat extrapolation, and discounting."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from bond_engine.day_count import year_fraction
from bond_engine.models import ValidationError, ZeroCurvePoint


@dataclass(frozen=True)
class ZeroCurve:
    """Zero-rate curve with ACT/365F time, linear rate interpolation, and flat extrapolation."""

    points: tuple[ZeroCurvePoint, ...]
    compounding: str = "PERIODIC"
    compounding_frequency: int | None = 1

    def __post_init__(self) -> None:
        if not self.points:
            raise ValidationError("'zero_curve' must contain at least one point.")
        sorted_pts = tuple(sorted(self.points, key=lambda p: p.tenor_years))
        for i in range(1, len(sorted_pts)):
            if sorted_pts[i].tenor_years == sorted_pts[i - 1].tenor_years:
                raise ValidationError(
                    f"Duplicate 'tenor_years' in zero_curve: {sorted_pts[i].tenor_years}."
                )
        if self.compounding == "PERIODIC":
            if self.compounding_frequency is None or self.compounding_frequency <= 0:
                raise ValidationError("'compounding_frequency' must be positive for PERIODIC zero curve.")
            m = Decimal(self.compounding_frequency)
            for p in sorted_pts:
                if p.rate <= -m:
                    raise ValidationError(
                        f"Zero rate ({p.rate}) must be > -{m} for PERIODIC compounding."
                    )
        object.__setattr__(self, "points", sorted_pts)

    def rate_at(self, tenor_years: Decimal) -> Decimal:
        """Return zero rate at tenor_years using linear interpolation and flat extrapolation."""
        if tenor_years <= self.points[0].tenor_years:
            return self.points[0].rate
        if tenor_years >= self.points[-1].tenor_years:
            return self.points[-1].rate

        for i in range(1, len(self.points)):
            p0 = self.points[i - 1]
            p1 = self.points[i]
            if tenor_years <= p1.tenor_years:
                w = (tenor_years - p0.tenor_years) / (p1.tenor_years - p0.tenor_years)
                return p0.rate + w * (p1.rate - p0.rate)

        return self.points[-1].rate  # pragma: no cover

    def discount_factor_at_time(self, t_years: Decimal, rate_shift: Decimal = Decimal("0")) -> Decimal:
        """Compute discount factor for time t_years (with optional parallel rate shift)."""
        if t_years <= Decimal("0"):
            return Decimal("1")
        r = self.rate_at(t_years) + rate_shift
        if self.compounding == "PERIODIC":
            assert self.compounding_frequency is not None
            m = Decimal(self.compounding_frequency)
            return (Decimal("1") + r / m) ** (-m * t_years)
        return (-r * t_years).exp()

    def discount_factor(
        self,
        settlement_date: date,
        payment_date: date,
        rate_shift: Decimal = Decimal("0"),
    ) -> Decimal:
        """Compute discount factor from settlement_date to payment_date using ACT/365F."""
        t_years = year_fraction(settlement_date, payment_date, "ACT/365F")
        return self.discount_factor_at_time(t_years, rate_shift=rate_shift)

"""Data models and strict input validation for the bond pricing engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

VALID_FREQUENCIES = frozenset({1, 2, 4, 12})
VALID_DAY_COUNTS = frozenset({
    "30/360",
    "Actual/365 Fixed",
    "Actual/360",
    "Actual/Actual",
})
VALID_BUSINESS_DAY_CONVENTIONS = frozenset({
    "following",
    "modified_following",
    "preceding",
    "unadjusted",
})
VALID_COMPOUNDING = frozenset({"annual", "periodic", "continuous"})


class ValidationError(ValueError):
    """Raised when bond input fails schema or domain validation."""


def _parse_decimal(value: Any, field_name: str) -> Decimal:
    """Parse a finite Decimal from int, float, str, or Decimal; reject bool/NaN/Inf."""
    if isinstance(value, bool) or value is None:
        raise ValidationError(f"'{field_name}' must be a finite number, got {type(value).__name__}.")
    if isinstance(value, (int, str, Decimal)):
        try:
            d = Decimal(str(value)) if not isinstance(value, Decimal) else value
        except InvalidOperation as exc:
            raise ValidationError(f"'{field_name}' is not a valid decimal: {value!r}") from exc
    elif isinstance(value, float):
        try:
            d = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValidationError(f"'{field_name}' is not a valid decimal: {value!r}") from exc
    else:
        raise ValidationError(f"'{field_name}' must be a number, got {type(value).__name__}.")

    if not d.is_finite():
        raise ValidationError(f"'{field_name}' must be finite (no NaN or Infinity), got {value!r}.")
    return d


def _parse_date(value: Any, field_name: str) -> date:
    """Parse an ISO-8601 YYYY-MM-DD date string or date object."""
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ValidationError(f"'{field_name}' must be an ISO date string (YYYY-MM-DD), got {value!r}.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f"'{field_name}' is not a valid ISO date (YYYY-MM-DD): {value!r}.") from exc


@dataclass(frozen=True)
class BondInput:
    """Validated input specification for a fixed-rate bond."""

    face_value: Decimal
    coupon_rate: Decimal
    frequency: int
    settlement_date: date
    maturity_date: date
    yield_rate: Decimal
    issue_date: date | None = None
    day_count: str = "30/360"
    business_day_convention: str = "unadjusted"
    holidays: tuple[date, ...] = field(default_factory=tuple)
    compounding: str = "periodic"

    def __post_init__(self) -> None:
        if not self.face_value.is_finite() or self.face_value <= Decimal("0"):
            raise ValidationError(f"'face_value' must be > 0, got {self.face_value}.")
        if not self.coupon_rate.is_finite() or self.coupon_rate < Decimal("0"):
            raise ValidationError(f"'coupon_rate' must be >= 0, got {self.coupon_rate}.")
        if isinstance(self.frequency, bool) or self.frequency not in VALID_FREQUENCIES:
            raise ValidationError(
                f"'frequency' must be one of {sorted(VALID_FREQUENCIES)}, got {self.frequency!r}."
            )
        if self.settlement_date >= self.maturity_date:
            raise ValidationError(
                f"'maturity_date' ({self.maturity_date}) must be strictly after "
                f"'settlement_date' ({self.settlement_date})."
            )
        if self.issue_date is not None and self.issue_date > self.settlement_date:
            raise ValidationError(
                f"'issue_date' ({self.issue_date}) cannot be after "
                f"'settlement_date' ({self.settlement_date})."
            )
        if self.day_count not in VALID_DAY_COUNTS:
            raise ValidationError(
                f"Unknown 'day_count' {self.day_count!r}. Valid: {sorted(VALID_DAY_COUNTS)}."
            )
        if self.business_day_convention not in VALID_BUSINESS_DAY_CONVENTIONS:
            raise ValidationError(
                f"Unknown 'business_day_convention' {self.business_day_convention!r}. "
                f"Valid: {sorted(VALID_BUSINESS_DAY_CONVENTIONS)}."
            )
        if self.compounding not in VALID_COMPOUNDING:
            raise ValidationError(
                f"Unknown 'compounding' {self.compounding!r}. Valid: {sorted(VALID_COMPOUNDING)}."
            )
        if not self.yield_rate.is_finite():
            raise ValidationError(f"'yield' must be finite, got {self.yield_rate}.")
        if self.compounding == "periodic" and self.yield_rate <= Decimal(-self.frequency):
            raise ValidationError(
                f"'yield' ({self.yield_rate}) must be > -{self.frequency} for periodic compounding."
            )
        if self.compounding == "annual" and self.yield_rate <= Decimal("-1"):
            raise ValidationError(
                f"'yield' ({self.yield_rate}) must be > -1 for annual compounding."
            )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BondInput:
        """Construct and validate a BondInput from a parsed JSON dictionary."""
        if not isinstance(data, dict):
            raise ValidationError("Input JSON root must be an object.")

        required = ("face_value", "coupon_rate", "frequency", "settlement_date", "maturity_date", "yield")
        missing = [k for k in required if k not in data]
        if missing:
            raise ValidationError(f"Missing required field(s): {', '.join(missing)}.")

        face_value = _parse_decimal(data["face_value"], "face_value")
        coupon_rate = _parse_decimal(data["coupon_rate"], "coupon_rate")

        raw_freq = data["frequency"]
        if isinstance(raw_freq, bool) or not isinstance(raw_freq, int):
            raise ValidationError(f"'frequency' must be an integer, got {raw_freq!r}.")

        settlement_date = _parse_date(data["settlement_date"], "settlement_date")
        maturity_date = _parse_date(data["maturity_date"], "maturity_date")
        issue_date = _parse_date(data["issue_date"], "issue_date") if data.get("issue_date") is not None else None

        yield_rate = _parse_decimal(data["yield"], "yield")

        raw_holidays = data.get("holidays", [])
        if not isinstance(raw_holidays, list):
            raise ValidationError("'holidays' must be a list of ISO date strings.")
        holidays = tuple(sorted(_parse_date(h, "holidays[]") for h in raw_holidays))

        day_count = data.get("day_count", "30/360")
        if not isinstance(day_count, str):
            raise ValidationError("'day_count' must be a string.")

        bdc = data.get("business_day_convention", "unadjusted")
        if not isinstance(bdc, str):
            raise ValidationError("'business_day_convention' must be a string.")

        compounding = data.get("compounding", "periodic")
        if not isinstance(compounding, str):
            raise ValidationError("'compounding' must be a string.")

        return cls(
            face_value=face_value,
            coupon_rate=coupon_rate,
            frequency=raw_freq,
            settlement_date=settlement_date,
            maturity_date=maturity_date,
            yield_rate=yield_rate,
            issue_date=issue_date,
            day_count=day_count,
            business_day_convention=bdc,
            holidays=holidays,
            compounding=compounding,
        )


@dataclass(frozen=True)
class CashFlowRow:
    """Single projected cash flow row in the pricing output."""

    date: date
    amount: Decimal
    day_count_fraction: Decimal
    discount_factor: Decimal
    present_value: Decimal

    def to_dict(self) -> dict[str, str]:
        return {
            "date": self.date.isoformat(),
            "amount": f"{self.amount:.2f}",
            "day_count_fraction": str(self.day_count_fraction),
            "discount_factor": f"{self.discount_factor:.10f}",
            "present_value": f"{self.present_value:.6f}",
        }


@dataclass(frozen=True)
class PricingResult:
    """Deterministic pricing output for a fixed-rate bond."""

    clean_price: Decimal
    dirty_price: Decimal
    accrued_interest: Decimal
    compounding: str
    cash_flows: tuple[CashFlowRow, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "clean_price": f"{self.clean_price:.2f}",
            "dirty_price": f"{self.dirty_price:.2f}",
            "accrued_interest": f"{self.accrued_interest:.2f}",
            "compounding": self.compounding,
            "cash_flows": [cf.to_dict() for cf in self.cash_flows],
        }

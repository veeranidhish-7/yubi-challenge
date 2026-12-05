"""Data models and strict input validation for the bond pricing engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from typing import Any

OUTPUT_QUANT = Decimal("0.000001")

VALID_FREQUENCIES = frozenset({0, 1, 2, 4, 12})
VALID_COMPOUNDING_FREQUENCIES = frozenset({1, 2, 4, 12})
VALID_DAY_COUNTS = frozenset({
    "30/360_BOND_BASIS",
    "ACT/365F",
    "ACT/360",
    "ACT/ACT_ICMA",
})
VALID_BUSINESS_DAY_CONVENTIONS = frozenset({
    "UNADJUSTED",
    "FOLLOWING",
    "MODIFIED_FOLLOWING",
    "PRECEDING",
})
VALID_COMPOUNDING = frozenset({"PERIODIC", "CONTINUOUS"})

KNOWN_INPUT_FIELDS = frozenset({
    "face_value",
    "coupon_rate",
    "frequency",
    "issue_date",
    "maturity_date",
    "settlement_date",
    "day_count",
    "business_day_convention",
    "holidays",
    "compounding",
    "compounding_frequency",
    "yield",
    "clean_price",
    "zero_curve",
    "amortisation",
})


class ValidationError(ValueError):
    """Raised when bond input fails schema or domain validation."""


def format_decimal_6(value: Decimal) -> str:
    """Format a Decimal as a string with 6 decimal places using ROUND_HALF_EVEN."""
    try:
        return str(value.quantize(OUTPUT_QUANT, rounding=ROUND_HALF_EVEN))
    except InvalidOperation as exc:
        raise ValidationError(f"Numeric value {value} is out of range for 6-decimal formatting.") from exc


def _parse_decimal_str(value: Any, field_name: str) -> Decimal:
    """Parse a finite Decimal strictly from a JSON string."""
    if not isinstance(value, str):
        raise ValidationError(
            f"'{field_name}' must be a JSON string representing a decimal number, "
            f"got {type(value).__name__}."
        )
    try:
        d = Decimal(value)
    except InvalidOperation as exc:
        raise ValidationError(f"'{field_name}' is not a valid decimal string: {value!r}") from exc

    if not d.is_finite():
        raise ValidationError(f"'{field_name}' must be finite (no NaN or Infinity), got {value!r}.")
    if d != Decimal("0") and abs(d.adjusted()) > 1000:
        raise ValidationError(f"'{field_name}' magnitude is out of supported range, got {value!r}.")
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
class ZeroCurvePoint:
    """Single point on a zero-rate curve."""

    tenor_years: Decimal
    rate: Decimal

    def __post_init__(self) -> None:
        if not self.tenor_years.is_finite() or self.tenor_years <= Decimal("0"):
            raise ValidationError(f"'tenor_years' must be > 0, got {self.tenor_years}.")
        if not self.rate.is_finite():
            raise ValidationError(f"'rate' must be finite, got {self.rate}.")


@dataclass(frozen=True)
class AmortisationEvent:
    """Scheduled principal repayment on a coupon date."""

    date: date
    principal: Decimal

    def __post_init__(self) -> None:
        if not self.principal.is_finite() or self.principal <= Decimal("0"):
            raise ValidationError(f"Amortisation 'principal' must be > 0, got {self.principal}.")


@dataclass(frozen=True)
class BondInput:
    """Validated input specification for a fixed-rate, zero-coupon, or amortising bond."""

    face_value: Decimal
    coupon_rate: Decimal
    frequency: int
    settlement_date: date
    maturity_date: date
    yield_rate: Decimal | None = None
    clean_price: Decimal | None = None
    zero_curve: tuple[ZeroCurvePoint, ...] | None = None
    amortisation: tuple[AmortisationEvent, ...] | None = None
    issue_date: date | None = None
    day_count: str = "30/360_BOND_BASIS"
    business_day_convention: str = "UNADJUSTED"
    holidays: tuple[date, ...] = field(default_factory=tuple)
    compounding: str = "PERIODIC"
    compounding_frequency: int | None = None

    def __post_init__(self) -> None:
        if not self.face_value.is_finite() or self.face_value <= Decimal("0"):
            raise ValidationError(f"'face_value' must be > 0, got {self.face_value}.")
        if not self.coupon_rate.is_finite() or self.coupon_rate < Decimal("0"):
            raise ValidationError(f"'coupon_rate' must be >= 0, got {self.coupon_rate}.")
        if isinstance(self.frequency, bool) or self.frequency not in VALID_FREQUENCIES:
            raise ValidationError(
                f"'frequency' must be one of {sorted(VALID_FREQUENCIES)}, got {self.frequency!r}."
            )
        if self.frequency == 0 and self.coupon_rate != Decimal("0"):
            raise ValidationError("'coupon_rate' must be 0 when 'frequency' is 0 (zero-coupon bond).")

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

        if self.compounding == "PERIODIC":
            resolved_cf = self.compounding_frequency if self.compounding_frequency is not None else self.frequency
            if isinstance(resolved_cf, bool) or resolved_cf not in VALID_COMPOUNDING_FREQUENCIES:
                if self.frequency == 0 and self.compounding_frequency is None:
                    raise ValidationError(
                        "'compounding_frequency' is required for zero-coupon bonds (frequency=0) "
                        "with PERIODIC compounding."
                    )
                raise ValidationError(
                    f"'compounding_frequency' must be one of {sorted(VALID_COMPOUNDING_FREQUENCIES)}, "
                    f"got {resolved_cf!r}."
                )
            object.__setattr__(self, "compounding_frequency", resolved_cf)
        else:
            if self.compounding_frequency is not None and (
                isinstance(self.compounding_frequency, bool)
                or self.compounding_frequency not in VALID_COMPOUNDING_FREQUENCIES
            ):
                raise ValidationError(
                    f"'compounding_frequency' must be one of {sorted(VALID_COMPOUNDING_FREQUENCIES)}, "
                    f"got {self.compounding_frequency!r}."
                )

        quote_count = sum(x is not None for x in (self.yield_rate, self.clean_price, self.zero_curve))
        if quote_count != 1:
            raise ValidationError("Exactly one of 'yield_rate', 'clean_price', or 'zero_curve' must be set.")

        if self.yield_rate is not None:
            if not self.yield_rate.is_finite():
                raise ValidationError(f"'yield' must be finite, got {self.yield_rate}.")
            if self.compounding == "PERIODIC":
                assert self.compounding_frequency is not None
                if self.yield_rate <= Decimal(-self.compounding_frequency):
                    raise ValidationError(
                        f"'yield' ({self.yield_rate}) must be > -{self.compounding_frequency} "
                        f"for PERIODIC compounding."
                    )

        if self.clean_price is not None:
            if not self.clean_price.is_finite() or self.clean_price <= Decimal("0"):
                raise ValidationError(f"'clean_price' must be > 0, got {self.clean_price}.")

        if self.zero_curve is not None:
            if len(self.zero_curve) == 0:
                raise ValidationError("'zero_curve' must contain at least one point.")
            tenors = [p.tenor_years for p in self.zero_curve]
            if len(set(tenors)) != len(tenors):
                raise ValidationError("'zero_curve' must not contain duplicate 'tenor_years'.")
            if self.compounding == "PERIODIC":
                assert self.compounding_frequency is not None
                m = Decimal(self.compounding_frequency)
                for p in self.zero_curve:
                    if p.rate <= -m:
                        raise ValidationError(
                            f"Zero curve rate ({p.rate}) must be > -{m} for PERIODIC compounding."
                        )

        if self.amortisation is not None:
            if self.frequency == 0:
                raise ValidationError("Amortisation is not supported for zero-coupon bonds (frequency=0).")
            if len(self.amortisation) == 0:
                raise ValidationError("'amortisation' must not be empty when provided.")
            amort_dates = [e.date for e in self.amortisation]
            if len(set(amort_dates)) != len(amort_dates):
                raise ValidationError("'amortisation' must not contain duplicate dates.")
            total_prin = sum((e.principal for e in self.amortisation), Decimal("0"))
            if total_prin != self.face_value:
                raise ValidationError(
                    f"Amortisation principals must sum to face_value ({self.face_value}), got {total_prin}."
                )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BondInput:
        """Construct and validate a BondInput from a parsed JSON dictionary."""
        if not isinstance(data, dict):
            raise ValidationError("Input JSON root must be an object.")

        unknown = sorted(set(data.keys()) - KNOWN_INPUT_FIELDS)
        if unknown:
            raise ValidationError(f"Unknown input field(s): {', '.join(unknown)}.")

        quote_keys = [k for k in ("yield", "clean_price", "zero_curve") if k in data]
        if len(quote_keys) != 1:
            raise ValidationError(
                "Input must provide exactly one of 'yield', 'clean_price', or 'zero_curve'."
            )

        required = ("face_value", "coupon_rate", "frequency", "settlement_date", "maturity_date")
        missing = [k for k in required if k not in data]
        if missing:
            raise ValidationError(f"Missing required field(s): {', '.join(missing)}.")

        face_value = _parse_decimal_str(data["face_value"], "face_value")
        coupon_rate = _parse_decimal_str(data["coupon_rate"], "coupon_rate")
        yield_rate = _parse_decimal_str(data["yield"], "yield") if "yield" in data else None
        clean_price = _parse_decimal_str(data["clean_price"], "clean_price") if "clean_price" in data else None

        zero_curve: tuple[ZeroCurvePoint, ...] | None = None
        if "zero_curve" in data:
            raw_curve = data["zero_curve"]
            if not isinstance(raw_curve, list):
                raise ValidationError("'zero_curve' must be a list of {tenor_years, rate} objects.")
            pts: list[ZeroCurvePoint] = []
            for item in raw_curve:
                if not isinstance(item, dict) or set(item.keys()) != {"tenor_years", "rate"}:
                    raise ValidationError("Each zero_curve entry must have exactly 'tenor_years' and 'rate'.")
                pts.append(
                    ZeroCurvePoint(
                        tenor_years=_parse_decimal_str(item["tenor_years"], "zero_curve[].tenor_years"),
                        rate=_parse_decimal_str(item["rate"], "zero_curve[].rate"),
                    )
                )
            zero_curve = tuple(pts)

        amortisation: tuple[AmortisationEvent, ...] | None = None
        if "amortisation" in data and data["amortisation"] is not None:
            raw_amort = data["amortisation"]
            if not isinstance(raw_amort, list):
                raise ValidationError("'amortisation' must be a list of {date, principal} objects.")
            events: list[AmortisationEvent] = []
            for item in raw_amort:
                if not isinstance(item, dict) or set(item.keys()) != {"date", "principal"}:
                    raise ValidationError("Each amortisation entry must have exactly 'date' and 'principal'.")
                events.append(
                    AmortisationEvent(
                        date=_parse_date(item["date"], "amortisation[].date"),
                        principal=_parse_decimal_str(item["principal"], "amortisation[].principal"),
                    )
                )
            amortisation = tuple(events)

        raw_freq = data["frequency"]
        if isinstance(raw_freq, bool) or not isinstance(raw_freq, int):
            raise ValidationError(f"'frequency' must be an integer, got {raw_freq!r}.")

        raw_cf = data.get("compounding_frequency")
        if raw_cf is not None and (isinstance(raw_cf, bool) or not isinstance(raw_cf, int)):
            raise ValidationError(f"'compounding_frequency' must be an integer, got {raw_cf!r}.")

        settlement_date = _parse_date(data["settlement_date"], "settlement_date")
        maturity_date = _parse_date(data["maturity_date"], "maturity_date")
        issue_date = _parse_date(data["issue_date"], "issue_date") if data.get("issue_date") is not None else None

        raw_holidays = data.get("holidays", [])
        if not isinstance(raw_holidays, list):
            raise ValidationError("'holidays' must be a list of ISO date strings.")
        holidays = tuple(sorted({_parse_date(h, "holidays[]") for h in raw_holidays}))

        day_count = data.get("day_count", "30/360_BOND_BASIS")
        if not isinstance(day_count, str):
            raise ValidationError("'day_count' must be a string.")

        bdc = data.get("business_day_convention", "UNADJUSTED")
        if not isinstance(bdc, str):
            raise ValidationError("'business_day_convention' must be a string.")

        compounding = data.get("compounding", "PERIODIC")
        if not isinstance(compounding, str):
            raise ValidationError("'compounding' must be a string.")

        return cls(
            face_value=face_value,
            coupon_rate=coupon_rate,
            frequency=raw_freq,
            settlement_date=settlement_date,
            maturity_date=maturity_date,
            yield_rate=yield_rate,
            clean_price=clean_price,
            zero_curve=zero_curve,
            amortisation=amortisation,
            issue_date=issue_date,
            day_count=day_count,
            business_day_convention=bdc,
            holidays=holidays,
            compounding=compounding,
            compounding_frequency=raw_cf,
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
            "amount": format_decimal_6(self.amount),
            "day_count_fraction": format_decimal_6(self.day_count_fraction),
            "discount_factor": format_decimal_6(self.discount_factor),
            "present_value": format_decimal_6(self.present_value),
        }


@dataclass(frozen=True)
class PricingResult:
    """Deterministic pricing output for a fixed-rate or zero-coupon bond."""

    clean_price: Decimal
    dirty_price: Decimal
    accrued_interest: Decimal
    macaulay_duration: Decimal
    modified_duration: Decimal
    convexity: Decimal
    dv01: Decimal
    compounding: str
    compounding_frequency: int | None
    cash_flows: tuple[CashFlowRow, ...]
    solved_yield: Decimal | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "clean_price": format_decimal_6(self.clean_price),
            "dirty_price": format_decimal_6(self.dirty_price),
            "accrued_interest": format_decimal_6(self.accrued_interest),
            "macaulay_duration": format_decimal_6(self.macaulay_duration),
            "modified_duration": format_decimal_6(self.modified_duration),
            "convexity": format_decimal_6(self.convexity),
            "dv01": format_decimal_6(self.dv01),
            "compounding": self.compounding,
            "cash_flows": [cf.to_dict() for cf in self.cash_flows],
        }
        if self.compounding == "PERIODIC" and self.compounding_frequency is not None:
            out["compounding_frequency"] = self.compounding_frequency
        if self.solved_yield is not None:
            out["yield"] = format_decimal_6(self.solved_yield)
        return out

"""Zero-curve bootstrapping from par/coupon bond instruments (shortest maturity first)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from typing import Any

from bond_engine.curve import ZeroCurve
from bond_engine.day_count import year_fraction
from bond_engine.models import (
    BondInput,
    VALID_COMPOUNDING,
    VALID_COMPOUNDING_FREQUENCIES,
    ValidationError,
    ZeroCurvePoint,
    _parse_date,
    _parse_decimal_str,
    format_decimal_6,
)
from bond_engine.pricing import _build_cash_flow_plan
from bond_engine.solver import solve_ytm

KNOWN_BOOTSTRAP_TOP_FIELDS = frozenset({
    "settlement_date",
    "compounding",
    "compounding_frequency",
    "instruments",
})

KNOWN_INSTRUMENT_FIELDS = frozenset({
    "maturity_date",
    "face_value",
    "coupon_rate",
    "frequency",
    "day_count",
    "clean_price",
    "issue_date",
    "business_day_convention",
    "holidays",
})


@dataclass(frozen=True)
class BootstrapResult:
    """Bootstrapped zero curve output."""

    settlement_date: date
    compounding: str
    compounding_frequency: int | None
    zero_curve: tuple[ZeroCurvePoint, ...]

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "settlement_date": self.settlement_date.isoformat(),
            "compounding": self.compounding,
            "zero_curve": [
                {
                    "tenor_years": format_decimal_6(p.tenor_years),
                    "rate": format_decimal_6(p.rate),
                }
                for p in self.zero_curve
            ],
        }
        if self.compounding == "PERIODIC" and self.compounding_frequency is not None:
            out["compounding_frequency"] = self.compounding_frequency
        return out


def parse_bootstrap_input(data: dict[str, Any]) -> tuple[date, str, int | None, list[BondInput]]:
    """Parse and validate bootstrap JSON payload."""
    if not isinstance(data, dict):
        raise ValidationError("Bootstrap input JSON root must be an object.")

    unknown_top = sorted(set(data.keys()) - KNOWN_BOOTSTRAP_TOP_FIELDS)
    if unknown_top:
        raise ValidationError(f"Unknown bootstrap field(s): {', '.join(unknown_top)}.")

    for req in ("settlement_date", "compounding", "instruments"):
        if req not in data:
            raise ValidationError(f"Missing required bootstrap field: '{req}'.")

    settlement_date = _parse_date(data["settlement_date"], "settlement_date")
    compounding = data["compounding"]
    if not isinstance(compounding, str) or compounding not in VALID_COMPOUNDING:
        raise ValidationError(
            f"Unknown 'compounding' {compounding!r}. Valid: {sorted(VALID_COMPOUNDING)}."
        )

    raw_cf = data.get("compounding_frequency")
    if compounding == "PERIODIC":
        cf_val = 1 if raw_cf is None else raw_cf
        if isinstance(cf_val, bool) or cf_val not in VALID_COMPOUNDING_FREQUENCIES:
            raise ValidationError(
                f"'compounding_frequency' must be one of {sorted(VALID_COMPOUNDING_FREQUENCIES)}, got {cf_val!r}."
            )
        compounding_frequency: int | None = cf_val
    else:
        if raw_cf is not None and (isinstance(raw_cf, bool) or raw_cf not in VALID_COMPOUNDING_FREQUENCIES):
            raise ValidationError(
                f"'compounding_frequency' must be one of {sorted(VALID_COMPOUNDING_FREQUENCIES)}, got {raw_cf!r}."
            )
        compounding_frequency = raw_cf

    raw_instruments = data["instruments"]
    if not isinstance(raw_instruments, list) or len(raw_instruments) == 0:
        raise ValidationError("'instruments' must be a non-empty list.")

    bonds: list[BondInput] = []
    seen_maturities: set[date] = set()

    for idx, item in enumerate(raw_instruments):
        if not isinstance(item, dict):
            raise ValidationError(f"instruments[{idx}] must be an object.")
        unknown_inst = sorted(set(item.keys()) - KNOWN_INSTRUMENT_FIELDS)
        if unknown_inst:
            raise ValidationError(
                f"Unknown field(s) in instruments[{idx}]: {', '.join(unknown_inst)}."
            )
        for req in ("maturity_date", "face_value", "coupon_rate", "frequency", "day_count", "clean_price"):
            if req not in item:
                raise ValidationError(f"Missing required field '{req}' in instruments[{idx}].")

        mat_date = _parse_date(item["maturity_date"], f"instruments[{idx}].maturity_date")
        if mat_date in seen_maturities:
            raise ValidationError(f"Duplicate maturity_date in bootstrap instruments: {mat_date}.")
        seen_maturities.add(mat_date)

        raw_freq = item["frequency"]
        if isinstance(raw_freq, bool) or not isinstance(raw_freq, int):
            raise ValidationError(f"'frequency' in instruments[{idx}] must be an integer.")

        raw_holidays = item.get("holidays", [])
        if not isinstance(raw_holidays, list):
            raise ValidationError(f"'holidays' in instruments[{idx}] must be a list.")
        holidays = tuple(sorted({_parse_date(h, f"instruments[{idx}].holidays[]") for h in raw_holidays}))

        issue_date = (
            _parse_date(item["issue_date"], f"instruments[{idx}].issue_date")
            if item.get("issue_date") is not None
            else None
        )
        bdc = item.get("business_day_convention", "UNADJUSTED")
        if not isinstance(bdc, str):
            raise ValidationError(f"'business_day_convention' in instruments[{idx}] must be a string.")
        day_count = item["day_count"]
        if not isinstance(day_count, str):
            raise ValidationError(f"'day_count' in instruments[{idx}] must be a string.")

        bonds.append(
            BondInput(
                face_value=_parse_decimal_str(item["face_value"], f"instruments[{idx}].face_value"),
                coupon_rate=_parse_decimal_str(item["coupon_rate"], f"instruments[{idx}].coupon_rate"),
                frequency=raw_freq,
                settlement_date=settlement_date,
                maturity_date=mat_date,
                clean_price=_parse_decimal_str(item["clean_price"], f"instruments[{idx}].clean_price"),
                issue_date=issue_date,
                day_count=day_count,
                business_day_convention=bdc,
                holidays=holidays,
                compounding=compounding,
                compounding_frequency=compounding_frequency,
            )
        )

    bonds.sort(key=lambda b: b.maturity_date)
    return settlement_date, compounding, compounding_frequency, bonds


def bootstrap_zero_curve(
    settlement_date: date,
    compounding: str,
    compounding_frequency: int | None,
    instruments: list[BondInput],
) -> BootstrapResult:
    """Bootstrap a zero curve from unique-maturity bonds sorted shortest first."""
    if not instruments:
        raise ValidationError("'instruments' must be non-empty.")

    sorted_bonds = sorted(instruments, key=lambda b: b.maturity_date)
    for i in range(1, len(sorted_bonds)):
        if sorted_bonds[i].maturity_date == sorted_bonds[i - 1].maturity_date:
            raise ValidationError(
                f"Duplicate maturity_date in bootstrap instruments: {sorted_bonds[i].maturity_date}."
            )

    try:
        with localcontext() as ctx:
            ctx.prec = 28
            known_points: list[ZeroCurvePoint] = []

            for bond in sorted_bonds:
                if bond.clean_price is None:
                    raise ValidationError("All bootstrap instruments must specify 'clean_price'.")

                accrued, plan = _build_cash_flow_plan(bond)
                target_dirty = bond.clean_price + accrued
                cf_times = [
                    (year_fraction(settlement_date, pay_date, "ACT/365F"), amount)
                    for pay_date, amount, _, _ in plan
                ]
                tenor_i = year_fraction(settlement_date, bond.maturity_date, "ACT/365F")

                def _eval_and_deriv(r_i: Decimal) -> tuple[Decimal, Decimal]:
                    trial_curve = ZeroCurve(
                        points=tuple(known_points + [ZeroCurvePoint(tenor_years=tenor_i, rate=r_i)]),
                        compounding=compounding,
                        compounding_frequency=compounding_frequency,
                    )
                    dirty = Decimal("0")
                    for t_j, amt in cf_times:
                        dirty += amt * trial_curve.discount_factor_at_time(t_j)
                    # Forward finite difference for smooth derivative (handles linear interpolation cleanly)
                    eps = Decimal("1e-7")
                    c_up = ZeroCurve(
                        points=tuple(known_points + [ZeroCurvePoint(tenor_years=tenor_i, rate=r_i + eps)]),
                        compounding=compounding,
                        compounding_frequency=compounding_frequency,
                    )
                    dirty_up = sum(
                        (amt * c_up.discount_factor_at_time(t_j) for t_j, amt in cf_times),
                        Decimal("0"),
                    )
                    dp_dr = (dirty_up - dirty) / eps
                    return dirty, dp_dr

                guess = known_points[-1].rate if known_points else (
                    bond.coupon_rate if bond.coupon_rate > Decimal("0") else Decimal("0.05")
                )
                solved_r = solve_ytm(
                    price_and_deriv_fn=_eval_and_deriv,
                    target_dirty_price=target_dirty,
                    compounding=compounding,
                    compounding_frequency=compounding_frequency,
                    initial_guess=guess,
                )
                known_points.append(ZeroCurvePoint(tenor_years=tenor_i, rate=solved_r))
    except ValidationError:
        raise
    except (ArithmeticError, ValueError) as exc:
        raise ValidationError(f"Numeric overflow or invalid arithmetic during bootstrapping: {exc}") from exc

    return BootstrapResult(
        settlement_date=settlement_date,
        compounding=compounding,
        compounding_frequency=compounding_frequency,
        zero_curve=tuple(known_points),
    )

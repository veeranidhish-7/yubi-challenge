"""Log-log price elasticity of demand estimator (separate from bond duration)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from typing import Any, Sequence

from bond_engine.models import ValidationError, _parse_decimal_str, format_decimal_6

KNOWN_ELASTICITY_TOP_FIELDS = frozenset({"observations", "label"})


@dataclass(frozen=True)
class DemandObservation:
    """Single positive (price, quantity) demand observation."""

    price: Decimal
    quantity: Decimal

    def __post_init__(self) -> None:
        if not self.price.is_finite() or self.price <= Decimal("0"):
            raise ValidationError(f"Elasticity 'price' must be > 0, got {self.price}.")
        if not self.quantity.is_finite() or self.quantity <= Decimal("0"):
            raise ValidationError(f"Elasticity 'quantity' must be > 0, got {self.quantity}.")


@dataclass(frozen=True)
class ElasticityResult:
    """Log-log OLS elasticity estimate and uncertainty metrics."""

    elasticity: Decimal
    standard_error: Decimal
    intercept: Decimal
    r_squared: Decimal
    n_observations: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "elasticity": format_decimal_6(self.elasticity),
            "standard_error": format_decimal_6(self.standard_error),
            "intercept": format_decimal_6(self.intercept),
            "r_squared": format_decimal_6(self.r_squared),
            "n_observations": self.n_observations,
        }


def parse_elasticity_input(payload: Any) -> list[DemandObservation]:
    """Parse a JSON list or {'observations': [...], 'label': ...} into DemandObservations."""
    if isinstance(payload, list):
        raw_obs = payload
    elif isinstance(payload, dict):
        unknown = sorted(set(payload.keys()) - KNOWN_ELASTICITY_TOP_FIELDS)
        if unknown:
            raise ValidationError(f"Unknown elasticity field(s): {', '.join(unknown)}.")
        if "observations" not in payload or not isinstance(payload["observations"], list):
            raise ValidationError("Elasticity object must contain an 'observations' list.")
        raw_obs = payload["observations"]
    else:
        raise ValidationError("Elasticity input must be a JSON array or an object with 'observations'.")

    observations: list[DemandObservation] = []
    for idx, item in enumerate(raw_obs):
        if not isinstance(item, dict) or set(item.keys()) != {"price", "quantity"}:
            raise ValidationError(
                f"observations[{idx}] must be an object with exactly 'price' and 'quantity'."
            )
        observations.append(
            DemandObservation(
                price=_parse_decimal_str(item["price"], f"observations[{idx}].price"),
                quantity=_parse_decimal_str(item["quantity"], f"observations[{idx}].quantity"),
            )
        )
    return observations


def estimate_elasticity(observations: Sequence[DemandObservation]) -> ElasticityResult:
    """Fit ln(Q) = alpha + epsilon * ln(P) via OLS and report elasticity with standard error."""
    n = len(observations)
    if n < 3:
        raise ValidationError(
            f"Elasticity estimation requires at least 3 positive (price, quantity) pairs, got {n}."
        )

    distinct_prices = {obs.price for obs in observations}
    if len(distinct_prices) < 2:
        raise ValidationError("Elasticity estimation requires differing prices across observations.")

    try:
        with localcontext() as ctx:
            ctx.prec = 28

            if len({obs.quantity for obs in observations}) == 1:
                return ElasticityResult(
                    elasticity=Decimal("0"),
                    standard_error=Decimal("0"),
                    intercept=observations[0].quantity.ln(),
                    r_squared=Decimal("1"),
                    n_observations=n,
                )

            xs = [obs.price.ln() for obs in observations]
            ys = [obs.quantity.ln() for obs in observations]

            n_dec = Decimal(n)
            x_mean = sum(xs, Decimal("0")) / n_dec
            y_mean = sum(ys, Decimal("0")) / n_dec

            sxx = sum(((x - x_mean) ** 2 for x in xs), Decimal("0"))
            sxy = sum(((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)), Decimal("0"))
            syy = sum(((y - y_mean) ** 2 for y in ys), Decimal("0"))

            if sxx <= Decimal("0"):
                raise ValidationError("Price variance must be positive for elasticity estimation.")

            elasticity = sxy / sxx
            intercept = y_mean - elasticity * x_mean

            ssr = sum(
                ((y - (intercept + elasticity * x)) ** 2 for x, y in zip(xs, ys)),
                Decimal("0"),
            )
            dof = Decimal(n - 2)
            s2 = ssr / dof
            standard_error = (s2 / sxx).sqrt()
            r_squared = Decimal("1") - (ssr / syy) if syy > Decimal("0") else Decimal("1")
    except ValidationError:
        raise
    except (ArithmeticError, ValueError) as exc:
        raise ValidationError(f"Numeric overflow or invalid arithmetic during elasticity estimation: {exc}") from exc

    return ElasticityResult(
        elasticity=elasticity,
        standard_error=standard_error,
        intercept=intercept,
        r_squared=r_squared,
        n_observations=n,
    )

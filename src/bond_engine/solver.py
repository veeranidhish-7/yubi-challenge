"""Safeguarded Newton-Raphson yield-to-maturity solver with bracketed bisection fallback."""

from __future__ import annotations

from decimal import Decimal
from typing import Callable

from bond_engine.models import ValidationError

SOLVER_TOL = Decimal("1e-15")
MAX_ITERATIONS = 100


def solve_ytm(
    price_and_deriv_fn: Callable[[Decimal], tuple[Decimal, Decimal]],
    target_dirty_price: Decimal,
    compounding: str,
    compounding_frequency: int | None,
    initial_guess: Decimal,
) -> Decimal:
    """Solve for yield y such that P(y) == target_dirty_price using safeguarded Newton-Raphson.

    P(y) is strictly decreasing in y for positive cash flows.
    Falls back to bisection whenever a Newton step leaves the active bracket [y_low, y_high].
    """
    if target_dirty_price <= Decimal("0"):
        raise ValidationError(f"Target dirty price must be > 0, got {target_dirty_price}.")

    # Set domain-safe lower bound for yield.
    if compounding == "PERIODIC":
        assert compounding_frequency is not None
        m = Decimal(compounding_frequency)
        domain_floor = -m
        y_low = max(-m * Decimal("0.9"), Decimal("-0.5"))
    else:
        domain_floor = None
        y_low = Decimal("-0.5")

    # Expand lower bracket until P(y_low) >= target_dirty_price.
    for _ in range(80):
        p_low, _ = price_and_deriv_fn(y_low)
        if p_low >= target_dirty_price:
            break
        if domain_floor is not None:
            y_low = (y_low + domain_floor) / Decimal("2")
        else:
            y_low = y_low * Decimal("2") - Decimal("0.5")
    else:
        raise ValidationError("Failed to bracket yield from below for the given clean_price.")

    # Expand upper bracket until P(y_high) <= target_dirty_price.
    y_high = max(initial_guess, Decimal("0.2"))
    for _ in range(40):
        p_high, _ = price_and_deriv_fn(y_high)
        if p_high <= target_dirty_price:
            break
        y_high *= Decimal("2")
    else:
        raise ValidationError("Failed to bracket yield from above for the given clean_price.")

    # Clamp initial guess inside (y_low, y_high).
    y = initial_guess
    if not (y_low < y < y_high):
        y = (y_low + y_high) / Decimal("2")

    tol = SOLVER_TOL * max(Decimal("1"), target_dirty_price)

    for _ in range(MAX_ITERATIONS):
        p_val, dp_dy = price_and_deriv_fn(y)
        err = p_val - target_dirty_price

        if abs(err) <= tol or abs(y_high - y_low) <= SOLVER_TOL:
            return y

        # P(y) is strictly decreasing: if P(y) > target, root is > y.
        if err > Decimal("0"):
            y_low = y
        else:
            y_high = y

        # Attempt Newton-Raphson step; fall back to bisection if outside (y_low, y_high).
        if dp_dy != Decimal("0"):
            y_next = y - err / dp_dy
            if y_low < y_next < y_high:
                y = y_next
                continue

        y = (y_low + y_high) / Decimal("2")

    return (y_low + y_high) / Decimal("2")

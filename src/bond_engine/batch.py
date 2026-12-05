"""Deterministic serial and parallel batch bond pricing."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from typing import Any, Sequence

from bond_engine.models import BondInput, PricingResult, ValidationError
from bond_engine.pricing import price_bond


def _price_single(bond: BondInput) -> PricingResult:
    return price_bond(bond)


def parse_batch_input(payload: Any) -> list[BondInput]:
    """Parse a batch JSON payload (list of bond objects or {'bonds': [...]}) into BondInputs."""
    if isinstance(payload, list):
        raw_bonds = payload
    elif isinstance(payload, dict):
        unknown = sorted(set(payload.keys()) - {"bonds"})
        if unknown:
            raise ValidationError(f"Unknown batch field(s): {', '.join(unknown)}.")
        if "bonds" not in payload or not isinstance(payload["bonds"], list):
            raise ValidationError("Batch object must contain a 'bonds' list.")
        raw_bonds = payload["bonds"]
    else:
        raise ValidationError("Batch input must be a JSON array or an object with a 'bonds' list.")

    if len(raw_bonds) == 0:
        raise ValidationError("Batch input must contain at least one bond.")

    return [BondInput.from_dict(item) for item in raw_bonds]


def price_batch(bonds: Sequence[BondInput], workers: int = 1) -> list[PricingResult]:
    """Price a sequence of bonds serially (workers=1) or in parallel (workers>1).

    Output order and values are deterministic and byte-identical regardless of workers.
    """
    if workers < 1:
        raise ValidationError(f"'workers' must be >= 1, got {workers}.")
    if workers == 1 or len(bonds) <= 1:
        return [price_bond(b) for b in bonds]

    with ProcessPoolExecutor(max_workers=workers) as executor:
        return list(executor.map(_price_single, bonds))

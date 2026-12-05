"""Command-line interface for the bond pricing engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from bond_engine.models import BondInput, ValidationError
from bond_engine.pricing import price_bond_from_yield


def _reject_non_standard_constant(token: str) -> None:
    raise ValidationError(f"Non-standard JSON constant {token!r} is not allowed.")


def parse_json_payload(raw_text: str) -> dict:
    """Parse JSON strictly, rejecting NaN/Infinity constants."""
    try:
        data = json.loads(raw_text, parse_constant=_reject_non_standard_constant)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON input: {exc}") from exc
    if not isinstance(data, dict):
        raise ValidationError("Input JSON root must be an object.")
    return data


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Execute the CLI and return an exit code."""
    parser = argparse.ArgumentParser(
        prog="bond-engine",
        description="High-precision deterministic bond pricing engine.",
    )
    parser.add_argument(
        "--input",
        "-i",
        type=Path,
        default=None,
        help="Path to input JSON file (defaults to stdin).",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Path to output JSON file (defaults to stdout).",
    )

    args = parser.parse_args(argv)

    try:
        raw_text = args.input.read_text(encoding="utf-8") if args.input else sys.stdin.read()
        payload = parse_json_payload(raw_text)
        bond = BondInput.from_dict(payload)
        result = price_bond_from_yield(bond)
        output_text = json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"
    except ValidationError as exc:
        print(f"Validation error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"I/O error: {exc}", file=sys.stderr)
        return 1

    if args.output:
        args.output.write_text(output_text, encoding="utf-8")
    else:
        sys.stdout.write(output_text)
    return 0


def main() -> None:
    raise SystemExit(run_cli())


if __name__ == "__main__":
    main()

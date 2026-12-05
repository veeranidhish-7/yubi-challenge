"""Command-line interface for the bond pricing engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from bond_engine.bootstrap import bootstrap_zero_curve, parse_bootstrap_input
from bond_engine.models import BondInput, ValidationError
from bond_engine.pricing import price_bond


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


def _handle_price(input_path: Path | None, output_path: Path | None) -> int:
    raw_text = input_path.read_text(encoding="utf-8") if input_path else sys.stdin.read()
    payload = parse_json_payload(raw_text)
    bond = BondInput.from_dict(payload)
    result = price_bond(bond)
    output_text = json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"

    if output_path:
        output_path.write_text(output_text, encoding="utf-8")
    else:
        sys.stdout.write(output_text)
    return 0


def _handle_bootstrap(input_path: Path | None, output_path: Path | None) -> int:
    raw_text = input_path.read_text(encoding="utf-8") if input_path else sys.stdin.read()
    payload = parse_json_payload(raw_text)
    settlement_date, compounding, comp_freq, instruments = parse_bootstrap_input(payload)
    result = bootstrap_zero_curve(settlement_date, compounding, comp_freq, instruments)
    output_text = json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"

    if output_path:
        output_path.write_text(output_text, encoding="utf-8")
    else:
        sys.stdout.write(output_text)
    return 0


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Execute the CLI and return an exit code."""
    parser = argparse.ArgumentParser(
        prog="bond-engine",
        description="High-precision deterministic bond pricing engine.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    price_parser = subparsers.add_parser("price", help="Price a single bond.")
    price_parser.add_argument("--input", "-i", type=Path, default=None, help="Input JSON file (default: stdin).")
    price_parser.add_argument("--output", "-o", type=Path, default=None, help="Output JSON file (default: stdout).")

    for name, help_text in (
        ("batch", "Price a batch of bonds (Stage 6)."),
        ("bootstrap", "Bootstrap a zero curve (Stage 5)."),
        ("elasticity", "Estimate price elasticity of demand (Stage 6)."),
    ):
        sub = subparsers.add_parser(name, help=help_text)
        sub.add_argument("--input", "-i", type=Path, default=None)
        sub.add_argument("--output", "-o", type=Path, default=None)

    args = parser.parse_args(argv)

    try:
        if args.command == "price":
            return _handle_price(args.input, args.output)
        if args.command == "bootstrap":
            return _handle_bootstrap(args.input, args.output)
        raise ValidationError(f"Subcommand '{args.command}' is not implemented in Stage 5.")
    except ValidationError as exc:
        print(f"Validation error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"I/O error: {exc}", file=sys.stderr)
        return 1


def main() -> None:
    raise SystemExit(run_cli())


if __name__ == "__main__":
    main()

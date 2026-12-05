"""Command-line interface for the bond pricing engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

from bond_engine.batch import parse_batch_input, price_batch
from bond_engine.bootstrap import bootstrap_zero_curve, parse_bootstrap_input
from bond_engine.elasticity import estimate_elasticity, parse_elasticity_input
from bond_engine.models import BondInput, ValidationError
from bond_engine.pricing import price_bond


def _reject_non_standard_constant(token: str) -> None:
    raise ValidationError(f"Non-standard JSON constant {token!r} is not allowed.")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj: dict[str, Any] = {}
    for key, val in pairs:
        if key in obj:
            raise ValidationError(f"Duplicate JSON key: {key!r}.")
        obj[key] = val
    return obj


def parse_json_value(raw_text: str) -> Any:
    """Parse JSON strictly, rejecting NaN/Infinity constants and duplicate keys."""
    try:
        return json.loads(
            raw_text,
            parse_constant=_reject_non_standard_constant,
            object_pairs_hook=_reject_duplicate_keys,
        )
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON input: {exc}") from exc


def parse_json_payload(raw_text: str) -> dict:
    """Parse JSON object strictly, rejecting NaN/Infinity constants."""
    data = parse_json_value(raw_text)
    if not isinstance(data, dict):
        raise ValidationError("Input JSON root must be an object.")
    return data


def _write_output(output_text: str, output_path: Path | None) -> None:
    if output_path:
        output_path.write_text(output_text, encoding="utf-8")
    else:
        sys.stdout.write(output_text)


def _handle_price(input_path: Path | None, output_path: Path | None) -> int:
    raw_text = input_path.read_text(encoding="utf-8") if input_path else sys.stdin.read()
    payload = parse_json_payload(raw_text)
    bond = BondInput.from_dict(payload)
    result = price_bond(bond)
    output_text = json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"
    _write_output(output_text, output_path)
    return 0


def _handle_bootstrap(input_path: Path | None, output_path: Path | None) -> int:
    raw_text = input_path.read_text(encoding="utf-8") if input_path else sys.stdin.read()
    payload = parse_json_payload(raw_text)
    settlement_date, compounding, comp_freq, instruments = parse_bootstrap_input(payload)
    result = bootstrap_zero_curve(settlement_date, compounding, comp_freq, instruments)
    output_text = json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"
    _write_output(output_text, output_path)
    return 0


def _handle_batch(input_path: Path | None, output_path: Path | None, workers: int) -> int:
    raw_text = input_path.read_text(encoding="utf-8") if input_path else sys.stdin.read()
    payload = parse_json_value(raw_text)
    bonds = parse_batch_input(payload)
    results = price_batch(bonds, workers=workers)
    out_obj = {"count": len(results), "results": [r.to_dict() for r in results]}
    output_text = json.dumps(out_obj, indent=2, sort_keys=True) + "\n"
    _write_output(output_text, output_path)
    return 0


def _handle_elasticity(input_path: Path | None, output_path: Path | None) -> int:
    raw_text = input_path.read_text(encoding="utf-8") if input_path else sys.stdin.read()
    payload = parse_json_value(raw_text)
    observations = parse_elasticity_input(payload)
    result = estimate_elasticity(observations)
    output_text = json.dumps(result.to_dict(), indent=2, sort_keys=True) + "\n"
    _write_output(output_text, output_path)
    return 0


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Execute the CLI and return an exit code."""
    parser = argparse.ArgumentParser(
        prog="bond-engine",
        description="High-precision deterministic bond pricing engine.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (
        ("price", "Price a single bond."),
        ("bootstrap", "Bootstrap a zero curve from bond instruments."),
        ("elasticity", "Estimate price elasticity of demand (log-log OLS)."),
    ):
        sub = subparsers.add_parser(name, help=help_text)
        sub.add_argument("--input", "-i", type=Path, default=None, help="Input JSON file (default: stdin).")
        sub.add_argument("--output", "-o", type=Path, default=None, help="Output JSON file (default: stdout).")

    batch_parser = subparsers.add_parser("batch", help="Price a batch of bonds.")
    batch_parser.add_argument("--input", "-i", type=Path, default=None, help="Input JSON file (default: stdin).")
    batch_parser.add_argument("--output", "-o", type=Path, default=None, help="Output JSON file (default: stdout).")
    batch_parser.add_argument("--workers", "-w", type=int, default=1, help="Number of worker processes (default: 1).")

    args = parser.parse_args(argv)

    try:
        if args.command == "price":
            return _handle_price(args.input, args.output)
        if args.command == "bootstrap":
            return _handle_bootstrap(args.input, args.output)
        if args.command == "batch":
            return _handle_batch(args.input, args.output, args.workers)
        if args.command == "elasticity":
            return _handle_elasticity(args.input, args.output)
        raise ValidationError(f"Unknown command '{args.command}'.")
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

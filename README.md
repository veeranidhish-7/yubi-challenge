# High-Precision Bond Pricing Engine

Deterministic, high-precision fixed-income pricing engine built in Python using `decimal.Decimal` (28-digit internal precision, `ROUND_HALF_UP` to 2 decimal places for monetary outputs).

## Architecture (Stage 1)
- `src/bond_engine/models.py`: Strict schema and domain validation (`BondInput`, `PricingResult`, `CashFlowRow`, `ValidationError`).
- `src/bond_engine/pricing.py`: Fixed-coupon and zero-coupon pricing from yield over whole periods (`annual`, `periodic`, `continuous` compounding).
- `src/bond_engine/cli.py`: Deterministic JSON CLI (`bond-engine --input <file> [--output <file>]`).

## Run Command
```bash
make run
```
Or locally without Docker:
```bash
.venv/bin/bond-engine --input data/sample_bond.json
```

## Test Command
```bash
make test
```

## Current Limitations (Stage 1)
- Only whole coupon periods between `settlement_date` and `maturity_date` are supported; irregular stubs, end-of-month rules, and business-day adjustments are scheduled for Stage 2.
- Day-count fractions and accrued interest for mid-period settlements are scheduled for Stage 3.
- YTM solver, Macaulay/modified duration, convexity, and DV01 are scheduled for Stage 4.
- Zero curves, bootstrapping, amortising bonds, batch pricing, and price elasticity are scheduled for Stages 5–6.

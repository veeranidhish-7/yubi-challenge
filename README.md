# High-Precision Bond Pricing Engine

Deterministic, high-precision fixed-income pricing engine built in Python 3.13.0 using `decimal.Decimal` (28-digit internal precision, `ROUND_HALF_EVEN` to 6 decimal places for output).

## Architecture (Stage 1)
- `src/bond_engine/models.py`: Strict schema and domain validation (`BondInput`, `PricingResult`, `CashFlowRow`, `ValidationError`).
- `src/bond_engine/pricing.py`: Fixed-coupon and zero-coupon bullet bond pricing from yield over whole coupon periods (`PERIODIC` and `CONTINUOUS` compounding).
- `src/bond_engine/cli.py`: Deterministic JSON CLI with subcommands `price`, `batch`, `bootstrap`, `elasticity` (`price` implemented in Stage 1).

## Run Command
```bash
make run
```

## Test Command
In Docker:
```bash
make docker-test
```
Locally:
```bash
make test
```

## Current Limitations (Stage 1)
- Only `yield` input, bullet bonds, and settlement on coupon dates (whole periods) are supported.
- Irregular schedules, stubs, end-of-month dates, and business-day adjustments are scheduled for Stage 2.
- Day-count fractions (`30/360_BOND_BASIS`, `ACT/365F`, `ACT/360`, `ACT/ACT_ICMA`) and accrued interest are scheduled for Stage 3.
- YTM solver (`clean_price` input), Macaulay/modified duration, convexity, and DV01 are scheduled for Stage 4.
- Zero curves, bootstrapping, amortising bonds, `batch`, and `elasticity` are scheduled for Stages 5–6.

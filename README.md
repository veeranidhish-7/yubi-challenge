# High-Precision Bond Pricing Engine

Deterministic, high-precision fixed-income pricing engine built in Python 3.13.0 using `decimal.Decimal` (28-digit internal precision, `ROUND_HALF_EVEN` to 6 decimal places for output).

## Architecture (Stage 2)
- `src/bond_engine/models.py`: Strict schema and domain validation (`BondInput`, `PricingResult`, `CashFlowRow`, `ValidationError`).
- `src/bond_engine/schedule.py`: Backward schedule generation from maturity, short first stub detection, end-of-month (EOM) snapping, and business-day adjustments (`UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`) on payment dates only.
- `src/bond_engine/pricing.py`: Fixed-coupon and zero-coupon bullet bond pricing from yield using generated schedules (`PERIODIC` and `CONTINUOUS` compounding).
- `src/bond_engine/cli.py`: Deterministic JSON CLI with subcommands `price`, `batch`, `bootstrap`, `elasticity` (`price` implemented).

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

## Current Limitations (Stage 2)
- Mid-period settlement and stub coupon pricing require Stage 3 day-count fractions and accrued interest.
- Day-count fractions (`30/360_BOND_BASIS`, `ACT/365F`, `ACT/360`, `ACT/ACT_ICMA`) and accrued interest are scheduled for Stage 3.
- YTM solver (`clean_price` input), Macaulay/modified duration, convexity, and DV01 are scheduled for Stage 4.
- Zero curves, bootstrapping, amortising bonds, `batch`, and `elasticity` are scheduled for Stages 5–6.

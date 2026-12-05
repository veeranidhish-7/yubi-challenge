# High-Precision Bond Pricing Engine

Deterministic, high-precision fixed-income pricing engine built in Python 3.13.0 using `decimal.Decimal` (28-digit internal precision, `ROUND_HALF_EVEN` to 6 decimal places for output).

## Architecture (Stage 6)
- `src/bond_engine/models.py`: Strict schema and domain validation (`BondInput`, `PricingResult`, `CashFlowRow`, `ZeroCurvePoint`, `AmortisationEvent`, `ValidationError`).
- `src/bond_engine/schedule.py`: Backward schedule generation from maturity, short first stub detection, end-of-month (EOM) snapping, and business-day adjustments (`UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`) on payment dates only.
- `src/bond_engine/day_count.py`: Day-count conventions (`30/360_BOND_BASIS`, `ACT/365F`, `ACT/360`, `ACT/ACT_ICMA`).
- `src/bond_engine/curve.py`: Zero-rate curve (`ACT/365F` time from settlement, linear interpolation on zero rates, flat extrapolation).
- `src/bond_engine/solver.py`: Safeguarded Newton-Raphson YTM solver with bracketed bisection fallback.
- `src/bond_engine/bootstrap.py`: Zero-curve bootstrapping from unique-maturity bonds sorted shortest first.
- `src/bond_engine/pricing.py`: Bullet, zero-coupon, and amortising bond pricing from `yield`, `clean_price`, or `zero_curve`, plus duration, convexity, and DV01.
- `src/bond_engine/batch.py`: Deterministic serial and parallel (`ProcessPoolExecutor`) batch pricing.
- `src/bond_engine/elasticity.py`: Log-log OLS price elasticity of demand estimator (separate from duration).
- `src/bond_engine/benchmark.py`: Reproducible 1x and 10x throughput/latency benchmark suite.
- `src/bond_engine/cli.py`: Deterministic JSON CLI with subcommands `price`, `batch`, `bootstrap`, `elasticity`.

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

## Benchmark Command
```bash
make bench
```

## Current Limitations (Stage 6)
- Stage 7 finalisation (1000-bond random QuantLib cross-check and `SUBMISSION.md`) is pending.

# High-Precision Bond Pricing Engine

Deterministic, high-precision fixed-income pricing engine built in Python 3.13.0 using `decimal.Decimal` (28-digit internal precision, `ROUND_HALF_EVEN` to 6 decimal places for output).

## Architecture
- `src/bond_engine/models.py`: Strict schema/domain validation (`BondInput`, `PricingResult`, `CashFlowRow`, `ZeroCurvePoint`, `AmortisationEvent`, `ValidationError`).
- `src/bond_engine/schedule.py`: Backward schedule generation from maturity, short first stub detection, end-of-month (EOM) snapping, and business-day adjustments (`UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`) on payment dates only.
- `src/bond_engine/day_count.py`: Day-count conventions (`30/360_BOND_BASIS`, `ACT/365F`, `ACT/360`, `ACT/ACT_ICMA`).
- `src/bond_engine/curve.py`: Zero-rate curve (`ACT/365F` time from settlement, linear interpolation on zero rates, flat extrapolation).
- `src/bond_engine/solver.py`: Safeguarded Newton-Raphson YTM solver with bracketed bisection fallback.
- `src/bond_engine/bootstrap.py`: Zero-curve bootstrapping from unique-maturity bonds sorted shortest first.
- `src/bond_engine/pricing.py`: Bullet, zero-coupon, and amortising bond pricing from `yield`, `clean_price`, or `zero_curve`, plus Macaulay/modified duration, convexity, and DV01.
- `src/bond_engine/batch.py`: Deterministic serial and parallel (`ProcessPoolExecutor`) batch pricing.
- `src/bond_engine/elasticity.py`: Log-log OLS price elasticity of demand estimator (separate from duration).
- `src/bond_engine/benchmark.py`: Reproducible 1x and 10x throughput/latency benchmark suite.
- `src/bond_engine/cli.py`: Deterministic JSON CLI with subcommands `price`, `batch`, `bootstrap`, `elasticity`.

## Data Flow
1. CLI parses strict JSON (rejecting `NaN`/`Infinity`, non-string money/rates, and unknown fields).
2. `generate_schedule()` builds backward unadjusted accrual periods from `maturity_date` and adjusts `payment_date`s.
3. `day_count.year_fraction()` computes accrual fractions and coupon amounts (on outstanding principal for amortising bonds).
4. `pricing.py` discounts cash flows (via `yield`, `solve_ytm`, or `ZeroCurve`) and computes duration, convexity, and DV01.
5. Output is serialized deterministically with sorted keys and 6-decimal `ROUND_HALF_EVEN` strings.

## Commands
- **Run end-to-end in Docker**: `make run`
- **Run all tests in Docker**: `make docker-test`
- **Run all tests locally**: `make test`
- **Run 1x/10x benchmarks in Docker**: `make bench`

## Limitations
- Only short first stubs are generated automatically (no long/back stub overrides).
- Zero-curve bootstrapping assumes unique maturities and linear interpolation on zero rates (`ACT/365F`).
- `ACT/365F`, `ACT/360`, and EOM `30/360_BOND_BASIS` mid-period discounting follow Section 11's `(remaining/total + idx)/freq` rule, which differs from QuantLib's cumulative `yearFraction(settle, cf_date)` discounting; the `30/360` QuantLib price comparison also skips settlements on day 31 due to `30/360_BOND_BASIS` non-additivity.
- Omitting `issue_date` derives the previous regular coupon date from the maturity-based backward schedule (no stub); amortising bonds without `issue_date` are rejected if any amortisation date is on or before `settlement_date`.
- A printed 6-decimal `bootstrap` zero curve reprices instruments only approximately due to 6-decimal output rounding.
- `elasticity` sample data in `data/sample_elasticity.json` is synthetic.

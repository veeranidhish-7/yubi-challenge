# Stage 1 Explanation

## What Was Built
- **Repository & Docker environment**: `pyproject.toml`, `requirements.lock` (all dependencies pinned including `QuantLib==1.44`, `pytest==9.2.0`, `hypothesis==6.170.28`), `Dockerfile` (pinned `python:3.13.0-slim-bookworm`), `Makefile`, `data/sample_bond.json`, `README.md`, `AI_LOG.md`, `SUBMISSION.md`, and `.gitignore`.
- **Strict input validation (`src/bond_engine/models.py`)**: Enforces Section 11 rules — money and rates must be JSON strings parsed to `Decimal`; unknown fields/values are rejected; exactly one of `yield`, `clean_price`, `zero_curve` is required (`clean_price` and `zero_curve` rejected in Stage 1); `frequency` in `{0, 1, 2, 4, 12}` (`compounding_frequency` required for zero-coupon with `PERIODIC`); valid `day_count`, `business_day_convention`, `compounding`; `settlement_date < maturity_date`; `issue_date <= settlement_date`; `NaN`/`Infinity` rejected.
- **Fixed-coupon & zero-coupon pricing (`src/bond_engine/pricing.py`)**: Prices bullet bonds from `yield` on coupon-date settlements using 28-digit `Decimal` internal precision, no intermediate rounding, and `ROUND_HALF_EVEN` to 6 decimal places for output. Unimplemented fields (`accrued_interest`, `day_count_fraction`, duration/convexity/DV01) are omitted.
- **CLI (`src/bond_engine/cli.py`)**: Subcommands `price`, `batch`, `bootstrap`, `elasticity` (`price` active in Stage 1; others return exit code `2` with a clear Stage 1 error).

## Test Results
- **In Docker (`make docker-test`)**: **38 passed in 0.50s** on `python:3.13.0-slim-bookworm` (`QuantLib==1.44` installed in image).
- **In Docker (`make docker-run`)**: `bond-engine price --input data/sample_bond.json` returned `clean_price = "974.687053"`, `dirty_price = "974.687053"`, 3 cash flows.
- **Known-answer tests**: `974.69` (`8%`, 3y, `9%`), `1000.00` (`8%`, 3y, `8%`), `1026.24` (`8%`, 3y, `7%`), `826.45` (zero-coupon, 2y, `10%`) all passed.
- **Property tests (Hypothesis)**: Yield monotonicity (higher yield -> lower price) and deterministic byte-identical JSON output passed.

## What Is Still Unverified
- Stages 2–7 features: cash-flow schedules with stubs, end-of-month rules, business-day adjustments, day-count fractions, accrued interest, YTM solver, duration/convexity/DV01, zero curves, amortising bonds, QuantLib 1000-bond cross-check, `batch`, `bootstrap`, `elasticity`, and benchmarks.

## Plain-Language Explanation & Worked Example
A fixed-coupon bond promises regular interest payments (coupons) plus the original principal (face value) at maturity. Because a dollar in the future is worth less than a dollar today, each future cash flow is discounted back to the settlement date using the bond's yield. Summing those discounted cash flows gives the bond's price.

### Worked Example (`data/sample_bond.json`)
- **Inputs**: `face_value = "1000"`, `coupon_rate = "0.08"` (`80.000000` per year), `frequency = 1`, `compounding = "PERIODIC"`, `compounding_frequency = 1`, `settlement_date = "2026-01-01"`, `maturity_date = "2029-01-01"`, `yield = "0.09"`.
- **2027-01-01**: $80 / 1.09^1 = 73.394495$
- **2028-01-01**: $80 / 1.09^2 = 67.334399$
- **2029-01-01**: $(80 + 1000) / 1.09^3 = 833.958158$
- **Total (`clean_price` and `dirty_price`)**: $73.394495 + 67.334399 + 833.958158 = \mathbf{974.687053}$ (rounds to `974.69` at 2 decimals).

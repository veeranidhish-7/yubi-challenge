# Stage 1 Explanation

## What Was Built
- **Repository skeleton**: `pyproject.toml`, `requirements.lock` (exact pinned test/dev dependencies), `Dockerfile` (pinned `python:3.13.0-slim-bookworm` base image), `Makefile`, `data/sample_bond.json`, `README.md`, `AI_LOG.md`, `SUBMISSION.md`, and `.gitignore`.
- **Strict input validation (`src/bond_engine/models.py`)**: Validates `face_value > 0`, `coupon_rate >= 0`, `frequency in {1, 2, 4, 12}`, ISO dates with `settlement_date < maturity_date` and `issue_date <= settlement_date`, valid `day_count`, `business_day_convention`, and `compounding` values, and rejects `NaN`, `Infinity`, booleans, and missing required fields.
- **Whole-period fixed-coupon & zero-coupon pricing (`src/bond_engine/pricing.py`)**: Computes discount factors, per-period cash flows, present values, dirty price, and clean price using `decimal.Decimal` with 28-digit internal precision and `ROUND_HALF_UP` to 2 decimal places. Supports `periodic`, `annual`, and `continuous` compounding.
- **Deterministic CLI (`src/bond_engine/cli.py`)**: Reads JSON from `--input` or stdin (rejecting non-standard `NaN`/`Infinity` tokens) and emits sorted, indented JSON to `--output` or stdout.

## Test Results
- `pytest -v`: **30 passed in 0.84s**
  - All 4 Stage 1 known-answer tests passed (`974.69`, `1000.00`, `1026.24`, `826.45`).
  - Hypothesis property tests passed for yield monotonicity (higher yield -> lower price) and byte-identical deterministic JSON output.
  - Validation tests passed for negative/zero face value, `NaN`/`Infinity`, `maturity_date <= settlement_date`, `issue_date > settlement_date`, unknown conventions, and missing fields.
  - CLI tests passed on `data/sample_bond.json` and invalid input exit code `2`.

## What Is Still Unverified
- **Docker build and container run (`make run`)**: Could not run because the Docker daemon is not running on the host (`/Users/veeranidhishg/.docker/run/docker.sock` missing).
- **Stages 2–7 features**: Irregular cash-flow schedules/stubs, end-of-month/business-day rules, day-count fractions (`30/360`, `Actual/365 Fixed`, `Actual/360`, `Actual/Actual`), accrued interest, YTM solver, duration/convexity/DV01, zero curves, QuantLib cross-checks, elasticity, and benchmarks.

## Plain-Language Explanation & Worked Example
A fixed-coupon bond promises regular interest payments (coupons) plus the original loan amount (face value) at maturity. Because money today is worth more than money in the future, each future payment is discounted back to today using the bond's yield. Adding up all those discounted payments gives the bond's price.

### Worked Example (`data/sample_bond.json`)
- **Inputs**: Face value = `1000`, annual coupon rate = `8%` (`80.00` per year), frequency = `1` (annual), 3 years (`2026-01-01` to `2029-01-01`), annual compounding, yield = `9%` (`0.09`).
- **Year 1 (`2027-01-01`)**: $80 / 1.09^1 = 73.394495$
- **Year 2 (`2028-01-01`)**: $80 / 1.09^2 = 67.334399$
- **Year 3 (`2029-01-01`)**: $(80 + 1000) / 1.09^3 = 1080 / 1.295029 = 833.958158$
- **Total (Dirty & Clean Price)**: $73.394495 + 67.334399 + 833.958158 = 974.687053 \rightarrow \mathbf{974.69}$ (accrued interest is `0.00` because settlement is on a coupon date).

# Problem 1: High-Precision Bond Pricing Engine

- **Candidate Name**: Gondimalla Veera Nidhish
- **College & Roll Number**: VIT-AP University | 23BCE7421
- **Repository Link**: https://github.com/veeranidhish-7/yubi-challenge
- **Commit Hash**: `cdce16cebe6d6612a282f1ca3fbf1f1524a69f10`

## Problem Definition
Fixed-income pricing requires exact monetary arithmetic, unambiguous date-schedule conventions, and deterministic behaviour across serial and parallel runs. Binary floating-point (`float64`) introduces representation drift, while underspecified stub, end-of-month (EOM), and day-count rules cause silent valuation mismatches. The goal is a reproducible CLI engine supporting bullet, zero-coupon, and amortising bonds; yield, clean-price (YTM), and zero-curve valuation; risk sensitivities; curve bootstrapping; and separate log-log demand elasticity estimation.

## Solution Approach
We built a pure-Python 3.13.0 engine using 28-digit `decimal.Decimal` arithmetic with no intermediate rounding and `ROUND_HALF_EVEN` 6-decimal output formatting. **Use case**: a fixed-income desk prices a portfolio of corporate and amortising bonds against a bootstrapped zero curve, computes DV01/duration for hedging, and runs `batch` pricing across worker processes with byte-identical audit outputs.

## User Interface Design
A deterministic JSON CLI (`bond-engine`) exposes four subcommands:
- `price`: prices a single bond from `yield`, `clean_price`, or `zero_curve`.
- `batch`: prices a bond list serially or via `--workers N`.
- `bootstrap`: bootstraps a zero curve shortest-maturity-first from unique-maturity instruments.
- `elasticity`: fits $\ln(Q)=\alpha+\varepsilon\ln(P)$ on `(price, quantity)` pairs, reporting $\varepsilon$ and its standard error.

All monetary/rate inputs are JSON strings; `NaN`, `Infinity`, and unknown fields return exit code `2`.

## System Architecture & Technical Approach
- `models.py`: strict schema/domain validation (`BondInput`, `ZeroCurvePoint`, `AmortisationEvent`).
- `schedule.py`: backward generation from `maturity_date`, short first stubs, EOM snapping, and payment-only business-day adjustments (`UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`).
- `day_count.py`: `30/360_BOND_BASIS`, `ACT/365F`, `ACT/360`, and `ACT/ACT_ICMA`.
- `curve.py` & `bootstrap.py`: `ACT/365F` zero-rate linear interpolation, flat extrapolation, and sequential root-finding.
- `solver.py` & `pricing.py`: analytical-derivative Newton-Raphson YTM solver with bracketed bisection fallback, Macaulay/modified duration, convexity, and central-difference DV01.
- `batch.py` & `elasticity.py`: `ProcessPoolExecutor` batching and log-log OLS estimator.

## Invariants, Concurrency & Edge Conditions
Property tests (Hypothesis) and unit tests verify:
- Higher yield strictly lowers price; `dirty_price = clean_price + accrued_interest`.
- `price -> yield -> price` round-trips within `1e-11`.
- Serial (`workers=1`) and parallel (`workers=4`) batches produce byte-identical JSON.
- 1,000 random `ACT/ACT_ICMA` bonds (including short stubs, EOM, leap days, and 100 YTM solves) cross-checked against QuantLib 1.44 yielded max differences of `1.155e-12` (accrued), `4.964e-11` (clean), `4.930e-11` (dirty), and `2.370e-15` (YTM).
- Edge cases tested: 1-day-to-maturity, leap-day settlements, negative yields, horizontal demand (`elasticity=0`), and invalid inputs (`NaN`, negative face, maturity <= settlement).

## Empirical Benchmarks
Measured via `make bench` in Docker (`python:3.13.0-slim-bookworm`, Linux aarch64, 8 CPUs, `3.83 GiB` RAM, QuantLib `1.44`) on a synthetic mix (80% yield-priced, 20% YTM-solved, 2–11y maturities):
- **1x (500 bonds)**: Serial `583.17 bonds/s` (`0.8574s`, `p50=1.227ms`, `p95=3.899ms`, `p99=7.600ms`); Parallel (4 workers) `1920.68 bonds/s` (`0.2603s`).
- **10x (5,000 bonds)**: Serial `559.20 bonds/s` (`8.9414s`, `p50=1.261ms`, `p95=3.965ms`, `p99=7.665ms`); Parallel (4 workers) `1765.96 bonds/s` (`2.8313s`).

## Trade-Off Analysis & Scalability Limits
Using `decimal.Decimal` instead of `float64`/NumPy guarantees exact decimal rounding and zero binary-float drift, at the cost of ~1.2ms per-bond serial latency. Multiprocessing scales throughput ~3.2x on 4 workers without shared-state contention. For `ACT/365F`, `ACT/360`, and EOM `30/360` mid-period discounting, our engine follows the spec's `(remaining/total + idx)/freq` rule rather than QuantLib's cumulative `yearFraction(settle, cf_date)`, which explains convention differences on those curves.

## AI Assistance Audit Log
Tools used: **Claude** (spec planning/drafting), **Antigravity / Gemini** (implementation, tests, Docker, docs). Real bugs logged in `AI_LOG.md`:
1. Stage 1: `BuildBackendWarning` before `README.md` existed — created `README.md`.
2. Stage 1: Mental-arithmetic slip (`974.687059` vs `974.687053`) in initial CLI test — fixed to exact Decimal sum.
3. Stage 2: `from_dict` ignored `clean_price: null` alongside `yield` — fixed to check key presence.
4. Stage 2: Future-period filter checked `accrual_end > settlement_date` — fixed to `payment_date > settlement_date`.
5. Stage 3: Zero-coupon `ACT/ACT_ICMA` stub denominator used stub length instead of `(ref_s, ref_e)` — fixed.
6. Stage 3: Coupon-bond stub discounting divided by stub length instead of regular reference period — fixed (now matches QuantLib `< 1e-8`).
7. Stage 5: Missing `min_rate - 1bp <= -m` guard in zero-curve DV01 — added forward-diff fallback.
8. Stage 6: 28-digit Decimal ULP noise on constant-quantity elasticity (`[50, 50, 50]`) — added exact constant-quantity check.

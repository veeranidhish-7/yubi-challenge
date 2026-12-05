# Problem 1: High-Precision Bond Pricing Engine

- **Candidate Name**: Gondimalla Veera Nidhish
- **College & Roll Number**: VIT-AP University | 23BCE7421
- **Repository Link**: https://github.com/veeranidhish-7/yubi-challenge
- **Commit Hash**: `cdce16cebe6d6612a282f1ca3fbf1f1524a69f10`

## Problem Definition
Fixed-income pricing requires exact monetary arithmetic, unambiguous date-schedule conventions, and deterministic behaviour across serial and parallel runs. Binary floating-point (`float64`) introduces representation drift, while underspecified stub, end-of-month (EOM), and day-count rules cause silent valuation mismatches. The goal is a reproducible CLI engine supporting bullet, zero-coupon, and amortising bonds; yield, clean-price (YTM), and zero-curve valuation; risk sensitivities; curve bootstrapping; and separate log-log demand elasticity estimation.

## Solution Approach
We built a pure-Python 3.13.0 engine using 28-digit `decimal.Decimal` arithmetic and `ROUND_HALF_EVEN` 6-decimal output formatting. **Use case**: a fixed-income desk prices a portfolio of corporate and amortising bonds against a bootstrapped zero curve, computes DV01/duration for hedging, and runs `batch` pricing across worker processes with byte-identical audit outputs.

## User Interface Design
A deterministic JSON CLI (`bond-engine`) exposes `price`, `batch`, `bootstrap`, and `elasticity`:
1. User passes JSON via `--input` or stdin to `bond-engine <subcommand>`.
2. Strict parser rejects duplicate JSON keys, `NaN`/`Infinity`, non-string money/rates, extreme overflows, and unknown fields with exit code `2`.
3. Engine computes schedule, day-count fractions, and valuation/risk metrics in 28-digit `Decimal` (elasticity fits $\ln(Q)=\alpha+\varepsilon\ln(P)$).
4. Deterministic sorted-key JSON with 6-decimal `ROUND_HALF_EVEN` strings is written to `--output` or stdout.

## System Architecture & Technical Approach
- `models.py`: strict schema/domain validation (`BondInput`, `ZeroCurvePoint`, `AmortisationEvent`).
- `schedule.py`: backward generation from `maturity_date`, short first stubs (when `issue_date` is given), EOM snapping, and payment-only business-day adjustments (`UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`).
- `day_count.py`: `30/360_BOND_BASIS`, `ACT/365F`, `ACT/360`, and `ACT/ACT_ICMA`.
- `curve.py` & `bootstrap.py`: `ACT/365F` zero-rate linear interpolation, flat extrapolation, and sequential root-finding.
- `solver.py` & `pricing.py`: analytical-derivative Newton-Raphson YTM solver with bracketed bisection fallback:
  - Price & Accrued: $P_{\text{dirty}}=\sum CF_i\cdot DF(t_i)$, $DF(t)=(1+y/m)^{-mt}$ (periodic) or $e^{-yt}$ (continuous), $AI=N_{\text{out}}\cdot c\cdot\alpha(\text{start},\text{settle})$, $P_{\text{clean}}=P_{\text{dirty}}-AI$.
  - Duration & Convexity: $D_{\text{mac}}=\frac{\sum t_i PV_i}{P_{\text{dirty}}}$, $D_{\text{mod}}=\frac{D_{\text{mac}}}{1+y/m}$ ($D_{\text{mac}}$ if continuous); $C=\frac{\sum t_i(t_i+1/m)PV_i}{P_{\text{dirty}}(1+y/m)^2}$ ($\frac{\sum t_i^2 PV_i}{P_{\text{dirty}}}$ if continuous); central-difference DV01.
- `batch.py` & `elasticity.py`: `ProcessPoolExecutor` batching and log-log OLS estimator.

## Invariants, Concurrency & Edge Conditions
Property tests (Hypothesis) and unit tests verify:
- Higher yield strictly lowers price; `dirty_price = clean_price + accrued_interest`.
- `price -> yield -> price` round-trips within `1e-11`.
- Serial (`workers=1`) and parallel (`workers=4`) batches produce byte-identical JSON.
- 1,000 random `ACT/ACT_ICMA` bonds (including short stubs, EOM, leap days, and 100 YTM solves) cross-checked against QuantLib 1.44 yielded max differences of `1.155e-12` (accrued), `4.964e-11` (clean), `4.930e-11` (dirty), and `2.370e-15` (YTM).
- Edge cases tested: 1-day-to-maturity, leap-day settlements, negative yields, horizontal demand (`elasticity=0`), duplicate JSON keys, extreme overflows, and invalid inputs (`NaN`, negative face, maturity <= settlement).

## Empirical Benchmarks
Measured via `make bench` in Docker (`python:3.13.0-slim-bookworm`, Linux aarch64, 8 CPUs, `3.83 GiB` RAM, QuantLib `1.44`) on a synthetic mix (80% yield-priced, 20% YTM-solved, 2–11y maturities):
- **1x (500 bonds)**: Serial `584.87 bonds/s` (`0.8549s`, `p50=1.174ms`, `p95=3.912ms`, `p99=7.534ms`); Parallel (4 workers) `1973.19 bonds/s` (`0.2534s`).
- **10x (5,000 bonds)**: Serial `561.57 bonds/s` (`8.9037s`, `p50=1.246ms`, `p95=3.945ms`, `p99=7.578ms`); Parallel (4 workers) `1857.96 bonds/s` (`2.6911s`).

## Trade-Off Analysis & Scalability Limits
Using 28-digit `decimal.Decimal` instead of `float64`/NumPy avoids base-2 representation error on decimal coupons/prices and aligns with financial `ROUND_HALF_EVEN` rules, at the cost of ~1.2ms per-bond serial latency. At 10x load, the bottleneck is per-bond `Decimal` exponentiation/schedule construction and `ProcessPoolExecutor` pickling overhead (~3.3x speedup on 4 workers). **Proposed remedy (not implemented)**: batch-group bonds sharing schedules/curves and vectorize bulk screening in `float64`/NumPy, reserving `Decimal` for final audit pricing. For `ACT/365F`, `ACT/360`, EOM `30/360`, and day-31 `30/360` settlements, our engine follows Section 11's `(remaining/total + idx)/freq` rule rather than QuantLib's cumulative `yearFraction(settle, cf_date)`.

## AI Assistance Audit Log
Tools used: **Claude** (spec planning/drafting and post-implementation code review), **Antigravity / Gemini** (implementation, tests, Docker, docs). Real bugs logged in `AI_LOG.md`:
1. Stage 1: `BuildBackendWarning` before `README.md` existed — created `README.md`.
2. Stage 1: Mental-arithmetic slip (`974.687059` vs `974.687053`) in initial CLI test — fixed to exact Decimal sum.
3. Stage 2: `from_dict` ignored `clean_price: null` alongside `yield` — fixed to check key presence.
4. Stage 2: Future-period filter checked `accrual_end > settlement_date` — fixed to `payment_date > settlement_date`.
5. Stage 3: Zero-coupon `ACT/ACT_ICMA` stub denominator used stub length instead of `(ref_s, ref_e)` — fixed.
6. Stage 3: Coupon-bond stub discounting divided by stub length instead of regular reference period — fixed.
7. Stage 5: Missing `min_rate - 1bp <= -m` guard in zero-curve DV01 — added forward-diff fallback.
8. Stage 6: 28-digit Decimal ULP noise on constant-quantity elasticity — added exact constant-quantity check.
9. Claude Review: Omitted `issue_date` anchored at settlement, extreme-number overflows, and duplicate JSON keys — fixed with previous-coupon derivation, `ArithmeticError` -> `ValidationError` guards, and `object_pairs_hook`.

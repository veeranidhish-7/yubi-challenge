# Bond Pricing Engine — Stage-by-Stage Explanation

---

## Stage 1: Skeleton, Docker, Input Validation, and Fixed-Coupon Pricing from Yield

### What Was Built
- **Repository & Docker environment**: `pyproject.toml`, `requirements.lock` (all dependencies pinned including `QuantLib==1.44`, `pytest==9.2.0`, `hypothesis==6.170.28`), `Dockerfile` (pinned `python:3.13.0-slim-bookworm`), `Makefile`, `data/sample_bond.json`, `README.md`, `AI_LOG.md`, `SUBMISSION.md`, and `.gitignore`.
- **Strict input validation (`src/bond_engine/models.py`)**: Enforces Section 11 rules — money and rates must be JSON strings parsed to `Decimal`; unknown fields/values are rejected; `frequency` in `{0, 1, 2, 4, 12}` (`compounding_frequency` required for zero-coupon with `PERIODIC`); valid `day_count`, `business_day_convention`, `compounding`; `settlement_date < maturity_date`; `issue_date <= settlement_date`; `NaN`/`Infinity` rejected.
- **Fixed-coupon & zero-coupon pricing (`src/bond_engine/pricing.py`)**: Prices bullet bonds from `yield` on coupon-date settlements using 28-digit `Decimal` internal precision, no intermediate rounding, and `ROUND_HALF_EVEN` to 6 decimal places for output.
- **CLI (`src/bond_engine/cli.py`)**: Subcommands `price`, `batch`, `bootstrap`, `elasticity` (`price` active in Stage 1).

### Test Results
- **In Docker (`make docker-test`)**: **38 passed in 0.50s** on `python:3.13.0-slim-bookworm`.
- **Known-answer tests**: `974.69` (`8%`, 3y, `9%`), `1000.00` (`8%`, 3y, `8%`), `1026.24` (`8%`, 3y, `7%`), `826.45` (zero-coupon, 2y, `10%`) all passed.
- **Property tests (Hypothesis)**: Yield monotonicity (higher yield -> lower price) and deterministic byte-identical JSON output passed.

### What Was Unverified After Stage 1
- Stages 2–7 features (schedules, day counts, YTM/duration, zero curves, batch/elasticity, benchmarks).

### Plain-Language Explanation & Worked Example
A fixed-coupon bond promises regular interest payments (coupons) plus the original principal (face value) at maturity. Because a dollar in the future is worth less than a dollar today, each future cash flow is discounted back to the settlement date using the bond's yield. Summing those discounted cash flows gives the bond's price.

- **Worked Example (`data/sample_bond.json`)**: `face_value = "1000"`, `coupon_rate = "0.08"` (`80.000000`/yr), `frequency = 1`, `compounding = "PERIODIC"`, `compounding_frequency = 1`, `settlement_date = "2026-01-01"`, `maturity_date = "2029-01-01"`, `yield = "0.09"`.
  - `2027-01-01`: $80 / 1.09^1 = 73.394495$
  - `2028-01-01`: $80 / 1.09^2 = 67.334399$
  - `2029-01-01`: $(80 + 1000) / 1.09^3 = 833.958158$
  - **Total (`clean_price` and `dirty_price`)**: $73.394495 + 67.334399 + 833.958158 = \mathbf{974.687053}$ (rounds to `974.69` at 2 decimals).

---

## Stage 2: Cash-Flow Schedules, Stubs, End-of-Month Dates, and Business-Day Conventions

### What Was Built
- **Schedule generator (`src/bond_engine/schedule.py`)**:
  - Generates unadjusted accrual periods backward from `maturity_date` to `issue_date` (or `settlement_date` if `issue_date` is omitted).
  - Detects **short first stubs** automatically when `issue_date` does not land on the backward grid.
  - Enforces **end-of-month (EOM)** snapping: if `maturity_date` is the last day of its month, all unadjusted coupon dates snap to their month-ends (including Feb 28/29).
  - Applies **business-day conventions** (`UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`) using weekends (Sat/Sun) and `holidays`, adjusting **`payment_date` only** while keeping accrual periods unadjusted.
- **Pricing integration (`src/bond_engine/pricing.py`)**: Uses `generate_schedule()` to build future cash flows, excluding any coupon paid on or before `settlement_date`.

### Test Results
- **In Docker (`make docker-test`)**: **45 passed in 0.63s** (later expanded to **49 passed in 0.61s** after strict review).
- Verified regular semiannual schedules, short first stubs, EOM snapping across leap years, all 4 business-day conventions with holidays, payment-only adjustment, settlement-date coupon exclusion, `CONTINUOUS` compounding, and QuantLib cross-checks for regular fixed-coupon bonds.

### What Was Unverified After Stage 2
- Stages 3–7 features (day counts, accrued interest, YTM/duration, zero curves, batch/elasticity, benchmarks).

### Plain-Language Explanation & Worked Example
A bond's coupon schedule is built **backward from maturity** so regular coupon dates always line up with the maturity date. If the issue date falls between two grid dates, the first period is a **short first stub**. If a coupon date lands on a weekend or holiday, only the **cash payment date** moves according to the business-day rule—the interest accrual dates stay fixed.

- **Worked Example**: `issue_date = 2026-01-31`, `maturity_date = 2028-01-31`, `frequency = 1`, `business_day_convention = MODIFIED_FOLLOWING`.
  - Unadjusted accrual periods: `[2026-01-31, 2027-01-31)` and `[2027-01-31, 2028-01-31)`.
  - `2027-01-31` is a Sunday. `FOLLOWING` would be `2027-02-01` (a new month), so `MODIFIED_FOLLOWING` rolls back to Friday **`2027-01-29`** for `payment_date`, while Period 2 still accrues from unadjusted `2027-01-31` to `2028-01-31`.

---

## Stage 3: Day-Count Conventions and Accrued Interest

### What Was Built
- **Day-count engine (`src/bond_engine/day_count.py`)**:
  - `30/360_BOND_BASIS` (ISDA / US 30/360 Bond Basis: if `d1 == 31` -> `30`; if `d2 == 31` and `d1 == 30` -> `30`).
  - `ACT/365F` (`actual_days / 365`).
  - `ACT/360` (`actual_days / 360`).
  - `ACT/ACT_ICMA` (`actual_days / (frequency * ref_period_days)` using the notional regular reference period for stubs).
- **Accrued interest & mid-period pricing (`src/bond_engine/pricing.py`, `src/bond_engine/models.py`)**:
  - Computes `accrued_interest` from the current period's `accrual_start` to `settlement_date`.
  - Discounts mid-period settlements using Section 11's rule: `(remaining_dcf / total_dcf + k) / frequency` (using `(ref_s0, ref_e0)` for stubs).
  - Computes `clean_price = dirty_price - accrued_interest` with 28-digit `Decimal` precision and outputs `accrued_interest` and `day_count_fraction` rounded to 6 decimals (`ROUND_HALF_EVEN`).

### Test Results
- **In Docker (`make docker-test`)**: **65 passed in 0.85s** (expanded to **70 passed in 0.73s** after strict review).
- **Section 5 known answers**: `1 Jan 2026 to 1 Jul 2026` -> `30/360_BOND_BASIS = 0.5`, `ACT/365F = 181/365`, `ACT/360 = 181/360`, `ACT/ACT_ICMA = 0.5`.
- **Property test (Hypothesis)**: `dirty_price == clean_price + accrued_interest` across random dates, frequencies, coupons, yields, and all 4 day-count conventions.
- **QuantLib cross-check**: `accrued_interest` matches QuantLib to `< 1e-8` across all 4 day-count conventions (including stubs and EOM), and `clean_price`/`dirty_price` match QuantLib to `< 1e-8` for `ACT/ACT_ICMA` (including stubs) and regular non-EOM `30/360_BOND_BASIS`.

### What Was Unverified After Stage 3
- Stages 4–7 features (YTM solver, duration/convexity/DV01, zero curves, batch/elasticity, benchmarks).

### Plain-Language Explanation & Worked Example
When you buy a bond between two coupon dates, the seller has already earned part of the next coupon (**accrued interest**). The total cash you pay is the **dirty price** (present value of all future cash flows), and the quoted market price excluding accrued interest is the **clean price** (`clean = dirty - accrued`). **Day-count conventions** define exactly how we measure the fraction of a year between two dates.

- **Worked Example**: Face = `1000`, coupon = `8%`, `frequency = 1`, `issue_date = 2026-01-01`, `settlement_date = 2026-07-01`, `maturity_date = 2028-01-01`, `day_count = 30/360_BOND_BASIS`, `yield = 8%`.
  - Accrued fraction (`2026-01-01` to `2026-07-01`): `180 / 360 = 0.5`.
  - **Accrued interest**: `1000 * 0.08 * 0.5 = 40.000000`.
  - Remaining fraction of period: `0.5`, so cash flows at `2027-01-01` (`80`) and `2028-01-01` (`1080`) are discounted by `0.5` and `1.5` years at `8%`:
    - `dirty_price` = $80 / 1.08^{0.5} + 1080 / 1.08^{1.5} = 1039.230485$
    - `clean_price` = $1039.230485 - 40.000000 = \mathbf{999.230485}$.

---

## Stage 4: Yield-to-Maturity Solver, Duration, Convexity, and DV01

### What Was Built
- **YTM Solver (`src/bond_engine/solver.py`)**: Safeguarded Newton-Raphson solver using the analytical derivative $dP/dy$ with automatic bracket expansion (`[y_low, y_high]`) and bisection fallback whenever a Newton step leaves the bracket. Handles par, discount, premium, negative-yield, zero-coupon, and mid-period bonds.
- **Risk Metrics (`src/bond_engine/pricing.py`, `src/bond_engine/models.py`)**:
  - **Macaulay duration**: $\frac{\sum t_i \cdot PV_i}{P_{\text{dirty}}}$
  - **Modified duration**: $\frac{D_{\text{Mac}}}{1 + y/m}$ for `PERIODIC` compounding ($D_{\text{Mac}}$ for `CONTINUOUS`).
  - **Convexity**: $\frac{\sum t_i (t_i + 1/m) PV_i}{P_{\text{dirty}}(1 + y/m)^2}$ for `PERIODIC` ($\frac{\sum t_i^2 PV_i}{P_{\text{dirty}}}$ for `CONTINUOUS`).
  - **DV01**: Positive central difference $(P(y - 1\text{bp}) - P(y + 1\text{bp})) / 2$ per Section 11.
- **CLI & Input (`src/bond_engine/models.py`, `src/bond_engine/cli.py`)**: `price` now accepts `clean_price` (solving and outputting `yield`) as well as `yield`.

### Test Results
- **In Docker (`make docker-test`)**: **80 passed in 1.00s** (expanded to **82 passed in 0.90s** after strict review).
- **Section 5 known answers**: `8%, 3 years, yield 9%` -> Macaulay duration `2.780316` (`~2.780`), modified duration `2.550748` (`~2.551`).
- **YTM known answers**: `974.687053 -> 0.090000`, `1000.000000 -> 0.080000`, `1026.243172 -> 0.070000`, `826.446281` (zero-coupon) `-> 0.100000`, plus negative-yield solve and bisection-fallback verification.
- **Property test (Hypothesis)**: `Price -> yield -> price` round-trip recovers `y` within `1e-11` and `clean_price` within `1e-10`.
- **QuantLib cross-check**: Macaulay duration (`< 1e-8`), modified duration (`< 1e-8`), convexity (`< 1e-6`), and `bondYield` (`< 1e-8`) all match QuantLib.

### What Was Unverified After Stage 4
- Stages 5–7 features (zero curves, bootstrapping, amortising bonds, batch/elasticity, benchmarks).

### Plain-Language Explanation & Worked Example
- **Duration** measures how sensitive a bond's price is to interest-rate changes (roughly the weighted-average time until you receive your cash flows). **Convexity** captures the curvature of the price-yield curve. **DV01** is the exact dollar price change for a 1-basis-point (`0.01%`) drop in yield.
- **YTM Solver**: Given a market `clean_price`, the solver finds the exact yield `y` whose discounted cash flows match `clean_price + accrued_interest`, using Newton-Raphson for fast convergence and bisection as a safety net.

- **Worked Example (`data/sample_bond.json`: Face 1000, 8%, 3 years, yield 9%)**:
  - Present values: $PV_1 = 73.394495$, $PV_2 = 67.334399$, $PV_3 = 833.958158$, total $P = 974.687053$.
  - **Macaulay duration**: $(1 \cdot 73.394495 + 2 \cdot 67.334399 + 3 \cdot 833.958158) / 974.687053 = \mathbf{2.780316}$ years.
  - **Modified duration**: $2.780316 / 1.09 = \mathbf{2.550748}$.
  - **DV01**: $(P(0.0899) - P(0.0901)) / 2 = \mathbf{0.248618}$.

---

## Stage 5: Zero Curve, Interpolation, Bootstrapping, and Amortising Bonds

### What Was Built
- **Zero Curve (`src/bond_engine/curve.py`)**: Evaluates zero rates at `ACT/365F` time from `settlement_date` using **linear interpolation on zero rates** between curve points and **flat extrapolation** outside the min/max tenors (per Section 11). Supports `PERIODIC` and `CONTINUOUS` compounding, with parallel-shift (`±1bp`) DV01, effective modified duration, and convexity.
- **Amortising Bonds (`src/bond_engine/models.py`, `src/bond_engine/pricing.py`)**: Supports `amortisation` schedules (`[{date, principal}]`), verifying every date is a coupon date and principals sum to `face_value`. Coupons and accrued interest accrue strictly on **outstanding principal** after prior repayments.
- **Bootstrapping (`src/bond_engine/bootstrap.py`, `src/bond_engine/cli.py`)**: Implements `bootstrap` CLI subcommand (`bootstrap_zero_curve`), sorting unique-maturity instruments shortest-first and solving each maturity's zero rate sequentially so the resulting curve reprices every input bond to `< 1e-10`.

### Test Results
- **In Docker (`make docker-test`)**: **90 passed in 0.92s**.
- **Zero curve**: Verified linear interpolation (`2.0y` midpoint -> `0.05`) and flat extrapolation (`0.5y -> 0.04`, `5.0y -> 0.06`).
- **Amortising bonds**: Verified par amortising bond (`500` at Y1, `500` at Y2, `10%` coupon -> cash flows `600.00`, `550.00`, price `1000.00`), mid-period accrued interest on remaining principal (`600 * 10% * 0.5 = 30`), and rejection of non-coupon amortisation dates or mismatched principal sums.
- **Bootstrapping**: Verified unsorted input instruments are sorted shortest-first and the bootstrapped curve reproduces every instrument's `clean_price` within `1e-10`, plus CLI `bootstrap` subcommand and duplicate-maturity rejection.

### What Is Still Unverified
- Stages 6–7: `batch` pricing, `elasticity` log-log regression with uncertainty, 1000-bond QuantLib cross-check, benchmarks, and final `SUBMISSION.md`.

### Plain-Language Explanation & Worked Example
- **Zero Curve**: Instead of discounting all cash flows with a single yield, a zero curve assigns a different interest rate to each maturity and draws straight lines between them (flat outside the endpoints).
- **Bootstrapping**: Starting from the shortest bond and moving outward, we solve for each maturity's zero rate one by one so that every bond's discounted cash flows match its market price.
- **Amortising Bond**: Instead of repaying all principal at maturity, principal is paid back in scheduled chunks; each coupon is calculated only on the principal still outstanding.

- **Worked Example (Amortising Bond)**: `face_value = "1000"`, `coupon_rate = "0.10"`, `frequency = 1`, 2 years (`2026-01-01` to `2028-01-01`), `amortisation = [{"date": "2027-01-01", "principal": "500"}, {"date": "2028-01-01", "principal": "500"}]`, `yield = "0.10"`.
  - `2027-01-01`: Outstanding = `1000` -> coupon = `100`, principal = `500`, total CF = **`600.000000`**.
  - `2028-01-01`: Outstanding = `500` -> coupon = `50`, principal = `500`, total CF = **`550.000000`**.
  - **Price at `10%` yield**: $600 / 1.10 + 550 / 1.10^2 = 545.454545 + 454.545455 = \mathbf{1000.000000}$.

---

## Stage 6: Batch Pricing, Price Elasticity of Demand, and Benchmarks

### What Was Built
- **Batch Pricing (`src/bond_engine/batch.py`, `src/bond_engine/cli.py`)**: Implements `price_batch(bonds, workers)` and the `batch` CLI subcommand (`--workers N`), supporting serial (`workers=1`) and `ProcessPoolExecutor` parallel execution (`workers > 1`) with deterministic, byte-identical JSON output.
- **Price Elasticity of Demand (`src/bond_engine/elasticity.py`, `src/bond_engine/cli.py`)**: Separate from bond duration; fits the log-log OLS model $\ln(Q_i) = \alpha + \varepsilon \ln(P_i) + u_i$ in 28-digit `Decimal` precision, reporting `elasticity`, `standard_error`, `intercept`, `r_squared`, and `n_observations`. Rejects `< 3` pairs, non-positive values, and identical prices. Sample data in `data/sample_elasticity.json` is explicitly labeled `SYNTHETIC_SAMPLE_DATA`.
- **Benchmarks (`src/bond_engine/benchmark.py`, `Makefile`)**: One-command reproducible benchmark (`make bench` / `make docker-bench`) measuring 1x (500 bonds) and 10x (5,000 bonds) loads, throughput (bonds/sec), p50/p95/p99 latency, and full environment metadata.

### Test & Benchmark Results (in Docker)
- **In Docker (`make docker-test`)**: **99 passed in 1.13s** (including serial-vs-parallel byte-identical batch output, exact power-law elasticity recovery, validation errors, and CLI tests).
- **In Docker (`make docker-bench`)** on Python `3.13.0`, `Linux-6.12.76-linuxkit-aarch64`, 8 CPUs, `3.83 GiB` RAM, `QuantLib 1.44`:
  - **1x (500 bonds)**: Serial `583.17 bonds/s` (`p50 = 1.227 ms`, `p95 = 3.8986 ms`, `p99 = 7.6002 ms`); Parallel (4 workers) `1920.68 bonds/s` (`0.2603s`).
  - **10x (5000 bonds)**: Serial `559.20 bonds/s` (`p50 = 1.2607 ms`, `p95 = 3.965 ms`, `p99 = 7.665 ms`); Parallel (4 workers) `1765.96 bonds/s` (`2.8313s`).

### What Is Still Unverified
- Stage 7: 1000-bond random QuantLib cross-check (with largest-difference report), edge-case sweep, clean Docker build, and final `SUBMISSION.md` (<= 800 words).

### Plain-Language Explanation & Worked Example
- **Batch Pricing**: Prices a list of bonds either one-by-one or across multiple CPU cores, always returning results in the exact input order so the JSON output is byte-identical.
- **Price Elasticity of Demand**: Measures how sensitive buyer demand is to price changes ($\varepsilon = \%\Delta Q / \%\Delta P$). By taking natural logs of `(price, quantity)` pairs and fitting a straight line, the slope $\varepsilon$ is the elasticity and the regression standard error measures its uncertainty.

- **Worked Example (Exact Power-Law Elasticity)**:
  - Observations: `(10, 10)`, `(20, 2.5)`, `(40, 0.625)` (where $Q = 1000 \cdot P^{-2}$).
  - Log-log regression fits $\ln(Q) = \ln(1000) - 2 \cdot \ln(P)$, returning `elasticity = "-2.000000"`, `standard_error = "0.000000"`, `r_squared = "1.000000"`.

---

## Stage 7: Edge Cases, 1,000-Bond QuantLib Cross-Check, Clean Docker Build, and Documents

### What Was Built
- **1,000-Bond QuantLib Cross-Check & Edge Cases (`tests/test_stage7_quantlib_1000_and_edges.py`)**:
  - Cross-checked 1,000 random `ACT/ACT_ICMA` bonds (varying face `100`–`10000`, coupon `0%`–`15%`, frequencies `{1, 2, 4, 12}`, yields `0.5%`–`18%`, short first stubs, EOM leap-year schedules, and mid-period settlements, plus 100 YTM solves) against QuantLib `1.44`.
  - Added edge-case tests for 1-day-to-maturity settlement, leap-day (`2028-02-29`) settlement, and `0%` YTM.
- **Documentation (`README.md`, `SUBMISSION.md`, `Explanation.md`)**:
  - Finalized `README.md` (architecture, data flow, run/test/benchmark commands, limitations).
  - Finalized `SUBMISSION.md` under 800 words with all required Section 9 headings, placeholders for personal details, real benchmark numbers, and real `AI_LOG.md` entries.

### Test Results (in Docker)
- **In Docker (`make docker-test`)**: **103 passed in 2.51s**.
- **1,000-bond QuantLib `1.44` max differences**:
  - `max_accrued_diff = 1.155e-12`
  - `max_clean_diff = 4.964e-11`
  - `max_dirty_diff = 4.930e-11`
  - `max_ytm_diff = 2.370e-15`

### What Is Still Unverified
- Personal candidate fields in `SUBMISSION.md` (`Candidate Name`, `College & Roll Number`, `Repository Link`, `Commit Hash`) are left as placeholders for the user to fill in.

### Plain-Language Explanation & Worked Example
In Stage 7 we stress-tested the engine against an independent industry library (QuantLib) across 1,000 randomized bonds—including leap years, short stubs, month-end schedules, and mid-period settlements—to prove our `Decimal` math agrees to ~11+ decimal places (`< 5e-11`).

- **Worked Example (1-Day-to-Maturity Edge Case)**:
  - `face_value = "1000"`, `coupon_rate = "0.06"`, `frequency = 2`, `issue_date = 2026-01-01`, `settlement_date = 2026-06-30`, `maturity_date = 2026-07-01`, `day_count = ACT/365F`, `yield = "0.05"`.
  - Even with only 1 day remaining, `dirty_price = clean_price + accrued_interest` holds identically and the final coupon + principal cash flow is discounted cleanly.

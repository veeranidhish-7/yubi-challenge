# Spec: High-Precision Bond Pricing Engine (Yubi Problem 1)

## 0. Rules for the agent
- Work one stage at a time. After each stage: run all tests, show the real output, commit, then STOP and wait for me.
- Never weaken, skip or delete a test, or change an expected value, to make it pass. If you think an expected value is wrong, show the working and ask.
- No hardcoded answers or lookup tables for test inputs.
- Never invent benchmark numbers or results. Report only what you ran.
- Record every real bug or wrong assumption you made in `AI_LOG.md` (what, how found, fix).
- Hard deadline: Sunday 5:00 PM IST. Final commit by 3:30 PM. A smaller correct engine beats a large broken one.

## 1. Goal
A deterministic, fast bond pricing engine with a command-line interface.

Input (JSON): face value, coupon rate, frequency, issue date, maturity date, settlement date, day count, business-day convention, holiday list, and either a yield or a zero curve. State the compounding convention.

Output (JSON): clean price, dirty price, accrued interest, cash-flow table (date, amount, day-count fraction, discount factor, present value), Macaulay duration, modified duration, convexity, DV01.

## 2. Stack
Python, `decimal` for money and rounding, NumPy only where a benchmark shows it helps, pytest, Hypothesis, QuantLib (tests only), Docker. Pin exact versions of all dependencies, including indirect ones, and pin the base image.

## 3. Repository
`README.md`, `SUBMISSION.md`, `AI_LOG.md`, `Dockerfile`, `Makefile`, `pyproject.toml`, lockfile, `src/`, `tests/`, `data/` (sample inputs).
`make run` must build and run end to end on sample data in under 3 minutes.

## 4. Stages
1. Skeleton, Docker, input validation, fixed-coupon price from yield.
2. Cash-flow schedules, stubs, end-of-month dates, business-day conventions.
3. Day counts: 30/360 (name the variant), Actual/365 Fixed, Actual/360, Actual/Actual (name the variant). Accrued interest.
4. Yield-to-maturity solver (safe bracketed fallback), duration, convexity, DV01.
5. Zero curve, interpolation (document it), bootstrapping. Zero-coupon and amortising bonds.
6. Batch pricing, price elasticity of demand, benchmarks.
7. Edge cases, clean Docker build, documents.

If time runs short, cut from stage 5 and list the cut as a limitation. Price elasticity is in the problem statement, so keep it.

## 5. Known answers (must be tests)
Face 1000, annual coupon and compounding, whole periods:
- 8%, 3 years, yield 9% -> 974.69
- 8%, 3 years, yield 8% -> 1000.00
- 8%, 3 years, yield 7% -> 1026.24
- zero coupon, 2 years, yield 10% -> 826.45
- 8%, 3 years, yield 9% -> Macaulay duration about 2.780, modified about 2.551

1 Jan 2026 to 1 Jul 2026:
- 30/360 -> 0.5
- Actual/365 Fixed -> 181/365
- Actual/360 -> 181/360

## 6. Invariants (property tests)
- Higher yield gives a lower price (positive future cash flows).
- Dirty price = clean price + accrued interest.
- Price -> yield -> price returns the original within a stated tolerance.
- Same input gives byte-identical output, serial or parallel.
- Bad input (negative face, maturity before settlement, unknown convention, NaN) gives a clear error.
- Cross-check at least 1000 random bonds against QuantLib with matching conventions. Report the largest difference and explain any mismatch.

## 7. Elasticity
Elasticity = % change in quantity demanded / % change in price. No real demand data is given, so accept (price, quantity) data as input, fit a log-log model, and report the estimate with its uncertainty. Label any sample data as synthetic. Keep this separate from duration.

## 8. Benchmarks
Bonds per second, p50/p95/p99 latency, 10x load. Record CPU, RAM, versions and dataset. Provide one command to reproduce.

## 9. Documents
- README: architecture, flow, one run command, test command, limitations.
- SUBMISSION.md: at most 800 words, with these headings: header (problem number and title, candidate name, college and roll number, repo link, commit hash); Problem Definition; Solution Approach with use case; User Interface Design; System Architecture & Technical Approach; Invariants, Concurrency & Edge Conditions; Empirical Benchmarks; Trade-Off Analysis & Scalability Limits; AI Assistance Audit Log.
- Leave personal fields as clear placeholders for me.
- The AI log must use only real entries from AI_LOG.md and list every AI tool used (including those used to plan and write this spec: Claude).

## 10. After each stage, tell me
What was built, test results, what is still unverified, and a plain-language explanation with one worked example so I can defend it live. Store this all in an explanation file named Explanation.md

## 11. Clarifications (these override earlier sections if they conflict)

### Input
- Exactly one of `yield`, `clean_price`, `zero_curve`. If `clean_price` is given, solve and output `yield`.
- Rates are decimals (0.08 means 8%). Money and rates are JSON strings, parsed to Decimal.
- Prices are in currency per bond of the original face value.
- Dates: YYYY-MM-DD.
- `frequency`: 1, 2, 4, 12, or 0 (zero coupon).
- `compounding`: PERIODIC or CONTINUOUS. `compounding_frequency` defaults to `frequency`; for zero coupon with PERIODIC it is required.
- `day_count`: 30/360_BOND_BASIS, ACT/365F, ACT/360, ACT/ACT_ICMA.
- `business_day_convention`: UNADJUSTED, FOLLOWING, MODIFIED_FOLLOWING, PRECEDING.
- `holidays`: list of dates; Saturday and Sunday are non-business days.
- Unknown fields or values are errors.

### Conventions
- Generate schedules backward from maturity; default is a short first stub. If maturity is month-end, coupon dates are month-end.
- Business-day adjustment moves payment dates only, not accrual periods.
- Settlement must be on or after issue and before maturity. A coupon paid on the settlement date is excluded.
- Yield discounting between coupon dates uses the fraction of the current period remaining plus whole periods.
- Zero curve: list of {tenor_years, rate}; time is ACT/365F from settlement; linear interpolation on zero rates; flat extrapolation.
- DV01 is positive: (P(y - 1bp) - P(y + 1bp)) / 2.

### Amortisation and bootstrapping
- `amortisation`: list of {date, principal}. Dates must be coupon dates and principal must sum to face value. Coupons accrue on outstanding principal. Omit for bullet bonds.
- Bootstrap input: list of {maturity_date, face_value, coupon_rate, frequency, day_count, clean_price}, plus settlement_date and compounding. Unique maturities, solved shortest first.

### Output
- Money and rates are strings with 6 decimals, ROUND_HALF_EVEN. Do not round intermediate values.
- Omit fields not yet implemented. Never output placeholder zeros.
- Stage 1 supports only yield input, bullet bonds and settlement on coupon dates. Reject anything else clearly.

### CLI
- Subcommands: `price`, `batch`, `bootstrap`, `elasticity`.
- `elasticity` takes a file of (price, quantity) pairs; needs at least 3 positive pairs with differing prices.

### Environment
- Python 3.13.0, pinned. Confirm all dependencies, including QuantLib, install in the Docker build.
- Run `git init`, add `.gitignore`, and commit after each stage.
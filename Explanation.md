# Stage 2 Explanation

## What Was Built
- **Schedule generator (`src/bond_engine/schedule.py`)**:
  - Generates unadjusted accrual periods backward from `maturity_date` to `issue_date` (or `settlement_date` if `issue_date` is omitted).
  - Detects **short first stubs** automatically when `issue_date` does not land on the backward grid.
  - Enforces **end-of-month (EOM)** snapping: if `maturity_date` is the last day of its month, all unadjusted coupon dates snap to their month-ends (including Feb 28/29).
  - Applies **business-day conventions** (`UNADJUSTED`, `FOLLOWING`, `MODIFIED_FOLLOWING`, `PRECEDING`) using weekends (Sat/Sun) and `holidays`, adjusting **`payment_date` only** while keeping accrual periods unadjusted.
- **Pricing integration (`src/bond_engine/pricing.py`)**:
  - Uses `generate_schedule()` to build future cash flows, excluding any coupon paid on or before `settlement_date`, and emits adjusted `payment_date`s in `cash_flows`.

## Test Results
- **In Docker (`make docker-test`)**: **45 passed** (see real output below).
- New Stage 2 tests (`tests/test_schedule_stage2.py`):
  - Regular semiannual schedule generation.
  - Short first stub generated backward from maturity.
  - EOM snapping across months and leap years (`2026-02-28` -> `2026-08-31` -> `2027-02-28` -> `2027-08-31` -> `2028-02-29`).
  - `UNADJUSTED`, `FOLLOWING`, `PRECEDING`, `MODIFIED_FOLLOWING` (including month-boundary rollback on `2026-01-31` Saturday -> `2026-01-30` Friday) and custom holidays.
  - Verification that business-day adjustment moves `payment_date` only, leaving `accrual_start`/`accrual_end` unadjusted.
  - Verification that a coupon paid on `settlement_date` is excluded from pricing.
  - Hypothesis property test verifying schedule contiguity, valid business-day `payment_date`s, and stub-only-first invariant.

## What Is Still Unverified
- Stages 3–7 features: day-count fractions (`30/360_BOND_BASIS`, `ACT/365F`, `ACT/360`, `ACT/ACT_ICMA`), accrued interest, mid-period discounting, stub coupon amounts, YTM solver, duration/convexity/DV01, zero curves, amortising bonds, QuantLib 1000-bond cross-check, `batch`, `bootstrap`, `elasticity`, and benchmarks.

## Plain-Language Explanation & Worked Example
A bond's coupon schedule is built **backward from maturity** so that regular coupon dates always line up with the final maturity date. If the issue date falls in between two regular dates, the first period is shorter than normal (a **short first stub**). If a coupon date lands on a weekend or holiday, only the **cash payment date** moves according to the business-day rule—the interest accrual dates stay fixed.

### Worked Example
- **Inputs**: `issue_date = 2026-01-31`, `maturity_date = 2028-01-31`, `frequency = 1`, `business_day_convention = MODIFIED_FOLLOWING`.
- **Unadjusted accrual periods** (backward from `2028-01-31`):
  - Period 1: `2026-01-31` to `2027-01-31`
  - Period 2: `2027-01-31` to `2028-01-31`
- **Business-day adjustment**:
  - `2027-01-31` is a Sunday. `FOLLOWING` would be `2027-02-01` (February—a new month), so `MODIFIED_FOLLOWING` rolls back to Friday **`2027-01-29`** for `payment_date`.
  - Period 2 still accrues from unadjusted **`2027-01-31`** to `2028-01-31`.

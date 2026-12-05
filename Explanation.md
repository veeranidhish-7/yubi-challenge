# Stage 3 Explanation

## What Was Built
- **Day-count engine (`src/bond_engine/day_count.py`)**:
  - `30/360_BOND_BASIS` (ISDA / US 30/360 Bond Basis: if `d1 == 31` -> `30`; if `d2 == 31` and `d1 == 30` -> `30`).
  - `ACT/365F` (`actual_days / 365`).
  - `ACT/360` (`actual_days / 360`).
  - `ACT/ACT_ICMA` (`actual_days / (frequency * ref_period_days)` using the notional regular reference period for stubs).
- **Accrued interest & mid-period pricing (`src/bond_engine/pricing.py`, `src/bond_engine/models.py`)**:
  - Computes `accrued_interest` from the current period's `accrual_start` to `settlement_date`.
  - Computes each period's `day_count_fraction` and coupon amount.
  - Discounts mid-period settlements using Section 11's rule: `(remaining_dcf / total_dcf + k) / frequency` (fraction of the current period remaining plus whole periods).
  - Computes `clean_price = dirty_price - accrued_interest` with full 28-digit `Decimal` precision and outputs `accrued_interest` and `day_count_fraction` rounded to 6 decimals (`ROUND_HALF_EVEN`).

## Test Results
- **In Docker (`make docker-test`)**: **65 passed** (see real output below).
- **Section 5 known answers**: `1 Jan 2026 to 1 Jul 2026` -> `30/360_BOND_BASIS = 0.5`, `ACT/365F = 181/365`, `ACT/360 = 181/360`, `ACT/ACT_ICMA = 0.5`.
- **Property test (Hypothesis)**: `dirty_price == clean_price + accrued_interest` across random dates, frequencies, coupons, yields, and all 4 day-count conventions.
- **QuantLib cross-check**: `accrued_interest` matches QuantLib to `< 1e-8` across all 4 day-count conventions (including short stubs and EOM schedules), and `clean_price` / `dirty_price` match QuantLib to `< 1e-8` for `ACT/ACT_ICMA` and regular `30/360_BOND_BASIS`. (For `ACT/365F`, `ACT/360`, EOM `30/360`, and stubs, QuantLib discounts using cumulative `yearFraction(settle, cf_date)` rather than Section 11's `(remaining/total + idx)/freq`.)

## What Is Still Unverified
- Stages 4–7: YTM solver (`clean_price` input), Macaulay/modified duration, convexity, DV01, zero curves, amortising bonds, 1000-bond QuantLib cross-check, `batch`, `bootstrap`, `elasticity`, and benchmarks.

## Plain-Language Explanation & Worked Example
When you buy a bond between two coupon dates, the seller has already earned part of the next coupon. That earned portion is **accrued interest**. The total cash you pay is the **dirty price** (present value of all future cash flows), and the quoted market price excluding accrued interest is the **clean price** (`clean = dirty - accrued`). **Day-count conventions** define exactly how we measure the fraction of a year between two dates.

### Worked Example
- **Inputs**: Face = `1000`, coupon = `8%`, `frequency = 1` (annual), `issue_date = 2026-01-01`, `settlement_date = 2026-07-01`, `maturity_date = 2028-01-01`, `day_count = 30/360_BOND_BASIS`, `yield = 8%`.
- **Accrued fraction** (`2026-01-01` to `2026-07-01` under `30/360_BOND_BASIS`): `180 / 360 = 0.5`.
- **Accrued interest**: `1000 * 0.08 * 0.5 = 40.000000`.
- **Remaining fraction of current period**: `0.5 / 1.0 = 0.5`, so cash flows at `2027-01-01` (`80`) and `2028-01-01` (`1080`) are discounted by `0.5` and `1.5` years at `8%`:
  - `dirty_price` = $80 / 1.08^{0.5} + 1080 / 1.08^{1.5} = 1039.230485$
  - `clean_price` = $1039.230485 - 40.000000 = \mathbf{999.230485}$.

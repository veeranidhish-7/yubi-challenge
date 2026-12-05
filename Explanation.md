# Stage 5 Explanation

## What Was Built
- **Zero Curve (`src/bond_engine/curve.py`)**: Evaluates zero rates at `ACT/365F` time from `settlement_date` using **linear interpolation on zero rates** between curve points and **flat extrapolation** outside the min/max tenors (per Section 11). Supports `PERIODIC` and `CONTINUOUS` compounding, with parallel-shift (`±1bp`) DV01, effective modified duration, and convexity.
- **Amortising Bonds (`src/bond_engine/models.py`, `src/bond_engine/pricing.py`)**: Supports `amortisation` schedules (`[{date, principal}]`), verifying every date is a coupon date and principals sum to `face_value`. Coupons and accrued interest accrue strictly on **outstanding principal** after prior repayments.
- **Bootstrapping (`src/bond_engine/bootstrap.py`, `src/bond_engine/cli.py`)**: Implements `bootstrap` CLI subcommand (`bootstrap_zero_curve`), sorting unique-maturity instruments shortest-first and solving each maturity's zero rate sequentially so the resulting curve reprices every input bond to `< 1e-10`.

## Test Results
- **In Docker (`make docker-test`)**: **90 passed** (see real output below).
- **Zero curve**: Verified linear interpolation (`2.0y` midpoint -> `0.05`) and flat extrapolation (`0.5y -> 0.04`, `5.0y -> 0.06`).
- **Amortising bonds**: Verified par amortising bond (`500` at Y1, `500` at Y2, `10%` coupon -> cash flows `600.00`, `550.00`, price `1000.00`), mid-period accrued interest on remaining principal (`600 * 10% * 0.5 = 30`), and rejection of non-coupon amortisation dates or mismatched principal sums.
- **Bootstrapping**: Verified unsorted input instruments are sorted shortest-first and the bootstrapped curve reproduces every instrument's `clean_price` within `1e-10`, plus CLI `bootstrap` subcommand and duplicate-maturity rejection.

## What Is Still Unverified
- Stages 6–7: `batch` pricing, `elasticity` log-log regression with uncertainty, 1000-bond QuantLib cross-check, benchmarks, and final `SUBMISSION.md`.

## Plain-Language Explanation & Worked Example
- **Zero Curve**: Instead of discounting all cash flows with a single yield, a zero curve assigns a different interest rate to each maturity (e.g., 1-year rate `5%`, 3-year rate `7%`) and draws straight lines between them (flat outside the endpoints).
- **Bootstrapping**: Starting from the shortest bond and moving outward, we solve for each maturity's zero rate one by one so that every bond's discounted cash flows match its market price.
- **Amortising Bond**: Instead of repaying all principal at maturity, principal is paid back in scheduled chunks; each coupon is calculated only on the principal still outstanding.

### Worked Example (Amortising Bond)
- **Inputs**: `face_value = "1000"`, `coupon_rate = "0.10"`, `frequency = 1`, 2 years (`2026-01-01` to `2028-01-01`), `amortisation = [{"date": "2027-01-01", "principal": "500"}, {"date": "2028-01-01", "principal": "500"}]`, `yield = "0.10"`.
- **Year 1 (`2027-01-01`)**: Outstanding = `1000` -> coupon = `100`, principal = `500`, total CF = **`600.000000`**.
- **Year 2 (`2028-01-01`)**: Outstanding = `500` -> coupon = `50`, principal = `500`, total CF = **`550.000000`**.
- **Price at `10%` yield**: $600 / 1.10 + 550 / 1.10^2 = 545.454545 + 454.545455 = \mathbf{1000.000000}$.

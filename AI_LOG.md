# AI Assistance & Bug Log

## AI Tools Used
- **Claude**: Used to plan and draft `Spec.md`.
- **Antigravity (Gemini)**: Used to implement the codebase, tests, Docker setup, and documentation stage by stage.

## Real Bugs & Wrong Assumptions Log
| Stage | What | How Found | Fix |
|---|---|---|---|
| 1 | `pip install --no-deps -e .` emitted a `BuildBackendWarning` because `pyproject.toml` referenced `README.md` before `README.md` was created. | Observed during local editable install verification. | Created `README.md` before committing Stage 1. |
| 1 | Initial `test_cli_price_sample_bond` asserted `"974.687059"` instead of `"974.687053"` due to a mental-arithmetic rounding slip on the 6th decimal place of `80/1.09 + 80/1.09^2 + 1080/1.09^3`. | Caught immediately when running `pytest` after switching output formatting to 6 decimals per Section 11. | Updated test assertion to the exact Decimal sum `"974.687053"`. |
| 2 | `BondInput.from_dict()` ignored `"clean_price": null` or `"zero_curve": null` when `"yield"` was also present, instead of enforcing "exactly one of yield, clean_price, zero_curve". | Found during strict Stage 2 examiner review against Section 11. | Changed quote key check from `k in data and data[k] is not None` to `k in data`. |
| 2 | `price_bond_from_yield()` filtered future periods using `p.accrual_end > settlement_date and p.payment_date > settlement_date`, which could prematurely drop an unpaid coupon whose `accrual_end` fell on a weekend before `settlement_date` while `payment_date` rolled forward. | Found during strict Stage 2 examiner review against Section 11 ("A coupon paid on the settlement date is excluded"). | Changed filter to `p.payment_date > bond.settlement_date`. |
| 3 | Zero-coupon pricing with `ACT/ACT_ICMA` and mid-year `settlement_date` computed `tot = year_fraction(first_p.accrual_start, first_p.accrual_end, ...)` where `first_p.accrual_start == settlement_date`, causing `rem / tot == 1` regardless of remaining days. | Found during strict Stage 3 examiner review. | Changed `tot` to use the notional regular reference period `(ref_s, ref_e)`. |
| 3 | Stub-period discounting in `price_bond_from_yield()` divided `remaining_dcf` by the stub's own `total_dcf` (and set `w = 1` when settled on `issue_date`), discounting a short first stub as if it were a full regular period. | Found during strict Stage 3 examiner review and QuantLib `ACT/ACT_ICMA` stub comparison. | Changed `total_dcf` to use `(ref_s0, ref_e0)` and removed the `not current.is_stub` bypass for stub settlements on `issue_date`; now matches QuantLib `ACT/ACT_ICMA` stub pricing to `< 1e-8`. |
| 5 | `_evaluate_on_zero_curve()` shifted all curve rates down by 1bp without checking whether `min_rate - 1bp <= -m` under `PERIODIC` compounding. | Found during strict Stage 5 examiner review. | Added `can_shift_down` guard before shifting rates down, falling back to forward difference when `min_rate - 1bp <= -m`. |
| 6 | `estimate_elasticity()` produced `~1e-54` elasticity and `r_squared = 0` on constant-quantity inputs (`[50, 50, 50]`) due to 28-digit Decimal ULP rounding in `sum(ys) / 3 - ln(50)`. | Caught by `test_batch_invalid_workers_and_elasticity_horizontal_demand`. | Added exact check for `len({obs.quantity}) == 1` returning `elasticity = 0`, `standard_error = 0`, `r_squared = 1`. |

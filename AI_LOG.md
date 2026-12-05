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

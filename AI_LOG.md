# AI Assistance & Bug Log

## AI Tools Used
- **Claude**: Used to plan and draft `Spec.md`.
- **Antigravity (Gemini)**: Used to implement the codebase, tests, Docker setup, and documentation stage by stage.

## Real Bugs & Wrong Assumptions Log
| Stage | What | How Found | Fix |
|---|---|---|---|
| 1 | `pip install --no-deps -e .` emitted a `BuildBackendWarning` because `pyproject.toml` referenced `README.md` before `README.md` was created. | Observed during local editable install verification. | Created `README.md` before committing Stage 1. |
| 1 | Initial `test_cli_price_sample_bond` asserted `"974.687059"` instead of `"974.687053"` due to a mental-arithmetic rounding slip on the 6th decimal place of `80/1.09 + 80/1.09^2 + 1080/1.09^3`. | Caught immediately when running `pytest` after switching output formatting to 6 decimals per Section 11. | Updated test assertion to the exact Decimal sum `"974.687053"`. |

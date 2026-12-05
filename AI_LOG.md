# AI Assistance & Bug Log

## AI Tools Used
- **Claude**: Used to plan and draft `Spec.md`.
- **Antigravity (Gemini)**: Used to implement the codebase, tests, and documentation stage by stage.

## Real Bugs & Wrong Assumptions Log
| Stage | What | How Found | Fix |
|---|---|---|---|
| 1 | `pip install --no-deps -e .` emitted a `BuildBackendWarning` because `pyproject.toml` referenced `README.md` before `README.md` was created. | Observed during local editable install verification. | Created `README.md` before committing Stage 1. |
| 1 | `make run` failed locally because the Docker daemon is not running (`docker.sock: no such file or directory`). | Observed when running `make run`. | Documented as unverified in `Explanation.md`; verified CLI locally via `.venv/bin/bond-engine`. |

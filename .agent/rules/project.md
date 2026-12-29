Agent rules: Bid Compliance Verification
Read before every task: `docs/MEMORY.md`, `docs/RULES.md`, and the doc for the area you touch
(`API.md`, `DATABASE.md`, `DESIGN.md`, `ARCHITECTURE.md`). The docs are the source of truth.
Always
Check GitHub first before planning or building any feature: run `.\scripts\sync_check.ps1` (or `git fetch origin` + `git log HEAD..origin/main --oneline`), and read `docs/OWNERSHIP.md` and existing files to verify the feature is not already claimed or built. If new commits exist on `origin/main`, tell the user before pulling and installing updated dependencies.
When two people change the same feature or overlapping files, compare both versions side-by-side (contracts, tests, error handling, edge cases, lint), recommend how to merge without dropping useful teammate code, apply the merge only after approval, run all tests, and show the user the diff before pushing.
Make a short plan first and wait for approval before writing code.
Work in small steps: one endpoint, one migration or one screen at a time.
Edit only the files of the feature you were asked to work on. Ask before touching shared files
(`docker-compose.yml`, `docs/contracts/*`, CI, migrations owned by someone else).
Write or update tests with every change and run them. Report the real output.
Update `API.md`, `DATABASE.md` or `DESIGN.md` in the same change when behaviour changes.
Before editing shared files, say so and wait for approval. The user pulls, merges and pushes. You do not run `git push`.
Pin dependency versions, and check that a package and version exist before using it.
Use tokens from `frontend/src/styles/tokens.css`. No hard-coded colours.
Never
Let an LLM decide compliance. The deterministic rule engine decides.
Return `fail` when any input is uncertain or a lookup failed. Return `needs_review`.
Present mock registry output as official verification. Label it simulated.
Use real PAN, GST, Udyam or personal data, or commit `.env` or `data/`.
Use MinIO. Storage goes through `storage.py` (local folder now, S3 later).
Use the State Emblem of India, or MyGov or GeM logos.
Run destructive commands (delete, drop, force push) without asking.
Resolve merge conflicts without showing the user the result, or drop the other person's code.
Environment
Python 3.12 in `.venv` (`.\.venv\Scripts\python.exe`; do not use system Python 3.15).
Before adding any package, verify it supports Python 3.12 on Windows and pin it in `requirements.txt`.
FastAPI, SQLAlchemy 2, Alembic, PostgreSQL on localhost:5433, Redis on 6379,
Celery, React + Vite + TypeScript. Windows with PowerShell and Docker Desktop (WSL 2).
# Ownership

Features are **independent and built end to end** (screen, API, tables, background code, tests).
There are no fixed roles. Whoever is free claims the next task, builds all of it, and marks it done.

## How we claim work
1. `git pull`, then pick the next unclaimed feature in the table below (build order).
2. Write your name and the date in **Claimed by**, commit that one-line change and push it **first**, so nobody else starts the same feature.
3. Build the whole feature. Update **Status** when it is done (`Done, <date>`).
4. If you stop, clear your name and leave a note in `MEMORY.md` so someone can continue.
5. One feature at a time per person, plus small bug fixes.

## Features (in build order)
Status values: `Open`, `In progress`, `Done`. The A, B, C tags match the feature areas used in `PHASES.md`. They are areas of work, not people.

| # | Feature | Area | Includes | Needs first | Claimed by | Status |
|---|---|---|---|---|---|---|
| 1 | Foundation | Shared | Compose stack, FastAPI skeleton, DB connection, `/health` | none | Harsh (2026-12-22) | Done, 2026-12-22 |
| 2 | Schema and login | B | Alembic migrations, JWT login, roles, seed users | 1 | Harsh (2026-12-22) | Done, 2026-12-22 |
| 3 | Synthetic dataset | A | Document generator, `labels.csv`, quality variants | none | Harsh (2026-12-22) | Done, 2026-12-22 |
| 4 | App shell and UI kit | C | React shell, `tokens.css`, shared components, login page | 1 | Harsh (2026-12-22) | Done, 2026-12-22 |
| 5 | Tenders and bids | B | Tender and bid API, versioned rules, pages | 2, 4 | Harsh (2026-12-23) | Done, 2026-12-23 |
| 6 | Document upload | A | Upload API, storage service, hash duplicate check, document list | 2, 4 | Amrutha (2026-12-25) | Done, 2026-12-25 |
| 7 | OCR and extraction | A | OCR, classifier, field extraction, confidence, fields viewer | 3, 6 | Amrutha (2026-12-25) | Done, 2026-12-25 |
| 8 | Background jobs | A | Celery tasks, retries, idempotency | 6 | Amrutha (2026-12-30) | Done, 2026-12-30 |
| 9 | Mock registry | B | GST, PAN, Udyam lookups with failure modes | 1 | Amrutha (2026-12-30) | Done, 2026-12-30 |
| 10 | Rule engine and results | B | About 8-10 rules, verdict logic, bid result page | 5, 7, 9 | Amrutha (2026-12-30) | Done, 2026-12-30 |
| 11 | Review queue | C | Reviewer screen, decisions, verdict recompute | 10 | | Open |
| 12 | Audit log and evidence view | C | Insert-only log, evidence page | 2 | | Open |
| 13 | PDF report | C | Report generator and download | 10 | | Open |
| 14 | Evaluation | A/B | `run_eval.py`, results tables, threshold sweep | 7, 10 | | Open |
| 15 | Failure and security tests | All | Registry down, worker crash, roles, audit permissions | 10, 11 | | Open |
| 16 | Thin RAG (stretch) | C | BM25 clause search, clause beside each result | 10 | | Open |
| 17 | Thin LangGraph (stretch) | C | Graph with a human-review pause | 10, 11 | | Open |
| 18 | Docs and demo | All | README, architecture diagram, demo script | 10 | | Open |

Features 3, 4, 6 and 9 do not depend on each other, so up to three people can start at once.

## Staying independent
- Build against the sample files in `docs/contracts/examples/` until the real feature lands. Extraction output and check results use the schemas in `docs/contracts/`.
- Do not change a schema, an endpoint in `API.md` or a table in `DATABASE.md` without telling the others first. Update the doc in the same commit.
- Keep your code in your feature's own files:

| Area | Typical files |
|---|---|
| A Documents | `worker/extraction/`, `backend/app/api/documents.py`, `backend/app/services/storage.py`, `tests/dataset/`, `frontend/src/pages/documents/` |
| B Rules | `worker/rules/`, `mock_gov/`, `backend/app/api/{tenders,bids,verify}.py`, `alembic/`, `frontend/src/pages/{tenders,bids}/` |
| C Review | `backend/app/api/{reviews,audit}.py`, `backend/app/reports/`, `backend/app/rag/`, `backend/app/workflow/`, `frontend/src/components/ui/`, `frontend/src/pages/review/` |

## Shared files (conflicts likely)
`backend/app/main.py` (router list), `requirements.txt`, `package.json`, `package-lock.json`, `docker-compose.yml`, `docs/contracts/*`, `docs/MEMORY.md`, Alembic migrations.
Make small edits, pull before editing, push soon after, and send a message if you change `docker-compose.yml`, a contract or the CI setup. How to merge each one is in `GIT_WORKFLOW.md`.

## Done means
The feature works end to end, tests pass (including one failure case), the doc for anything you changed is updated, you can demo it in two minutes, and it has an evaluation number if it affects results.

## Being blocked
If you are stuck for a day, say so in the team chat. If a claimed feature has had no push for three days, ask the owner, and after that anyone may take it over (note it in `MEMORY.md`).

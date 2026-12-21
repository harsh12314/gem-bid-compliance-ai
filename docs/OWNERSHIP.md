# Ownership (vertical features)

Each member owns one feature **end to end**: screen, API, tables, background code, tests, evaluation number.
Assign A, B, C by interest. Write the names here once agreed.

| Letter | Member | Feature |
|---|---|---|
| A | (assign) | Document upload and extraction |
| B | (assign) | Tender rules and verification |
| C | (assign) | Review, explanation, report and platform |

## A: Documents
- **Screens:** upload, document list, extracted-fields viewer with confidence.
- **API:** `POST /bids/{id}/documents`, `GET /bids/{id}/documents`, `GET /documents/{id}`, `/extraction`, `/file`.
- **Tables:** `documents`, `extractions`.
- **Code:** `worker/extraction/`, `backend/app/services/storage.py`, dataset generator in `tests/dataset/`.
- **Also owns:** synthetic dataset and the extraction benchmark.
- **Done when:** a scanned PAN or GST document becomes fields with confidence, page and position, and accuracy is measured.
- **First tasks:** generate 20 fake documents with a CSV of true values, upload endpoint, run OCR on one image.

## B: Rules and verification
- **Screens:** tender and rules page, bid result page with checks.
- **API:** tenders, bids, `verify`, `runs`, `checks`.
- **Tables:** `tenders`, `tender_rule_versions`, `bids`, `verification_runs`, `checks`.
- **Code:** `worker/rules/`, `mock_gov/`, Alembic migrations, CI, auth.
- **Done when:** every rule returns pass, fail, needs_review or skipped with a reason, and false rejection and acceptance rates are measured.
- **First tasks:** migrations, GSTIN and PAN format rules with tests, mock GST lookup with a timeout mode.

## C: Review, report and platform
- **Screens:** review queue and card, evidence page, audit trail, report download, app shell and shared UI kit.
- **API:** `reviews`, `audit`, `report`, `explanation`.
- **Tables:** `reviews`, `audit_log`, `tender_clauses`.
- **Code:** `backend/app/reports/`, `backend/app/rag/`, `backend/app/workflow/`, `frontend/src/components/ui/`, Docker.
- **Done when:** an uncertain check is reviewed by a person, the verdict updates, and the report shows the evidence trail.
- **First tasks:** compose stack, React shell with login, review queue on fixture data, audit table.

## Shared (all three)
Login, walking skeleton, contracts in `docs/contracts/`, weekly integration, final report and demo.

## Interfaces
- A to B: extraction JSON (`docs/contracts/extraction.schema.json`).
- B to C: check result JSON (`docs/contracts/check_result.schema.json`).
- Each feature builds against the sample files in `docs/contracts/examples/` until the real parts connect.

## Rules of engagement
- Edit only your feature's files. Shared files need approval from all three (see GIT_WORKFLOW.md).
- Review PRs that touch your area within one working day.
- Stuck for a day? Pair for an hour. Do not stay silently blocked.
- If A is behind at day 10, move the Celery work to B. If C is behind in week 4, drop RAG first.

# Architecture

## 1. Overview
```
            React UI (Vite, TypeScript)
                     | JSON over HTTP, JWT
              FastAPI backend (api/v1)
        |            |                |
   PostgreSQL     Redis          Storage interface
  (state, audit)  (queue, cache)  (local folder; S3 later)
                     |
               Celery workers
   classify -> OCR -> extract -> validate -> cross-check
                     -> lookups -> rule engine -> report
                                        |
                                 mock_gov service
                              (GST / PAN / Udyam, :8001)
```

## 2. Components
| Component | Responsibility | Tech |
|---|---|---|
| Frontend | Screens for officers, reviewers, admins | React, Vite, TypeScript |
| Backend API | Auth, CRUD, orchestration, enqueue jobs | FastAPI, SQLAlchemy, Alembic |
| Worker | OCR, extraction, rule evaluation, reports | Celery, PaddleOCR (Tesseract fallback) |
| Rule engine | Deterministic decisions | Pure Python, no I/O except lookups |
| Mock registry | Simulated GST, PAN, Udyam lookups with failure modes | FastAPI, port 8001 |
| Database | State, versions, audit | PostgreSQL 16 (Docker, host port 5433) |
| Queue and cache | Jobs and short-lived cache | Redis 7 |
| Storage | Uploaded documents and reports | Local folder behind `storage.py` (S3 via boto3 later) |
| Retrieval (thin) | Tender clauses beside results | BM25 first, embeddings optional |
| Workflow (thin) | Graph with a human-review pause | LangGraph wrapping existing steps |

## 3. Verification flow
1. Officer uploads documents. API stores files, writes `documents` rows (`uploaded`).
2. `POST /bids/{id}/verify` creates a `verification_runs` row and enqueues `verify_bid`. Returns `202`.
3. Worker: for each document without an extraction, classify, OCR and extract. Fields get confidence, page and position.
4. Worker loads the tender's rule version and runs the rule engine over extracted fields.
5. Each rule yields `pass`, `fail`, `needs_review` or `skipped`, with reason and evidence. One `checks` row per rule per run, inserted in a single transaction with audit entries.
6. Verdict is aggregated. Bid status becomes `compliant`, `non_compliant` or `pending_review`.
7. Reviewers resolve `needs_review` checks. The verdict is recomputed after each decision.
8. Report is generated on request from stored results.

## 4. Decision rules (the core)
- **Conclusive evidence:** a check is conclusive only if every input field has confidence >= `CONF_THRESHOLD` (default 0.80, configurable) and passes format validation, or is corroborated by another document or lookup.
- **No conclusive evidence** -> `needs_review`. A rule never returns `fail` on uncertain input.
- **Lookup error or timeout** -> `needs_review`, never `fail`.
- **Verdict:** any mandatory `fail` -> `non_compliant`; else any `needs_review` -> `pending_review`; else `compliant`. Optional rules only add warnings.
- Extraction confidence (did we read it right?) is stored separately from the compliance outcome (does it meet the rule?).

## 5. Confidence
`field.confidence = ocr_confidence`, reduced when format validation fails or when two extraction methods disagree.
The exact formula lives in `worker/extraction/confidence.py` with unit tests. Thresholds are tuned using the risk-coverage analysis in EVALUATION.md.

## 6. Rule engine design
- Rules are JSON stored per tender version (see DATABASE.md). Evaluators are registered functions: `presence`, `format`, `cross_field`, `cross_document`, `date`, `lookup`.
- Adding a rule type means one evaluator function plus tests. No other code changes.
- Every result stores `rule_id`, `rule_version`, `inputs`, `reason`, `evidence`.

## 7. Failure handling
| Failure | Behaviour |
|---|---|
| Worker crash mid-run | Task retries with backoff, skips finished documents, unique constraint on `(run_id, rule_id)` prevents duplicates |
| OCR returns nothing | Field confidence 0 -> `needs_review` |
| Mock registry down | `needs_review` with reason "lookup unavailable" |
| Duplicate upload | `409 conflict`, file not stored twice |
| Rule set changes | New version created. Old runs keep their `rule_version` |

## 8. Storage interface
`backend/app/services/storage.py` exposes `save(file) -> key`, `open(key)`, `delete(key)`.
`STORAGE_BACKEND=local` uses `UPLOAD_DIR`. `s3` uses boto3 later. MinIO is **not** used
(its community Docker image is no longer published).

## 9. Deployment
- **Development:** Docker Compose for Postgres and Redis. Backend, worker and frontend run on the host while developing.
- **Demo:** all services containerised in one Compose file.
- **AWS (documented, deploy only if time allows):** ECS Fargate for backend and worker, RDS PostgreSQL, ElastiCache Redis, S3, CloudWatch, Secrets Manager, IAM least privilege.

## 10. Key decisions
See MEMORY.md for the dated decision log.

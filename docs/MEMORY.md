# Project Memory

Living context for the team and for the coding agent. **Read this first. Update it whenever a decision or status changes.**

## Summary
Bid Compliance Verification for GeM Procurement. Decision-support system: classify and extract
bidder documents, cross-check, apply versioned tender rules deterministically, route uncertainty
to human reviewers, explain every result. Synthetic data and mock registries only.
Team: Code Blooded (CVR College of Engineering). Build window: 30 days.

## Current status
| Item | Value |
|---|---|
| Phase | 0 (setup) |
| Day | 1 |
| Last working demo | none yet |
| Blockers | none |

## Decision log
| ID | Date | Decision | Reason |
|---|---|---|---|
| D-001 | 2026-12-21 | No MinIO. Uploads use a local folder behind a storage interface, S3 later | MinIO's community Docker image is no longer published |
| D-002 | 2026-12-21 | Docker Postgres on host port 5433 | Avoid clashing with the native Postgres installed on laptops |
| D-003 | 2026-12-21 | Compliance decisions are deterministic. AI only extracts and explains | Defensible, testable, no LLM verdicts |
| D-004 | 2026-12-21 | Uncertain input or lookup failure -> `needs_review`, never `fail` | Avoid wrongful rejection |
| D-005 | 2026-12-21 | Features are independent and built end to end by whoever claims them. No fixed roles | See OWNERSHIP.md |
| D-009 | 2026-12-21 | Everyone works on `main`: commit, pull, resolve conflicts, test, then push. Pull requests are optional | Small team, independent features. See GIT_WORKFLOW.md |
| D-006 | 2026-12-21 | 30-day scope. AWS documented, not deployed. RAG and LangGraph thin versions | Time |
| D-007 | 2026-12-21 | UI follows a government-portal style without official emblems or logos | Legal restriction on emblem use, avoid implying official status |
| D-008 | 2026-12-21 | Udyam and GST certificates have no invented expiry rule. Use registration-date vs bid-deadline | They do not normally carry expiry dates |
| D-010 | 2026-12-22 | Use Python 3.12 in `.venv` (`.\.venv\Scripts\python.exe`), not system Python 3.15. Pin verified packages in `requirements.txt` | PaddlePaddle/PaddleOCR compatibility on Windows |
| D-011 | 2026-12-29 | Disable MKLDNN (`enable_mkldnn=False`, `FLAGS_use_mkldnn=0`), use `ocr_version="PP-OCRv4"` with doc orientation/unwarping/textline orientation disabled in `worker/extraction/ocr.py` | Avoids PaddlePaddle 3.3.1 oneDNN/PIR error on Windows CPU and cuts OCR time from ~38s to ~11s per image |

## Glossary
| Term | Meaning |
|---|---|
| GeM | Government e-Marketplace, India's public procurement portal |
| Tender | Public request to buy, with eligibility rules |
| Bid / bidder | A seller's offer / the seller |
| PAN | Permanent Account Number (tax ID, format AAAAA9999A) |
| GSTIN | 15-character GST identification number that embeds the PAN |
| Udyam | MSME registration number (format UDYAM-XX-00-0000000) |
| Compliance | Meeting a tender's eligibility conditions |
| Needs review | Evidence too uncertain for an automatic decision |
| Evidence trail | Link from a result to document, page, field, clause and rule |
| Confidence | Reliability score (0 to 1) for an extracted field |
| Mock registry | Our simulated GST/PAN/Udyam lookup service |

## Known issues
(none yet)

## Open questions
- Which public sample tenders do we index for clause retrieval?
- Is an LLM used for explanation drafting, or template text only?

## Session log (newest first)
Format: `YYYY-MM-DD | who | what changed | what is next`
- 2026-12-31 | Harsh | Built Feature #10 (Rule engine and results): deterministic `worker/rules/` (6 evaluators: `presence`, `format`, `cross_field`, `cross_document`, `date`, `lookup`; `HttpRegistryClient` with timeout/retries & masked logs; `aggregate_verdict`), wired into `worker/tasks.py`, added `GET /bids/{id}/checks` & `GET /checks/{id}/explanation` (contract-compliant), updated `BidDetailPage` with Run verification, polling, Simulated registry labels & expandable evidence trail; 67 backend unit tests + 13 frontend tests passing, ruff/eslint/build clean | Next: push #10, then build Feature #11 (Review queue)
- 2026-12-31 | Harsh | Pulled Feature #9 (`5e89b8a`) and built Feature #8 (Background jobs): pinned `celery==5.7.0` (`[redis]`), `worker/celery_app.py`, idempotent `worker/tasks.py` with exponential retry backoff, `POST /bids/{id}/verify` (`202`/`409`) & `GET /bids/{id}/runs/{run_id}`, optional `?async_job=true` on `/documents/{id}/extract`; 43 unit tests passing, ruff clean | Next: push #8, then build Feature #10 (Rule engine and results)
- 2026-12-29 | Sujith | Built Feature #9 (Mock registry): standalone FastAPI service in `mock_gov/` (port 8001) with `/health`, `/gst/{gstin}`, `/pan/{pan}`, `/udyam/{id}`, `"simulated": true` on every response (including errors/404), `?mode=slow|timeout|error`, masked logging, and optional synthetic dataset loading from `data/dataset`; 38 backend/worker/mock_gov unit tests passing, ruff clean | Next: start `mock_gov` on `:8001` when testing lookups, push #9, then build Feature #10 (Rule engine and results) or #8 (Background jobs)
- 2026-12-29 | Harsh | Built Feature #7 (OCR and extraction): `worker/extraction/` (CPU PaddleOCR with `enable_mkldnn=False`, classifier, confidence scorer, template extractor, pipeline), `POST /documents/{id}/extract`, `DocumentViewerPage` with bbox overlay & confidence bars, fixed `sync_check.ps1` PowerShell 5.1 encoding; real OCR smoke test on `BID-001_pan_card_clean.png` matched `labels.csv`, 32 backend unit tests + 11 frontend tests passing, ruff/eslint/build clean | Next: push #7, then build Feature #8 (Background jobs) or #9 (Mock registry)
- 2026-12-29 | Sujith | Set up Python 3.12 `.venv` (`paddlepaddle==3.3.1`, `paddleocr==3.8.0`) and built Feature #6 (Document upload): `storage.py` local backend with traversal guard, `documents` schemas/service/router (`/bids/{id}/documents`, `/documents/{id}`, `/extraction`, authenticated `/file`), pinned `python-multipart==0.0.37`, `Dropzone` UI component + `BidDetailPage` upload/download UI; 26 backend unit tests + 9 frontend tests passing, ruff & eslint & build clean | Next: start Docker Desktop for live DB smoke check, push #6, then build Feature #7 (OCR and extraction) or #9 (Mock registry)
- 2026-12-23 | Harsh | Built Feature #5 (Tenders and bids): schemas, service, `/tenders` & `/bids` routers with rule versioning + audit entries, `DashboardPage` live tenders/stats, `TenderDetailPage`, `BidDetailPage`, 21 backend unit tests + 6 frontend tests passing, ruff clean | Next: start Docker Desktop for live DB smoke check, push #5, then build Feature #6 (Document upload) or #9 (Mock registry)
- 2026-12-22 | Harsh | Built Feature #4 (App shell & UI kit): React 18 + Vite + TS strict, `tokens.css` with dark mode toggle, shared UI kit, `AppShell`, typed API client, `LoginPage`, `DashboardPage` (live `/health`), Vitest tests | Next: push #4, then build Feature #9 (Mock registry) or #5 (Tenders and bids)
- 2026-12-22 | Harsh | Built Feature #3 (Synthetic dataset): deterministic Pillow generator (`tests/dataset/generate.py`), generated 60 PNGs (20 PAN/20 GST/20 Udyam, 5 quality variants) into git-ignored `data/dataset/`, `labels.csv` (70/30 dev/held_out), `bids.json` with injected discrepancies, 2 tests passing | Next: Feature #4 (App shell & UI kit) or #9 (Mock registry)
- 2026-12-22 | Harsh | Built Feature #2 (Schema and login): SQLAlchemy models for all 11 tables, Alembic migration `0001_initial_schema` with append-only `bidcheck_app` role on `audit_log`, JWT login/me + RBAC guard, idempotent seed script, 14 tests passing | Next: Feature #3 (Synthetic dataset), #4 (App shell & UI kit), #5 (Tenders and bids), #6 (Document upload), #9 (Mock registry), or #12 (Audit log)
- 2026-12-22 | Harsh | Verified Feature #1 live: Docker Postgres:5433 and Redis:6379 healthy, `GET /api/v1/health` returned `200 {'status': 'ok', 'db': 'ok', 'redis': 'ok'}`. Marked #1 Done | Next: claim Feature #2 (Schema and login), #3 (Synthetic dataset), #4 (App shell & UI kit), or #9 (Mock registry)
- 2026-12-22 | Harsh | Built Feature #1 backend skeleton (`/api/v1/health`, config, logging, errors, DB/Redis helpers), pinned deps, 5 unit tests passing, ruff clean | Start Docker Desktop and verify live `/api/v1/health` against Postgres:5433 and Redis:6379
- 2026-12-22 | team | Verified Python 3.12.10 in `.venv`, `paddlepaddle==3.3.1`, and `paddleocr==3.8.0`; recorded `requirements.txt` and updated docs | Claim feature #1 in OWNERSHIP.md
- 2026-12-21 | team | Docs created, repo skeleton | Phase 0 setup and walking skeleton
- 2026-12-21 | team | Switched to claim-a-feature ownership and push-to-main workflow | Claim feature #1 in OWNERSHIP.md

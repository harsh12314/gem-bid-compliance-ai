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
| Phase | 3 (decisions & review) |
| Day | — |
| Last working demo | Upload -> OCR -> Background worker -> Rule engine -> Verdict & evidence UI |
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
| D-011 | 2026-12-25 | Disable OneDNN/MKLDNN when calling PaddleOCR 3.8.0 / PaddlePaddle 3.3.1 on Windows CPU (`enable_mkldnn=False`, `PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT=False`, `FLAGS_use_mkldnn=0`) | Avoids `ConvertPirAttribute2RuntimeAttribute` PIR `NotImplementedError` on Windows CPU |
| D-012 | 2026-12-30 | Run Celery 5.7.0 worker on Windows with `--pool=solo`, `task_acks_late=True`, and `worker_prefetch_multiplier=1`; pin `packaging==26.3` and `python-dateutil==2.9.0.post0` | Windows does not support prefork; keeps Celery + Kombu Redis dependencies conflict-free |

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
- 2026-12-30 | Amrutha | Built Feature #10 (Rule engine and results): pure evaluators in `worker/rules/{models,evaluators,registry}.py` (`presence`, `format`, `cross_field`, `cross_document`, `date`, `lookup` + verdict aggregation), wired into `worker/tasks.py` idempotently, added `GET /bids/{id}/checks` & `GET /checks/{id}/explanation`, updated `BidDetailPage.tsx` with evidence panel + simulated labels, unit & frontend tests | Next: Feature #11 (Review queue), #12 (Audit log), or #13 (PDF report)
- 2026-12-30 | Amrutha | Built Feature #9 (Mock registry): `mock_gov/{__init__,data,main}.py` on `:8001` loading `data/dataset/` discrepancies (`cancelled_gstin`, `unknown_udyam`) with `simulated: true` and `?mode=timeout|error|slow`, plus injectable `worker/registry_client.py` + unit tests. Features #1–#9 complete | Next: commit & push #6–#9, then build Feature #10 (Rule engine and results)
- 2026-12-30 | Amrutha | Built Feature #8 (Background jobs): pinned `celery==5.7.0` (+ aligned `packaging`/`python-dateutil`, recorded D-012), `worker/celery_app.py`, `worker/tasks.py` (`extract_document_task`, `verify_bid_task` with retries + backoff + idempotency), `backend/app/schemas/verify.py`, `services/verify.py`, `api/verify.py` (`POST /bids/{id}/verify` 202/409/503, `GET /bids/{id}/runs/{run_id}`), **Run verification** button + polling on `BidDetailPage.tsx` + tests | Next: Feature #9 (Mock registry), then commit & push #6–#9 together
- 2026-12-30 | Amrutha | Audited Features #6 & #7 end to end: fixed NumPy array truthiness bug in `worker/extraction/ocr.py` (`_first_present`) + added regression test. Verified real `PaddleOcrEngine` on PAN clean, GST blur, Udyam rotated, and PDF via `pypdfium2` — all matched ground truth with `bbox`. 33 unit + 3 integration + 11 frontend tests, Ruff, ESLint, and Vite build all green | Next: Feature #8 (Background jobs), #9 (Mock registry), or #12 (Audit log)
- 2026-12-25 | Amrutha | Built Feature #7 (OCR and extraction): `worker/extraction/{ocr,classifier,validators,confidence,extractor}.py` (PaddleOCR with D-011 OneDNN workaround + `pypdfium2`), `backend/app/services/extraction.py`, `POST /documents/{id}/extract`, `DocumentExtractionViewer.tsx`, confidence bars + low-confidence chip on `BidDetailPage.tsx`, unit & frontend tests | Next: Feature #8 (Background jobs), #9 (Mock registry), or #12 (Audit log)
- 2026-12-25 | Amrutha | Passed PaddleOCR smoke test on `BID-001_pan_card_clean.png` (recorded D-011 OneDNN workaround). Built Feature #6 (Document upload): `storage.py`, `schemas/documents.py`, `services/documents.py`, `api/documents.py`, pinned `python-multipart==0.0.37`, `DocumentUploadPanel.tsx`, wired `BidDetailPage.tsx` with authenticated file viewer + tests | Next: live DB check with Docker Desktop, then build Feature #7 (OCR and extraction), #9 (Mock registry), or #12 (Audit log)
- 2026-12-23 | Harsh | Built Feature #5 (Tenders and bids): schemas, service, `/tenders` & `/bids` routers with rule versioning + audit entries, `DashboardPage` live tenders/stats, `TenderDetailPage`, `BidDetailPage`, 21 backend unit tests + 6 frontend tests passing, ruff clean | Next: start Docker Desktop for live DB smoke check, push #5, then build Feature #6 (Document upload) or #9 (Mock registry)
- 2026-12-22 | Harsh | Built Feature #4 (App shell & UI kit): React 18 + Vite + TS strict, `tokens.css` with dark mode toggle, shared UI kit, `AppShell`, typed API client, `LoginPage`, `DashboardPage` (live `/health`), Vitest tests | Next: push #4, then build Feature #9 (Mock registry) or #5 (Tenders and bids)
- 2026-12-22 | Harsh | Built Feature #3 (Synthetic dataset): deterministic Pillow generator (`tests/dataset/generate.py`), generated 60 PNGs (20 PAN/20 GST/20 Udyam, 5 quality variants) into git-ignored `data/dataset/`, `labels.csv` (70/30 dev/held_out), `bids.json` with injected discrepancies, 2 tests passing | Next: Feature #4 (App shell & UI kit) or #9 (Mock registry)
- 2026-12-22 | Harsh | Built Feature #2 (Schema and login): SQLAlchemy models for all 11 tables, Alembic migration `0001_initial_schema` with append-only `bidcheck_app` role on `audit_log`, JWT login/me + RBAC guard, idempotent seed script, 14 tests passing | Next: Feature #3 (Synthetic dataset), #4 (App shell & UI kit), #5 (Tenders and bids), #6 (Document upload), #9 (Mock registry), or #12 (Audit log)
- 2026-12-22 | Harsh | Verified Feature #1 live: Docker Postgres:5433 and Redis:6379 healthy, `GET /api/v1/health` returned `200 {'status': 'ok', 'db': 'ok', 'redis': 'ok'}`. Marked #1 Done | Next: claim Feature #2 (Schema and login), #3 (Synthetic dataset), #4 (App shell & UI kit), or #9 (Mock registry)
- 2026-12-22 | Harsh | Built Feature #1 backend skeleton (`/api/v1/health`, config, logging, errors, DB/Redis helpers), pinned deps, 5 unit tests passing, ruff clean | Start Docker Desktop and verify live `/api/v1/health` against Postgres:5433 and Redis:6379
- 2026-12-22 | team | Verified Python 3.12.10 in `.venv`, `paddlepaddle==3.3.1`, and `paddleocr==3.8.0`; recorded `requirements.txt` and updated docs | Claim feature #1 in OWNERSHIP.md
- 2026-12-21 | team | Docs created, repo skeleton | Phase 0 setup and walking skeleton
- 2026-12-21 | team | Switched to claim-a-feature ownership and push-to-main workflow | Claim feature #1 in OWNERSHIP.md

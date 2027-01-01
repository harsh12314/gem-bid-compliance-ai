# API Specification

Base URL (local): `http://localhost:8000/api/v1` | Mock registry: `http://localhost:8001`
Auth: `Authorization: Bearer <JWT>` on every endpoint except `/health` and `/auth/login`.
Format: JSON, UTF-8. IDs are UUIDs. Timestamps are ISO 8601 UTC.

## Conventions
**Error shape (all errors):**
```json
{"error": {"code": "validation_error", "message": "GSTIN must be 15 characters", "details": {}}}
```
| HTTP | code | When |
|---|---|---|
| 400 | `validation_error` | Bad input |
| 401 | `unauthorized` | Missing or invalid token |
| 403 | `forbidden` | Role not allowed |
| 404 | `not_found` | Unknown id |
| 409 | `conflict` | Duplicate file, invalid state transition |
| 422 | `unprocessable` | File cannot be read |
| 500 | `internal_error` | Unexpected. Never leaks stack traces |

**Roles:** `officer`, `reviewer`, `admin` (admin can do everything an officer can).
**Check results:** `pass`, `fail`, `needs_review`, `skipped`.
**Bid status:** `draft`, `processing`, `pending_review`, `compliant`, `non_compliant`.
**Document status:** `uploaded`, `extracting`, `extracted`, `failed`.

## Health
`GET /health` -> `200 {"status":"ok","db":"ok","redis":"ok"}` (no auth)

## Auth
| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/auth/login` | public | Body `{email, password}` -> `{access_token, token_type:"bearer", role}` |
| GET | `/auth/me` | any | Current user |

## Tenders
| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/tenders` | admin | Body `{title, deadline, required_documents[], rules[]}` creates version 1 |
| GET | `/tenders` | any | List |
| GET | `/tenders/{id}` | any | Includes latest rule version |
| PUT | `/tenders/{id}/rules` | admin | Creates a **new** rule version, never edits in place |
| GET | `/tenders/{id}/clauses` | any | Clause text used for explanations |

Rule object:
```json
{"id":"R-GST-FMT","type":"format","doc_type":"gst_certificate","field":"gstin",
 "params":{"pattern":"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"},
 "severity":"mandatory","clause_ref":"ITB 4.2(a)"}
```

## Bids
| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/tenders/{id}/bids` | officer | Body `{bidder_name}` -> bid in `draft` |
| GET | `/tenders/{id}/bids` | any | List with status |
| GET | `/bids/{id}` | any | Bid, documents, latest verdict |

## Documents
| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/bids/{id}/documents` | officer | `multipart/form-data`: `file`, optional `doc_type`. PDF, PNG, JPG, max 10 MB. Returns `201`, or `409` on duplicate hash |
| GET | `/bids/{id}/documents` | any | List with status and detected type |
| GET | `/documents/{id}` | any | Metadata |
| GET | `/documents/{id}/extraction` | any | Matches `docs/contracts/extraction.schema.json` |
| POST | `/documents/{id}/extract` | officer | Runs OCR + extraction synchronously (temp trigger until Feature #8 Celery). Returns `ExtractionResponse` |
| GET | `/documents/{id}/file` | officer, reviewer, admin | Authenticated file stream, never a public URL |

## Verification
| Method | Path | Role | Notes |
|---|---|---|---|
| POST | `/bids/{id}/verify` | officer | Enqueues a run (`verification_runs`). `202 {"run_id": "...", "status": "queued"}`. `409` if a run is in progress. `503` if Redis queue is unavailable |
| GET | `/bids/{id}/runs/{run_id}` | any | `{id, bid_id, rule_version, status: queued|running|done|failed, started_at, finished_at}` |
| GET | `/bids/{id}/checks?run_id=` | any | Each item matches `docs/contracts/check_result.schema.json` |
| GET | `/checks/{id}/explanation` | any | Reason, evidence and the matching tender clause |

## Reviews
| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/reviews/queue` | reviewer | `needs_review` checks, oldest first |
| POST | `/checks/{id}/review` | reviewer | Body `{decision: "approve"|"reject", comment}`. Recomputes verdict. `409` if not `needs_review` |

## Audit and report
| Method | Path | Role | Notes |
|---|---|---|---|
| GET | `/bids/{id}/audit` | admin, reviewer | Append-only entries |
| GET | `/bids/{id}/report` | any | `application/pdf` |

## Mock registry (simulation only)
Every response includes `"simulated": true`.
| Method | Path | Notes |
|---|---|---|
| GET | `/health` | Health check (`{"status":"ok","simulated":true,"counts":{...}}`) |
| GET | `/gst/{gstin}` | `{gstin, legal_name, status: active|cancelled, simulated: true}` |
| GET | `/pan/{pan}` | `{pan, name, valid, simulated: true}` |
| GET | `/udyam/{id}` | `{udyam, enterprise_name, category, simulated: true}` |

Failure modes: add `?mode=timeout` (sleeps past the client timeout), `?mode=error` (500), `?mode=slow` (2 s delay).
Unknown ids return `404`, which the rule engine treats as `needs_review` unless the tender says otherwise.

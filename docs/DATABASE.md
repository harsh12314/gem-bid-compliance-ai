# Database

PostgreSQL 16. Migrations: Alembic only. Never edit tables by hand.
Local: `localhost:5433`, database `bidcheck` (see `.env.example`).

## Entity overview
```
users
tenders -< tender_rule_versions
        -< tender_clauses
        -< bids -< documents -< extractions
                -< verification_runs -< checks -< reviews
audit_log (append-only, references any entity)
```

## Schema
```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('officer','reviewer','admin')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE tenders (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  title TEXT NOT NULL,
  deadline DATE NOT NULL,
  required_documents TEXT[] NOT NULL DEFAULT '{}',
  current_rule_version INT NOT NULL DEFAULT 1,
  created_by UUID REFERENCES users(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE tender_rule_versions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tender_id UUID NOT NULL REFERENCES tenders(id),
  version INT NOT NULL,
  rules JSONB NOT NULL,
  created_by UUID REFERENCES users(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tender_id, version)
);

CREATE TABLE tender_clauses (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tender_id UUID NOT NULL REFERENCES tenders(id),
  clause_ref TEXT NOT NULL,
  text TEXT NOT NULL,
  UNIQUE (tender_id, clause_ref)
);

CREATE TABLE bids (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tender_id UUID NOT NULL REFERENCES tenders(id),
  bidder_name TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'draft'
    CHECK (status IN ('draft','processing','pending_review','compliant','non_compliant')),
  created_by UUID REFERENCES users(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_bids_tender_status ON bids (tender_id, status);

CREATE TABLE documents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  bid_id UUID NOT NULL REFERENCES bids(id),
  doc_type TEXT CHECK (doc_type IN ('pan_card','gst_certificate','msme_udyam','other')),
  doc_type_confidence REAL,
  storage_key TEXT NOT NULL,
  original_name TEXT NOT NULL,
  sha256 CHAR(64) NOT NULL,
  status TEXT NOT NULL DEFAULT 'uploaded'
    CHECK (status IN ('uploaded','extracting','extracted','failed')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (bid_id, sha256)
);

CREATE TABLE extractions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id UUID NOT NULL REFERENCES documents(id),
  fields JSONB NOT NULL,            -- matches docs/contracts/extraction.schema.json
  method TEXT NOT NULL,             -- 'regex','paddleocr+template','layoutlm','llm'
  model_version TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_extractions_document ON extractions (document_id);

CREATE TABLE verification_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  bid_id UUID NOT NULL REFERENCES bids(id),
  rule_version INT NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','done','failed')),
  started_at TIMESTAMPTZ,
  finished_at TIMESTAMPTZ
);

CREATE TABLE checks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id UUID NOT NULL REFERENCES verification_runs(id),
  bid_id UUID NOT NULL REFERENCES bids(id),
  rule_id TEXT NOT NULL,
  rule_version INT NOT NULL,
  severity TEXT NOT NULL CHECK (severity IN ('mandatory','optional')),
  result TEXT NOT NULL CHECK (result IN ('pass','fail','needs_review','skipped')),
  reason TEXT NOT NULL,
  evidence JSONB NOT NULL DEFAULT '[]',
  resolved_result TEXT CHECK (resolved_result IN ('pass','fail')),  -- set by a review
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (run_id, rule_id)
);
CREATE INDEX idx_checks_bid ON checks (bid_id);
CREATE INDEX idx_checks_review ON checks (result) WHERE result = 'needs_review';

CREATE TABLE reviews (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  check_id UUID NOT NULL REFERENCES checks(id),
  reviewer_id UUID NOT NULL REFERENCES users(id),
  decision TEXT NOT NULL CHECK (decision IN ('approve','reject')),
  comment TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (
  id BIGSERIAL PRIMARY KEY,
  actor_id UUID,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id UUID,
  details JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_entity ON audit_log (entity_type, entity_id);
```

## Rules for the schema
- **Append-only audit:** the application database role gets `INSERT` and `SELECT` on `audit_log`, and no `UPDATE` or `DELETE`. Enforce this in a migration, then test it.
- **Idempotency:** `UNIQUE (run_id, rule_id)` makes a retried worker safe.
- **Versioning:** rule sets are never edited in place. A change inserts a new `tender_rule_versions` row.
- **Effective result:** a reviewed check's effective result is `resolved_result` if set, otherwise `result`.
- **No personal data in logs:** store only what is needed in `details`.
- **Timestamps:** always `timestamptz`, UTC.

## Seed data
`backend/scripts/seed.py` creates one admin, one officer, one reviewer, one sample tender
with rules and clauses, and (from the dataset) a few sample bids. Passwords come from `.env`.

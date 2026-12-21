# PRD: Bid Compliance Verification for GeM Procurement

Status: Draft v1 | Build window: 30 days | Team: Code Blooded (3 members)

## 1. Problem
Evaluating a bid on a government e-procurement platform requires officials to examine
bidder documents (PAN, GST registration, MSME/Udyam) against tender eligibility conditions.
Manual checking is slow and error-prone, hides inconsistencies across documents, and leaves
weak records of why a decision was made. A wrongly rejected or wrongly accepted bid
undermines fairness, so results must be explainable.

## 2. Users
| Role | Needs |
|---|---|
| **Officer** | Create bids, upload documents, run verification, read results and reports |
| **Reviewer** | Resolve `needs_review` checks quickly, with evidence beside each item |
| **Admin** | Create tenders and rule sets, manage users, view audit trails |

## 3. Goals
1. Classify uploaded documents and extract structured fields with per-field confidence.
2. Validate formats and cross-check fields across documents.
3. Compare against **mock** government registries (clearly labelled simulation).
4. Apply versioned tender rules with a deterministic rule engine.
5. Route uncertain or contradictory cases to humans. Never reject on uncertain input.
6. Give every result an evidence trail and an append-only audit log.
7. Produce a PDF evaluation report.
8. Measure the system on a labelled synthetic dataset (see EVALUATION.md).

## 4. Non-goals
- Access to real government databases or real bidder documents.
- Awarding decisions, price comparison, technical spec scoring.
- Proving a document is forged. We flag inconsistency, not forgery.
- Production-scale throughput.

## 5. User stories
- As an officer, I upload a bidder's documents and see each document's type and extracted fields.
- As an officer, I run verification and see each rule's result with a plain-language reason.
- As a reviewer, I open the queue, see the document beside the extracted value, and approve or reject the check.
- As an admin, I define a tender's required documents and rules, and rule changes create a new version.
- As an auditor, I can follow any verdict back to the page, field, clause and rule behind it.

## 6. Functional requirements
| ID | Requirement | Phase |
|---|---|---|
| FR-1 | JWT login with roles officer, reviewer, admin | P1 |
| FR-2 | Create tenders with a versioned rule set and required documents | P2 |
| FR-3 | Create bids under a tender | P2 |
| FR-4 | Upload documents (PDF/PNG/JPG), hash-based duplicate rejection, private storage | P2 |
| FR-5 | Classify documents as `pan_card`, `gst_certificate`, `msme_udyam`, `other` | P2 |
| FR-6 | OCR and field extraction with confidence per field, page and position | P2 |
| FR-7 | Background processing with retries and idempotent re-runs | P2 |
| FR-8 | Mock GST, PAN and Udyam lookup service with failure modes | P2 |
| FR-9 | Rule engine: presence, format, cross-field, cross-document, date, lookup rules | P3 |
| FR-10 | Three-state outcome per rule and bid verdict aggregation | P3 |
| FR-11 | Review queue, review decisions, verdict recompute | P3 |
| FR-12 | Append-only audit log and evidence view | P3 |
| FR-13 | PDF report | P3 |
| FR-14 | Clause retrieval beside each result (thin RAG) | P4 |
| FR-15 | Workflow graph with a human-review pause (thin LangGraph) | P4 |
| FR-16 | Evaluation script producing the metrics table | P4 |

## 7. Non-functional requirements
- **Explainability:** every check stores rule id, rule version, inputs, reason and evidence.
- **Safety:** low confidence or lookup failure yields `needs_review`, never `fail`.
- **Reliability:** a crashed worker never creates duplicate results.
- **Security:** role-based access, private files, no secrets in Git, no personal data in logs.
- **Runs on a CPU-only laptop** with Docker Desktop.

## 8. Scope
**MVP (must ship):** FR-1 to FR-13, FR-16.
**Thin versions (ship if on schedule):** FR-14, FR-15.
**Cut:** AWS deployment (document the architecture), LayoutLM fine-tuning, Textract, tender-to-rules generation, multilingual, Kafka, MCP.
**Cut order if behind:** RAG, then LangGraph, then PDF polish (use template explanations).

## 9. Success measures
No target numbers are promised in advance. We report measured values for:
classification accuracy, field precision and recall, false rejection rate, false acceptance rate,
latency per document and per bid, and human-review rate (all defined in EVALUATION.md).

## 10. Assumptions and constraints
- Synthetic documents only. Real PAN, GST or Udyam documents must never enter the repo.
- Mock APIs simulate registries. Their results never count as official verification.
- Team laptops are CPU-only. OCR runs on CPU.
- Udyam and standard GST certificates do not normally carry an expiry date. Do not invent one.
  Date rules apply where a document carries a date (for example registration date vs bid deadline).

## 11. Risks
| Risk | Mitigation |
|---|---|
| PaddleOCR install problems on Windows | Time-box to half a day, fall back to Tesseract or EasyOCR |
| Dataset takes too long | Start day 1, 60 documents is enough |
| Features not integrating | Contracts in docs/contracts, walking skeleton, weekly integration |
| Scope creep | Freeze features on day 26 |

## 12. Open questions
- Exact tender documents used for the clause index (public sample tenders only).
- Which LLM, if any, drafts explanations. Template explanations are the default.

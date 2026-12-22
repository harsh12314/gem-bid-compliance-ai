"""Idempotent seed script for local development.

Creates one admin, one officer, one reviewer, and one sample tender with rules and clauses.
Passwords come from .env (SEED_ADMIN_PASSWORD, SEED_OFFICER_PASSWORD, SEED_REVIEWER_PASSWORD).
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_session_factory
from app.core.logging import get_logger
from app.core.security import hash_password
from app.models.entities import Tender, TenderClause, TenderRuleVersion, User

logger = get_logger(__name__)

SAMPLE_TENDER_TITLE = "Sample GeM IT Hardware Procurement (Synthetic)"

SAMPLE_RULES = [
    {
        "id": "R-PAN-REQ",
        "type": "presence",
        "doc_type": "pan_card",
        "field": "pan",
        "params": {},
        "severity": "mandatory",
        "clause_ref": "ITB 4.1(a)",
    },
    {
        "id": "R-GST-FMT",
        "type": "format",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"pattern": "^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"},
        "severity": "mandatory",
        "clause_ref": "ITB 4.2(a)",
    },
    {
        "id": "R-GST-PAN",
        "type": "cross_document",
        "doc_type": "gst_certificate",
        "field": "gstin",
        "params": {"match_doc": "pan_card", "match_field": "pan", "slice": [2, 12]},
        "severity": "mandatory",
        "clause_ref": "ITB 4.2(a)",
    },
]

SAMPLE_CLAUSES = [
    ("ITB 4.1(a)", "Bidder must submit a valid PAN card issued in the legal entity's name."),
    (
        "ITB 4.2(a)",
        "Bidder must provide an active GST registration certificate whose embedded PAN matches "
        "the submitted PAN card.",
    ),
]


def _upsert_user(db: Session, email: str, password: str, role: str) -> User:
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        return existing
    user = User(email=email, password_hash=hash_password(password), role=role)
    db.add(user)
    db.flush()
    return user


def seed(db: Session) -> None:
    """Insert baseline users and sample tender if they do not already exist."""
    settings = get_settings()

    admin = _upsert_user(db, "admin@example.com", settings.seed_admin_password, "admin")
    _upsert_user(db, "officer@example.com", settings.seed_officer_password, "officer")
    _upsert_user(db, "reviewer@example.com", settings.seed_reviewer_password, "reviewer")

    tender = db.scalar(select(Tender).where(Tender.title == SAMPLE_TENDER_TITLE))
    if tender is None:
        tender = Tender(
            title=SAMPLE_TENDER_TITLE,
            deadline=date(2027, 3, 31),
            required_documents=["pan_card", "gst_certificate", "msme_udyam"],
            current_rule_version=1,
            created_by=admin.id,
        )
        db.add(tender)
        db.flush()

        db.add(
            TenderRuleVersion(
                tender_id=tender.id,
                version=1,
                rules=SAMPLE_RULES,
                created_by=admin.id,
            )
        )
        for clause_ref, clause_text in SAMPLE_CLAUSES:
            db.add(
                TenderClause(
                    tender_id=tender.id,
                    clause_ref=clause_ref,
                    text=clause_text,
                )
            )

    db.commit()
    logger.info("Seed completed successfully.")


def main() -> None:
    session_factory = get_session_factory()
    with session_factory() as db:
        seed(db)


if __name__ == "__main__":
    main()

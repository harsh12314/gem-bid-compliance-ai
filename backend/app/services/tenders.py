from uuid import UUID

from fastapi import status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.entities import (
    AuditLog,
    Bid,
    Check,
    Document,
    Tender,
    TenderClause,
    TenderRuleVersion,
    User,
    VerificationRun,
)
from app.schemas.bids import BidCheckSummary, BidCreate, BidDetail, BidDocumentSummary
from app.schemas.tenders import (
    RuleSpec,
    RuleVersionResponse,
    RuleVersionUpdate,
    TenderCreate,
    TenderDetail,
)


def _validate_unique_rule_ids(rules: list[RuleSpec]) -> None:
    seen: set[str] = set()
    for rule in rules:
        if rule.id in seen:
            raise AppError(
                "validation_error",
                f"Duplicate rule id: {rule.id}",
                status_code=status.HTTP_400_BAD_REQUEST,
                details={"rule_id": rule.id},
            )
        seen.add(rule.id)


def _get_tender_or_404(db: Session, tender_id: UUID) -> Tender:
    tender = db.get(Tender, tender_id)
    if tender is None:
        raise AppError("not_found", "Tender not found", status_code=status.HTTP_404_NOT_FOUND)
    return tender


def create_tender(db: Session, payload: TenderCreate, actor: User) -> TenderDetail:
    """Create a tender with rule version 1 and optional clauses."""
    _validate_unique_rule_ids(payload.rules)

    clause_refs = [c.clause_ref for c in payload.clauses]
    if len(clause_refs) != len(set(clause_refs)):
        raise AppError(
            "validation_error",
            "Duplicate clause_ref in tender clauses",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    tender = Tender(
        title=payload.title.strip(),
        deadline=payload.deadline,
        required_documents=list(payload.required_documents),
        current_rule_version=1,
        created_by=actor.id,
    )
    db.add(tender)
    db.flush()

    rules_json = [r.model_dump() for r in payload.rules]
    db.add(
        TenderRuleVersion(
            tender_id=tender.id,
            version=1,
            rules=rules_json,
            created_by=actor.id,
        )
    )
    for clause in payload.clauses:
        db.add(
            TenderClause(
                tender_id=tender.id,
                clause_ref=clause.clause_ref.strip(),
                text=clause.text.strip(),
            )
        )

    db.add(
        AuditLog(
            actor_id=actor.id,
            action="tender.created",
            entity_type="tender",
            entity_id=tender.id,
            details={"rule_version": 1, "rule_count": len(payload.rules)},
        )
    )
    db.commit()
    db.refresh(tender)

    return TenderDetail(
        id=tender.id,
        title=tender.title,
        deadline=tender.deadline,
        required_documents=list(tender.required_documents),
        current_rule_version=tender.current_rule_version,
        created_at=tender.created_at,
        rules=payload.rules,
    )


def list_tenders(db: Session) -> list[Tender]:
    """List tenders newest first."""
    return list(db.scalars(select(Tender).order_by(desc(Tender.created_at))))


def get_tender_detail(db: Session, tender_id: UUID) -> TenderDetail:
    """Return a tender with its latest versioned rule set."""
    tender = _get_tender_or_404(db, tender_id)
    rule_ver = db.scalar(
        select(TenderRuleVersion).where(
            TenderRuleVersion.tender_id == tender.id,
            TenderRuleVersion.version == tender.current_rule_version,
        )
    )
    rules = [RuleSpec.model_validate(r) for r in (rule_ver.rules if rule_ver else [])]
    return TenderDetail(
        id=tender.id,
        title=tender.title,
        deadline=tender.deadline,
        required_documents=list(tender.required_documents),
        current_rule_version=tender.current_rule_version,
        created_at=tender.created_at,
        rules=rules,
    )


def add_rule_version(
    db: Session, tender_id: UUID, payload: RuleVersionUpdate, actor: User
) -> RuleVersionResponse:
    """Append a new rule version for a tender without modifying prior versions."""
    _validate_unique_rule_ids(payload.rules)
    tender = _get_tender_or_404(db, tender_id)

    new_version = tender.current_rule_version + 1
    rules_json = [r.model_dump() for r in payload.rules]
    rule_ver = TenderRuleVersion(
        tender_id=tender.id,
        version=new_version,
        rules=rules_json,
        created_by=actor.id,
    )
    db.add(rule_ver)
    tender.current_rule_version = new_version

    db.add(
        AuditLog(
            actor_id=actor.id,
            action="tender.rules_updated",
            entity_type="tender",
            entity_id=tender.id,
            details={"rule_version": new_version, "rule_count": len(payload.rules)},
        )
    )
    db.commit()
    db.refresh(rule_ver)

    return RuleVersionResponse(
        tender_id=tender.id,
        version=rule_ver.version,
        rules=payload.rules,
        created_at=rule_ver.created_at,
    )


def list_tender_clauses(db: Session, tender_id: UUID) -> list[TenderClause]:
    """Return clauses attached to a tender ordered by clause_ref."""
    _get_tender_or_404(db, tender_id)
    return list(
        db.scalars(
            select(TenderClause)
            .where(TenderClause.tender_id == tender_id)
            .order_by(TenderClause.clause_ref)
        )
    )


def create_bid(db: Session, tender_id: UUID, payload: BidCreate, actor: User) -> Bid:
    """Create a new bid in draft status under the given tender."""
    _get_tender_or_404(db, tender_id)
    bid = Bid(
        tender_id=tender_id,
        bidder_name=payload.bidder_name.strip(),
        status="draft",
        created_by=actor.id,
    )
    db.add(bid)
    db.flush()

    db.add(
        AuditLog(
            actor_id=actor.id,
            action="bid.created",
            entity_type="bid",
            entity_id=bid.id,
            details={"tender_id": str(tender_id)},
        )
    )
    db.commit()
    db.refresh(bid)
    return bid


def list_tender_bids(db: Session, tender_id: UUID) -> list[Bid]:
    """List bids for a tender newest first."""
    _get_tender_or_404(db, tender_id)
    return list(
        db.scalars(select(Bid).where(Bid.tender_id == tender_id).order_by(desc(Bid.created_at)))
    )


def get_bid_detail(db: Session, bid_id: UUID) -> BidDetail:
    """Return a bid with its uploaded documents and latest verification run checks."""
    bid = db.get(Bid, bid_id)
    if bid is None:
        raise AppError("not_found", "Bid not found", status_code=status.HTTP_404_NOT_FOUND)

    docs = list(
        db.scalars(select(Document).where(Document.bid_id == bid.id).order_by(Document.created_at))
    )
    latest_run = db.scalar(
        select(VerificationRun)
        .where(VerificationRun.bid_id == bid.id)
        .order_by(desc(VerificationRun.started_at), desc(VerificationRun.id))
    )
    checks: list[Check] = []
    if latest_run is not None:
        checks = list(
            db.scalars(select(Check).where(Check.run_id == latest_run.id).order_by(Check.rule_id))
        )

    return BidDetail(
        id=bid.id,
        tender_id=bid.tender_id,
        bidder_name=bid.bidder_name,
        status=bid.status,  # type: ignore[arg-type]
        created_at=bid.created_at,
        updated_at=bid.updated_at,
        documents=[BidDocumentSummary.model_validate(d) for d in docs],
        latest_run_id=latest_run.id if latest_run else None,
        latest_run_status=latest_run.status if latest_run else None,
        checks=[BidCheckSummary.model_validate(c) for c in checks],
    )

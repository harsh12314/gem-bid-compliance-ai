from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user, require_roles
from app.models.entities import User
from app.schemas.tenders import (
    RuleVersionResponse,
    RuleVersionUpdate,
    TenderClauseResponse,
    TenderCreate,
    TenderDetail,
    TenderSummary,
)
from app.services import tenders as tender_service

router = APIRouter(prefix="/tenders", tags=["tenders"])


@router.post("", response_model=TenderDetail, status_code=status.HTTP_201_CREATED)
def create_tender(
    payload: TenderCreate,
    db: Session = Depends(get_db),  # noqa: B008
    actor: User = Depends(require_roles("admin")),  # noqa: B008
) -> TenderDetail:
    """Create a new tender with rule version 1 (admin only)."""
    return tender_service.create_tender(db, payload, actor)


@router.get("", response_model=list[TenderSummary])
def list_tenders(
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[TenderSummary]:
    """List all tenders."""
    tenders = tender_service.list_tenders(db)
    return [TenderSummary.model_validate(t) for t in tenders]


@router.get("/{tender_id}", response_model=TenderDetail)
def get_tender(
    tender_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> TenderDetail:
    """Return tender metadata and latest rule version."""
    return tender_service.get_tender_detail(db, tender_id)


@router.put("/{tender_id}/rules", response_model=RuleVersionResponse)
def update_tender_rules(
    tender_id: UUID,
    payload: RuleVersionUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    actor: User = Depends(require_roles("admin")),  # noqa: B008
) -> RuleVersionResponse:
    """Create a new rule version for a tender (admin only; never edits in place)."""
    return tender_service.add_rule_version(db, tender_id, payload, actor)


@router.get("/{tender_id}/clauses", response_model=list[TenderClauseResponse])
def get_tender_clauses(
    tender_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[TenderClauseResponse]:
    """List tender clauses used for explanations."""
    clauses = tender_service.list_tender_clauses(db, tender_id)
    return [TenderClauseResponse.model_validate(c) for c in clauses]

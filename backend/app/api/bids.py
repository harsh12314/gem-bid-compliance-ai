from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_current_user, require_roles
from app.models.entities import User
from app.schemas.bids import BidCreate, BidDetail, BidSummary
from app.services import tenders as tender_service

router = APIRouter(tags=["bids"])


@router.post(
    "/tenders/{tender_id}/bids",
    response_model=BidSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_bid(
    tender_id: UUID,
    payload: BidCreate,
    db: Session = Depends(get_db),  # noqa: B008
    actor: User = Depends(require_roles("officer")),  # noqa: B008
) -> BidSummary:
    """Create a bid in draft status under a tender (officer or admin)."""
    bid = tender_service.create_bid(db, tender_id, payload, actor)
    return BidSummary.model_validate(bid)


@router.get("/tenders/{tender_id}/bids", response_model=list[BidSummary])
def list_tender_bids(
    tender_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> list[BidSummary]:
    """List bids submitted for a tender."""
    bids = tender_service.list_tender_bids(db, tender_id)
    return [BidSummary.model_validate(b) for b in bids]


@router.get("/bids/{bid_id}", response_model=BidDetail)
def get_bid(
    bid_id: UUID,
    db: Session = Depends(get_db),  # noqa: B008
    _user: User = Depends(get_current_user),  # noqa: B008
) -> BidDetail:
    """Return bid metadata, documents, and latest verification checks."""
    return tender_service.get_bid_detail(db, bid_id)

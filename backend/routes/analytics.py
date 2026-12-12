"""Productivity Analytics routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.user import User
from backend.schemas.analytics import AnalyticsOverview, ProductivityReport
from backend.services.analytics_service import get_overview, get_productivity_report
from backend.utils.security import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview", response_model=AnalyticsOverview)
def overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_overview(db, current_user.id)


@router.get("/productivity", response_model=ProductivityReport)
def productivity(
    days: int = Query(default=14, ge=7, le=90),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_productivity_report(db, current_user.id, days=days)

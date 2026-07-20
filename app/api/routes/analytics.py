"""Analytics routes: history summaries and the weekly dashboard."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.analytics import DashboardOut, PlanSummary
from app.services import analytics_service

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/history", response_model=list[PlanSummary])
def history(
    days: int = Query(default=60, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[PlanSummary]:
    """Per-day completion summaries for the history calendar/list."""
    return analytics_service.get_history(db, current_user.id, days=days)


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    trend_days: int = Query(default=7, ge=1, le=31),
    window_days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DashboardOut:
    """Weekly stats: trend, skipped categories, productive hours, streak."""
    return analytics_service.build_dashboard(
        db, current_user.id, trend_days=trend_days, window_days=window_days
    )

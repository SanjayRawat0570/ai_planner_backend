"""Recurring-routine routes: detect templates and apply them to a day."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.plan import PlanOut
from app.schemas.routine import ApplyRoutineRequest, RoutineTemplate
from app.services import routine_service

router = APIRouter(prefix="/api/routines", tags=["routines"])


@router.get("", response_model=list[RoutineTemplate])
def list_routines(
    window_days: int = Query(default=14, ge=3, le=60),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[RoutineTemplate]:
    """Detected recurring tasks the user can reuse as templates."""
    return routine_service.detect_routines(
        db, current_user.id, window_days=window_days
    )


@router.post("/apply", response_model=PlanOut)
def apply_routines(
    payload: ApplyRoutineRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PlanOut:
    """Add the selected routine tasks to the target date's plan."""
    return routine_service.apply_routines(
        db, current_user.id, target=payload.date, titles=payload.titles
    )

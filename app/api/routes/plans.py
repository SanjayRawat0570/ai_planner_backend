"""Plan routes: generate, fetch today, fetch by date/id."""
from __future__ import annotations

import uuid
from datetime import date as date_type
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.plan import PlanGenerateRequest, PlanOut, ReplanRequest
from app.schemas.review import DailyReviewOut
from app.schemas.task import TaskOut
from app.services import history_service, plan_service, review_service
from app.services.gemini_service import GeminiError, gemini_service

router = APIRouter(prefix="/api/plans", tags=["plans"])


@router.post("", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
def generate_plan(
    payload: PlanGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PlanOut:
    """Generate a plan from natural language and save it.

    If a plan already exists for the target date and `force` is false, returns
    HTTP 409 so the frontend can ask the user to confirm replacement.
    """
    plan_date = payload.date or date_type.today()

    existing = plan_service.get_plan_for_date(db, current_user.id, plan_date)
    if existing is not None and not payload.force:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={
                "message": "A plan already exists for this date. Confirm to replace it.",
                "existing_plan_id": str(existing.id),
            },
        )

    # Context-aware planning: feed the last 7 days of history to Gemini.
    history_summary = history_service.build_history_summary(
        db, current_user.id, before=plan_date, days=7
    )

    try:
        gemini_plan = gemini_service.generate_plan(
            prompt=payload.prompt,
            plan_date=plan_date,
            history_summary=history_summary,
            carry_forward=payload.carry_forward or None,
        )
    except GeminiError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=exc.friendly) from exc

    plan = plan_service.create_plan_from_gemini(
        db, user_id=current_user.id, plan_date=plan_date, gemini_plan=gemini_plan
    )
    return plan


@router.get("/carry-forward", response_model=list[TaskOut])
def carry_forward(
    date: date_type | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[TaskOut]:
    """Incomplete tasks from the previous day, suggested for the target date."""
    target = date or date_type.today()
    return history_service.get_carry_forward(db, current_user.id, for_date=target)


@router.get("/today", response_model=PlanOut | None)
def get_today(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PlanOut | None:
    """Return today's plan, or null if none exists yet."""
    plan = plan_service.get_plan_for_date(db, current_user.id, date_type.today())
    return plan


@router.get("/by-date/{plan_date}", response_model=PlanOut | None)
def get_by_date(
    plan_date: date_type,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PlanOut | None:
    """Return the plan for a specific date, or null."""
    return plan_service.get_plan_for_date(db, current_user.id, plan_date)


@router.get("/{plan_id}", response_model=PlanOut)
def get_by_id(
    plan_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PlanOut:
    """Return a plan by id (must belong to the current user)."""
    plan = plan_service.get_plan_by_id(db, current_user.id, plan_id)
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan not found")
    return plan


@router.post("/{plan_id}/replan", response_model=PlanOut)
def replan(
    plan_id: uuid.UUID,
    payload: ReplanRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PlanOut:
    """Reshuffle the remaining (not-yet-done) tasks from the current time onward.

    Completed/partial tasks are preserved; pending/skipped tasks are replaced by
    an AI-reshuffled set that fits the rest of the day.
    """
    plan = plan_service.get_plan_by_id(db, current_user.id, plan_id)
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan not found")

    now = payload.current_time or datetime.now().time().replace(second=0, microsecond=0)

    completed = [
        f"{t.title} ({t.start_time.strftime('%H:%M')}-{t.end_time.strftime('%H:%M')})"
        for t in plan.tasks
        if t.status.value in ("done", "partial")
    ]
    remaining = [
        t.title
        for t in plan.tasks
        if t.status.value in ("pending", "skipped") and t.category.value != "break"
    ]
    if not remaining:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "There are no remaining tasks to replan.",
        )

    history_summary = history_service.build_history_summary(
        db, current_user.id, before=plan.date, days=7
    )
    try:
        gemini_plan = gemini_service.generate_replan(
            plan_date=plan.date,
            current_time=now,
            completed=completed,
            remaining=remaining,
            message=payload.message,
            history_summary=history_summary,
        )
    except GeminiError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=exc.friendly) from exc

    return plan_service.apply_replan(db, plan=plan, gemini_plan=gemini_plan)


@router.post("/{plan_id}/review", response_model=DailyReviewOut)
def create_review(
    plan_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DailyReviewOut:
    """Generate (or regenerate) the end-of-day AI review for a plan."""
    plan = plan_service.get_plan_by_id(db, current_user.id, plan_id)
    if plan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Plan not found")

    try:
        return review_service.generate_and_store_review(db, plan=plan)
    except GeminiError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=exc.friendly) from exc

"""Business logic for creating, replacing, and scoring plans.

Kept free of FastAPI/HTTP concerns so it is easy to unit test.
"""
from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import PlanSource, TaskStatus
from app.models.plan import Plan
from app.models.task import Task
from app.models.task_status_history import TaskStatusHistory
from app.schemas.gemini import GeminiPlan

# Status weights for the completion score: done=1, partial=0.5, else 0.
_STATUS_WEIGHT = {
    TaskStatus.done: 1.0,
    TaskStatus.partial: 0.5,
    TaskStatus.skipped: 0.0,
    TaskStatus.pending: 0.0,
}


def get_plan_for_date(db: Session, user_id: uuid.UUID, plan_date: date) -> Plan | None:
    """Return the user's plan for a given date, or None."""
    stmt = select(Plan).where(Plan.user_id == user_id, Plan.date == plan_date)
    return db.execute(stmt).scalar_one_or_none()


def get_plan_by_id(db: Session, user_id: uuid.UUID, plan_id: uuid.UUID) -> Plan | None:
    """Return a plan by id, scoped to the owning user."""
    stmt = select(Plan).where(Plan.id == plan_id, Plan.user_id == user_id)
    return db.execute(stmt).scalar_one_or_none()


def create_plan_from_gemini(
    db: Session,
    *,
    user_id: uuid.UUID,
    plan_date: date,
    gemini_plan: GeminiPlan,
    source: PlanSource = PlanSource.generated,
) -> Plan:
    """Persist a validated Gemini plan, replacing any existing plan for the date.

    The caller is responsible for confirming replacement (force flag).
    """
    existing = get_plan_for_date(db, user_id, plan_date)
    if existing is not None:
        db.delete(existing)  # cascade removes tasks + history
        db.flush()

    plan = Plan(
        user_id=user_id,
        date=plan_date,
        summary=gemini_plan.summary,
        source=source,
        completion_score=0.0,
    )
    db.add(plan)
    db.flush()  # assign plan.id

    for index, gtask in enumerate(gemini_plan.tasks):
        db.add(
            Task(
                plan_id=plan.id,
                title=gtask.title,
                start_time=gtask.start,
                end_time=gtask.end,
                priority=gtask.priority,
                category=gtask.category,
                ai_tag=gtask.ai_tag,
                notes=gtask.notes,
                status=TaskStatus.pending,
                order_index=index,
            )
        )

    db.commit()
    db.refresh(plan)
    return plan


def apply_replan(
    db: Session, *, plan: Plan, gemini_plan: GeminiPlan
) -> Plan:
    """Replace the plan's not-yet-completed tasks with a reshuffled set.

    Completed tasks (done/partial) are preserved with their status and history;
    pending/skipped tasks are removed and replaced by the new remaining tasks.
    """
    kept = [t for t in plan.tasks if t.status in (TaskStatus.done, TaskStatus.partial)]
    to_remove = [t for t in plan.tasks if t.status in (TaskStatus.pending, TaskStatus.skipped)]
    for task in to_remove:
        db.delete(task)
    db.flush()

    # Re-index: kept tasks first (by start time), then the new reshuffled tasks.
    kept.sort(key=lambda t: t.start_time)
    for index, task in enumerate(kept):
        task.order_index = index

    next_index = len(kept)
    for offset, gtask in enumerate(gemini_plan.tasks):
        db.add(
            Task(
                plan_id=plan.id,
                title=gtask.title,
                start_time=gtask.start,
                end_time=gtask.end,
                priority=gtask.priority,
                category=gtask.category,
                ai_tag=gtask.ai_tag,
                notes=gtask.notes,
                status=TaskStatus.pending,
                order_index=next_index + offset,
            )
        )

    plan.source = PlanSource.replanned
    plan.summary = gemini_plan.summary or plan.summary
    db.flush()
    plan.completion_score = compute_completion_score(plan)
    db.commit()
    db.refresh(plan)
    return plan


def update_task_status(
    db: Session, *, task: Task, status: TaskStatus
) -> Plan:
    """Update a task's status, record history, and recompute the plan score."""
    task.status = status
    db.add(TaskStatusHistory(task_id=task.id, status=status))
    db.flush()

    plan = task.plan
    plan.completion_score = compute_completion_score(plan)
    db.commit()
    db.refresh(plan)
    return plan


def compute_completion_score(plan: Plan) -> float:
    """Return completion as a 0..1 fraction across the plan's non-break tasks.

    Breaks are excluded so that skipping a scheduled break doesn't penalize
    the user's productivity score.
    """
    scored = [t for t in plan.tasks if t.category.value != "break"]
    if not scored:
        return 0.0
    total = sum(_STATUS_WEIGHT[t.status] for t in scored)
    return round(total / len(scored), 4)

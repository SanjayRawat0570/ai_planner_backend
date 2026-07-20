"""Task routes: update a task's completion status."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.task import Task
from app.models.user import User
from app.schemas.plan import PlanOut
from app.schemas.task import TaskStatusUpdate
from app.services import plan_service

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.patch("/{task_id}/status", response_model=PlanOut)
def set_task_status(
    task_id: uuid.UUID,
    payload: TaskStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PlanOut:
    """Mark a task done/skipped/partial/pending and return the updated plan.

    Returning the whole plan lets the frontend refresh the progress bar in a
    single round-trip after an optimistic update.
    """
    task = db.get(Task, task_id)
    if task is None or task.plan.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")

    plan = plan_service.update_task_status(db, task=task, status=payload.status)
    return plan

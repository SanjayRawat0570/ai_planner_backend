"""Plan request/response schemas."""
from __future__ import annotations

import uuid
from datetime import date as date_type
from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PlanSource
from app.schemas.review import DailyReviewOut
from app.schemas.task import TaskOut


class PlanGenerateRequest(BaseModel):
    """Request to generate (or regenerate) a plan from natural language."""

    prompt: str = Field(min_length=1, max_length=4000)
    date: date_type | None = Field(
        default=None, description="Defaults to today (server local date) if omitted."
    )
    force: bool = Field(
        default=False,
        description="If a plan already exists for the date, set true to replace it.",
    )
    carry_forward: list[str] = Field(
        default_factory=list,
        description="Accepted carry-forward task titles from yesterday to include.",
    )


class ReplanRequest(BaseModel):
    """Request to reshuffle the remaining tasks of today's plan."""

    message: str | None = Field(
        default=None,
        max_length=500,
        description='Optional note, e.g. "I lost 2 hours".',
    )
    current_time: time | None = Field(
        default=None,
        description="Current local time HH:MM; defaults to server time if omitted.",
    )


class PlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    date: date_type
    summary: str
    source: PlanSource
    completion_score: float
    created_at: datetime
    updated_at: datetime
    tasks: list[TaskOut] = []
    review: DailyReviewOut | None = None


class PlanExistsError(BaseModel):
    """Returned (HTTP 409) when a plan already exists and force is false."""

    detail: str = "A plan already exists for this date."
    existing_plan_id: uuid.UUID

"""Schemas for history summaries and the analytics dashboard."""
from __future__ import annotations

import uuid
from datetime import date as date_type

from pydantic import BaseModel

from app.models.enums import Category


class PlanSummary(BaseModel):
    """Lightweight per-day summary used by the history list/calendar."""

    plan_id: uuid.UUID
    date: date_type
    summary: str
    completion_score: float  # 0..1
    done_count: int
    total_count: int


class TrendPoint(BaseModel):
    date: date_type
    score: float  # 0..1


class CategoryCount(BaseModel):
    category: Category
    count: int


class HourCount(BaseModel):
    hour: int  # 0..23
    count: int


class DashboardOut(BaseModel):
    """Everything the dashboard needs in a single round-trip."""

    trend: list[TrendPoint]
    skipped_categories: list[CategoryCount]
    productive_hours: list[HourCount]
    streak: int
    days_planned: int
    avg_completion: float  # 0..1 across the window
    best_hour: int | None  # hour with the most completed tasks, if any

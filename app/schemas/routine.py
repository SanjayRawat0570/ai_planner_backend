"""Routine (recurring pattern) schemas."""
from __future__ import annotations

from datetime import date as date_type
from datetime import time

from pydantic import BaseModel, Field

from app.models.enums import Category, Priority


class RoutineTemplate(BaseModel):
    """A detected recurring task the user can reuse."""

    title: str
    category: Category
    priority: Priority
    start_time: time
    end_time: time
    days_present: int  # how many of the recent days it appeared on
    window_days: int  # size of the window examined


class ApplyRoutineRequest(BaseModel):
    """Apply selected routine titles to a target date's plan."""

    date: date_type
    titles: list[str] = Field(min_length=1)

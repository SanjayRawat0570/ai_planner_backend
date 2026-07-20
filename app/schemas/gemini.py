"""Pydantic models that validate the JSON returned by Gemini.

These mirror the fixed response schema requested from the model. If Gemini
returns something that does not validate here, the service retries once and
then surfaces a clear error.
"""
from __future__ import annotations

from datetime import date as date_type
from datetime import time

from pydantic import BaseModel, Field, field_validator

from app.models.enums import AiTag, Category, Priority


def _parse_hhmm(value: str) -> time:
    """Parse 'HH:MM' (tolerating '9:00' and '24:00') into a time object."""
    value = value.strip()
    if value == "24:00":
        return time(23, 59)
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


def _coerce_ai_tag(value: object) -> object:
    """Normalize a few common variants Gemini may emit for ai_tag."""
    if isinstance(value, str):
        v = value.strip().lower().replace("_", "-").replace(" ", "-")
        if v in {"", "none", "null"}:
            return None
        if v in {"deepwork"}:
            return "deep-work"
        return v
    return value


class GeminiTask(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    start: time
    end: time
    priority: Priority
    category: Category
    ai_tag: AiTag | None = None
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("start", "end", mode="before")
    @classmethod
    def _coerce_time(cls, value: object) -> object:
        if isinstance(value, str):
            return _parse_hhmm(value)
        return value

    @field_validator("ai_tag", mode="before")
    @classmethod
    def _normalize_ai_tag(cls, value: object) -> object:
        return _coerce_ai_tag(value)


class GeminiPlan(BaseModel):
    date: date_type
    summary: str = Field(default="", max_length=500)
    tasks: list[GeminiTask] = Field(default_factory=list)


class GeminiReview(BaseModel):
    """Validates the end-of-day review JSON from Gemini."""

    went_well: str = Field(default="", max_length=1500)
    to_improve: str = Field(default="", max_length=1500)

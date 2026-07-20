"""Shared enumerations used across models and schemas."""
from __future__ import annotations

import enum


class Priority(str, enum.Enum):
    high = "high"
    medium = "medium"
    low = "low"


class Category(str, enum.Enum):
    study = "study"
    work = "work"
    health = "health"
    personal = "personal"
    break_ = "break"
    other = "other"


class TaskStatus(str, enum.Enum):
    pending = "pending"
    done = "done"
    skipped = "skipped"
    partial = "partial"


class AiTag(str, enum.Enum):
    urgent = "urgent"
    deep_work = "deep-work"
    routine = "routine"


class PlanSource(str, enum.Enum):
    generated = "generated"
    replanned = "replanned"


class ChatRole(str, enum.Enum):
    user = "user"
    assistant = "assistant"

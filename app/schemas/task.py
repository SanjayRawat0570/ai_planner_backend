"""Task request/response schemas."""
from __future__ import annotations

import uuid
from datetime import time

from pydantic import BaseModel, ConfigDict

from app.models.enums import AiTag, Category, Priority, TaskStatus


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    start_time: time
    end_time: time
    priority: Priority
    category: Category
    ai_tag: AiTag | None = None
    notes: str | None = None
    status: TaskStatus
    order_index: int


class TaskStatusUpdate(BaseModel):
    status: TaskStatus

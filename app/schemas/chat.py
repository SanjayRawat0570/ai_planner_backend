"""Chat request/response schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ChatRole


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: ChatRole
    content: str
    created_at: datetime


class ChatReply(BaseModel):
    """Returned by POST /api/chat: the persisted user + assistant messages."""

    user_message: ChatMessageOut
    assistant_message: ChatMessageOut

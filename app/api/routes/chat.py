"""Chat-with-your-planner routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.models.enums import ChatRole
from app.models.user import User
from app.schemas.chat import ChatMessageOut, ChatReply, ChatRequest
from app.services import chat_service
from app.services.gemini_service import GeminiError, gemini_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.get("/messages", response_model=list[ChatMessageOut])
def messages(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ChatMessageOut]:
    """Return the user's chat history (oldest first)."""
    return chat_service.get_history(db, current_user.id)


@router.post("", response_model=ChatReply)
def send(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatReply:
    """Answer a question using retrieval over the user's own history."""
    user_msg = chat_service.save_message(
        db, current_user.id, ChatRole.user, payload.message
    )

    context = chat_service.build_context(db, current_user.id, payload.message)
    try:
        answer = gemini_service.generate_chat_reply(
            question=payload.message, context=context
        )
    except GeminiError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=exc.friendly) from exc

    assistant_msg = chat_service.save_message(
        db, current_user.id, ChatRole.assistant, answer
    )
    return ChatReply(user_message=user_msg, assistant_message=assistant_msg)

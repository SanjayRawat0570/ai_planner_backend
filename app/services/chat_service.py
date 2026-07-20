"""Chat-with-your-planner: retrieval over the user's own data (mini-RAG).

We build a compact CONTEXT string from the user's plans/tasks — overall stats
plus tasks that match keywords in the question — and hand it to Gemini. All
retrieval is deterministic DB work; the LLM only phrases the answer.
"""
from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.chat_message import ChatMessage
from app.models.enums import ChatRole, TaskStatus
from app.models.plan import Plan

# Words ignored when extracting keywords from a question.
_STOPWORDS = {
    "how", "much", "many", "did", "do", "i", "my", "the", "a", "an", "of", "on",
    "in", "this", "that", "week", "month", "today", "yesterday", "have", "has",
    "was", "were", "am", "is", "are", "to", "for", "and", "or", "with", "get",
    "got", "been", "last", "over", "past", "time", "spend", "spent", "hours",
    "hour", "minutes", "what", "when", "which", "show", "me", "about", "days",
    "day", "you", "your",
}


def _keywords(question: str) -> list[str]:
    """Extract lowercase content words from a question."""
    tokens = re.findall(r"[a-zA-Z]{3,}", question.lower())
    return [t for t in tokens if t not in _STOPWORDS]


def _minutes(start, end) -> int:
    """Duration in minutes between two time objects (same day)."""
    return max(0, (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute))


def _load_recent_plans(db: Session, user_id: uuid.UUID, days: int) -> list[Plan]:
    since = date.today() - timedelta(days=days)
    stmt = (
        select(Plan)
        .where(Plan.user_id == user_id, Plan.date >= since)
        .options(selectinload(Plan.tasks))
        .order_by(Plan.date.asc())
    )
    return list(db.execute(stmt).scalars().all())


def build_context(db: Session, user_id: uuid.UUID, question: str, *, days: int = 35) -> str:
    """Build the retrieval CONTEXT string for the question."""
    plans = _load_recent_plans(db, user_id, days)
    if not plans:
        return "No planning history is available yet."

    keywords = _keywords(question)

    # --- Overall stats over the window ---
    total_days = len(plans)
    avg_completion = round(
        100 * sum(p.completion_score for p in plans) / total_days
    )
    start = plans[0].date.isoformat()
    end = plans[-1].date.isoformat()

    lines = [
        f"Window: {start} to {end} ({total_days} planned days).",
        f"Average completion: {avg_completion}%.",
    ]

    # --- Keyword-matched tasks (the "retrieval" step) ---
    if keywords:
        matched_minutes_done: dict[str, int] = defaultdict(int)
        matched_done: dict[str, int] = defaultdict(int)
        matched_total: dict[str, int] = defaultdict(int)
        examples: list[str] = []

        for plan in plans:
            for task in plan.tasks:
                title_l = task.title.lower()
                cat_l = task.category.value
                if any(k in title_l or k in cat_l for k in keywords):
                    key = task.title
                    matched_total[key] += 1
                    if task.status == TaskStatus.done:
                        matched_done[key] += 1
                        matched_minutes_done[key] += _minutes(
                            task.start_time, task.end_time
                        )
                    if len(examples) < 12:
                        examples.append(
                            f"{plan.date.isoformat()}: {task.title} "
                            f"({task.start_time.strftime('%H:%M')}-"
                            f"{task.end_time.strftime('%H:%M')}) — {task.status.value}"
                        )

        if matched_total:
            lines.append("")
            lines.append(f"Tasks matching {keywords}:")
            for title in sorted(matched_total, key=lambda t: -matched_total[t]):
                hrs = matched_minutes_done[title] / 60
                lines.append(
                    f"- '{title}': appeared {matched_total[title]}x, "
                    f"completed {matched_done[title]}x, "
                    f"~{hrs:.1f}h done."
                )
            lines.append("")
            lines.append("Matching occurrences:")
            lines.extend(f"- {e}" for e in examples)
        else:
            lines.append("")
            lines.append(f"No tasks matched {keywords} in this window.")

    return "\n".join(lines)


def get_history(db: Session, user_id: uuid.UUID, *, limit: int = 50) -> list[ChatMessage]:
    """Return the user's recent chat messages, oldest first."""
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.user_id == user_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(limit)
    )
    rows = list(db.execute(stmt).scalars().all())
    return list(reversed(rows))


def save_message(
    db: Session, user_id: uuid.UUID, role: ChatRole, content: str
) -> ChatMessage:
    """Persist a chat message."""
    msg = ChatMessage(user_id=user_id, role=role, content=content)
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg

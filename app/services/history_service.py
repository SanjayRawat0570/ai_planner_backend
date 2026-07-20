"""Builds context strings from the user's history for context-aware planning,
and detects carry-forward tasks from the previous day.
"""
from __future__ import annotations

import uuid
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import TaskStatus
from app.models.plan import Plan
from app.schemas.task import TaskOut


def _load_plans_between(
    db: Session, user_id: uuid.UUID, start: date, end: date
) -> list[Plan]:
    """Load plans in [start, end], with tasks eager-loaded, oldest first."""
    stmt = (
        select(Plan)
        .where(Plan.user_id == user_id, Plan.date >= start, Plan.date <= end)
        .options(selectinload(Plan.tasks))
        .order_by(Plan.date.asc())
    )
    return list(db.execute(stmt).scalars().all())


def build_history_summary(
    db: Session, user_id: uuid.UUID, *, before: date, days: int = 7
) -> str | None:
    """Return a compact text summary of the last `days` days before `before`.

    Returns None if there is no history, so callers can omit the section.
    """
    start = before - timedelta(days=days)
    end = before - timedelta(days=1)
    plans = _load_plans_between(db, user_id, start, end)
    if not plans:
        return None

    lines: list[str] = []
    skipped_by_cat: Counter[str] = Counter()
    done_hours: Counter[int] = Counter()
    # Track how often a given task title was skipped vs done (habit detection).
    skipped_titles: Counter[str] = Counter()

    for plan in plans:
        scored = [t for t in plan.tasks if t.category.value != "break"]
        done = sum(1 for t in scored if t.status == TaskStatus.done)
        pct = round(100 * plan.completion_score)
        lines.append(f"- {plan.date.isoformat()}: {pct}% ({done}/{len(scored)} done)")
        for t in plan.tasks:
            if t.status == TaskStatus.skipped:
                skipped_by_cat[t.category.value] += 1
                skipped_titles[t.title.lower()] += 1
            if t.status == TaskStatus.done:
                done_hours[t.start_time.hour] += 1

    parts = ["Daily completion (most recent last):", *lines]

    if done_hours:
        top_hours = [f"{h:02d}:00" for h, _ in done_hours.most_common(3)]
        parts.append("Most productive hours (most tasks completed): " + ", ".join(top_hours))

    if skipped_by_cat:
        top_skip = [f"{c} ({n})" for c, n in skipped_by_cat.most_common(3)]
        parts.append("Most skipped categories: " + ", ".join(top_skip))

    # Highlight tasks skipped on 2+ days as habits to reschedule.
    habitual = [title for title, n in skipped_titles.items() if n >= 2]
    if habitual:
        parts.append(
            "Frequently skipped tasks (consider rescheduling these to a better time): "
            + ", ".join(habitual[:4])
        )

    return "\n".join(parts)


def get_carry_forward(
    db: Session, user_id: uuid.UUID, *, for_date: date
) -> list[TaskOut]:
    """Return incomplete tasks from the day before `for_date` as suggestions.

    "Incomplete" = pending, skipped, or partial (i.e. not fully done) and not a
    break. These are surfaced so the user can accept/reject each when planning.
    """
    prev_day = for_date - timedelta(days=1)
    plans = _load_plans_between(db, user_id, prev_day, prev_day)
    if not plans:
        return []

    plan = plans[0]
    suggestions = [
        TaskOut.model_validate(t)
        for t in plan.tasks
        if t.category.value != "break" and t.status != TaskStatus.done
    ]
    return suggestions

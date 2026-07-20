"""Recurring-routine detection and application.

Detects tasks that recur across recent days (e.g. gym on 5 of the last 7 days)
and lets the user apply those templates to a new day.
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import TaskStatus
from app.models.plan import Plan
from app.models.task import Task
from app.schemas.routine import RoutineTemplate

# A task must appear on at least this fraction of recent days to be a routine.
_MIN_FRACTION = 0.5
_MIN_DAYS = 3


def _normalize(title: str) -> str:
    """Group similar titles (case-insensitive, trimmed)."""
    return title.strip().lower()


def _load_plans(db: Session, user_id: uuid.UUID, days: int) -> list[Plan]:
    since = date.today() - timedelta(days=days)
    stmt = (
        select(Plan)
        .where(Plan.user_id == user_id, Plan.date >= since)
        .options(selectinload(Plan.tasks))
        .order_by(Plan.date.asc())
    )
    return list(db.execute(stmt).scalars().all())


def detect_routines(
    db: Session, user_id: uuid.UUID, *, window_days: int = 14
) -> list[RoutineTemplate]:
    """Return recurring task templates from the recent window."""
    plans = _load_plans(db, user_id, window_days)
    if not plans:
        return []

    planned_days = len(plans)
    # For each normalized title, collect the tasks (to pick a representative).
    groups: dict[str, list[Task]] = defaultdict(list)
    days_seen: dict[str, set[date]] = defaultdict(set)

    for plan in plans:
        for task in plan.tasks:
            if task.category.value == "break":
                continue
            key = _normalize(task.title)
            groups[key].append(task)
            days_seen[key].add(plan.date)

    threshold = max(_MIN_DAYS, round(_MIN_FRACTION * planned_days))
    templates: list[RoutineTemplate] = []
    for key, tasks in groups.items():
        present = len(days_seen[key])
        if present < threshold:
            continue
        # Representative = the most common recent instance (last one wins here).
        rep = tasks[-1]
        templates.append(
            RoutineTemplate(
                title=rep.title,
                category=rep.category,
                priority=rep.priority,
                start_time=rep.start_time,
                end_time=rep.end_time,
                days_present=present,
                window_days=planned_days,
            )
        )

    templates.sort(key=lambda t: -t.days_present)
    return templates


def apply_routines(
    db: Session, user_id: uuid.UUID, *, target: date, titles: list[str]
) -> Plan:
    """Add selected routine tasks to the target date's plan.

    Creates an empty plan for the date if none exists. Skips titles that are
    already present on that day (case-insensitive) to avoid duplicates.
    """
    from app.models.enums import PlanSource
    from app.services.plan_service import compute_completion_score

    plan = db.execute(
        select(Plan)
        .where(Plan.user_id == user_id, Plan.date == target)
        .options(selectinload(Plan.tasks))
    ).scalar_one_or_none()

    if plan is None:
        plan = Plan(
            user_id=user_id,
            date=target,
            summary="Routine tasks",
            source=PlanSource.generated,
        )
        db.add(plan)
        db.flush()

    # Templates to apply, matched from the detected routines by title.
    detected = {t.title.lower(): t for t in detect_routines(db, user_id)}
    existing_titles = {t.title.lower() for t in plan.tasks}

    next_index = max((t.order_index for t in plan.tasks), default=-1) + 1
    for title in titles:
        tmpl = detected.get(title.lower())
        if tmpl is None or tmpl.title.lower() in existing_titles:
            continue
        db.add(
            Task(
                plan_id=plan.id,
                title=tmpl.title,
                start_time=tmpl.start_time,
                end_time=tmpl.end_time,
                priority=tmpl.priority,
                category=tmpl.category,
                status=TaskStatus.pending,
                order_index=next_index,
            )
        )
        existing_titles.add(tmpl.title.lower())
        next_index += 1

    db.flush()
    # Reorder tasks chronologically for a clean timeline.
    for index, task in enumerate(sorted(plan.tasks, key=lambda t: t.start_time)):
        task.order_index = index

    plan.completion_score = compute_completion_score(plan)
    db.commit()
    db.refresh(plan)
    return plan

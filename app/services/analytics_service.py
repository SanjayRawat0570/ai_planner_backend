"""Analytics: history summaries, weekly dashboard stats, and streaks.

All computation is done in Python over the user's plans. Data volumes for a
personal planner are tiny, so clarity is preferred over SQL aggregation.
"""
from __future__ import annotations

import uuid
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.enums import TaskStatus
from app.models.plan import Plan
from app.schemas.analytics import (
    CategoryCount,
    DashboardOut,
    HourCount,
    PlanSummary,
    TrendPoint,
)

# A day "counts" toward a streak when completion is at or above this fraction.
STREAK_THRESHOLD = 0.8


def _load_plans(
    db: Session, user_id: uuid.UUID, *, since: date | None = None
) -> list[Plan]:
    """Load the user's plans (with tasks eager-loaded), newest first."""
    stmt = (
        select(Plan)
        .where(Plan.user_id == user_id)
        .options(selectinload(Plan.tasks))
        .order_by(Plan.date.desc())
    )
    if since is not None:
        stmt = stmt.where(Plan.date >= since)
    return list(db.execute(stmt).scalars().all())


def _counts(plan: Plan) -> tuple[int, int]:
    """Return (done_count, scored_total) excluding break tasks."""
    scored = [t for t in plan.tasks if t.category.value != "break"]
    done = sum(1 for t in scored if t.status == TaskStatus.done)
    return done, len(scored)


def get_history(
    db: Session, user_id: uuid.UUID, *, days: int = 60
) -> list[PlanSummary]:
    """Return per-day summaries for the last `days` days, newest first."""
    since = date.today() - timedelta(days=days)
    plans = _load_plans(db, user_id, since=since)
    summaries: list[PlanSummary] = []
    for plan in plans:
        done, total = _counts(plan)
        summaries.append(
            PlanSummary(
                plan_id=plan.id,
                date=plan.date,
                summary=plan.summary,
                completion_score=plan.completion_score,
                done_count=done,
                total_count=total,
            )
        )
    return summaries


def _compute_streak(scores_by_date: dict[date, float], today: date) -> int:
    """Count consecutive qualifying days ending at today (or yesterday).

    An in-progress today that has no plan (or hasn't hit the threshold yet)
    does not break an otherwise-active streak: we start the walk from yesterday
    in that case.
    """
    def qualifies(d: date) -> bool:
        return scores_by_date.get(d, 0.0) >= STREAK_THRESHOLD

    cursor = today
    if not qualifies(today):
        # Don't penalize an unfinished today; start from yesterday.
        cursor = today - timedelta(days=1)

    streak = 0
    while qualifies(cursor):
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def build_dashboard(
    db: Session, user_id: uuid.UUID, *, trend_days: int = 7, window_days: int = 30
) -> DashboardOut:
    """Compute the weekly dashboard payload."""
    today = date.today()
    window_start = today - timedelta(days=window_days)
    plans = _load_plans(db, user_id, since=window_start)

    scores_by_date = {p.date: p.completion_score for p in plans}

    # --- Completion trend: one point per day for the last `trend_days` days ---
    trend: list[TrendPoint] = []
    for offset in range(trend_days - 1, -1, -1):
        d = today - timedelta(days=offset)
        trend.append(TrendPoint(date=d, score=scores_by_date.get(d, 0.0)))

    # --- Most skipped categories & best productive hours (over the window) ---
    skipped: Counter[str] = Counter()
    done_hours: Counter[int] = Counter()
    for plan in plans:
        for task in plan.tasks:
            if task.status == TaskStatus.skipped:
                skipped[task.category.value] += 1
            if task.status == TaskStatus.done:
                done_hours[task.start_time.hour] += 1

    skipped_categories = [
        CategoryCount(category=cat, count=count)  # type: ignore[arg-type]
        for cat, count in skipped.most_common()
    ]
    productive_hours = [
        HourCount(hour=hour, count=count)
        for hour, count in sorted(done_hours.items())
    ]
    best_hour = done_hours.most_common(1)[0][0] if done_hours else None

    # --- Streak & averages ---
    streak = _compute_streak(scores_by_date, today)
    days_planned = len(plans)
    avg_completion = (
        round(sum(p.completion_score for p in plans) / days_planned, 4)
        if days_planned
        else 0.0
    )

    return DashboardOut(
        trend=trend,
        skipped_categories=skipped_categories,
        productive_hours=productive_hours,
        streak=streak,
        days_planned=days_planned,
        avg_completion=avg_completion,
        best_hour=best_hour,
    )

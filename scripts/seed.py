"""Seed script: creates a demo user with 7 days of realistic history.

Run from the backend directory:
    python -m scripts.seed

This makes the analytics and (later) context-aware features testable
immediately. Safe to re-run: it clears the demo user's existing plans first.

Demo credentials:
    email:    demo@planpilot.app
    password: demopass123
"""
from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

# Ensure tables exist when running against SQLite without migrations.
import app.models  # noqa: F401
from app.core.security import hash_password
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.enums import Category, PlanSource, Priority, TaskStatus
from app.models.plan import Plan
from app.models.task import Task
from app.models.task_status_history import TaskStatusHistory
from app.models.user import User

DEMO_EMAIL = "demo@planpilot.app"
DEMO_PASSWORD = "demopass123"

# A realistic recurring weekday template: (title, start, end, priority, category)
TEMPLATE = [
    ("Morning routine & breakfast", time(7, 30), time(8, 30), Priority.medium, Category.personal),
    ("College / classes", time(9, 0), time(13, 0), Priority.high, Category.study),
    ("Lunch break", time(13, 0), time(13, 45), Priority.low, Category.break_),
    ("Study DSA (focus block)", time(14, 0), time(16, 0), Priority.high, Category.study),
    ("Work on portfolio project", time(16, 15), time(17, 30), Priority.medium, Category.work),
    ("Gym / workout", time(18, 0), time(19, 0), Priority.medium, Category.health),
    ("Dinner & wind down", time(20, 0), time(21, 0), Priority.low, Category.personal),
]


def _weighted_status(rng: random.Random, category: Category) -> TaskStatus:
    """Pick a plausible status. The morning gym-like items are skipped more."""
    if category == Category.break_:
        return TaskStatus.done
    roll = rng.random()
    if roll < 0.68:
        return TaskStatus.done
    if roll < 0.82:
        return TaskStatus.partial
    return TaskStatus.skipped


def seed() -> None:
    """Create/refresh the demo user and 7 days of history."""
    Base.metadata.create_all(bind=engine)
    rng = random.Random(42)  # deterministic seed for reproducible demo data

    with SessionLocal() as db:
        user = db.execute(select(User).where(User.email == DEMO_EMAIL)).scalar_one_or_none()
        if user is None:
            user = User(
                email=DEMO_EMAIL,
                hashed_password=hash_password(DEMO_PASSWORD),
                display_name="Demo User",
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        else:
            # Clear existing plans so re-runs are idempotent.
            for plan in list(user.plans):
                db.delete(plan)
            db.commit()

        today = date.today()
        for days_ago in range(7, 0, -1):  # 7 days ending yesterday
            plan_date = today - timedelta(days=days_ago)
            plan = Plan(
                user_id=user.id,
                date=plan_date,
                summary="A focused study day with an evening workout.",
                source=PlanSource.generated,
            )
            db.add(plan)
            db.flush()

            done_weight = 0.0
            scored = 0
            for index, (title, start, end, priority, category) in enumerate(TEMPLATE):
                status = _weighted_status(rng, category)
                task = Task(
                    plan_id=plan.id,
                    title=title,
                    start_time=start,
                    end_time=end,
                    priority=priority,
                    category=category,
                    status=status,
                    order_index=index,
                )
                db.add(task)
                db.flush()

                # Record a status-change event timestamped on that day.
                changed_at = datetime.combine(
                    plan_date, end, tzinfo=timezone.utc
                )
                db.add(
                    TaskStatusHistory(task_id=task.id, status=status, changed_at=changed_at)
                )

                if category != Category.break_:
                    scored += 1
                    done_weight += 1.0 if status == TaskStatus.done else (
                        0.5 if status == TaskStatus.partial else 0.0
                    )

            plan.completion_score = round(done_weight / scored, 4) if scored else 0.0
            db.commit()

        print(f"Seeded demo user '{DEMO_EMAIL}' with 7 days of history.")
        print(f"Login with password: {DEMO_PASSWORD}")


if __name__ == "__main__":
    seed()

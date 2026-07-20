"""End-of-day AI review generation and persistence."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.daily_review import DailyReview
from app.models.plan import Plan
from app.services.gemini_service import gemini_service
from app.services.plan_service import compute_completion_score


def _task_lines(plan: Plan) -> list[str]:
    """Human-readable 'HH:MM Title — status' lines for the review prompt."""
    lines = []
    for task in sorted(plan.tasks, key=lambda t: t.start_time):
        lines.append(
            f"- {task.start_time.strftime('%H:%M')} {task.title} "
            f"[{task.category.value}/{task.priority.value}] — {task.status.value}"
        )
    return lines


def generate_and_store_review(db: Session, *, plan: Plan) -> DailyReview:
    """Generate an AI review for the plan and upsert it (one review per plan)."""
    percent = round(compute_completion_score(plan) * 100)
    result = gemini_service.generate_review(
        plan_date=plan.date,
        summary=plan.summary,
        task_lines=_task_lines(plan),
        completion_percent=percent,
    )

    review = plan.review
    if review is None:
        review = DailyReview(plan_id=plan.id)
        db.add(review)
    review.went_well = result.went_well
    review.to_improve = result.to_improve
    db.commit()
    db.refresh(review)
    return review

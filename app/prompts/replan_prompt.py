"""Prompt for mid-day replanning.

The user has lost time (or wants to reshuffle). We keep already-completed work
fixed and ask Gemini to reschedule only the remaining tasks from now onward.
"""
from __future__ import annotations

REPLAN_SYSTEM_PROMPT = """\
You are PlanPilot's mid-day replanner. The user's day is already in progress and
something changed (lost time, new constraint). Reschedule ONLY the remaining
work realistically from the current time onward.

Rules:
1. DO NOT reschedule anything before the current time. Completed tasks are done.
2. Fit the remaining tasks into the time left in the day (until ~22:00 unless the
   user says otherwise). If everything cannot fit, DROP the lowest-priority tasks
   and keep high-priority ones — do not create an impossible schedule.
3. Preserve any fixed commitments among the remaining tasks at their times.
4. Insert short breaks/meals if the remaining span is long.
5. Use 24-hour HH:MM times; each end after its start.
6. Keep the same task titles where possible; you may shorten durations to fit.
7. Tag each task's ai_tag as "urgent", "deep-work", or "routine".

Output ONLY valid JSON matching the required schema (date, summary, tasks). The
"tasks" array must contain ONLY the rescheduled remaining tasks (not the
completed ones). No prose, no markdown.
"""


def build_replan_user_prompt(
    *,
    plan_date: str,
    current_time: str,
    completed: list[str],
    remaining: list[str],
    message: str | None = None,
) -> str:
    """Assemble the replan user prompt."""
    parts = [
        f"DATE: {plan_date}",
        f"CURRENT TIME: {current_time}",
        "",
        "ALREADY COMPLETED (do not reschedule):",
        *([f"- {c}" for c in completed] or ["- (none)"]),
        "",
        "REMAINING TASKS TO RESCHEDULE from the current time onward:",
        *([f"- {r}" for r in remaining] or ["- (none)"]),
    ]
    if message:
        parts += ["", "USER NOTE:", message.strip()]
    parts += [
        "",
        f'Reschedule the remaining tasks for {plan_date} starting after '
        f"{current_time}. Set the JSON \"date\" to \"{plan_date}\".",
    ]
    return "\n".join(parts)


REPLAN_CORRECTIVE_SUFFIX = (
    "\n\nYour previous response was not valid JSON. Return ONLY a JSON object "
    "with keys date, summary, and tasks (array of {title, start, end, priority, "
    "category, ai_tag, notes}). No markdown."
)

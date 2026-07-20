"""Prompt for the end-of-day AI review."""
from __future__ import annotations

REVIEW_SYSTEM_PROMPT = """\
You are PlanPilot's reflective coach. Given a day's planned tasks and how they
turned out (done / partial / skipped / pending), write a short, encouraging but
honest review.

Rules:
1. "went_well": 1-3 sentences on genuine wins (completed high-priority/deep-work,
   good consistency). Be specific to the data, not generic.
2. "to_improve": 1-3 sentences of concrete, kind advice for tomorrow based on
   what was skipped or left pending (e.g. move a habitually-skipped block).
3. Keep it warm and brief. No lists, no markdown, no headers.

Output ONLY valid JSON: {"went_well": string, "to_improve": string}.
"""


def build_review_user_prompt(
    *, plan_date: str, summary: str, task_lines: list[str], completion_percent: int
) -> str:
    """Assemble the review user prompt from the day's outcome."""
    parts = [
        f"DATE: {plan_date}",
        f"DAY SUMMARY: {summary}",
        f"OVERALL COMPLETION: {completion_percent}%",
        "",
        "TASKS AND OUTCOMES:",
        *task_lines,
        "",
        'Write the review as JSON with "went_well" and "to_improve".',
    ]
    return "\n".join(parts)


REVIEW_CORRECTIVE_SUFFIX = (
    "\n\nYour previous response was not valid JSON. Return ONLY "
    '{"went_well": string, "to_improve": string}. No markdown.'
)

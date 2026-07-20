"""System prompt and prompt builders for plan generation.

The prompt is intentionally explicit about constraints so the model produces
realistic, non-overpacked plans that respect fixed commitments.
"""
from __future__ import annotations

PLAN_SYSTEM_PROMPT = """\
You are PlanPilot, an expert daily planning assistant. You turn a person's
free-text description of their day into a realistic, well-structured schedule.

Follow these rules strictly:
1. RESPECT FIXED COMMITMENTS. If the user states a fixed time (classes,
   meetings, appointments), schedule those tasks at exactly those times and
   never move or overlap them.
2. BE REALISTIC. Do not over-pack the day. Leave transition time between
   blocks. A person cannot do 16 hours of deep work.
3. INSERT BREAKS AND MEALS. Add short breaks between long focus blocks and
   include reasonable meal times (breakfast/lunch/dinner) if the day spans them.
4. HONOR STATED DURATIONS. If the user says "study DSA for 2 hours", allocate
   roughly 2 hours (split into focus blocks with breaks if long).
5. USE 24-HOUR TIME in HH:MM format. Times must be within a single day and
   each task's end must be after its start.
6. PRIORITIES: mark truly important/deadline items "high", supporting work
   "medium", and routine/optional items "low".
7. CATEGORIES must be one of: study, work, health, personal, break, other.
8. Keep "notes" to a short, optional actionable tip (or omit it).
9. If HISTORY is provided, adapt to the user's real patterns (e.g. if they
   consistently skip early-morning workouts, schedule exercise later).
10. PRIORITY INTELLIGENCE: tag every task with an "ai_tag" of exactly one of:
    - "urgent": time-sensitive or deadline-driven work.
    - "deep-work": requires sustained focus (studying, coding, writing, design).
    - "routine": habitual or low-cognitive-load (meals, commute, chores, breaks).
11. Schedule "deep-work" tasks during the user's MOST PRODUCTIVE HOURS when
    HISTORY provides them, unless a fixed commitment occupies that time.

Output ONLY valid JSON matching the required schema. No prose, no markdown.
"""


def build_plan_user_prompt(
    *,
    prompt: str,
    plan_date: str,
    history_summary: str | None = None,
    carry_forward: list[str] | None = None,
) -> str:
    """Assemble the user-facing portion of the plan-generation prompt."""
    parts = [
        f"TARGET DATE: {plan_date}",
        "",
        "USER REQUEST (natural language):",
        prompt.strip(),
    ]
    if carry_forward:
        parts += [
            "",
            "CARRIED-OVER TASKS from yesterday the user may want to include:",
            *[f"- {item}" for item in carry_forward],
        ]
    if history_summary:
        parts += [
            "",
            "HISTORY (summary of the user's last 7 days — use to plan realistically):",
            history_summary.strip(),
        ]
    parts += [
        "",
        f'Produce the plan for {plan_date}. Set the JSON "date" field to exactly "{plan_date}".',
    ]
    return "\n".join(parts)


CORRECTIVE_SUFFIX = (
    "\n\nYour previous response could not be parsed as valid JSON matching the "
    "schema. Return ONLY a single JSON object with keys: date (YYYY-MM-DD), "
    "summary (string), and tasks (array of objects with title, start (HH:MM), "
    "end (HH:MM), priority, category, ai_tag, notes). No markdown, no commentary."
)

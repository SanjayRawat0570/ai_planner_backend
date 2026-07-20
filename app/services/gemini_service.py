"""The single module that owns all Google Gemini interactions.

Design goals:
- The API key never leaves the backend.
- Every generation call requests JSON-only output using a fixed response schema,
  so parsing is stable.
- Responses are validated with Pydantic. On validation failure we retry ONCE
  with a corrective instruction, then raise a clear error.
- Rate-limit / transport errors are wrapped in `GeminiError` so callers can show
  a friendly message instead of crashing.
- If no API key is configured, realistic MOCK data is returned so the whole app
  is runnable before wiring the real key.

Public methods:
- generate_plan   — natural language -> structured day plan (context-aware).
- generate_replan — reshuffle the remaining tasks mid-day.
- generate_review — end-of-day reflective summary.
"""
from __future__ import annotations

import json
import logging
from datetime import date, time
from typing import Any, Callable, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.prompts.plan_prompt import (
    CORRECTIVE_SUFFIX,
    PLAN_SYSTEM_PROMPT,
    build_plan_user_prompt,
)
from app.prompts.replan_prompt import (
    REPLAN_CORRECTIVE_SUFFIX,
    REPLAN_SYSTEM_PROMPT,
    build_replan_user_prompt,
)
from app.prompts.review_prompt import (
    REVIEW_CORRECTIVE_SUFFIX,
    REVIEW_SYSTEM_PROMPT,
    build_review_user_prompt,
)
from app.prompts.chat_prompt import CHAT_SYSTEM_PROMPT, build_chat_user_prompt
from app.schemas.gemini import GeminiPlan, GeminiReview

logger = logging.getLogger("planpilot.gemini")

TModel = TypeVar("TModel", bound=BaseModel)


class GeminiError(Exception):
    """Raised when Gemini cannot produce a usable result.

    `friendly` is a user-safe message; `detail` is for logs.
    """

    def __init__(self, friendly: str, detail: str | None = None) -> None:
        super().__init__(detail or friendly)
        self.friendly = friendly
        self.detail = detail or friendly


# --- Response schemas handed to Gemini via response_schema -------------------

_TASK_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "start": {"type": "string"},
        "end": {"type": "string"},
        "priority": {"type": "string", "enum": ["high", "medium", "low"]},
        "category": {
            "type": "string",
            "enum": ["study", "work", "health", "personal", "break", "other"],
        },
        "ai_tag": {"type": "string", "enum": ["urgent", "deep-work", "routine"]},
        "notes": {"type": "string"},
    },
    "required": ["title", "start", "end", "priority", "category", "ai_tag"],
}

PLAN_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "date": {"type": "string"},
        "summary": {"type": "string"},
        "tasks": {"type": "array", "items": _TASK_SCHEMA},
    },
    "required": ["date", "summary", "tasks"],
}

REVIEW_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "went_well": {"type": "string"},
        "to_improve": {"type": "string"},
    },
    "required": ["went_well", "to_improve"],
}


class GeminiService:
    """Thin wrapper around the Gemini client with validation + mock fallback."""

    def __init__(self) -> None:
        self._model = None
        if settings.gemini_enabled:
            self._configure_client()

    def _configure_client(self) -> None:
        """Lazily configure the google-generativeai client."""
        try:
            import google.generativeai as genai

            genai.configure(api_key=settings.gemini_api_key)
            self._model = genai.GenerativeModel(settings.gemini_model)
        except Exception as exc:  # pragma: no cover - import/config guard
            logger.warning("Failed to configure Gemini client: %s", exc)
            self._model = None

    # ---- public API ----------------------------------------------------

    def generate_plan(
        self,
        *,
        prompt: str,
        plan_date: date,
        history_summary: str | None = None,
        carry_forward: list[str] | None = None,
    ) -> GeminiPlan:
        """Generate and validate a structured plan (context-aware when history
        and carry-forward items are supplied). Falls back to a mock plan."""
        if self._model is None:
            logger.info("GEMINI_API_KEY not set — returning mock plan.")
            return self._mock_plan(prompt=prompt, plan_date=plan_date)

        user_prompt = build_plan_user_prompt(
            prompt=prompt,
            plan_date=plan_date.isoformat(),
            history_summary=history_summary,
            carry_forward=carry_forward,
        )
        return self._generate(
            system_prompt=PLAN_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=PLAN_RESPONSE_SCHEMA,
            model_cls=GeminiPlan,
            corrective_suffix=CORRECTIVE_SUFFIX,
        )

    def generate_replan(
        self,
        *,
        plan_date: date,
        current_time: time,
        completed: list[str],
        remaining: list[str],
        message: str | None = None,
        history_summary: str | None = None,
    ) -> GeminiPlan:
        """Reschedule the remaining tasks from `current_time` onward."""
        if self._model is None:
            logger.info("GEMINI_API_KEY not set — returning mock replan.")
            return self._mock_replan(
                plan_date=plan_date, current_time=current_time, remaining=remaining
            )

        user_prompt = build_replan_user_prompt(
            plan_date=plan_date.isoformat(),
            current_time=current_time.strftime("%H:%M"),
            completed=completed,
            remaining=remaining,
            message=message,
        )
        if history_summary:
            user_prompt += f"\n\nHISTORY (for realism):\n{history_summary}"
        return self._generate(
            system_prompt=REPLAN_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=PLAN_RESPONSE_SCHEMA,
            model_cls=GeminiPlan,
            corrective_suffix=REPLAN_CORRECTIVE_SUFFIX,
        )

    def generate_review(
        self,
        *,
        plan_date: date,
        summary: str,
        task_lines: list[str],
        completion_percent: int,
    ) -> GeminiReview:
        """Produce a short end-of-day review."""
        if self._model is None:
            logger.info("GEMINI_API_KEY not set — returning mock review.")
            return self._mock_review(completion_percent=completion_percent)

        user_prompt = build_review_user_prompt(
            plan_date=plan_date.isoformat(),
            summary=summary,
            task_lines=task_lines,
            completion_percent=completion_percent,
        )
        return self._generate(
            system_prompt=REVIEW_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=REVIEW_RESPONSE_SCHEMA,
            model_cls=GeminiReview,
            corrective_suffix=REVIEW_CORRECTIVE_SUFFIX,
        )

    def generate_chat_reply(self, *, question: str, context: str) -> str:
        """Answer a question about the user's data using retrieved context.

        Returns plain text (not JSON). Falls back to a deterministic reply that
        surfaces the retrieved context when no API key is configured.
        """
        if self._model is None:
            logger.info("GEMINI_API_KEY not set — returning mock chat reply.")
            return self._mock_chat_reply(question=question, context=context)

        user_prompt = build_chat_user_prompt(question=question, context=context)
        try:
            response = self._model.generate_content(  # type: ignore[union-attr]
                [CHAT_SYSTEM_PROMPT, user_prompt],
                generation_config={"temperature": 0.4},
            )
            text = (response.text or "").strip()
            return text or "I couldn't find an answer in your history for that."
        except Exception as exc:  # noqa: BLE001
            message = str(exc).lower()
            if "quota" in message or "rate" in message or "429" in message:
                raise GeminiError(
                    "The AI is busy right now (free-tier limit reached). "
                    "Please wait a moment and try again.",
                    detail=str(exc),
                ) from exc
            raise GeminiError(
                "Could not reach the AI service. Please try again shortly.",
                detail=str(exc),
            ) from exc

    # ---- generation core ----------------------------------------------

    def _generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict[str, Any],
        model_cls: type[TModel],
        corrective_suffix: str,
    ) -> TModel:
        """Call the model, validate, and retry once with a corrective prompt."""
        raw = self._call_model(system_prompt, user_prompt, response_schema)
        result = self._try_validate(raw, model_cls)
        if result is not None:
            return result

        logger.info("Gemini response failed validation; retrying with correction.")
        raw = self._call_model(
            system_prompt, user_prompt + corrective_suffix, response_schema
        )
        result = self._try_validate(raw, model_cls)
        if result is not None:
            return result

        raise GeminiError(
            "The AI returned an unexpected format. Please try again.",
            detail=f"Validation failed twice. Last raw response: {raw[:500]!r}",
        )

    def _call_model(
        self, system_prompt: str, user_prompt: str, response_schema: dict[str, Any]
    ) -> str:
        """Call Gemini and return the raw text, wrapping errors."""
        try:
            response = self._model.generate_content(  # type: ignore[union-attr]
                [system_prompt, user_prompt],
                generation_config={
                    "response_mime_type": "application/json",
                    "response_schema": response_schema,
                    "temperature": 0.7,
                },
            )
            return response.text or ""
        except Exception as exc:  # noqa: BLE001 - normalize all SDK errors
            message = str(exc).lower()
            if "quota" in message or "rate" in message or "429" in message:
                raise GeminiError(
                    "The AI is busy right now (free-tier limit reached). "
                    "Please wait a moment and try again.",
                    detail=str(exc),
                ) from exc
            raise GeminiError(
                "Could not reach the AI service. Please try again shortly.",
                detail=str(exc),
            ) from exc

    @staticmethod
    def _try_validate(raw: str, model_cls: type[TModel]) -> TModel | None:
        """Attempt to parse+validate raw text into `model_cls`."""
        text = raw.strip()
        if not text:
            return None
        # Strip accidental markdown fences if present.
        if text.startswith("```"):
            text = text.strip("`")
            if text.lstrip().lower().startswith("json"):
                text = text.lstrip()[4:]
        try:
            data = json.loads(text)
            return model_cls.model_validate(data)
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.debug("Validation failure: %s", exc)
            return None

    # ---- mocks (used when no API key is configured) -------------------

    @staticmethod
    def _mock_plan(*, prompt: str, plan_date: date) -> GeminiPlan:
        """Return a realistic canned plan that lightly reflects the prompt."""
        lowered = prompt.lower()
        tasks: list[dict[str, Any]] = [
            {
                "title": "Morning routine & breakfast",
                "start": time(7, 30),
                "end": time(8, 30),
                "priority": "medium",
                "category": "personal",
                "ai_tag": "routine",
                "notes": "Hydrate and plan intentions for the day.",
            }
        ]
        if "college" in lowered or "class" in lowered or "9 to 1" in lowered:
            tasks.append(
                {
                    "title": "College / classes",
                    "start": time(9, 0),
                    "end": time(13, 0),
                    "priority": "high",
                    "category": "study",
                    "ai_tag": "routine",
                    "notes": "Fixed commitment.",
                }
            )
        tasks.append(
            {
                "title": "Lunch break",
                "start": time(13, 0),
                "end": time(13, 45),
                "priority": "low",
                "category": "break",
                "ai_tag": "routine",
                "notes": None,
            }
        )
        if "dsa" in lowered or "study" in lowered:
            tasks.append(
                {
                    "title": "Study DSA (focus block)",
                    "start": time(14, 0),
                    "end": time(16, 0),
                    "priority": "high",
                    "category": "study",
                    "ai_tag": "deep-work",
                    "notes": "Two 50-min blocks with a short break.",
                }
            )
        if "resume" in lowered or "work" in lowered or "project" in lowered:
            tasks.append(
                {
                    "title": "Finish resume",
                    "start": time(16, 15),
                    "end": time(17, 15),
                    "priority": "medium",
                    "category": "work",
                    "ai_tag": "deep-work",
                    "notes": "Tighten bullet points and export PDF.",
                }
            )
        if "gym" in lowered or "workout" in lowered or "exercise" in lowered:
            tasks.append(
                {
                    "title": "Gym / workout",
                    "start": time(18, 0),
                    "end": time(19, 0),
                    "priority": "medium",
                    "category": "health",
                    "ai_tag": "routine",
                    "notes": "Evening slot — easier to stay consistent.",
                }
            )
        tasks.append(
            {
                "title": "Dinner & wind down",
                "start": time(20, 0),
                "end": time(21, 0),
                "priority": "low",
                "category": "personal",
                "ai_tag": "routine",
                "notes": None,
            }
        )

        return GeminiPlan.model_validate(
            {
                "date": plan_date.isoformat(),
                "summary": "A balanced day with focused study and an evening workout.",
                "tasks": tasks,
            }
        )

    @staticmethod
    def _mock_replan(
        *, plan_date: date, current_time: time, remaining: list[str]
    ) -> GeminiPlan:
        """Evenly spread the remaining task titles across the rest of the day."""
        start_hour = min(max(current_time.hour + 1, 8), 21)
        tasks: list[dict[str, Any]] = []
        cursor = start_hour
        for title in remaining:
            if cursor >= 22:
                break  # ran out of day; drop the rest (lowest priority last)
            tasks.append(
                {
                    "title": title,
                    "start": time(cursor, 0),
                    "end": time(min(cursor + 1, 23), 0),
                    "priority": "medium",
                    "category": "other",
                    "ai_tag": "routine",
                    "notes": "Rescheduled.",
                }
            )
            cursor += 1
        return GeminiPlan.model_validate(
            {
                "date": plan_date.isoformat(),
                "summary": "Remaining tasks reshuffled for the rest of the day.",
                "tasks": tasks,
            }
        )

    @staticmethod
    def _mock_chat_reply(*, question: str, context: str) -> str:
        """Deterministic reply that reflects the retrieved context.

        Not as fluent as the real model, but grounded and useful for the demo.
        """
        if context.strip().startswith("No planning history"):
            return (
                "I don't have any planning history for you yet. Plan and track a "
                "few days, then ask me again!"
            )
        # Surface the matched-task lines if the retrieval found any.
        lines = context.splitlines()
        matched = [ln for ln in lines if ln.startswith("- '")]
        if matched:
            summary = " ".join(matched[:4])
            return (
                f"Here's what I found in your history — {summary} "
                "(Set a GEMINI_API_KEY for a more conversational answer.)"
            )
        avg_line = next((ln for ln in lines if ln.startswith("Average")), "")
        window_line = next((ln for ln in lines if ln.startswith("Window")), "")
        return (
            f"{window_line} {avg_line} I couldn't find specific tasks matching your "
            "question, but that's your overall picture. "
            "(Set a GEMINI_API_KEY for a more conversational answer.)"
        ).strip()

    @staticmethod
    def _mock_review(*, completion_percent: int) -> GeminiReview:
        """A simple canned review keyed off the completion percentage."""
        if completion_percent >= 80:
            went = "Strong day — you completed most of your plan and stayed consistent."
            improve = "Keep the momentum; consider adding a small stretch goal tomorrow."
        elif completion_percent >= 50:
            went = "Solid effort — you got through a good chunk of your priorities."
            improve = "A few tasks slipped; try protecting your focus blocks from interruptions."
        else:
            went = "You showed up and made a start, which matters on tough days."
            improve = "Tomorrow, plan fewer, higher-impact tasks and schedule them earlier."
        return GeminiReview(went_well=went, to_improve=improve)


# Module-level singleton used by the rest of the app.
gemini_service = GeminiService()

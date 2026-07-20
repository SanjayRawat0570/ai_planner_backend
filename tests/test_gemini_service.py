"""Tests for the Gemini service with the network call mocked.

We verify:
- The mock-fallback path (no API key) returns a valid GeminiPlan.
- A well-formed model response is parsed and validated.
- A malformed-then-corrected response triggers exactly one retry.
- Two malformed responses raise GeminiError.
"""
from __future__ import annotations

from datetime import date

import pytest

from app.schemas.gemini import GeminiPlan
from app.services.gemini_service import GeminiError, GeminiService

VALID_JSON = """
{
  "date": "2026-07-19",
  "summary": "Solid study day.",
  "tasks": [
    {"title": "Study DSA", "start": "14:00", "end": "16:00",
     "priority": "high", "category": "study", "notes": "focus"}
  ]
}
"""


def test_mock_fallback_returns_valid_plan():
    """With no model configured, generate_plan returns a mock GeminiPlan."""
    service = GeminiService()
    service._model = None  # force mock path

    plan = service.generate_plan(
        prompt="college 9 to 1, study DSA 2 hours, gym evening",
        plan_date=date(2026, 7, 19),
    )
    assert isinstance(plan, GeminiPlan)
    assert plan.date == date(2026, 7, 19)
    assert any(t.category.value == "study" for t in plan.tasks)


class _FakeModel:
    """Stand-in for the genai model returning a scripted sequence of texts."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0

    def generate_content(self, *_args, **_kwargs):
        self.calls += 1
        text = self._responses.pop(0)

        class _R:
            def __init__(self, t):
                self.text = t

        return _R(text)


def test_valid_response_is_parsed():
    service = GeminiService()
    service._model = _FakeModel([VALID_JSON])

    plan = service.generate_plan(prompt="study", plan_date=date(2026, 7, 19))
    assert plan.summary == "Solid study day."
    assert service._model.calls == 1


def test_retries_once_on_bad_json_then_succeeds():
    service = GeminiService()
    service._model = _FakeModel(["not json at all", VALID_JSON])

    plan = service.generate_plan(prompt="study", plan_date=date(2026, 7, 19))
    assert isinstance(plan, GeminiPlan)
    assert service._model.calls == 2  # one retry


def test_raises_after_two_bad_responses():
    service = GeminiService()
    service._model = _FakeModel(["garbage", "still garbage"])

    with pytest.raises(GeminiError):
        service.generate_plan(prompt="study", plan_date=date(2026, 7, 19))
    assert service._model.calls == 2

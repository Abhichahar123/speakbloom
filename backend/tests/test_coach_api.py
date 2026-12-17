"""/api/analyze, /api/evaluate and /api/coach/* with fake AI providers."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.prompts import ANALYSIS_PROMPT_VERSION
from app.schemas import Lesson
from tests.conftest import make_services, make_settings
from tests.factories import (
    SCENARIO_A,
    SCENARIO_B,
    natural_improvement,
    raw_analysis,
    raw_bridge,
    raw_improvement,
    raw_success,
    raw_text,
)


class FakeAnalyzer:
    model = "fake-analysis-model"

    def __init__(self, output: Any) -> None:
        self.output = output
        self.calls: list[dict[str, Any]] = []

    async def analyze(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.output


class FakeEvaluator:
    model = "fake-evaluation-model"

    def __init__(self, output: Any) -> None:
        self.output = output
        self.calls: list[dict[str, Any]] = []

    async def evaluate(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.output


def api(**providers: Any) -> Iterator[TestClient]:
    settings = make_settings(rate_limit_per_minute=1000)
    with TestClient(create_app(settings, make_services(settings, **providers))) as client:
        yield client


@pytest.fixture
def analyzer() -> FakeAnalyzer:
    return FakeAnalyzer(raw_analysis(improvements=[natural_improvement(), raw_improvement()]))


@pytest.fixture
def client(analyzer: FakeAnalyzer) -> Iterator[TestClient]:
    yield from api(analyzer=analyzer, evaluator=None)


def analyze_body(
    depth: str = "detailed", transcript: str = SCENARIO_A, **extra: Any
) -> dict[str, Any]:
    return {
        "transcript": transcript,
        "question": "Tell me about yourself.",
        "preferences": {"feedback_depth": depth, "explanation_language": "en"},
        **extra,
    }


def test_analyze_returns_ranked_grounded_feedback_and_a_lesson(
    client: TestClient, analyzer: FakeAnalyzer
) -> None:
    response = client.post("/api/analyze", json=analyze_body("detailed"))
    assert response.status_code == 200, response.text
    data = response.json()
    assert (data["source"], data["model"], data["prompt_version"]) == (
        "live",
        "fake-analysis-model",
        ANALYSIS_PROMPT_VERSION,
    )
    assert data["status"] == "ready"
    # The model listed the optional phrasing first; the engine puts the real error first.
    assert [i["category"] for i in data["improvements"]] == ["grammar", "natural_expression"]
    assert data["active_improvement_ids"] == {"gentle": ["imp-2"], "detailed": ["imp-2", "imp-1"]}
    assert data["deferred_count"] == 0
    assert data["lesson"]["improvement"]["id"] == "imp-2"
    assert data["lesson"]["level"] == "hint"  # Challenge me
    assert data["successes"][0]["source_phrase"] == "my name is Priya"


def test_gentle_defers_the_rest(client: TestClient) -> None:
    data = client.post("/api/analyze", json=analyze_body("gentle")).json()
    assert data["deferred_count"] == 1
    assert data["lesson"]["level"] == "guided"


def test_learning_history_shapes_ranking_but_never_reaches_the_model(
    client: TestClient, analyzer: FakeAnalyzer
) -> None:
    history = [
        {
            "skill_id": "describing_location",
            "level": "independent",
            "independent_successes": 3,
            "label": "used_independently",
        },
        {
            "skill_id": "educational_background",
            "level": "guided",
            "needs_review": True,
            "label": "needs_another_attempt",
        },
    ]
    data = client.post("/api/analyze", json=analyze_body(learning_context=history)).json()
    assert data["lesson"]["improvement"]["skill_id"] == "educational_background"
    assert analyzer.calls == [{"question": "Tell me about yourself.", "transcript": SCENARIO_A}]


def test_fabricated_items_are_counted_not_shown() -> None:
    output = raw_analysis(improvements=[raw_improvement(source_phrase="I am from Mumbai")])
    for client in api(analyzer=FakeAnalyzer(output)):
        data = client.post("/api/analyze", json=analyze_body()).json()
    assert data["improvements"] == [] and data["lesson"] is None
    assert data["rejected_count"] == 1


def test_unclear_transcript_asks_for_clarification() -> None:
    output = raw_analysis(transcript_clarity="unclear")
    for client in api(analyzer=FakeAnalyzer(output)):
        data = client.post("/api/analyze", json=analyze_body()).json()
    assert data["status"] == "needs_clarification"
    assert data["clarification"]["en"]
    assert data["lesson"] is None and data["improvements"] == []


def test_bad_model_output_is_a_502_with_friendly_message() -> None:
    for client in api(analyzer=FakeAnalyzer({"nonsense": True})):
        response = client.post("/api/analyze", json=analyze_body())
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_bad_output"


def test_analyze_without_gemini_is_a_clear_503() -> None:
    for client in api():
        response = client.post("/api/analyze", json=analyze_body())
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_not_configured"


@pytest.mark.parametrize(
    "body",
    [
        analyze_body(transcript=""),
        analyze_body(transcript="x" * 2001),
        {**analyze_body(), "preferences": {"feedback_depth": "loud", "explanation_language": "en"}},
        {
            **analyze_body(),
            "learning_context": [{"skill_id": "describing_location", "level": "hint"}] * 13,
        },
        {**analyze_body(), "extra": 1},
    ],
)
def test_analyze_rejects_invalid_requests(client: TestClient, body: dict[str, Any]) -> None:
    response = client.post("/api/analyze", json=body)
    assert response.status_code == 422
    assert SCENARIO_A not in response.text  # never echo learner text


# --- evaluate ------------------------------------------------------------------------------


def start(client: TestClient, depth: str = "gentle", **body: Any) -> Lesson:
    data = client.post("/api/analyze", json=analyze_body(depth, **body)).json()
    return Lesson.model_validate(data["lesson"])


def evaluate(client: TestClient, lesson: Lesson, attempt: str, **extra: Any) -> Any:
    return client.post(
        "/api/evaluate",
        json={
            "attempt_transcript": attempt,
            "lesson": lesson.model_dump(),
            "preferences": {"feedback_depth": "gentle", "explanation_language": "en"},
            **extra,
        },
    )


def test_rule_decided_attempts_need_no_ai_provider(client: TestClient) -> None:
    lesson = start(client)  # evaluator is None in this client
    response = evaluate(client, lesson, "I belong to Delhi.")
    assert response.status_code == 200, response.text
    data = response.json()
    assert (data["outcome"], data["demonstrated"], data["model"], data["prompt_version"]) == (
        "success",
        "guided_repetition",
        None,
        "rules-v1",
    )
    assert data["lesson"]["level"] == "hint"
    assert data["skill_state"]["guided_successes"] == 1
    assert data["comparison"] == {
        "skill_id": "describing_location",
        "before": "I am belong to Delhi",
        "after": "I belong to Delhi.",
    }
    assert data["next_step"] == "continue"


def test_model_judged_attempt_updates_lesson_and_history() -> None:
    analyzer = FakeAnalyzer(raw_analysis(improvements=[raw_improvement()]))
    evaluator = FakeEvaluator(
        {
            "target_used": "yes",
            "evidence_phrase": "my friend belongs to Jaipur",
            "answers_question": True,
            "uses_hindi_for_target": False,
            "transcript_clarity": "clear",
            "feedback": raw_text("You used 'belongs to'."),
        }
    )
    for client in api(analyzer=analyzer, evaluator=evaluator):
        lesson = start(client)
        lesson = Lesson.model_validate(
            evaluate(client, lesson, "I belong to Delhi.").json()["lesson"]
        )
        lesson = Lesson.model_validate(evaluate(client, lesson, "I'm from Delhi.").json()["lesson"])
        assert lesson.level == "independent"
        data = evaluate(client, lesson, "Yes, my friend belongs to Jaipur.").json()
    assert (data["outcome"], data["demonstrated"]) == ("success", "independent_application")
    assert data["model"] == "fake-evaluation-model"
    assert data["next_step"] == "lesson_complete"
    assert data["lesson"]["status"] == "completed"
    assert data["skill_state"]["label"] == "used_independently"
    [call] = evaluator.calls
    assert call["lesson"].exercise.question == "Where is your best friend from?"


def test_ai_judged_attempt_without_gemini_is_503(client: TestClient) -> None:
    lesson = start(client)
    response = evaluate(client, lesson, "Something new entirely.")
    assert response.status_code == 503


def test_finished_lessons_and_mismatched_history_are_refused(client: TestClient) -> None:
    lesson = start(client).model_copy(update={"status": "completed"})
    assert evaluate(client, lesson, "I belong to Delhi.").status_code == 409
    lesson = start(client)
    wrong = {"skill_id": "describing_family", "level": "guided"}
    assert evaluate(client, lesson, "I belong to Delhi.", skill_state=wrong).status_code == 422


def test_beginner_journey_adapts_across_attempts() -> None:
    output = raw_analysis(
        communication_successes=[raw_success("I am from Delhi")], improvements=[raw_bridge()]
    )
    for client in api(analyzer=FakeAnalyzer(output)):
        lesson = start(client, transcript=SCENARIO_B)
        assert lesson.exercise.kind == "listen_and_repeat"
        first = evaluate(client, lesson, "Mujhe software development pasand hai.").json()
        assert (first["outcome"], first["lesson"]["exercise"]["kind"]) == (
            "needs_help",
            "repeat_in_chunks",
        )
        assert first["skill_state"]["label"] == "needs_another_attempt"
        second = evaluate(
            client,
            Lesson.model_validate(first["lesson"]),
            "I like... software development. I like software development.",
            skill_state=first["skill_state"],
        ).json()
        assert second["outcome"] == "success"
        assert second["lesson"]["exercise"]["kind"] == "complete_the_frame"
        assert second["skill_state"]["recent_outcomes"] == ["needs_help", "success"]


# --- coach controls --------------------------------------------------------------------------


def test_adjust_applies_controls_without_ai(client: TestClient) -> None:
    lesson = start(client, "detailed")
    response = client.post(
        "/api/coach/adjust", json={"lesson": lesson.model_dump(), "request": "easier"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["applied"] is True
    assert data["lesson"]["level"] == "guided"
    response = client.post("/api/coach/adjust", json={"lesson": data["lesson"], "request": "hint"})
    assert response.json()["applied"] is False


def test_lesson_endpoint_starts_any_improvement(client: TestClient) -> None:
    data = client.post("/api/analyze", json=analyze_body("detailed")).json()
    second = data["improvements"][1]
    response = client.post(
        "/api/coach/lesson",
        json={
            "improvement": second,
            "preferences": {"feedback_depth": "gentle", "explanation_language": "hi"},
        },
    )
    assert response.status_code == 200
    lesson = response.json()["lesson"]
    assert (lesson["improvement"]["id"], lesson["level"]) == (second["id"], "guided")


def test_demo_fixture_requests_are_refused_until_fixtures_exist(client: TestClient) -> None:
    response = client.post("/api/analyze", json=analyze_body(demo_fixture_id="anything"))
    assert response.status_code == 404

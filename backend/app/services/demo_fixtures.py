"""Demo journeys that run without provider keys.

A fixture stands in for one AI response. It is written in the exact shape the
model is asked to return, and everything after it is the live code path: the
evidence validator, the coaching engine and the rules that judge attempts.
Responses built from fixtures carry ``source: "demo_fixture"``.

The fixtures were written by hand in that shape. They are not recorded model
output, and the app never presents them as live.

A fixture is served only for the exact scripted transcript it was written for,
so a demo can't be used to get canned feedback on other text.
"""

from __future__ import annotations

import copy
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.errors import AppError
from app.schemas import (
    DemoScenario,
    FixtureId,
    SkillId,
    StrictModel,
    TranscriptText,
)
from app.services.language_analysis import AnalysisOutput
from app.services.practice_evaluation import RawEvaluation

logger = logging.getLogger("speakbloom.demo")

DEMO_PROMPT_VERSION = "demo-fixture-v1"
"""Reported as the prompt version for responses built from a fixture."""


class DemoFixtureError(Exception):
    """A fixture file is malformed or inconsistent. Raised at load time, never per request."""


class AnalysisFixture(StrictModel):
    fixture_id: FixtureId
    transcript: TranscriptText
    output: dict[str, Any]


class EvaluationFixture(StrictModel):
    fixture_id: FixtureId
    skill_id: SkillId
    attempt_transcript: TranscriptText
    output: dict[str, Any]


class ScenarioFile(StrictModel):
    about: str
    """A note for people reading the file. Not used by the app."""
    scenario: DemoScenario
    analysis: AnalysisFixture
    evaluations: list[EvaluationFixture]


@dataclass(frozen=True)
class DemoFixtures:
    scenarios: list[DemoScenario]
    analyses: dict[str, AnalysisFixture]
    evaluations: dict[str, EvaluationFixture]

    def analysis_output(self, fixture_id: str, transcript: str) -> dict[str, Any]:
        fixture = self.analyses.get(fixture_id)
        if fixture is None:
            raise _not_found()
        if fixture.transcript != transcript.strip():
            raise _mismatch()
        return copy.deepcopy(fixture.output)  # a request can never change the shared fixture

    def evaluation_output(self, fixture_id: str, skill_id: str, attempt: str) -> dict[str, Any]:
        fixture = self.evaluations.get(fixture_id)
        if fixture is None:
            raise _not_found()
        if fixture.skill_id != skill_id or fixture.attempt_transcript != attempt.strip():
            raise _mismatch()
        return copy.deepcopy(fixture.output)


def load_demo_fixtures(directory: Path) -> DemoFixtures:
    """Load and cross-check every ``*.json`` scenario file in ``directory``."""
    files = sorted(directory.glob("*.json"))
    if not files:
        raise DemoFixtureError(f"no scenario files in {directory}")

    scenarios: list[DemoScenario] = []
    analyses: dict[str, AnalysisFixture] = {}
    evaluations: dict[str, EvaluationFixture] = {}
    for path in files:
        try:
            parsed = ScenarioFile.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, ValidationError) as exc:
            raise DemoFixtureError(f"{path.name}: {exc}") from exc

        _check_model_shape(path.name, parsed.analysis.output, AnalysisOutput)
        for evaluation in parsed.evaluations:
            _check_model_shape(path.name, evaluation.output, RawEvaluation)
        _check_consistency(path.name, parsed)

        ids = [parsed.analysis.fixture_id, *(e.fixture_id for e in parsed.evaluations)]
        duplicates = (set(ids) & (analyses.keys() | evaluations.keys())) | {
            i for i in ids if ids.count(i) > 1
        }
        if duplicates:
            raise DemoFixtureError(f"{path.name}: duplicate fixture ids {sorted(duplicates)}")
        if any(s.id == parsed.scenario.id for s in scenarios):
            raise DemoFixtureError(f"{path.name}: duplicate scenario id {parsed.scenario.id}")

        scenarios.append(parsed.scenario)
        analyses[parsed.analysis.fixture_id] = parsed.analysis
        evaluations.update({e.fixture_id: e for e in parsed.evaluations})

    return DemoFixtures(scenarios=scenarios, analyses=analyses, evaluations=evaluations)


def try_load_demo_fixtures(directory: Path) -> DemoFixtures | None:
    """Demos are optional: a missing folder turns them off, a broken file is logged loudly."""
    if not directory.is_dir():
        logger.info("demo fixtures folder not found; demo journeys are off")
        return None
    try:
        return load_demo_fixtures(directory)
    except DemoFixtureError as exc:
        logger.error("demo journeys are off because a fixture is invalid: %s", exc)
        return None


def _check_model_shape(name: str, output: dict[str, Any], model: type[Any]) -> None:
    """The output must already be exactly what the model could return: no extra or
    missing keys, nothing that validation would change."""
    try:
        validated = model.model_validate(output)
    except ValidationError as exc:
        raise DemoFixtureError(f"{name}: output is not in the model's shape: {exc}") from exc
    if validated.model_dump(mode="json") != output:
        raise DemoFixtureError(f"{name}: output has extra, missing or unstripped fields")


def _check_consistency(name: str, parsed: ScenarioFile) -> None:
    scenario = parsed.scenario
    if scenario.analysis_fixture_id != parsed.analysis.fixture_id:
        raise DemoFixtureError(f"{name}: scenario names a different analysis fixture")
    if scenario.initial_transcript != parsed.analysis.transcript:
        raise DemoFixtureError(f"{name}: analysis fixture is for a different transcript")
    by_id = {e.fixture_id: e for e in parsed.evaluations}
    for attempt in scenario.attempts:
        fixture = by_id.get(attempt.fixture_id)
        if fixture is None:
            raise DemoFixtureError(f"{name}: no evaluation fixture {attempt.fixture_id}")
        if (fixture.attempt_transcript, fixture.skill_id) != (attempt.transcript, attempt.skill_id):
            raise DemoFixtureError(f"{name}: attempt {attempt.fixture_id} differs from its fixture")
    unused = by_id.keys() - {a.fixture_id for a in scenario.attempts}
    if unused:
        raise DemoFixtureError(f"{name}: evaluation fixtures not used by any attempt: {unused}")


def _not_found() -> AppError:
    return AppError("not_found", "That demo step doesn't exist. Restart the demo.", status_code=404)


def _mismatch() -> AppError:
    return AppError(
        "demo_fixture_mismatch",
        "Demo feedback is only available for the scripted answers. Restart the demo, or start a "
        "live session to practise with your own words.",
        status_code=422,
    )

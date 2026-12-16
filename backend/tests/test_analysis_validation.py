"""Semantic validation of model output: reject fabricated items, repair weak materials."""

from __future__ import annotations

from typing import Any

import pytest

from app.coaching import copy
from app.coaching.validation import split_into_chunks, validate_analysis
from app.errors import AppError
from tests.factories import (
    SCENARIO_A,
    SCENARIO_B,
    raw_analysis,
    raw_bridge,
    raw_improvement,
    raw_success,
    raw_text,
)


def test_grounded_grammar_item_is_accepted_with_span_and_id() -> None:
    result = validate_analysis(raw_analysis(), SCENARIO_A)
    assert result.rejected_count == 0
    [item] = result.improvements
    assert item.id == "imp-1"
    assert SCENARIO_A[item.span.start : item.span.end] == "I am belong to Delhi"
    assert item.reusable_pattern == "I belong to ____."
    assert item.hint_frame == "I ___ to Delhi."
    [success] = result.successes
    assert success.source_phrase == "my name is Priya"


def test_source_phrase_is_the_learners_exact_text_not_the_models_copy() -> None:
    raw = raw_analysis(improvements=[raw_improvement(source_phrase="i am BELONG to delhi")])
    [item] = validate_analysis(raw, SCENARIO_A).improvements
    assert item.source_phrase == "I am belong to Delhi"


def test_fabricated_improvement_is_rejected_and_counted() -> None:
    raw = raw_analysis(
        improvements=[
            raw_improvement(source_phrase="I am belong to Mumbai"),  # changed detail
            raw_improvement(source_phrase="I was born in Delhi"),  # never said
        ]
    )
    result = validate_analysis(raw, SCENARIO_A)
    assert result.improvements == []
    assert result.rejected == {"not_in_transcript": 2}


def test_fabricated_success_is_dropped() -> None:
    raw = raw_analysis(communication_successes=[raw_success("I have two sisters")])
    result = validate_analysis(raw, SCENARIO_A)
    assert result.successes == []
    assert result.rejected["success:not_in_transcript"] == 1


def test_empty_improvement_list_is_valid_for_correct_english() -> None:
    transcript = "Hello, my name is Priya. I am from Delhi. I graduated last year."
    raw = raw_analysis(improvements=[], communication_successes=[raw_success()])
    result = validate_analysis(raw, transcript)
    assert result.improvements == []
    assert result.rejected_count == 0
    assert not result.needs_clarification


def test_hindi_labelled_as_grammar_is_rejected() -> None:
    raw = raw_analysis(
        communication_successes=[],
        improvements=[
            raw_bridge(category="grammar"),
            raw_bridge(
                source_phrase="Maine graduation complete kiya hai",
                category="natural_expression",
                improved_expression="I completed my graduation.",
                pattern_chunks=["I completed", "my graduation."],
                reusable_pattern="I completed ____.",
                hint_frame=None,
            ),
        ],
    )
    result = validate_analysis(raw, SCENARIO_B)
    assert result.improvements == []
    assert result.rejected == {"hindi_labelled_as_english_issue": 2}


def test_bridge_must_start_from_hindi() -> None:
    raw = raw_analysis(improvements=[raw_improvement(category="language_bridge")])
    result = validate_analysis(raw, SCENARIO_A)
    assert result.rejected == {"bridge_without_hindi": 1}


def test_language_bridge_from_romanised_hindi_is_accepted() -> None:
    result = validate_analysis(raw_analysis(improvements=[raw_bridge()]), SCENARIO_B)
    [item] = result.improvements
    assert item.category == "language_bridge"
    assert item.source_phrase == "Mujhe software development pasand hai"


def test_bridge_from_devanagari_is_accepted() -> None:
    transcript = "मेरा नाम प्रिया है। I am from Delhi."
    raw = raw_analysis(
        communication_successes=[raw_success("मेरा नाम प्रिया है")],
        improvements=[
            raw_bridge(
                source_phrase="मेरा नाम प्रिया है",
                skill_id="self_introduction",
                improved_expression="My name is Priya.",
                alternative_expressions=["I'm Priya."],
                reusable_pattern="My name is ____.",
                pattern_chunks=["My name", "is Priya."],
                hint_frame="My ___ is Priya.",
            )
        ],
    )
    result = validate_analysis(raw, transcript)
    assert [i.source_phrase for i in result.improvements] == ["मेरा नाम प्रिया है"]
    assert [s.source_phrase for s in result.successes] == ["मेरा नाम प्रिया है"]


def test_no_change_is_rejected() -> None:
    raw = raw_analysis(improvements=[raw_improvement(improved_expression="I am belong to Delhi!")])
    assert validate_analysis(raw, SCENARIO_A).rejected == {"no_change": 1}


def test_suggestion_must_be_english() -> None:
    half_translated = raw_bridge(improved_expression="I software development pasand.")
    hindi_example = raw_bridge(new_context_example="Mujhe dosa pasand hai.")
    raw = raw_analysis(communication_successes=[], improvements=[half_translated])
    assert validate_analysis(raw, SCENARIO_B).rejected == {"suggestion_not_english": 1}
    raw = raw_analysis(communication_successes=[], improvements=[hindi_example])
    assert validate_analysis(raw, SCENARIO_B).rejected == {"suggestion_not_english": 1}


def test_malformed_items_are_rejected_individually() -> None:
    raw = raw_analysis(
        improvements=[
            {"source_phrase": "I am belong to Delhi"},  # missing fields
            raw_improvement(category="spelling"),  # unknown category
            raw_improvement(skill_id="made_up_skill"),
            raw_improvement(source_phrase="x" * 301),  # over length
            raw_improvement(),  # the good one survives
        ]
    )
    result = validate_analysis(raw, SCENARIO_A)
    assert len(result.improvements) == 1
    assert result.rejected == {"malformed": 4}


def test_overlapping_items_keep_the_first() -> None:
    raw = raw_analysis(
        improvements=[
            raw_improvement(),
            raw_improvement(
                source_phrase="belong to Delhi",
                improved_expression="I'm from Delhi.",
                pattern_chunks=["I'm from", "Delhi."],
                reusable_pattern="I'm from ____.",
                hint_frame=None,
            ),
        ]
    )
    result = validate_analysis(raw, SCENARIO_A)
    assert [i.id for i in result.improvements] == ["imp-1"]
    assert result.rejected == {"overlaps_earlier_item": 1}


def test_ids_stay_sequential_after_rejections() -> None:
    natural = raw_improvement(
        source_phrase="I completed my graduation last year",
        category="natural_expression",
        meaning_impact="minor",
        skill_id="educational_background",
        improved_expression="I graduated last year.",
        alternative_expressions=["I finished my degree last year."],
        reusable_pattern="I graduated ____.",
        pattern_chunks=["I graduated", "last year."],
        hint_frame="I ___ last year.",
        hint=raw_text("Try one verb that means 'completed my graduation'."),
        new_context_question="When did your brother finish school?",
        new_context_example="He graduated in 2022.",
    )
    raw = raw_analysis(
        improvements=[raw_improvement(source_phrase="never said this"), raw_improvement(), natural]
    )
    result = validate_analysis(raw, SCENARIO_A)
    assert [i.id for i in result.improvements] == ["imp-1", "imp-2"]
    assert [i.category for i in result.improvements] == ["grammar", "natural_expression"]


def test_unclear_transcript_asks_for_clarification_and_teaches_nothing() -> None:
    raw = raw_analysis(
        transcript_clarity="unclear",
        clarification_request=raw_text(
            "Could you say that again?", "क्या आप फिर से बोलेंगे?", "Kya aap phir se bolenge?"
        ),
    )
    result = validate_analysis(raw, SCENARIO_A)
    assert result.needs_clarification
    assert result.improvements == []
    assert result.clarification is not None
    assert result.clarification.en == "Could you say that again?"


def test_unclear_without_request_uses_fixed_copy() -> None:
    result = validate_analysis(raw_analysis(transcript_clarity="unclear"), SCENARIO_A)
    assert result.clarification == copy.CLARIFICATION


@pytest.mark.parametrize(
    "raw", [None, [], "text", {"improvements": []}, {"transcript_clarity": "maybe"}]
)
def test_unusable_envelope_is_a_provider_error(raw: Any) -> None:
    with pytest.raises(AppError) as caught:
        validate_analysis(raw, SCENARIO_A)
    assert caught.value.code == "provider_bad_output"


# --- repairs ----------------------------------------------------------------------------


def test_hint_that_gives_the_answer_is_replaced() -> None:
    raw = raw_analysis(improvements=[raw_improvement(hint=raw_text("Say: I belong to Delhi."))])
    result = validate_analysis(raw, SCENARIO_A)
    [item] = result.improvements
    assert item.hint == copy.HINT_WITH_FRAME
    assert result.repaired["hint_gave_answer"] == 1


def test_hint_giving_answer_in_hindi_text_is_also_caught() -> None:
    hint = raw_text(
        "Think about the verb.", "बोलिए: I belong to Delhi", "Boliye: I belong to Delhi"
    )
    raw = raw_analysis(improvements=[raw_improvement(hint=hint, hint_frame=None)])
    [item] = validate_analysis(raw, SCENARIO_A).improvements
    assert item.hint == copy.hint_with_pattern("I belong to ____.")


def test_pattern_blanks_are_normalised_or_replaced() -> None:
    raw = raw_analysis(improvements=[raw_improvement(reusable_pattern="I belong to _______ .")])
    [item] = validate_analysis(raw, SCENARIO_A).improvements
    assert item.reusable_pattern == "I belong to ____ ."

    raw = raw_analysis(improvements=[raw_improvement(reusable_pattern="I belong to [city].")])
    [item] = validate_analysis(raw, SCENARIO_A).improvements
    assert item.reusable_pattern == "I belong to Delhi."

    # A pattern that doesn't match the improved sentence would teach two things at once.
    raw = raw_analysis(improvements=[raw_improvement(reusable_pattern="I live in ____.")])
    [item] = validate_analysis(raw, SCENARIO_A).improvements
    assert item.reusable_pattern == "I belong to Delhi."


def test_chunks_must_build_the_improved_sentence() -> None:
    raw = raw_analysis(improvements=[raw_improvement(pattern_chunks=["I am", "from Delhi"])])
    result = validate_analysis(raw, SCENARIO_A)
    assert result.improvements[0].pattern_chunks == ["I belong", "to Delhi."]
    assert result.repaired["chunks"] == 1


def test_split_into_chunks() -> None:
    assert split_into_chunks("I like dosa.") == ["I like dosa."]
    assert split_into_chunks("I like software development a lot.") == [
        "I like software",
        "development a lot.",
    ]
    chunks = split_into_chunks(
        "I completed my graduation in computer science from Delhi last year."
    )
    assert len(chunks) == 3
    assert " ".join(chunks) == "I completed my graduation in computer science from Delhi last year."


def test_bad_hint_frame_becomes_none() -> None:
    for frame in ["I belong to Delhi.", "I ___ in Mumbai.", "___ ___ ___ ___ ___", "Mujhe ___"]:
        raw = raw_analysis(improvements=[raw_improvement(hint_frame=frame)])
        [item] = validate_analysis(raw, SCENARIO_A).improvements
        assert item.hint_frame is None, frame


def test_alternatives_drop_duplicates_and_hindi() -> None:
    raw = raw_analysis(
        improvements=[
            raw_improvement(
                alternative_expressions=[
                    "I belong to Delhi",
                    "I'm from Delhi.",
                    "Main Delhi se hoon.",
                ]
            )
        ]
    )
    [item] = validate_analysis(raw, SCENARIO_A).improvements
    assert item.alternative_expressions == ["I'm from Delhi."]


def test_hindi_text_without_devanagari_falls_back_to_hinglish() -> None:
    explanation = raw_text("Belong is a verb.", "Belong ek verb hai.", "Belong ek verb hai.")
    raw = raw_analysis(improvements=[raw_improvement(explanation=explanation)])
    result = validate_analysis(raw, SCENARIO_A)
    assert result.improvements[0].explanation.hi == "Belong ek verb hai."
    assert result.repaired["hindi_script"] == 1


def test_too_many_items_are_capped() -> None:
    transcript = " ".join(f"Mujhe item{i} pasand hai." for i in range(12))
    items = [
        raw_bridge(
            source_phrase=f"Mujhe item{i} pasand hai",
            improved_expression=f"I like item{i}.",
            pattern_chunks=["I like", f"item{i}."],
            hint_frame=None,
            alternative_expressions=[],
        )
        for i in range(12)
    ]
    raw = raw_analysis(communication_successes=[], improvements=items)
    result = validate_analysis(raw, transcript)
    assert len(result.improvements) == 6
    assert result.rejected == {"over_limit": 6}

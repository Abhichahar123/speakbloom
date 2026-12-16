"""Builders for model-shaped output (what Gemini is asked to return)."""

from __future__ import annotations

from typing import Any

SCENARIO_A = (
    "Hello, my name is Priya. I am belong to Delhi. I completed my graduation last year. "
    "I am interested in software development."
)
SCENARIO_B = (
    "Mera naam Priya hai. I am from Delhi. Maine graduation complete kiya hai last year. "
    "Mujhe software development pasand hai."
)


def raw_text(
    en: str = "English text.",
    hi: str = "हिंदी में लिखा हुआ।",
    hinglish: str = "Hinglish mein likha hua.",
) -> dict[str, str]:
    return {"en": en, "hi": hi, "hinglish": hinglish}


def raw_improvement(**overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "source_phrase": "I am belong to Delhi",
        "category": "grammar",
        "meaning_impact": "noticeable",
        "skill_id": "describing_location",
        "improved_expression": "I belong to Delhi.",
        "alternative_expressions": ["I'm from Delhi.", "I come from Delhi."],
        "reusable_pattern": "I belong to ____.",
        "pattern_chunks": ["I belong", "to Delhi."],
        "explanation": raw_text(
            "'Belong' is already a verb, so we don't add 'am'.",
            "'Belong' खुद एक क्रिया है, इसलिए इसके साथ 'am' नहीं लगाते।",
            "'Belong' khud ek verb hai, isliye iske saath 'am' nahi lagate.",
        ),
        "hint": raw_text(
            "Do you need 'am' before an action word like 'belong'?",
            "क्या 'belong' जैसे शब्द से पहले 'am' चाहिए?",
            "Kya 'belong' jaise word se pehle 'am' chahiye?",
        ),
        "hint_frame": "I ___ to Delhi.",
        "new_context_question": "Where is your best friend from?",
        "new_context_example": "My best friend belongs to Jaipur.",
    }
    item.update(overrides)
    return item


def raw_bridge(**overrides: Any) -> dict[str, Any]:
    item = raw_improvement(
        source_phrase="Mujhe software development pasand hai",
        category="language_bridge",
        meaning_impact="blocks_meaning",
        skill_id="expressing_preferences",
        improved_expression="I like software development.",
        alternative_expressions=["I enjoy software development."],
        reusable_pattern="I like ____.",
        pattern_chunks=["I like", "software development."],
        explanation=raw_text(
            "'Mujhe ___ pasand hai' becomes 'I like ___' in English.",
            "'मुझे ___ पसंद है' को अंग्रेज़ी में 'I like ___' कहते हैं।",
            "'Mujhe ___ pasand hai' ko English mein 'I like ___' kehte hain.",
        ),
        hint=raw_text(
            "Start with 'I', then the word for 'pasand'.",
            "'I' से शुरू कीजिए, फिर 'पसंद' का अंग्रेज़ी शब्द बोलिए।",
            "'I' se shuru kijiye, phir 'pasand' ka English word boliye.",
        ),
        hint_frame="I ___ software development.",
        new_context_question="What food do you like?",
        new_context_example="I like dosa.",
    )
    item.update(overrides)
    return item


def raw_success(source_phrase: str = "my name is Priya", **overrides: Any) -> dict[str, Any]:
    item: dict[str, Any] = {
        "source_phrase": source_phrase,
        "message": raw_text(
            "You told me your name clearly.",
            "आपने अपना नाम साफ़ बताया।",
            "Aapne apna naam saaf bataya.",
        ),
    }
    item.update(overrides)
    return item


def raw_analysis(**overrides: Any) -> dict[str, Any]:
    output: dict[str, Any] = {
        "transcript_clarity": "clear",
        "clarification_request": None,
        "intent_summary": "The learner gives their name, city, studies and interests.",
        "communication_successes": [raw_success()],
        "improvements": [raw_improvement()],
    }
    output.update(overrides)
    return output

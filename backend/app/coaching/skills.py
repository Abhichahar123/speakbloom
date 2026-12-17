"""Stable skill identifiers and what each one means.

The ids are stored in learners' browsers, so never rename one; add new ids
instead. Descriptions go into the analysis prompt so the model picks ids
consistently.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import get_args

from app.schemas import SkillId


@dataclass(frozen=True)
class Skill:
    title: str
    description: str
    patterns: tuple[str, ...]


SKILLS: dict[SkillId, Skill] = {
    "self_introduction": Skill(
        "Introducing yourself",
        "Saying your name and who you are.",
        ("My name is ____.", "I am a ____."),
    ),
    "describing_location": Skill(
        "Saying where you are from",
        "Where you are from or where you live.",
        ("I'm from ____.", "I belong to ____.", "I live in ____."),
    ),
    "expressing_preferences": Skill(
        "Saying what you like",
        "Things you like, enjoy or love.",
        ("I like ____.", "I enjoy ____."),
    ),
    "talking_about_interests": Skill(
        "Talking about interests",
        "Fields and topics you are interested in.",
        ("I'm interested in ____.", "I want to learn more about ____."),
    ),
    "educational_background": Skill(
        "Talking about your studies",
        "What and where you studied, and when you finished.",
        ("I graduated in ____.", "I studied ____ at ____."),
    ),
    "describing_work": Skill(
        "Talking about work",
        "Your job, workplace or what you do.",
        ("I work as ____.", "I work at ____."),
    ),
    "describing_family": Skill(
        "Talking about family",
        "The people in your family.",
        ("I have ____.", "My ____ is a ____."),
    ),
    "simple_present": Skill(
        "Present-tense verbs",
        "Facts and habits with the right verb form ('I live', 'she works'; not 'I am live').",
        ("I ____ every day.",),
    ),
    "simple_past": Skill(
        "Past-tense verbs",
        "Finished actions ('I finished', 'I went').",
        ("Last year, I ____.",),
    ),
    "present_perfect": Skill(
        "Have + past participle",
        "Things done or not done up to now: have/has + the verb's third form "
        "('I have finished', 'I have not gone yet'; not 'I have not studying' or 'I have went').",
        ("I have already ____.", "I have not ____ yet."),
    ),
    "future_goals": Skill(
        "Talking about goals",
        "Plans and hopes for the future.",
        ("I want to ____.", "I plan to ____."),
    ),
    "connecting_ideas": Skill(
        "Connecting ideas",
        "Linking sentences with and, because, so, but.",
        ("I ____ because ____.",),
    ),
}

assert set(SKILLS) == set(get_args(SkillId)), "every SkillId needs a catalog entry"


def catalog_for_prompt() -> str:
    lines = []
    for skill_id, skill in SKILLS.items():
        patterns = ", ".join(f'"{p}"' for p in skill.patterns)
        lines.append(f"- {skill_id}: {skill.description} Patterns: {patterns}")
    return "\n".join(lines)

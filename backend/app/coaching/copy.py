"""Fixed learner-facing text written by people, not generated.

Used for exercise instructions and whenever generated text is missing or fails a
check. Every entry exists in English, Hindi (Devanagari) and Hinglish. Wording
avoids gendered first-person verbs ("मुझे समझ नहीं आई", not "मैं समझ नहीं पाया"),
scores, and any comment on how the learner feels.
"""

from __future__ import annotations

from app.schemas import LocalizedText


def text(en: str, hi: str, hinglish: str) -> LocalizedText:
    return LocalizedText(en=en, hi=hi, hinglish=hinglish)


CLARIFICATION = text(
    en="I couldn't follow all of that. Could you say it again, or type your answer?",
    hi="मुझे आपकी पूरी बात समझ नहीं आई। क्या आप इसे फिर से बोल सकते हैं, या अपना जवाब टाइप कर सकते हैं?",
    hinglish="Mujhe aapki poori baat samajh nahi aayi. Kya aap ise phir se bol sakte hain, ya "
    "apna jawab type kar sakte hain?",
)

HINT_WITH_FRAME = text(
    en="Look at the frame and try to fill in the missing word yourself.",
    hi="ढाँचे को देखिए और खाली जगह वाला शब्द खुद भरने की कोशिश कीजिए।",
    hinglish="Frame ko dekhiye aur khaali jagah wala word khud bharne ki koshish kijiye.",
)


def hint_with_pattern(pattern: str) -> LocalizedText:
    return text(
        en=f"Use this pattern and put your own words in the gap: {pattern}",
        hi=f"इस पैटर्न का इस्तेमाल कीजिए और खाली जगह में अपने शब्द रखिए: {pattern}",
        hinglish=f"Is pattern ko use kijiye aur khaali jagah mein apne words rakhiye: {pattern}",
    )

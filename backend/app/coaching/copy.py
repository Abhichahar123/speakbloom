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


# --- exercise instructions ----------------------------------------------------------------

LISTEN_AND_REPEAT = text(
    en="Listen to the sentence, then say it out loud.",
    hi="वाक्य सुनिए, फिर उसे बोलकर दोहराइए।",
    hinglish="Sentence suniye, phir use bolkar dohraiye.",
)

REPEAT_IN_CHUNKS = text(
    en="Let's go in small parts. Say each part after you hear it, then say the whole sentence.",
    hi="छोटे-छोटे हिस्सों में चलते हैं। हर हिस्सा सुनकर बोलिए, फिर पूरा वाक्य बोलिए।",
    hinglish="Chhote-chhote parts mein chalte hain. Har part sunkar boliye, phir poora sentence "
    "boliye.",
)

COMPLETE_THE_FRAME = text(
    en="Now say the full sentence yourself. The frame shows where the missing words go.",
    hi="अब पूरा वाक्य खुद बोलिए। ढाँचा दिखाता है कि छूटे हुए शब्द कहाँ आएँगे।",
    hinglish="Ab poora sentence khud boliye. Frame dikhata hai ki chhoote hue words kahan aayenge.",
)

NEW_CONTEXT = text(
    en="Answer this new question in your own words, using the same pattern.",
    hi="इस नए सवाल का जवाब अपने शब्दों में दीजिए, उसी पैटर्न का इस्तेमाल करके।",
    hinglish="Is naye sawaal ka jawab apne words mein dijiye, usi pattern ka use karke.",
)


# --- feedback the rules give when they decide, or overrule, the model ---------------------


def said_correctly(sentence: str) -> LocalizedText:
    return text(
        en=f"You said “{sentence}” correctly.",
        hi=f"आपने “{sentence}” सही बोला।",
        hinglish=f"Aapne “{sentence}” sahi bola.",
    )


def still_in_hindi(pattern: str) -> LocalizedText:
    return text(
        en=f"Your idea came through. Next, try saying that part in English with the pattern: "
        f"{pattern}",
        hi=f"आपकी बात समझ आ गई। अब उस हिस्से को पैटर्न के साथ अंग्रेज़ी में बोलकर देखिए: {pattern}",
        hinglish=f"Aapki baat samajh aa gayi. Ab us part ko pattern ke saath English mein bolkar "
        f"dekhiye: {pattern}",
    )


def same_as_before(pattern: str) -> LocalizedText:
    return text(
        en=f"That sounds like your first version. Compare it with the pattern and try once "
        f"more: {pattern}",
        hi=f"यह आपके पहले वाले वाक्य जैसा ही है। पैटर्न से मिलाकर एक बार फिर कोशिश कीजिए: {pattern}",
        hinglish=f"Yeh aapke pehle wale sentence jaisa hi hai. Pattern se milakar ek baar phir "
        f"try kijiye: {pattern}",
    )


REPEATED_MODEL_SENTENCE = text(
    en="You said the practice sentence again. Now try answering the new question with your own "
    "details.",
    hi="आपने अभ्यास वाला वाक्य दोहराया। अब नए सवाल का जवाब अपनी बातों के साथ देकर देखिए।",
    hinglish="Aapne practice wala sentence dohraya. Ab naye sawaal ka jawab apni baaton ke saath "
    "dekar dekhiye.",
)

DID_NOT_ANSWER_QUESTION = text(
    en="Your sentence doesn't answer the new question yet. Listen to the question again and "
    "answer it with the pattern.",
    hi="आपका वाक्य अभी नए सवाल का जवाब नहीं दे रहा। सवाल फिर से सुनिए और पैटर्न से जवाब दीजिए।",
    hinglish="Aapka sentence abhi naye sawaal ka jawab nahi de raha. Sawaal phir se suniye aur "
    "pattern se jawab dijiye.",
)

UNCLEAR_ATTEMPT = text(
    en="I couldn't follow that attempt clearly, so it doesn't count either way. Please try "
    "once more, or type it.",
    hi="मुझे यह कोशिश साफ़ समझ नहीं आई, इसलिए इसे किसी तरफ़ नहीं गिना। एक बार फिर बोलिए या टाइप कीजिए।",
    hinglish="Mujhe yeh koshish saaf samajh nahi aayi, isliye ise kisi taraf nahi gina. Ek baar "
    "phir boliye ya type kijiye.",
)

EVIDENCE_NOT_FOUND = text(
    en="I couldn't point to where you used the pattern, so this attempt doesn't count either "
    "way. Please try once more.",
    hi="मुझे पक्का नहीं दिखा कि आपने पैटर्न कहाँ इस्तेमाल किया, इसलिए यह कोशिश किसी तरफ़ नहीं गिनी गई। एक "
    "बार फिर कोशिश कीजिए।",
    hinglish="Mujhe pakka nahi dikha ki aapne pattern kahan use kiya, isliye yeh koshish kisi "
    "taraf nahi gini gayi. Ek baar phir try kijiye.",
)

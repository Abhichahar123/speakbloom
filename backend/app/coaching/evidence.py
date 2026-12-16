"""Evidence grounding: every quoted phrase must exist in the learner's own text.

Matching is token-based after Unicode NFKC normalisation and case folding, and
ignores punctuation and spacing, so "I am belong to Delhi" matches
"I am  belong to Delhi." but a paraphrase, translation or transliteration
does not. Devanagari vowel signs (combining marks) and ZWJ/ZWNJ are kept inside
words, which a plain ``\\w`` regex would split.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from app.schemas import Span

_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'", "´": "'"})
_JOINERS = {"‌", "‍"}  # ZWNJ / ZWJ, used inside Devanagari words


@dataclass(frozen=True)
class Token:
    norm: str
    start: int
    end: int


def _is_word_char(char: str) -> bool:
    return unicodedata.category(char)[0] in "LMN" or char in _JOINERS or char == "'"


def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).translate(_APOSTROPHES).casefold()
    return "".join(c for c in folded if c not in _JOINERS)


def tokenize(text: str) -> list[Token]:
    """Words with their code-point offsets in ``text``."""
    prepared = text.translate(_APOSTROPHES)
    tokens: list[Token] = []
    index = 0
    length = len(prepared)
    while index < length:
        if not _is_word_char(prepared[index]):
            index += 1
            continue
        start = index
        while index < length and _is_word_char(prepared[index]):
            index += 1
        end = index
        # Quotes around a word are punctuation, not part of it.
        while start < end and prepared[start] == "'":
            start += 1
        while end > start and prepared[end - 1] == "'":
            end -= 1
        if start < end:
            norm = normalize(prepared[start:end])
            if norm:
                tokens.append(Token(norm, start, end))
    return tokens


def find_phrase(text: str, phrase: str) -> Span | None:
    """Span of the first occurrence of ``phrase``'s words, in order, in ``text``."""
    haystack = tokenize(text)
    needle = [token.norm for token in tokenize(phrase)]
    if not needle or len(needle) > len(haystack):
        return None
    width = len(needle)
    for offset in range(len(haystack) - width + 1):
        if all(haystack[offset + i].norm == needle[i] for i in range(width)):
            return Span(start=haystack[offset].start, end=haystack[offset + width - 1].end)
    return None


def word_count(text: str) -> int:
    return len(tokenize(text))


def same_words(a: str, b: str) -> bool:
    return [t.norm for t in tokenize(a)] == [t.norm for t in tokenize(b)]


# --- Hindi detection --------------------------------------------------------------------
#
# Used for two semantic checks: Hindi must never be labelled an English grammar
# problem, and a "language bridge" must actually start from Hindi. Romanised
# Hindi is detected with a list of common, unambiguous function words; words that
# are also everyday English ("main", "to", "me", "do", "so", "us", "tab", "jab") are left out.

ROMAN_HINDI_WORDS = frozenset(
    """
    hai hain hoon hun tha thi mujhe mujhko mera meri mere maine humne hamara hamari humko
    aap aapka aapki apna apni apne kya kyun kyon kaise nahi nahin aur bhi kiya kiye karta
    karti karte karna karni karunga karungi karke raha rahi rahe gaya gayi gaye ka ki ke ko
    se mein pasand naam ghar wala wali wale abhi bahut accha acha achha theek thik lekin
    kyunki isliye phir yahan wahan sab kuch toh matlab haan ji yaar unka
    uska unki uski tum tumhara woh vo yeh chahiye chahta chahti sakta sakti sakte padhai
    kaam saal pichle agle liye saath sath hota hoti hote diya liya mila mili
    """.split()  # noqa: SIM905 (a word list reads better as text)
)


def _is_devanagari(token: str) -> bool:
    return any("ऀ" <= char <= "ॿ" for char in token)


def is_hindi_token(norm_token: str) -> bool:
    return _is_devanagari(norm_token) or norm_token in ROMAN_HINDI_WORDS


def hindi_share(text: str) -> float:
    tokens = tokenize(text)
    if not tokens:
        return 0.0
    return sum(is_hindi_token(t.norm) for t in tokens) / len(tokens)


def contains_hindi(text: str) -> bool:
    return any(is_hindi_token(t.norm) for t in tokenize(text))


def has_devanagari(text: str) -> bool:
    return _is_devanagari(text)


def looks_english(text: str) -> bool:
    """True when ``text`` can be shown to the learner as English.

    No Devanagari, and no Romanised Hindi function word unless it is capitalised
    after the first word (a name such as "Abhi" in "My friend Abhi").
    """
    if has_devanagari(text):
        return False
    for position, token in enumerate(tokenize(text)):
        if token.norm in ROMAN_HINDI_WORDS:
            original = text.translate(_APOSTROPHES)[token.start : token.end]
            if position == 0 or not original[:1].isupper():
                return False
    return True


def is_subsequence(part: str, whole: str) -> bool:
    """Whether ``part``'s words appear in ``whole`` in the same order (gaps allowed)."""
    remaining = iter(t.norm for t in tokenize(whole))
    return all(
        any(word == candidate for candidate in remaining)
        for word in (t.norm for t in tokenize(part))
    )

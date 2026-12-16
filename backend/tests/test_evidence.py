"""Evidence matching: exact learner words survive normalisation; paraphrases don't."""

from __future__ import annotations

import unicodedata

import pytest

from app.coaching.evidence import (
    contains_hindi,
    find_phrase,
    hindi_share,
    is_subsequence,
    looks_english,
    normalize,
    same_words,
    tokenize,
)
from tests.factories import SCENARIO_A, SCENARIO_B


def test_finds_exact_phrase_with_offsets() -> None:
    span = find_phrase(SCENARIO_A, "I am belong to Delhi")
    assert span is not None
    assert SCENARIO_A[span.start : span.end] == "I am belong to Delhi"


@pytest.mark.parametrize(
    "variant",
    [
        "i am belong to delhi",  # case
        "I am  belong   to\nDelhi",  # whitespace
        "I am belong to Delhi.",  # trailing punctuation
        "“I am belong to Delhi”",  # curly quotes around the quote
        "I am belong, to Delhi",  # punctuation inside
    ],
)
def test_whitespace_case_and_punctuation_variants_match(variant: str) -> None:
    assert find_phrase(SCENARIO_A, variant) is not None


@pytest.mark.parametrize(
    "fabricated",
    [
        "I belong to Delhi",  # the correction, not what was said
        "I am from Delhi",  # paraphrase
        "I am belong to Mumbai",  # changed detail
        "belong Delhi",  # words not contiguous
        "I am belonging to Delhi",  # different word form
        "",
        "...",
    ],
)
def test_fabricated_or_altered_phrases_do_not_match(fabricated: str) -> None:
    assert find_phrase(SCENARIO_A, fabricated) is None


def test_partial_words_do_not_match() -> None:
    assert find_phrase("I am interested in development", "interest") is None
    assert find_phrase("I am interested in development", "develop ment") is None


def test_apostrophe_styles_are_equivalent() -> None:
    assert find_phrase("I’m from Delhi", "I'm from Delhi") is not None
    assert find_phrase("I'm from Delhi", "I`m from Delhi") is not None
    assert same_words("don’t stop", "don't stop")


def test_devanagari_words_stay_whole() -> None:
    text = "मेरा नाम प्रिया है। I am from Delhi."
    words = [t.norm for t in tokenize(text)]
    assert words[:4] == ["मेरा", "नाम", "प्रिया", "है"]
    span = find_phrase(text, "नाम प्रिया")
    assert span is not None and text[span.start : span.end] == "नाम प्रिया"


def test_devanagari_does_not_match_its_transliteration() -> None:
    # Evidence must be in the same script the learner's transcript uses.
    assert find_phrase("मेरा नाम प्रिया है", "mera naam Priya hai") is None
    assert find_phrase(SCENARIO_B, "मेरा नाम प्रिया है") is None


def test_nfkc_and_joiners_are_normalised() -> None:
    # "क़" can be one precomposed code point or "क" + nukta; both must match.
    decomposed = unicodedata.normalize("NFD", "क़िताब")
    composed = "क़िताब"
    assert normalize(decomposed) == normalize(composed)
    assert find_phrase(f"यह {decomposed} है", composed) is not None
    # Zero-width joiners inside a Devanagari word don't change the word.
    assert find_phrase("मैंने क्‍या किया", "मैंने क्या किया") is not None
    # Full-width Latin letters (NFKC compatibility) match plain ones.
    assert find_phrase("ｈｅｌｌｏ world", "hello world") is not None


def test_span_points_into_original_text_after_normalisation() -> None:
    text = "Hello,   I’M   from   Delhi!"
    span = find_phrase(text, "i'm from delhi")
    assert span is not None
    assert text[span.start : span.end] == "I’M   from   Delhi"


def test_hindi_detection_in_both_scripts() -> None:
    assert contains_hindi("Mujhe software development pasand hai")
    assert contains_hindi("मुझे कोडिंग पसंद है")
    assert not contains_hindi("I am belong to Delhi")
    # English words that are also Hindi words are not counted.
    assert not contains_hindi("Let me go to the main road")
    assert hindi_share("Maine graduation complete kiya hai last year") > 0.34
    assert hindi_share("I completed my graduation last year") == 0


def test_looks_english() -> None:
    assert looks_english("I belong to Delhi.")
    assert looks_english("My friend Abhi lives in Pune.")  # a name, not Hindi
    assert not looks_english("Mera name is Priya.")
    assert not looks_english("I like पढ़ाई.")
    assert not looks_english("I have done graduation hai")


def test_is_subsequence() -> None:
    assert is_subsequence("I ___ to Delhi.", "I belong to Delhi.")
    assert not is_subsequence("to I", "I belong to Delhi.")
    assert not is_subsequence("I am from", "I belong to Delhi.")

"""A wrong spelling is one a child might write: none ends in j."""

from flashtap.templates.families.spelling_patterns import spelling_words, wrong_spellings


def test_no_wrong_spelling_ends_in_j():
    for word in spelling_words():
        for spelt in wrong_spellings(word):
            assert not spelt.endswith("j"), (word.word, spelt)


def test_a_final_j_takes_an_e_only_where_the_vowel_keeps_its_sound():
    wrong = {w.word: wrong_spellings(w) for w in spelling_words()}
    assert "huje" in wrong["huge"]
    assert not any(t.endswith("je") for t in (*wrong["badge"], *wrong["dodge"]))

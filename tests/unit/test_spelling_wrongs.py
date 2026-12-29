"""A wrong spelling is one a child might write: none ends in j."""

from flashtap.templates.families.spelling_patterns import spelling_words, wrong_spellings


def test_no_wrong_spelling_ends_in_j():
    for word in spelling_words():
        for spelt in wrong_spellings(word):
            assert not spelt.endswith("j"), (word.word, spelt)

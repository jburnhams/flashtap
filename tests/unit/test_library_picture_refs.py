"""A picture only strata-etch draws passes verification when the word service sent a word for it."""

from flashtap.templates.seed import library_assets


def test_a_word_sent_with_a_drawing_only_etch_has_is_a_known_picture() -> None:
    rows = [{"concept": "980"}, {"concept": "1218", "tags": "green"}, {"concept": ""}, {}]

    assert set(library_assets(rows)) == {"concept-980", "concept-1218-green"}

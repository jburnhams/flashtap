"""A picture only strata-etch draws passes verification when the word service sent a word for it."""

import pytest

from flashtap import wordsource
from flashtap.templates import seed
from flashtap.templates.seed import build_verification_context, catalogue_assets, library_assets, sound_word_assets


def test_a_word_sent_with_a_drawing_only_etch_has_is_a_known_picture() -> None:
    rows = [{"concept": "980"}, {"concept": "1218", "tags": "green"}, {"concept": ""}, {}]

    assert set(library_assets(rows)) == {"concept-980", "concept-1218-green"}


def test_a_sound_word_s_own_picture_is_known_when_no_picture_word_uses_it(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = {"man": {"word": "man", "sounds": "m æ n"}, "zzz": {"word": "zzz"}, "mop": {"word": "mop", "concept": "980"}}
    assert set(sound_word_assets(rows.values())) == {"man"}
    # As it was live: "father" has its own drawing, so nothing in the manifest brings the man.
    without = {k: v for k, v in catalogue_assets().items() if k != "man"}
    monkeypatch.setattr(seed, "catalogue_assets", lambda: without)
    assert "man" not in (build_verification_context().etch_assets or {})
    monkeypatch.setattr(wordsource, "kept_sounds", lambda: rows)
    assert "man" in (build_verification_context().etch_assets or {})

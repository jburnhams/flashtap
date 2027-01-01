"""The approved story pictures: which rounds show one, and what such a round is evidence of."""

from __future__ import annotations

import io
import random
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from flashtap import rounds, storypictures
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from flashtap.templates.families import overlays as story_overlays
from tests import _synthetic as syn


def test_a_pictured_round_is_evidence_of_listening_with_pictures() -> None:
    plain = storypictures.PLAIN
    assert storypictures.credited(plain, "story:bear-cave") == storypictures.PICTURED
    assert storypictures.credited(plain, "noto:speaker-high-volume") == plain
    assert storypictures.credited("maths.calculation.add", "story:bear-cave") == "maths.calculation.add"


def test_the_listed_stories_are_the_ones_shown() -> None:
    held = storypictures.LIST.read_text(encoding="utf-8").split()
    assert held
    assert storypictures.shown(held[0]) == f"story:{held[0]}"
    assert storypictures.shown("no-such-story") == ""


def test_record_lists_the_stories_etch_has_a_picture_of(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(url: str, timeout: float) -> Any:
        if "gone" in url or "down" in url:
            raise urllib.error.HTTPError(url, 404 if "gone" in url else 503, "no", Message(), None)
        return io.BytesIO(b"{}")

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    path = tmp_path / "held.txt"
    assert storypictures.record("http://etch/", ["kept", "gone"], path) == ["kept"]
    assert path.read_text() == "kept\n"
    with pytest.raises(urllib.error.HTTPError):
        storypictures.record("http://etch/", ["down"], path)
    with pytest.raises(ValueError, match="http"):
        storypictures.record("file:///x", [], path)


@pytest.mark.parametrize("kind", ["story_answer", "story_heard", "story_feelings"])
def test_only_the_easiest_step_of_a_laddered_kind_shows_the_picture(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storypictures, "shown", lambda story: f"story:{story}")
    last = len(rounds.TEMPLATES[Mode(kind)].levels) - 1
    with story_overlays.use_overlay_pool(stories=syn.synthetic_story_overlays()):
        easy, harder = (rounds.generate(Mode(kind), choices=n, seed=3, level=lv) for n, lv in ((2, 0), (3, last)))
    assert easy.show.startswith(storypictures.PREFIX)
    assert not harder.show.startswith(storypictures.PREFIX)
    assert easy.skills[0].skill == storypictures.PICTURED
    assert harder.skills[0].skill == storypictures.PLAIN


@pytest.mark.parametrize("kind", ["story_who", "story_first", "story_truefalse"])
def test_a_two_tile_kind_takes_the_picture_away_on_its_second_step(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its tiles cannot say which step it is, so the step does (`Level.top`): with no harder step a picture on every
    round would leave nothing that is evidence of listening alone."""
    monkeypatch.setattr(storypictures, "shown", lambda story: f"story:{story}")
    levels = rounds.TEMPLATES[Mode(kind)].levels
    assert [lv.top for lv in levels][-2:] == [story_overlays.WHOLE, story_overlays.LAST]
    with (
        native_body.use_template_specs(syn.synthetic_story_templates_all_kinds()),
        story_overlays.use_overlay_pool(stories=syn.synthetic_story_overlays()),
    ):
        easy, harder = (rounds.generate(Mode(kind), choices=2, seed=3, level=n) for n in (0, len(levels) - 1))
    assert easy.show.startswith(storypictures.PREFIX)
    assert not harder.show.startswith(storypictures.PREFIX)
    assert len(easy.options) == len(harder.options) == 2


def test_a_round_that_asks_how_many_never_shows_the_picture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storypictures, "shown", lambda story: f"story:{story}")
    with story_overlays.use_overlay_pool(stories=syn.synthetic_story_overlays()):
        for kind in ("count", "compare"):
            built = story_overlays._build_story_built(kind, random.Random(3), 2, top=0)
            assert built.stimulus["show"] == story_overlays.SPEAKER_ICON


def test_how_a_thing_changed_is_asked_of_the_end_alone_and_with_no_picture(monkeypatch: pytest.MonkeyPatch) -> None:
    """The review of 1 January: the question named how the thing was, so the other tile was the answer unheard, and
    the picture showed the start."""
    monkeypatch.setattr(storypictures, "shown", lambda story: f"story:{story}")
    with (
        native_body.use_template_specs(syn.synthetic_story_templates_all_kinds()),
        story_overlays.use_overlay_pool(stories=syn.synthetic_story_overlays()),
    ):
        made = [rounds.generate(Mode("story_change"), choices=2, seed=seed, level=0) for seed in range(6)]
    for r in made:
        assert not r.show.startswith(storypictures.PREFIX)
        assert "At the start" not in r.say
        assert r.say.rstrip().endswith("at the end of the story?")


def test_not_in_the_story_shows_two_that_were(monkeypatch: pytest.MonkeyPatch) -> None:
    """Three tiles at both steps, so the step says which tells a short story with its picture."""
    monkeypatch.setattr(storypictures, "shown", lambda story: f"story:{story}")
    with (
        native_body.use_template_specs(syn.synthetic_story_templates_all_kinds()),
        story_overlays.use_overlay_pool(stories=syn.synthetic_story_overlays()),
    ):
        easy, harder = (rounds.generate(Mode("story_notin"), choices=3, seed=3, level=n) for n in (0, 1))
    assert len(easy.options) == len(harder.options) == 3
    assert easy.show.startswith(storypictures.PREFIX)
    assert not harder.show.startswith(storypictures.PREFIX)


def test_the_end_is_asked_in_the_verb_the_thing_was_told_in() -> None:
    """A name of two words, and a "they" that is one character (the review of PR 450)."""
    ask = story_overlays._question
    item = story_overlays.Item("change", "Then Bram Fox was sad. How is Bram Fox now?", (), (), ())
    assert ask(item) == "How is Bram Fox at the end of the story?"
    item = story_overlays.Item("change", "Then Bram was sad. How are they now?", (), (), ())
    assert ask(item) == "How is Bram at the end of the story?"
    item = story_overlays.Item("change", "Then the leaves were green. What are they now?", (), (), ())
    assert ask(item) == "How are the leaves at the end of the story?"

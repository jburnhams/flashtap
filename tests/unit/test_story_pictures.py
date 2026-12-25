"""The approved story pictures: which rounds show one, and what such a round is evidence of."""

from __future__ import annotations

import io
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from flashtap import rounds, storypictures
from flashtap.mechanics import Mode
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


@pytest.mark.parametrize("kind", ["story_answer", "story_heard", "story_notin", "story_who"])
def test_only_the_easiest_step_of_a_laddered_kind_shows_the_picture(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storypictures, "shown", lambda story: f"story:{story}")
    with story_overlays.use_overlay_pool(stories=syn.synthetic_story_overlays()):
        easy, harder = (rounds.generate(Mode(kind), choices=n, seed=3) for n in (2, 3))
    pictured = kind != "story_who"
    assert easy.show.startswith(storypictures.PREFIX) == pictured
    assert not harder.show.startswith(storypictures.PREFIX)
    assert easy.skills[0].skill == (storypictures.PICTURED if pictured else storypictures.PLAIN)
    assert harder.skills[0].skill == storypictures.PLAIN

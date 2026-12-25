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


def test_every_held_picture_is_an_svg() -> None:
    files = list(storypictures.DIR.glob("*.svg"))
    assert files
    for f in files:
        assert f.read_bytes().lstrip().startswith(b"<svg")
        assert storypictures.shown(f.stem) == f"story:{f.stem}"
    assert storypictures.shown("no-such-story") == ""


def test_fetch_keeps_approved_pictures_and_drops_the_rest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "gone.svg").write_text("<svg/>")

    def urlopen(url: str, timeout: float) -> Any:
        if "gone" in url:
            raise urllib.error.HTTPError(url, 404, "no", Message(), None)
        return io.BytesIO(b"<svg/>")

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    assert storypictures.fetch("http://etch/", ["kept", "gone"], tmp_path) == ["kept"]
    assert [f.name for f in tmp_path.glob("*.svg")] == ["kept.svg"]
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout: io.BytesIO(b"<html>"))
    with pytest.raises(ValueError, match="not an SVG"):
        storypictures.fetch("http://etch/", ["kept"], tmp_path)
    assert (tmp_path / "kept.svg").read_bytes() == b"<svg/>"
    with pytest.raises(ValueError, match="http"):
        storypictures.fetch("file:///x", [], tmp_path)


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

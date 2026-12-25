"""The approved story pictures: which rounds show one, and what such a round is evidence of."""

from __future__ import annotations

import io
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from flashtap import storypictures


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
    with pytest.raises(ValueError, match="http"):
        storypictures.fetch("file:///x", [], tmp_path)

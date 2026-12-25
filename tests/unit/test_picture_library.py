"""Where the browser is told to fetch pictures from (`flashtap.pictures.library`)."""

from __future__ import annotations

import pytest

from flashtap import pictures
from flashtap.pictures import library


def test_bundled_pictures_unless_told_where_the_library_is(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(library.ENV, raising=False)
    assert library.library() == library.PictureLibrary(url="", pictures={})


def test_every_catalogue_picture_names_its_concept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(library.ENV, "/etch")
    told = library.library()
    assert told.url == "/etch/"
    assert {p.id for p in pictures.catalogue()} <= set(told.pictures)

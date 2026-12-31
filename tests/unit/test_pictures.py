import json
import random
from pathlib import Path

import pytest

from flashtap import pictures
from flashtap.pictures import Picture, catalogue, categories, pick


def _titled() -> dict[str, tuple[str, str]]:
    """The title pairs the checks accepted, by picture id: the only ones the catalogue may mark as checked."""
    checks = json.loads((Path(pictures.__file__).parent / "plural_checks.json").read_text(encoding="utf8"))
    return {r["id"]: (r["title_singular"], r["title_plural"]) for r in checks["rows"] if "title_by" in r}


def test_catalogue_loads_with_every_field_and_a_known_category() -> None:
    cat = catalogue()
    assert len(cat) > 600
    assert set(categories()) == {"activities", "animals-nature", "food-drink", "objects", "travel-places"}
    for p in cat:
        assert isinstance(p, Picture)
        assert p.id.startswith(("noto:", "lucide:"))
        assert p.name
        assert p.title_singular
        assert p.title_plural
        # A Noto picture is its emoji; a Lucide line icon has none, so its name stands in for it.
        assert p.emoji or p.id.startswith("lucide:")


def test_lucide_pictures_are_curated_and_never_repeat_a_noto_name() -> None:
    cat = catalogue()
    lucide = [p for p in cat if p.id.startswith("lucide:")]
    assert len(lucide) >= 30
    noto_names = {p.name for p in cat if p.id.startswith("noto:")}
    for p in lucide:
        assert p.emoji == ""
        assert p.name not in noto_names  # a round never shows two pictures called "cat"
        assert p.plural_checked is (p.id in _titled())


def test_the_catalogue_names_its_sources_and_their_licences() -> None:
    import json

    data = json.loads(pictures.CATALOGUE.read_text(encoding="utf8"))
    assert "Apache-2.0" in data["sources"]["noto"]
    assert "ISC" in data["sources"]["lucide"]


def test_every_picture_id_is_unique() -> None:
    ids = [p.id for p in catalogue()]
    assert len(ids) == len(set(ids))


def test_pick_draws_from_the_category_and_respects_avoid() -> None:
    rng = random.Random(1)
    first = pick(rng, "animals-nature")
    assert first.category == "animals-nature"
    for _ in range(50):
        again = pick(rng, "animals-nature", avoid=frozenset({first.id}))
        assert again.id != first.id
        assert again.category == "animals-nature"


def test_only_accepted_titles_are_marked_checked_and_the_catalogue_holds_them() -> None:
    titled = _titled()
    assert titled
    assert {p.id: (p.title_singular, p.title_plural) for p in catalogue() if p.plural_checked} == titled
    category = sorted({p.category for p in catalogue() if p.plural_checked})[0]
    assert pick(random.Random(2), category, checked=True).plural_checked


def test_the_departing_plane_is_named_in_plain_words() -> None:
    # A screen reader says the title, and the picture set's own label is not what a child would call it.
    title = next(p for p in catalogue() if p.id == "noto:airplane-departure")
    assert (title.title_singular, title.title_plural) == ("aeroplane taking off", "aeroplanes taking off")


def test_pick_refuses_an_empty_pool_rather_than_returning_nothing() -> None:
    with pytest.raises(ValueError, match="no picture"):
        pick(random.Random(3), "animals-nature", avoid=frozenset(p.id for p in catalogue()))


def test_catalogue_refuses_a_different_version(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    bad = tmp_path / "catalogue.json"
    bad.write_text('{"version": 1, "pictures": []}', encoding="utf8")
    monkeypatch.setattr(pictures, "CATALOGUE", bad)
    pictures.catalogue.cache_clear()
    try:
        with pytest.raises(ValueError, match="not 2"):
            pictures.catalogue()
    finally:
        pictures.catalogue.cache_clear()

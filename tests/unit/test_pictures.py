import random

import pytest

from flashtap import pictures
from flashtap.pictures import Picture, catalogue, categories, pick


def _accepted_noun_ids() -> set[str]:
    """The pictures whose plural the plural checks accepted as a noun: the only ones a reviewed plural may mark."""
    import json
    from pathlib import Path

    import flashtap.pictures as pictures

    checks = json.loads((Path(pictures.__file__).parent / "plural_checks.json").read_text(encoding="utf8"))
    return {r["id"] for r in checks["rows"] if r.get("accepted") and r.get("accepted_kind") == "noun"}


def test_catalogue_loads_with_every_field_and_a_known_category() -> None:
    cat = catalogue()
    assert len(cat) > 600
    assert set(categories()) == {"activities", "animals-nature", "food-drink", "objects", "travel-places"}
    for p in cat:
        assert isinstance(p, Picture)
        assert p.id.startswith(("noto:", "lucide:"))
        assert p.name
        assert p.plural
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
        assert p.plural_checked is (p.id in _accepted_noun_ids())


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


def test_only_accepted_nouns_are_marked_with_a_reviewed_plural() -> None:
    # A plural is marked checked only when the plural checks accepted it as a noun. Anything else stays unchecked.
    checked = {p.id for p in catalogue() if p.plural_checked}
    assert checked
    assert checked <= _accepted_noun_ids()
    category = sorted({p.category for p in catalogue() if p.plural_checked})[0]
    picked = pick(random.Random(2), category, checked=True)
    assert picked.plural_checked


def test_pick_refuses_an_empty_pool_rather_than_returning_nothing() -> None:
    with pytest.raises(ValueError, match="no picture"):
        pick(random.Random(3), "animals-nature", avoid=frozenset(p.id for p in catalogue()))


def test_catalogue_refuses_a_different_version(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    bad = tmp_path / "catalogue.json"
    bad.write_text('{"version": 2, "pictures": []}', encoding="utf8")
    monkeypatch.setattr(pictures, "CATALOGUE", bad)
    pictures.catalogue.cache_clear()
    try:
        with pytest.raises(ValueError, match="not 1"):
            pictures.catalogue()
    finally:
        pictures.catalogue.cache_clear()

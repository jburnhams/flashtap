import random

import pytest

from flashtap import pictures
from flashtap.pictures import Picture, catalogue, categories, pick


def test_catalogue_loads_with_every_field_and_a_known_category() -> None:
    cat = catalogue()
    assert len(cat) > 600
    assert set(categories()) == {"activities", "animals-nature", "food-drink", "objects", "travel-places"}
    for p in cat:
        assert isinstance(p, Picture)
        assert p.id.startswith("noto:")
        assert p.name
        assert p.plural
        assert p.emoji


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


def test_pick_with_reviewed_plurals_only_has_none_until_someone_reads_them() -> None:
    # No plural has been read yet, so a round that needs a checked plural finds nothing and says so.
    assert not any(p.plural_checked for p in catalogue())
    with pytest.raises(ValueError, match="checked=True"):
        pick(random.Random(2), "food-drink", checked=True)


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

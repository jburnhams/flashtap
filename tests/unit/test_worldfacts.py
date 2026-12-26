"""Tests for live Taxonomy world facts and the `strata_python.scene_questions` bridge."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from strata_python.client import Rejected, Unavailable
from strata_python.clients.taxonomy import Concept, ConceptBook, ConceptName, TaxonomyClient, WorldFacts
from strata_python.scene import Node, Scene
from strata_python.scene_questions import Moment, Question

from flashtap import wordsource, worldfacts


def _concept(
    cid: int,
    name: str,
    *,
    meaning: str = "",
    world: WorldFacts | None = None,
    world_variants: dict[str, WorldFacts] | None = None,
) -> Concept:
    return Concept(
        id=cid,
        name=name,
        heading=name,
        plural="",
        kind="illustration",
        category="furniture",
        subject_group="",
        meaning=meaning,
        description="",
        variants="",
        names=(ConceptName(name, "", "added"),),
        merged={},
        world=world,
        world_variants=world_variants or {},
    )


class FakeTaxonomy(TaxonomyClient):
    def __init__(self, concepts: tuple[Concept, ...], *, fail: Exception | None = None) -> None:
        self._concepts = concepts
        self._fail = fail

    def concepts(self) -> ConceptBook:
        if self._fail is not None:
            raise self._fail
        return ConceptBook(version=1, concepts=self._concepts, called={c.name: (c.id, "") for c in self._concepts})


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "1")
    wordsource.forget()
    yield
    monkeypatch.delenv("FLASHTAP_LIVE_WORDS")
    wordsource.forget()


def test_disabled_by_default():
    assert not worldfacts.refresh(FakeTaxonomy((_concept(1, "table", meaning="oewn-04386330-n"),)))
    assert worldfacts.kept() == {}


@pytest.mark.usefixtures("live")
def test_fetch_refresh_cache_errors_and_corrupt_json():
    table = _concept(
        1,
        "table",
        meaning="oewn-04386330-n",
        world=WorldFacts(
            measure="h",
            size_m=0.75,
            mass_kg=18.0,
            typical_materials=("wood",),
            affordances=("support_surface",),
            sound_actions={"impact": "knock"},
        ),
        world_variants={"small": WorldFacts(measure="h", size_m=0.5, mass_kg=8.0)},
    )
    blank = _concept(2, "blank")
    client = FakeTaxonomy((table, blank))
    fetched = worldfacts.fetch(client)
    assert set(fetched) == {"table"}

    assert worldfacts.refresh(client)
    assert not worldfacts.refresh(client)  # unchanged
    wordsource.forget()
    loaded = worldfacts.kept()
    assert loaded["table"].meaning == "oewn-04386330-n"
    assert loaded["table"].world is not None
    assert loaded["table"].world.size_m == 0.75
    assert loaded["table"].world_variants["small"].mass_kg == 8.0

    # Errors keep existing cache; empty response keeps existing cache.
    assert not worldfacts.refresh(FakeTaxonomy((), fail=Unavailable("down")))
    assert not worldfacts.refresh(FakeTaxonomy((), fail=Rejected(503, "err")))
    assert not worldfacts.refresh(FakeTaxonomy((blank,)))
    assert "table" in worldfacts.kept()

    # Corrupt JSON and wrong-shaped JSON return empty dict safely; null world_variants defaults to {}.
    worldfacts._path().write_text(
        '{"table": {"id": 1, "name": "table", "world_variants": null}}',
        encoding="utf-8",
    )
    wordsource.forget()
    assert worldfacts.kept()["table"].world_variants == {}

    for bad in ("{not json", "[]", "null", '{"table": []}', '{"table": {"id": 1, "name": "t", "world_variants": []}}'):
        worldfacts._path().write_text(bad, encoding="utf-8")
        wordsource.forget()
        assert worldfacts.kept() == {}


@pytest.mark.usefixtures("live")
def test_wordsource_refresh_invokes_worldfacts_refresh(monkeypatch: pytest.MonkeyPatch):
    table = _concept(1, "table", meaning="oewn-04386330-n", world=WorldFacts(measure="h", size_m=0.75, mass_kg=18.0))
    calls = 0

    class Combined(FakeTaxonomy):
        def concepts(self) -> ConceptBook:
            nonlocal calls
            calls += 1
            return super().concepts()

        def lists(self) -> Any:
            return ()

        def word_list(self, name: str) -> Any:
            from strata_python.clients.taxonomy import WordList

            return WordList(name, "1", (), {}, {})

    import io

    class _EmptyResp(io.BytesIO):
        def __enter__(self) -> _EmptyResp:
            return self

        def __exit__(self, *_a: object) -> None:
            pass

    monkeypatch.setattr(
        wordsource.urllib.request, "urlopen", lambda *_a, **_kw: _EmptyResp(b'{"items": [], "next": null}')
    )
    # World-facts-only updates keep wordsource.refresh() returning False (words-only bool) and fetch concepts once.
    assert not wordsource.refresh(Combined((table,)))
    assert calls == 1
    assert "table" in worldfacts.kept()


def test_scene_questions_bridge_and_comparisons():
    table = _concept(
        1,
        "table",
        meaning="oewn-04386330-n",
        world=WorldFacts(measure="h", size_m=0.75, mass_kg=18.0, typical_materials=("wood",)),
    )
    chair = _concept(
        2,
        "chair",
        meaning="oewn-03005231-n",
        world=WorldFacts(measure="h", size_m=0.9, mass_kg=5.0, typical_materials=("wood", "metal")),
    )
    ball = _concept(3, "ball", world=WorldFacts(measure="d", size_m=0.22, mass_kg=0.45))
    house = _concept(4, "house", world=WorldFacts(measure="h", size_m=5.0, mass_kg=0.0))
    unknown = _concept(5, "cloud")

    assert worldfacts.told_material("t1", table) is not None
    assert worldfacts.told_material("c1", chair) is None  # ambiguous: 2 typical materials
    assert worldfacts.told_material("b1", ball) is None  # no material recorded
    assert worldfacts.told_material("u1", unknown) is None  # no world facts

    scene = Scene(
        nodes=[
            Node(id="t1", type="object", at=(100, 100), props={"kind": "table"}),
            Node(id="t2", type="object", at=(250, 100), props={"kind": "table"}),
        ]
    )
    # Only t1 is told to be wood; t2 is unknown -> "which table is wood?" must be refused.
    told_one = worldfacts.told_material("t1", table)
    assert told_one is not None
    telling = worldfacts.telling_for_moments(
        [Moment(scene=scene, told=[told_one])],
        {"table": table},
        extra_meanings={"sofa": "oewn-04263280-n", "whole": "oewn-00000001-a", "wood": "oewn-15098161-n"},
    )
    assert telling.meanings["table"] == "oewn-04386330-n"
    assert telling.meanings["sofa"] == "oewn-04263280-n"
    refusal = telling.problem(Question(ask="which", kind="table", about="material", value="wood"))
    assert refusal is not None

    # Both tables known (t1 wood, t2 plastic) -> unambiguous single answer; also exercises omitting extra_meanings.
    wood = _concept(10, "wood", meaning="oewn-15098161-n")
    plastic = _concept(11, "plastic", meaning="oewn-14996550-n")
    whole = _concept(12, "whole", meaning="oewn-00000001-a")
    told_two = worldfacts.told_material("t2", _concept(9, "bucket", world=WorldFacts(typical_materials=("plastic",))))
    assert told_two is not None
    telling_ok = worldfacts.telling_for_moments(
        [Moment(scene=scene, told=[told_one, told_two])],
        {"table": table, "wood": wood, "plastic": plastic, "whole": whole},
    )
    assert telling_ok.problem(Question(ask="which", kind="table", about="material", value="wood")) is None

    # Size comparisons pair only concepts sharing a measure; both skip unknowns and immovable (mass_kg == 0).
    stool = _concept(6, "stool", world=WorldFacts(measure="h", size_m=0.6, mass_kg=4.0))
    mug = _concept(7, "mug", world=WorldFacts(measure="h", size_m=0.10, mass_kg=0.35))
    marble = _concept(8, "marble", world=WorldFacts(measure="d", size_m=0.02, mass_kg=0.01))
    ordered = [chair, stool, table, mug, ball, marble, house, unknown]
    sizes = worldfacts.size_comparisons(ordered, min_ratio=2.0)
    assert any(p.larger == "house" and p.smaller == "mug" and p.measure == "h" for p in sizes)
    assert any(p.larger == "ball" and p.smaller == "marble" and p.measure == "d" for p in sizes)
    assert all({p.larger, p.smaller} != {"house", "ball"} for p in sizes)
    assert all(p.smaller != "cloud" and p.larger != "cloud" for p in sizes)
    assert all(p.ratio >= 2.0 for p in sizes)

    masses = worldfacts.mass_comparisons(ordered, min_ratio=2.0)
    assert any(p.larger == "table" and p.smaller == "chair" for p in masses)
    assert any(p.larger == "table" and p.smaller == "mug" for p in masses)
    assert all(p.larger != "house" and p.smaller != "house" for p in masses)
    assert all(p.ratio >= 2.0 for p in masses)

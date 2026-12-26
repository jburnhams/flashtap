"""Find it on the map (`flashtap.hotspot_map`): canonical Etch map snapshots and synthetic content validation."""

from __future__ import annotations

import pytest

from flashtap import content, rounds, snapshots
from flashtap.content import registry
from flashtap.content.model import PackMap, PackRegion
from flashtap.engine import model, pathway, policy
from flashtap.mechanics import Mechanic, Mode
from flashtap.templates import native_body
from tests import _synthetic as syn

KINDS = {Mode.FIND_COUNTRY: "uk", Mode.FIND_CONTINENT: "world"}


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    with native_body.use_template_specs(syn.synthetic_templates_for_modes(KINDS)):
        yield


def _synth_pack_map(map_id: str = "uk2", skill: str = "geography.location.uk_countries") -> PackMap:
    return PackMap(
        id=map_id,
        title="Synthetic map",
        aspect=1.0,
        skill=skill,
        regions=(
            PackRegion(id="north", label="North", points=((0.1, 0.1), (0.9, 0.1), (0.9, 0.3), (0.1, 0.3))),
            PackRegion(id="mid", label="Mid", points=((0.1, 0.35), (0.9, 0.35), (0.9, 0.6), (0.1, 0.6))),
            PackRegion(id="south", label="South", points=((0.1, 0.65), (0.9, 0.65), (0.9, 0.9), (0.1, 0.9))),
        ),
    )


def test_each_kind_has_a_step_for_every_region_of_its_map_and_credits_the_maps_skill() -> None:
    etch_maps = snapshots.load_etch_maps()
    for mode, map_id in KINDS.items():
        smap = etch_maps[f"map:{map_id}"]
        t = rounds.TEMPLATES[mode]
        assert [lv.choices for lv in t.levels] == [len(smap.regions)]
        assert t.most == len(smap.regions)
        assert mode not in rounds.DISABLED
        assert mode in policy.MAP_KINDS
        assert mode in pathway.MAP_MODES
    assert not policy.MAP_KINDS & policy.OFFERS["utility@48"]
    assert policy.OFFERS["utility@49"] >= policy.MAP_KINDS
    assert not pathway.MAP_MODES & {m for _, ms in pathway.bands_for(48) for m in ms}


@pytest.mark.parametrize("mode", list(KINDS))
def test_a_map_round_is_one_tap_on_the_named_region_and_every_region_is_an_option(mode: Mode) -> None:
    smap = snapshots.load_etch_maps()[f"map:{KINDS[mode]}"]
    asked = set()
    for seed in range(60):
        r = rounds.at_level(mode, 0, seed)
        assert r.mechanic is Mechanic.SELECT_ONE
        assert r.map is not None
        assert [g.id for g in r.map.regions] == [o.id for o in r.options] == [reg["id"] for reg in smap.regions]
        target = next(reg for reg in smap.regions if reg["id"] == r.answer)
        assert r.prompt == f"Find {target['label']} on the map."
        assert [o.id for o in r.options if o.correct] == [r.answer]
        wrong = next(o for o in r.options if not o.correct)
        assert wrong.feedback.startswith(f"No, that is {wrong.word}. Find ")
        assert wrong.reveal == target["label"]
        assert target["label"] not in r.map.title
        asked.add(r.answer)
    assert asked == {reg["id"] for reg in smap.regions}


def test_the_maps_regions_are_real_polygons_inside_the_picture_that_do_not_cover_each_other() -> None:
    for smap in snapshots.load_etch_maps().values():
        polys = [(reg["id"], tuple((float(x), float(y)) for x, y in reg["points"])) for reg in smap.regions]
        for _, pts in polys:
            assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in pts)
        if smap.backdrop:
            continue  # real seas share borders, so a corner may sit just inside its neighbour: the next test holds these
        for i, (aid, a) in enumerate(polys):
            for bid, b in polys[i + 1 :]:
                assert not any(_inside(p, b) for p in a if p not in b), (smap.id, aid, bid)
                assert not any(_inside(p, a) for p in b if p not in a), (smap.id, aid, bid)


def test_no_point_of_a_map_is_inside_two_regions() -> None:
    for smap in snapshots.load_etch_maps().values():
        polys = [tuple((float(x), float(y)) for x, y in reg["points"]) for reg in smap.regions]
        for i in range(1, 100):
            for j in range(1, 100):
                p = (i / 100 + 0.0013, j / 100 + 0.0007)
                assert sum(_inside(p, pts) for pts in polys) <= 1, (smap.id, p)


def _inside(p: tuple[float, float], poly: tuple[tuple[float, float], ...]) -> bool:
    x, y = p
    hit = False
    for (x0, y0), (x1, y1) in zip(poly, [*poly[1:], poly[0]], strict=True):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def test_the_content_check_refuses_a_map_a_round_cannot_use() -> None:
    r = content.load()
    good = _synth_pack_map()

    def problems(m: PackMap) -> list[str]:
        pack = r.packs[0].model_copy(update={"maps": (m,)})
        return [str(p) for p in registry.check_maps(registry.Registry([*r.packs, pack]))]

    assert problems(good) == []
    assert any("does not exist" in p for p in problems(good.model_copy(update={"id": "m1", "skill": "no.such.skill"})))
    first = good.regions[0]
    out = first.model_copy(update={"points": ((0.1, 0.1), (1.5, 0.1), (0.5, 0.5))})
    assert any(
        "outside the picture" in p
        for p in problems(good.model_copy(update={"id": "m2", "regions": (out, *good.regions[1:])}))
    )
    sliver = first.model_copy(update={"points": ((0.1, 0.1), (0.9, 0.1), (0.5, 0.1001))})
    assert any(
        "too small" in p or "cannot be tapped" in p
        for p in problems(good.model_copy(update={"id": "m3", "regions": (sliver, *good.regions[1:])}))
    )
    twin = good.regions[1].model_copy(update={"id": first.id})
    assert any(
        "used twice" in p
        for p in problems(good.model_copy(update={"id": "m4", "regions": (first, twin, *good.regions[2:])}))
    )


def test_a_map_id_cannot_reuse_any_other_id_and_a_map_round_guesses_among_its_regions() -> None:
    r = content.load()
    clash = _synth_pack_map(map_id="geography.location.continents")
    pack = r.packs[0].model_copy(update={"maps": (clash,)})
    assert any("used twice" in str(p) for p in registry.Registry([*r.packs, pack]).duplicates)
    shape = next(s for s in model.SHAPES if s.mode is Mode.FIND_CONTINENT)
    assert shape.options(4) == len(snapshots.load_etch_maps()["map:world"].regions) == 7

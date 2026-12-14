"""Find it on the map (0.98.0, kinds/maps.py): the pack's maps, and the two kinds drawn from them."""

import pytest

from flashtap import content, rounds
from flashtap.content import registry
from flashtap.content.model import PackMap
from flashtap.engine import model, pathway, policy
from flashtap.mechanics import Mechanic, Mode

KINDS = {Mode.FIND_COUNTRY: "uk", Mode.FIND_CONTINENT: "world"}


def test_each_kind_has_a_step_for_every_region_of_its_map_and_credits_the_maps_skill():
    for mode, map_id in KINDS.items():
        m = content.load().maps[map_id]
        t = rounds.TEMPLATES[mode]
        assert [lv.choices for lv in t.levels] == [len(m.regions)]
        assert t.most == len(m.regions)
        assert t.skills == ((m.skill, "primary"),)
        assert mode not in rounds.DISABLED
        assert mode in policy.MAP_KINDS
        assert mode in pathway.MAP_MODES
    assert not policy.MAP_KINDS & policy.OFFERS["utility@48"]
    assert policy.OFFERS["utility@49"] >= policy.MAP_KINDS
    assert not pathway.MAP_MODES & {m for _, ms in pathway.bands_for(48) for m in ms}


@pytest.mark.parametrize("mode", list(KINDS))
def test_a_map_round_is_one_tap_on_the_named_region_and_every_region_is_an_option(mode):
    m = content.load().maps[KINDS[mode]]
    asked = set()
    for seed in range(60):
        r = rounds.at_level(mode, 0, seed)
        assert r.mechanic is Mechanic.SELECT_ONE
        assert r.map is not None
        assert [g.id for g in r.map.regions] == [o.id for o in r.options] == [g.id for g in m.regions]
        target = next(g for g in m.regions if g.id == r.answer)
        assert r.prompt == f"Find {target.label} on the map."
        assert [o.id for o in r.options if o.correct] == [r.answer]
        wrong = next(o for o in r.options if not o.correct)
        assert wrong.feedback == f"No, that is {wrong.word}."
        assert wrong.reveal == target.label
        assert target.label not in r.map.title  # the map never gives the answer away
        asked.add(r.answer)
    assert asked == {g.id for g in m.regions}  # every region is asked


def test_the_maps_regions_are_real_polygons_inside_the_picture_that_do_not_cover_each_other():
    for m in content.load().maps.values():
        for g in m.regions:
            assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in g.points)
        for i, a in enumerate(m.regions):
            for b in m.regions[i + 1 :]:
                # a corner of one strictly inside the other would be an overlap a tap cannot tell apart
                assert not any(_inside(p, b.points) for p in a.points if p not in b.points), (m.id, a.id, b.id)
                assert not any(_inside(p, a.points) for p in b.points if p not in a.points), (m.id, a.id, b.id)


def test_no_point_of_a_map_is_inside_two_regions():
    # a grid of points catches what corners miss: identical or crossing regions (a shared border has no interior point twice)
    for m in content.load().maps.values():
        for i in range(1, 100):
            for j in range(1, 100):
                p = (i / 100 + 0.0013, j / 100 + 0.0007)
                assert sum(_inside(p, g.points) for g in m.regions) <= 1, (m.id, p)


def _inside(p: tuple[float, float], poly: tuple[tuple[float, float], ...]) -> bool:
    x, y = p
    hit = False
    for (x0, y0), (x1, y1) in zip(poly, [*poly[1:], poly[0]], strict=True):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def test_the_content_check_refuses_a_map_a_round_cannot_use():
    r = content.load()
    good = r.maps["uk"]

    def problems(m: PackMap) -> list[str]:
        pack = r.packs[0].model_copy(update={"maps": (m,)})
        return [str(p) for p in registry.check_maps(registry.Registry([*r.packs, pack]))]

    assert problems(good.model_copy(update={"id": "uk2"})) == []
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


def test_a_map_id_cannot_reuse_any_other_id_and_a_map_round_guesses_among_its_regions():
    r = content.load()
    clash = r.maps["uk"].model_copy(update={"id": "geography.location.continents"})
    pack = r.packs[0].model_copy(update={"maps": (clash,)})
    assert any("used twice" in str(p) for p in registry.Registry([*r.packs, pack]).duplicates)
    shape = next(s for s in model.SHAPES if s.mode is Mode.FIND_CONTINENT)
    assert shape.options(4) == len(r.maps["world"].regions) == 7

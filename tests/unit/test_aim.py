"""Which kinds a night's set is made from (engine/aim.py): a band for each area, its soft edge, and the order."""

import random
from typing import Any

from flashtap.engine import aim, made, model
from flashtap.engine.policy import Candidate, Config, SetAside, Why
from flashtap.engine.template_policy import band_of_template
from flashtap.mechanics import Mode
from flashtap.templates.runtime import RuntimeTemplate
from tests import _synthetic as syn
from tests.unit.test_made import _cand

MODES = [Mode.COUNTING, Mode.COLOURS, Mode.BLEND_CONTINUOUS]


def _templates() -> dict[str, RuntimeTemplate]:
    specs = syn.synthetic_templates_for_modes(MODES)
    return {
        k: RuntimeTemplate(id=k, version=1, status="live", spec=s, content_hash="", snapshots={})
        for k, s in specs.items()
    }


def test_a_band_opens_once_most_of_the_one_before_is_shown() -> None:
    skills = {0: {"a", "b", "c"}, 1: {"d"}, 2: {"e"}}
    assert aim.reached(skills, {"a"}.__contains__, 7) == 0
    assert aim.reached(skills, {"a", "b"}.__contains__, 7) == 1  # two in three
    assert aim.reached(skills, {"a", "b", "e"}.__contains__, 7) == 1  # the band between is not shown
    assert aim.reached(skills, {"a", "b", "d", "e"}.__contains__, 2) == 2  # there is no band after the last


def test_an_area_that_starts_high_up_does_not_open_from_the_start() -> None:
    late = {4: {"x"}}
    assert aim.reached(late, {"x"}.__contains__, 7, past=1) == 1
    assert aim.reached(late, set[str]().__contains__, 7, past=6) == 4


def _placed(cand: Candidate, away: int, config: Config | None = None) -> tuple[Candidate, dict[str, int]]:
    """`cand` as an area sees it that is `away` bands below the kind."""
    templates = _templates()
    reach = {made.area_of(cand.skill): band_of_template(templates[cand.mode]) - away}
    out, bands = aim.placed([cand], templates, reach, config or Config(choices=3, tries=0), made.area_of)
    return out[0], bands


def test_a_kind_opens_by_its_own_areas_band_and_closes_too_far_above_it() -> None:
    open_ = _cand("counting", "maths.number.count")
    later = open_.model_copy(update={"set_aside": SetAside.LATER})
    assert _placed(later, 1)[0].set_aside is None
    assert _placed(later, 2)[0].set_aside is SetAside.LATER
    assert _placed(open_, 2)[0].set_aside is SetAside.LATER
    assert _placed(open_, -3) == (open_, {"counting": -3})  # below is less likely, never shut
    gap = open_.model_copy(update={"set_aside": SetAside.PREREQUISITE})
    assert _placed(gap, 0)[0].set_aside is SetAside.PREREQUISITE  # only the band is this module's to lift
    due = open_.model_copy(update={"action": Why.REVIEW})
    assert _placed(due, 4) == (due, {})  # a review is taken wherever it sits


def test_a_kind_opened_by_its_area_still_waits_for_its_sounds() -> None:
    blend = _cand("blend_continuous", "phonics.blending").model_copy(update={"set_aside": SetAside.LATER})
    missing = Config(choices=3, tries=0, unvoiced=["/m/"])
    assert _placed(blend, 0, missing)[0].set_aside is SetAside.UNVOICED
    assert _placed(blend, 0)[0].set_aside is None


def test_the_edge_is_soft_and_a_short_set_fills_with_the_nearest() -> None:
    kinds = [_cand(f"k{i}", "maths.number.count") for i in range(4)]
    away = {"k0": 0, "k1": -1, "k2": -2, "k3": -5}
    taken: dict[str, int] = dict.fromkeys(away, 0)
    for seed in range(1000):
        for c in aim.near(kinds, away, random.Random(seed), lambda n: n >= 1):
            taken[c.mode] += 1
    assert taken["k0"] == 1000
    assert 430 < taken["k1"] < 570
    assert 60 < taken["k2"] < 140
    assert taken["k3"] < 50
    far = aim.near(kinds[2:], away, random.Random(0), lambda n: n >= 2)
    assert {c.mode for c in far} == {"k2", "k3"}  # easy ones rather than too few kinds


def test_waves_come_first_then_new_then_unsteady_then_known() -> None:
    def c(mode: str, why: Why) -> Any:
        return _cand(mode, "maths.number.count").model_copy(update={"action": why})

    order = [
        c("bonds_10", Why.PRACTISE),  # the first wave
        c("fuller", Why.INTRODUCE),  # the third
        c("counting", Why.INTRODUCE),
        c("counting", Why.PRACTISE),
        c("read_word", Why.CONSOLIDATE),  # known: its wave no longer puts it first
    ]
    ranks = [aim.rank(x) for x in order]
    assert ranks == sorted(ranks)
    assert len(set(ranks)) == len(ranks)
    keyed = c("bonds_10", Why.INTRODUCE).model_copy(update={"mode": "bonds_10:maths.number.bonds"})
    assert aim.rank(keyed)[0] == 0
    assert all(len(w) == len(set(w)) for w in aim.WAVES)
    assert len(aim.WAVE_OF) == sum(map(len, aim.WAVES))  # no round is in two waves


def test_each_area_has_its_own_band() -> None:
    k = model.fold([], model.graph())
    reach = aim.area_bands(_templates(), k, made.area_of)
    assert set(reach) == {"number", "stories", "reading"}
    # Nothing is shown yet, so each is at the first band that has a round at all.
    assert set(reach.values()) == {min(band_of_template(t) for t in _templates().values())}

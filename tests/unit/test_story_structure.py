"""Rounds built from a story's structured reading (kinds/story_structure.py): each type has one right answer, and a type no
story in the pack can build yet is set aside instead of failing."""

import json
import tomllib
from pathlib import Path

import pytest
from strata_python.stories.rounds import CannotBuild

from flashtap import content, rounds, stories
from flashtap.content.model import Pack
from flashtap.engine import pathway, policy
from flashtap.kinds import story_structure
from flashtap.mechanics import Mechanic, Mode

BUILT = [Mode(f"story_{k}") for k in ("first", "who", "truefalse", "count", "order", "route")]
UNBUILT = [Mode(f"story_{k}") for k in ("scene", "compare", "cause")]


def test_every_pack_story_carries_a_reading_that_loads_over_its_text():
    packed = content.load().stories
    assert {t.pack.id for t in story_structure.told()} == set(packed)


@pytest.mark.parametrize("mode", BUILT)
def test_a_built_kind_says_the_story_and_has_one_right_answer(mode):
    for seed in range(150):
        r = rounds.generate(mode, 3, seed)
        assert r.say
        assert r.say_on_hover
        assert not r.read_aloud  # the story is long: reading the answers in turn would cut it short
        if r.mechanic is Mechanic.SEQUENCE:
            assert len(r.pieces) == len(r.places) >= 3
        else:
            assert sum(o.correct for o in r.options) == 1
            assert r.answer == next(o.id for o in r.options if o.correct)
        assert rounds.generate(mode, 3, seed) == r


@pytest.mark.parametrize("mode", UNBUILT)
def test_a_kind_no_story_can_build_is_set_aside_and_says_so(mode):
    assert mode in rounds.DISABLED
    with pytest.raises(CannotBuild):
        rounds.generate(mode, 3, 1)


def test_the_set_aside_kinds_are_exactly_those_with_no_story_able():
    assert {Mode(f"story_{k}") for k in story_structure.DERIVE if not story_structure.pool(k)} == rounds.DISABLED
    assert not set(BUILT) & rounds.DISABLED


def test_the_kinds_open_with_utility_45_and_credit_listening_to_a_story():
    for mode in [*BUILT, *UNBUILT]:
        assert ("language.listening.story", "primary") in rounds.TEMPLATES[mode].skills
        assert mode in policy.STORY_MORE_KINDS
        assert mode in pathway.STORY_MORE_MODES
    assert not policy.STORY_MORE_KINDS & policy.OFFERS["utility@44"]
    assert policy.OFFERS["utility@45"] >= policy.STORY_MORE_KINDS
    assert not pathway.STORY_MORE_MODES & {m for _, ms in pathway.bands_for(44) for m in ms}


def test_a_stories_reading_that_does_not_fit_its_text_is_refused_by_the_content_checks():
    text = (Path(__file__).parents[2] / "src/flashtap/packs/stories-heard.toml").read_text()
    assert stories.check_pack(text) == []
    packed = list(Pack.model_validate(tomllib.loads(text)).stories)
    broken = packed[0].model_copy(update={"structure": "not json"})
    assert any("not JSON" in m for m in stories.check_pack(stories.render_pack([broken, *packed[1:]], 1)))
    reading = json.loads(packed[0].structure)
    reading["events"][0]["actor"] = "nobody"  # an event by someone the reading never named
    wrong = packed[0].model_copy(update={"structure": json.dumps(reading)})
    assert any("structure" in m for m in stories.check_pack(stories.render_pack([wrong, *packed[1:]], 1)))
    plain = [s.model_copy(update={"structure": ""}) for s in packed]
    assert stories.check_pack(stories.render_pack(plain, 1)) == []  # a pack with no readings is still a pack

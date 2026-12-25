"""Seasons and life cycles round a ring (0.99.0, kinds/cycles.py): the pack's cycles and the four kinds drawn from them."""

import pytest

from flashtap import content, rounds
from flashtap.content import registry
from flashtap.content.model import PackCycle
from flashtap.engine import pathway, policy
from flashtap.mechanics import InvalidRound, Mechanic, Mode, check

RINGS = {Mode.SEASONS_RING: "science.earth.seasons", Mode.LIFE_RING: "science.biology.life_cycles"}
AFTER = {Mode.SEASON_AFTER: "science.earth.seasons", Mode.STAGE_AFTER: "science.biology.life_cycles"}


def test_each_kind_credits_its_skill_and_the_policy_and_bands_know_it():
    for mode, skill in {**RINGS, **AFTER}.items():
        assert rounds.TEMPLATES[mode].skills == ((skill, "primary"),)
        assert mode not in rounds.DISABLED
        assert mode in policy.RING_KINDS
    assert rounds.TEMPLATES[Mode.SEASON_AFTER].held_out
    assert rounds.TEMPLATES[Mode.STAGE_AFTER].held_out
    assert frozenset(RINGS) == pathway.RING_MODES
    assert not policy.RING_KINDS & policy.OFFERS["utility@49"]
    assert policy.OFFERS["utility@50"] >= policy.RING_KINDS
    assert not pathway.RING_MODES & {m for _, ms in pathway.bands_for(49) for m in ms}
    assert {m for _, ms in pathway.bands_for(50) for m in ms} >= pathway.RING_MODES
    assert not pathway.BUILD_MODES & {m for _, ms in pathway.bands_for(50) for m in ms}


@pytest.mark.parametrize("mode", list(RINGS))
def test_a_ring_round_is_an_anchored_sequence_whose_places_follow_the_anchor_in_order(mode):
    cycles = content.load().cycles
    seen_anchors = set()
    for seed in range(80):
        r = rounds.at_level(mode, 0, seed)
        check(r)
        assert r.mechanic is Mechanic.SEQUENCE
        assert r.ring is not None
        assert r.ring.slots == len(r.places) + 1 == len(r.pieces) + 1
        cycle = next(c for c in cycles.values() if c.title == r.ring.title)
        n = len(cycle.items)
        start = cycle.items.index(r.ring.anchor)
        want = [cycle.items[(start + i + 1) % n] for i in range(n - 1)]
        assert [p.takes for p in r.places] == [[w.lower()] for w in want]
        assert {p.id for p in r.pieces} == {w.lower() for w in want}
        assert r.ring.anchor not in {p.word for p in r.pieces}
        if not cycle.rotates:
            assert r.ring.anchor == cycle.items[0]  # a life starts at its first stage
        seen_anchors.add(r.ring.anchor)
    if mode is Mode.SEASONS_RING:
        assert seen_anchors == set(cycles["cycle.seasons"].items)  # winter leads back to spring, so any start is fair


@pytest.mark.parametrize("mode", list(AFTER))
def test_a_what_comes_after_round_has_one_right_option_and_names_the_backwards_slip(mode):
    cycles = content.load().cycles
    backwards = 0
    for seed in range(120):
        r = rounds.at_level(mode, 0, seed)
        check(r)
        assert r.mechanic is Mechanic.SELECT_ONE
        assert r.ring is None
        assert [o.id for o in r.options if o.correct] == [r.answer]
        assert len({o.id for o in r.options}) == len(r.options)
        label = r.prompt.split(" comes just after ")[1].rstrip("?")
        right = next(o for o in r.options if o.correct)
        assert any(
            c.items[(c.items.index(label) + 1) % len(c.items)] == right.word
            for c in cycles.values()
            if label in c.items and (c.rotates or c.items.index(label) < len(c.items) - 1)
        )
        backwards += any(o.distractor == "backwards" for o in r.options)
    assert backwards  # the slip a learner with the ring backwards makes is offered


def test_a_cycle_naming_a_missing_skill_or_repeating_a_card_is_refused():
    r = content.load()
    bad = PackCycle(id="cycle.bad", title="Bad", skill="science.nothing", items=["a", "b", "B"])
    pack = r.packs[-1]
    patched = r.__class__(packs=[*r.packs[:-1], pack.model_copy(update={"cycles": [*pack.cycles, bad]})])
    texts = [p.message for p in registry.check_cycles(patched) if p.where == "cycle.bad"]
    assert any("science.nothing" in t for t in texts)
    assert any("used twice" in t for t in texts)


def test_a_ring_round_must_be_a_sequence_with_a_slot_for_every_place_and_its_anchor():
    r = rounds.at_level(Mode.SEASONS_RING, 0, 1)
    assert r.ring is not None
    for bad in (r.ring.model_copy(update={"slots": r.ring.slots + 1}),):
        with pytest.raises(InvalidRound, match="a ring is a sequence"):
            check(r.model_copy(update={"ring": bad}))
    with pytest.raises(InvalidRound, match="a ring is a sequence"):
        check(r.model_copy(update={"mechanic": Mechanic.SORT}))


def test_a_held_out_life_question_names_its_life_so_another_lifes_stage_is_not_also_right():
    for seed in range(30):
        r = rounds.at_level(Mode.STAGE_AFTER, 0, seed)
        assert r.prompt.startswith("In the life of a ")
        assert r.say == r.prompt
    assert rounds.at_level(Mode.SEASON_AFTER, 0, 1).prompt.startswith("Which season comes just after ")


def test_cards_are_told_apart_by_the_id_a_round_gives_them_and_a_cycle_only_pack_counts_for_its_kinds():
    r = content.load()
    bad = PackCycle(id="cycle.bad", title="Bad", skill="science.earth.seasons", items=["owl", "red fox", "red_fox"])
    pack = r.packs[-1]
    patched = r.__class__(packs=[*r.packs[:-1], pack.model_copy(update={"cycles": [*pack.cycles, bad]})])
    assert any("used twice" in p.message for p in registry.check_cycles(patched) if p.where == "cycle.bad")
    only_cycles = [p for p in r.packs if p.cycles]
    assert only_cycles
    content_of = rounds.content_of(Mode.SEASONS_RING)
    assert all(p.pack in content_of for p in only_cycles)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes([Mode.LIFE_RING, Mode.SEASONS_RING, Mode.SEASON_AFTER, Mode.STAGE_AFTER])
    ):
        yield

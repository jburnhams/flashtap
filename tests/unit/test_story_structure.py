"""Rounds built from a story's structured reading (kinds/story_structure.py): each type has one right answer, and a type no
story in the pack can build yet is set aside instead of failing."""

import json
import tomllib
from pathlib import Path

import pytest
from strata_python.stories import structure_story
from strata_python.stories.rounds import CannotBuild

from flashtap import content, rounds, stories
from flashtap.content.model import Pack
from flashtap.engine import pathway, policy
from flashtap.kinds import story_structure
from flashtap.mechanics import Mechanic, Mode, check

BUILT = [Mode(f"story_{k}") for k in ("first", "who", "truefalse", "count", "order", "route")]
TEXT = [Mode(f"story_{k}") for k in ("gap", "fix", "clue", "ordinal")]  # the four text kinds (0.95.0)
STORY6 = [
    Mode(f"story_{k}") for k in ("feelings", "notin", "next")
]  # how they feel, not in the story, what happens next (0.103.0)
STORY7 = [Mode(f"story_{k}") for k in ("problem_fix", "change")]  # what they did about it, then and now (0.105.0)
UNBUILT = [Mode(f"story_{k}") for k in ("scene", "compare", "cause")]


def test_every_pack_story_carries_a_reading_that_loads_over_its_text():
    packed = content.load().stories
    assert {t.pack.id for t in story_structure.told()} == set(packed)


def test_the_text_kinds_have_stories_and_open_with_utility_46():
    for mode in TEXT:
        assert not story_structure.without_stories() & {mode}
        assert ("language.listening.story", "primary") in rounds.TEMPLATES[mode].skills
        assert mode in policy.STORY3_KINDS
        assert mode in pathway.STORY3_MODES
    assert not policy.STORY3_KINDS & policy.OFFERS["utility@45"]
    assert policy.OFFERS["utility@46"] >= policy.STORY3_KINDS
    assert policy.OFFERS["utility@45"] >= policy.STORY_MORE_KINDS


def test_gap_blanks_one_word_the_story_said_and_fix_changes_one():
    gap = rounds.generate(Mode.STORY_GAP, 3, 1)
    assert "beep" in gap.say.split("Which word was missing?")[1]
    right = next(o for o in gap.options if o.correct)
    assert right.word
    assert right.word.lower() in gap.say.split("Which word was missing?")[0].lower()
    fix = rounds.generate(Mode.STORY_FIX, 3, 1)
    wrong = next(o for o in fix.options if o.correct)
    assert wrong.word in fix.say  # the changed sentence is in the telling
    assert (
        fix.say.count("Now listen again.") == 1
    )  # the story is told whole first, so the change has something to stand against
    assert fix.say.index("Now listen again.") > 0
    assert all(not o.feedback.endswith("..") for o in fix.options)  # a card that is a whole sentence ends once
    for o in fix.options:
        if not o.correct:
            assert o.word != wrong.word


def test_ordinal_asks_second_or_third_and_clue_gives_a_sentence_of_the_story():
    asked = {rounds.generate(Mode.STORY_ORDINAL, 3, s).say.rsplit("What happened ", 1)[1] for s in range(60)}
    assert asked <= {"second?", "third?"}
    clue = rounds.generate(Mode.STORY_CLUE, 3, 2)
    assert next(o for o in clue.options if o.correct).word in clue.say


@pytest.mark.parametrize("mode", [*BUILT, *TEXT, *STORY6])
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
def test_a_kind_no_story_can_build_says_so(mode, monkeypatch):
    monkeypatch.setattr(story_structure, "pool", lambda kind: ())  # a pack with no story that can build it
    with pytest.raises(CannotBuild):
        rounds.generate(mode, 3, 1)


@pytest.mark.parametrize("mode", [*UNBUILT, Mode.STORY_SUM, Mode.STORY_DIFFERENCE])
def test_the_held_back_kinds_build_a_valid_round_from_every_seed_of_every_step(mode):
    """The pack can build them now (every story carries a reading): a story that words two cards, causes or places alike
    gives way to the next, so no seed makes a round with repeated options or two places that look the same."""
    for level in range(len(rounds.TEMPLATES[mode].levels)):
        for seed in range(300):
            check(rounds.at_level(mode, level, seed))


def test_a_kind_no_story_can_build_is_set_aside():
    """A kind in `rounds.DISABLED` may be one the pack could now build (held back for a policy version that opens it), but
    a kind no story can build is never open."""
    assert {Mode(f"story_{k}") for k in story_structure.DERIVE if not story_structure.pool(k)} <= rounds.DISABLED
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
    arr = packed[0].model_copy(update={"structure": "[1]"})
    assert any("JSON object" in m for m in stories.check_pack(stories.render_pack([arr, *packed[1:]], 1)))
    # a hook that names a skill the packs do not have would credit nothing: refused; one that does is fine
    for skill, ok in (("maths.calculation.add", True), ("science.no.such.skill", False)):
        reading = json.loads(packed[0].structure)
        reading["hooks"] = [{"id": "h1", "subject": "maths", "skills": [skill]}]
        hooked = packed[0].model_copy(update={"structure": json.dumps(reading)})
        problems = stories.check_pack(stories.render_pack([hooked, *packed[1:]], 1))
        assert (problems == []) is ok, problems
        assert ok or any("science.no.such.skill" in m for m in problems)
    plain = [s.model_copy(update={"structure": ""}) for s in packed]
    assert stories.check_pack(stories.render_pack(plain, 1)) == []  # a pack with no readings is still a pack


def _richer(story_id: str):
    """A pack story whose reading also names two positions and two causes: what Where things were and Cause and effect need
    (none of the 13 real stories has them yet, so these kinds are set aside; the builders are checked on this one)."""
    t = next(t for t in story_structure.told() if t.pack.id == story_id)
    reading = json.loads(t.pack.structure)
    reading["relations"] = [
        {"id": "r1", "kind": "position", "a": "napkin", "b": "leg", "detail": "under"},
        {"id": "r2", "kind": "position", "a": "spoon", "b": "table", "detail": "on"},
        {"id": "r3", "kind": "cause", "a": "e1", "b": "e2", "detail": None},
        {"id": "r4", "kind": "cause", "a": "e4", "b": "e6", "detail": None},
    ]
    return story_structure.Told(
        t.pack, structure_story({"title": t.pack.title, "paragraphs": list(t.pack.paragraphs)}, reading, id=story_id)
    )


@pytest.mark.parametrize("kind", ["cause", "scene"])
def test_the_matching_kinds_build_once_a_story_has_the_relations(kind, monkeypatch):
    rich = _richer("goldilocks")
    monkeypatch.setattr(story_structure, "pool", lambda k: (rich,))
    for seed in range(40):
        r = rounds.generate(Mode(f"story_{kind}"), 3, seed)
        assert r.mechanic is (Mechanic.MATCH_PAIRS if kind == "cause" else Mechanic.SORT)
        assert r.pieces
        assert r.places
        assert all(p.takes for p in r.places)
        assert r.say


def test_a_route_with_more_places_than_ordinals_cannot_be_built(monkeypatch):
    import random

    from strata_python.stories import rounds as library

    long = library.Item("route", "p", (), tuple(f"p{i}" for i in range(len(story_structure.ORDINALS) + 1)), (), ())
    monkeypatch.setattr(story_structure, "route_item", lambda story, seed: long)
    with pytest.raises(CannotBuild):
        story_structure._route(story_structure.told()[0].story, random.Random(1), len(story_structure.ORDINALS) + 1)


def test_a_route_gives_the_places_of_its_level_not_every_place_the_story_visits():
    import random

    for t in story_structure.pool("route"):
        for n in (3, 4, 5):
            item = story_structure._route(t.story, random.Random(n), n)
            assert 3 <= len(item.key) <= n
            assert {c.id for c in item.cards} == set(item.key)
    for seed in range(60):
        body = rounds.generate(Mode.STORY_ROUTE, 3, seed)
        assert len(body.options) == 3  # the first step holds three places


def test_every_policy_version_has_bands_and_only_the_newest_hold_the_story_kinds():
    for version in range(1, 56):
        modes = {m for _, ms in pathway.bands_for(version) for m in ms}
        assert (modes >= pathway.STORY6_MODES) == (version >= 55)
        assert (modes >= pathway.STORY_MORE_MODES) == (version >= 45)
        assert (modes >= pathway.STORY3_MODES) == (version >= 46)
        assert (modes >= pathway.STORY4_MODES) == (version >= 47)
        assert (modes >= pathway.STORY5_MODES) == (version >= 48)
        assert (modes >= pathway.MAP_MODES) == (version >= 49)
        assert (modes >= pathway.STORY_MODES) == (version >= 44)


def test_a_file_that_is_not_a_pack_is_refused_with_the_reason():
    [message] = stories.check_pack("this is = not [toml")
    assert message.startswith("the pack cannot be read back")


def test_a_true_or_false_statement_is_a_fact_or_one_wrong_answer_never_both_spliced_together():
    for t in story_structure.told():
        facts = {f.text for f in t.story.facts}
        for kind_seed in range(60):
            try:
                item = story_structure._truefalse(t.story, __import__("random").Random(kind_seed), 4)
            except CannotBuild:
                break
            if item.key:
                assert item.prompt in facts
            else:
                assert item.prompt not in facts
                assert not any(f in item.prompt and f != item.prompt for f in facts)  # no fact inside another statement


def _who_or_none(t, seed=1):
    import random

    try:
        return story_structure._who(t.story, random.Random(seed), 4)
    except CannotBuild:
        return None


def test_who_asks_for_the_actor_of_an_event_in_its_own_words():
    asked = [(t, i) for t in story_structure.told() if (i := _who_or_none(t))]
    assert asked  # a story with two who could have done it
    for _, item in asked:
        assert item.prompt.startswith("Who ")
        assert item.prompt.endswith("?")
        assert len({c.text for c in item.cards}) == len(item.cards) >= 2
        assert item.key[0] in {c.id for c in item.cards}
    assert any(_who_or_none(t) is None for t in story_structure.told())  # a story with one actor cannot ask it


def test_a_tap_round_needs_a_wrong_card_and_a_cause_pair_set_needs_two_different_pairs(monkeypatch):
    import random

    from strata_python.stories.rounds import Card, Item

    t = story_structure.told()[0]
    lone = Item("first", "p", (Card("a", "a"),), ("a",), ())
    monkeypatch.setattr(story_structure, "_pick", lambda kind, rng, n: (t, lone))
    with pytest.raises(CannotBuild):
        story_structure.first(random.Random(1), 2)
    shared = Item("cause", "p", (Card("c1", "x"), Card("c2", "y")), (("c1", "e"), ("c2", "e")), (), (Card("e", "z"),))
    monkeypatch.setattr(story_structure, "_pick", lambda kind, rng, n: (t, shared))
    with pytest.raises(CannotBuild):
        story_structure.cause(random.Random(1), 2)  # two causes of one effect are one place, not two pairs


def test_who_and_true_or_false_say_so_when_the_story_gives_them_nothing(monkeypatch):
    import dataclasses
    import random

    t = next(t for t in story_structure.told() if _who_or_none(t))
    blind = dataclasses.replace(
        t.story, events=tuple(dataclasses.replace(e, caption="Someone does it") for e in t.story.events)
    )
    with pytest.raises(CannotBuild):
        story_structure._who(blind, random.Random(1), 4)
    bare = dataclasses.replace(t.story, facts=())
    with pytest.raises(CannotBuild):
        story_structure._truefalse(bare, random.Random(1), 4)


def test_a_story_that_fails_every_probe_says_so(monkeypatch):
    import random

    t = story_structure.told()[0]
    monkeypatch.setattr(story_structure, "pool", lambda k: (t,))

    def refuse(story: object, rng: object, n: int) -> object:
        raise CannotBuild("no")

    monkeypatch.setitem(story_structure.DERIVE, "first", refuse)
    with pytest.raises(CannotBuild):
        story_structure._pick("first", random.Random(1), 2)


def test_scene_leaves_out_a_thing_the_story_placed_twice(monkeypatch):
    import dataclasses

    t = _richer("goldilocks")
    positions = [r for r in t.story.relations if r.kind in ("position", "contains")]
    base = [r for r in t.story.relations if r.kind not in ("position", "contains")]
    napkin, spoon = positions
    third = dataclasses.replace(spoon, id="r5", a="baby_bear", b="table")  # a third thing, placed once
    moved = dataclasses.replace(napkin, id="r6", b="table")  # the napkin goes under the leg, then on the table

    def told(*relations):
        return story_structure.Told(t.pack, dataclasses.replace(t.story, relations=(*base, *relations)))

    monkeypatch.setattr(story_structure, "pool", lambda k: (told(napkin, spoon, third, moved),))
    r = rounds.generate(Mode.STORY_SCENE, 3, 1)
    assert {p.id for p in r.pieces} == {"spoon", "baby_bear"}  # the napkin moved, so it is not asked about
    assert sorted(pl.id for pl in r.places) == ["table"]
    assert sorted(r.places[0].takes) == ["baby_bear", "spoon"]
    monkeypatch.setattr(story_structure, "pool", lambda k: (told(napkin, spoon, moved),))
    with pytest.raises(CannotBuild):
        rounds.generate(Mode.STORY_SCENE, 3, 1)  # one thing left is not a board


def test_scene_counts_a_contains_link_by_the_thing_it_places(monkeypatch):
    """`contains` is read as the library reads it (thing first, container second): a container holding two things keeps
    both, and a thing in two containers is left out."""
    import dataclasses

    t = _richer("goldilocks")
    base = [r for r in t.story.relations if r.kind not in ("position", "contains")]
    napkin = next(r for r in t.story.relations if r.kind == "position")
    held_a = dataclasses.replace(napkin, id="c1", kind="contains", a="napkin", b="table", detail=None)
    held_b = dataclasses.replace(napkin, id="c2", kind="contains", a="spoon", b="table", detail=None)
    again = dataclasses.replace(napkin, id="c3", kind="contains", a="spoon", b="leg", detail=None)

    def told(*relations):
        return story_structure.Told(t.pack, dataclasses.replace(t.story, relations=(*base, *relations)))

    monkeypatch.setattr(story_structure, "pool", lambda k: (told(held_a, held_b),))
    r = rounds.generate(Mode.STORY_SCENE, 3, 1)
    assert {p.id for p in r.pieces} == {"napkin", "spoon"}  # one table holding two things keeps both
    assert sorted(r.places[0].takes) == ["napkin", "spoon"]
    held_c = dataclasses.replace(held_a, id="c4", a="baby_bear", b="table")  # a third thing, held once
    monkeypatch.setattr(story_structure, "pool", lambda k: (told(held_a, held_b, held_c, again),))
    r = rounds.generate(Mode.STORY_SCENE, 3, 1)
    assert {p.id for p in r.pieces} == {"napkin", "baby_bear"}  # the spoon is in two containers, so it is left out
    monkeypatch.setattr(story_structure, "pool", lambda k: (told(held_a, held_b, again),))
    with pytest.raises(CannotBuild):
        rounds.generate(Mode.STORY_SCENE, 3, 1)  # without the spoon only the napkin is left, which is not a board


def test_the_sum_opens_with_utility_47_waits_on_adding_and_is_set_aside_until_a_story_counts_twice():
    assert Mode.STORY_SUM in policy.STORY4_KINDS
    assert Mode.STORY_SUM in pathway.STORY4_MODES
    # adding is what it practises (its band, so it never waits on a later one) and the story is what it waits on
    assert rounds.TEMPLATES[Mode.STORY_SUM].skills == (
        ("maths.calculation.add", "primary"),
        ("language.listening.story", "secondary"),
    )
    assert not policy.STORY4_KINDS & policy.OFFERS["utility@46"]
    assert policy.OFFERS["utility@47"] >= policy.STORY4_KINDS
    assert not pathway.STORY4_MODES & {m for _, ms in pathway.bands_for(46) for m in ms}
    assert Mode.STORY_SUM in policy.STORY_HELD_KINDS  # held back through utility@55, open from utility@56


def test_the_sum_builds_once_a_story_counts_one_thing_twice(monkeypatch):
    t = story_structure.told()[0]
    reading = json.loads(t.pack.structure)
    entity = reading["entities"][-1]["id"]
    reading["quantities"] = [
        {"id": "q1", "kind": "count", "entity": entity, "value": 2, "sentence": "s1"},
        {"id": "q2", "kind": "count", "entity": entity, "value": 3, "sentence": "s2"},
    ]
    counted = story_structure.Told(
        t.pack, structure_story({"title": t.pack.title, "paragraphs": list(t.pack.paragraphs)}, reading, id=t.pack.id)
    )
    monkeypatch.setattr(story_structure, "pool", lambda k: (counted,))
    for seed in range(30):
        r = rounds.generate(Mode.STORY_SUM, 3, seed)
        assert r.say.endswith("altogether?")
        assert [o.word for o in r.options if o.correct] == ["5"]
        assert len(r.options) >= 2


def test_the_difference_opens_with_utility_48_waits_on_subtracting_and_is_set_aside_until_a_story_counts_two_things():
    assert Mode.STORY_DIFFERENCE in policy.STORY5_KINDS
    assert Mode.STORY_DIFFERENCE in pathway.STORY5_MODES
    assert rounds.TEMPLATES[Mode.STORY_DIFFERENCE].skills == (
        ("maths.calculation.subtract", "primary"),
        ("language.listening.story", "secondary"),
    )
    assert not policy.STORY5_KINDS & policy.OFFERS["utility@47"]
    assert policy.OFFERS["utility@48"] >= policy.STORY5_KINDS
    assert not pathway.STORY5_MODES & {m for _, ms in pathway.bands_for(47) for m in ms}
    assert Mode.STORY_DIFFERENCE in policy.STORY_HELD_KINDS


def test_the_difference_builds_once_a_story_counts_two_different_things(monkeypatch):
    t = story_structure.told()[0]
    reading = json.loads(t.pack.structure)
    a, b = reading["entities"][-2]["id"], reading["entities"][-1]["id"]
    reading["quantities"] = [
        {"id": "q1", "kind": "count", "entity": a, "value": 2, "sentence": "s1"},
        {"id": "q2", "kind": "count", "entity": b, "value": 5, "sentence": "s2"},
    ]
    counted = story_structure.Told(
        t.pack, structure_story({"title": t.pack.title, "paragraphs": list(t.pack.paragraphs)}, reading, id=t.pack.id)
    )
    monkeypatch.setattr(story_structure, "pool", lambda k: (counted,))
    for seed in range(30):
        r = rounds.generate(Mode.STORY_DIFFERENCE, 3, seed)
        assert "how many more" in r.say.lower()
        assert [o.word for o in r.options if o.correct] == ["3"]
        assert len(r.options) >= 2


def test_how_they_feel_asks_for_the_one_feeling_a_character_has_and_offers_other_families():
    import random

    built = 0
    for t in story_structure.pool("feelings"):
        item = story_structure._feelings(t.story, random.Random(1), 4)
        right = next(c.text for c in item.cards if c.id == "right")
        family = next((f for f in story_structure.FEELING_FAMILIES if right in f), {right})
        assert item.prompt.startswith("How does ")
        assert item.prompt.endswith(" feel?")
        assert len(item.cards) >= 2
        assert not {c.text for c in item.cards if c.id != "right"} & family
        assert item.evidence
        built += 1
    assert built >= 3  # the pack's stories that tie a feeling to one character


def test_not_in_the_story_puts_one_thing_the_story_never_names_among_ones_it_does():
    import random

    for t in story_structure.pool("notin")[:12]:
        item = story_structure._notin(t.story, random.Random(2), 4)
        said = story_structure._words(" ".join(s.text for s in t.story.sentences))
        odd = next(c.text for c in item.cards if c.id == "right")
        assert not story_structure._words(odd) & said
        text = " ".join(s.text for s in t.story.sentences).lower()
        assert all(c.text.lower() in text for c in item.cards if c.id != "right")
        assert len(item.cards) >= 3


def test_what_happens_next_names_the_event_that_followed_the_one_asked_about():
    import random

    for t in story_structure.pool("next")[:12]:
        for seed in range(6):
            item = story_structure._next(t.story, random.Random(seed), 4)
            events = [e for e in t.story.events if e.caption]
            asked = next(e for e in events if item.prompt.endswith(f"this: {e.caption}?"))
            after = events[events.index(asked) + 1]
            assert next(c.text for c in item.cards if c.id == "right") == after.caption
            assert all(c.text != asked.caption for c in item.cards)


def test_the_three_kinds_open_with_utility_55_and_credit_the_story_skill():
    for mode in STORY6:
        assert rounds.TEMPLATES[mode].skills == (("language.listening.story", rounds.P),)
        assert mode in policy.STORY6_KINDS
        assert mode in pathway.STORY6_MODES
        assert mode not in rounds.DISABLED
    assert not policy.STORY6_KINDS & policy.OFFERS["utility@54"]
    assert policy.OFFERS["utility@55"] >= policy.STORY6_KINDS
    assert not pathway.STORY6_MODES & {m for _, ms in pathway.bands_for(54) for m in ms}


def test_what_they_did_about_it_says_a_problem_and_offers_the_event_that_mended_it():
    import random

    pool = story_structure.pool("problem_fix")
    assert len(pool) >= 3  # the pack's stories whose reading carries a fix link
    for t in pool:
        item = story_structure._problem_fix(t.story, random.Random(1), 4)
        assert item.prompt.endswith("What did they do about it?")
        assert len(item.cards) >= 2
        assert len({c.text for c in item.cards}) == len(item.cards)  # no two cards read alike
        fixed = {r.b for r in t.story.relations if r.kind == "fix"}
        assert {c.id for c in item.cards} & fixed == set(item.key)  # the one remedy, never a second
        assert item.evidence


def test_then_and_now_gives_how_a_thing_was_and_asks_how_it_came_to_be():
    import random

    pool = story_structure.pool("change")
    assert len(pool) >= 3  # the pack's stories whose reading carries a change link
    for t in pool:
        item = story_structure._change(t.story, random.Random(1), 4)
        text = " ".join(s.text for s in t.story.sentences).lower()
        assert item.prompt.startswith("Then ")
        assert len(item.cards) >= 2
        assert item.key[0] in {c.id for c in item.cards}
        assert len({c.id for c in item.cards}) == len(
            item.cards
        )  # no card twice, so the right one is the only right one
        assert len({c.text for c in item.cards}) == len(item.cards)
        assert item.evidence
        assert all(c.text.lower() in text for c in item.cards)  # words the story itself uses


def test_the_two_kinds_credit_the_story_skill_and_open_with_utility_57():
    for mode in STORY7:
        assert rounds.TEMPLATES[mode].skills == (("language.listening.story", rounds.P),)
        assert mode in policy.STORY7_KINDS
        assert mode in pathway.STORY7_MODES
        assert mode not in rounds.DISABLED
    assert not policy.STORY7_KINDS & policy.OFFERS["utility@56"]
    assert policy.OFFERS["utility@57"] >= policy.STORY7_KINDS
    assert not pathway.STORY7_MODES & {m for _, ms in pathway.bands_for(56) for m in ms}


def test_a_false_statement_holding_a_fact_whole_is_left_out_of_true_or_false():
    import dataclasses

    t = _richer("goldilocks")
    f1, f2 = t.story.facts[0], t.story.facts[1]
    seeds = (
        dataclasses.replace(
            t.story.seeds[0], fact=f1.id, wrong=(f"Only {f1.text}", f2.text, "A bear sat on the moon.")
        ),
    )
    story = dataclasses.replace(t.story, seeds=seeds)
    falses = [s[1] for s in story_structure._statements(story)]
    assert falses == ["A bear sat on the moon."]  # one holds the fact whole, one is another fact word for word


def test_what_happens_next_needs_two_events_besides_the_two_it_asks_about():
    import dataclasses
    import random

    t = story_structure.pool("next")[0]
    events = [e for e in t.story.events if e.caption][:3]
    three = dataclasses.replace(t.story, events=tuple(events))
    with pytest.raises(CannotBuild):
        story_structure._next(three, random.Random(1), 4)  # asked, answer and one other make only three cards


def test_the_cloth_is_a_remedy_for_the_spill_and_the_snowman_change_is_not_asked():
    told = {t.pack.id: t.story for t in story_structure.told()}
    milk = told["fix-milk-R"]
    events = {e.id: e for e in milk.events}
    remedies = {r.b for r in milk.relations if r.kind == "fix"}
    assert any(events[b].caption == "Nan gets a cloth" for b in remedies)
    snow = told["change-snowman-2"]
    assert not [r for r in snow.relations if r.kind == "change" and r.detail == "tall>short"]

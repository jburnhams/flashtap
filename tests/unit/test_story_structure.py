"""Rounds built from a story's structured reading (`flashtap.templates.families.overlays`): each type has one right answer,
and a type no story in the pack can build yet is set aside instead of failing."""

import dataclasses
import json
import random

import pytest
from strata_python.stories import rounds as library
from strata_python.stories.rounds import CannotBuild, Card, Item
from strata_python.templates.overlay import overlay_from_story

from flashtap import rounds, stories
from flashtap.engine import pathway, policy
from flashtap.mechanics import Mechanic, Mode, check
from flashtap.templates import native_body
from flashtap.templates.families import overlays as story_overlays
from flashtap.templates.overlays import overlay_to_story, pack_id_of
from tests import _synthetic as syn

STORIES = syn.synthetic_story_overlays()


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    with (
        native_body.use_template_specs(syn.synthetic_story_templates_all_kinds()),
        story_overlays.use_overlay_pool(stories=STORIES),
    ):
        yield


BUILT = [Mode(f"story_{k}") for k in ("first", "who", "truefalse", "count", "order", "route")]
TEXT = [Mode(f"story_{k}") for k in ("gap", "fix", "clue", "ordinal")]  # the four text kinds (0.95.0)
STORY6 = [
    Mode(f"story_{k}") for k in ("feelings", "notin", "next")
]  # how they feel, not in the story, what happens next (0.103.0)
STORY7 = [Mode(f"story_{k}") for k in ("problem_fix", "change")]  # what they did about it, then and now (0.105.0)
UNBUILT = [Mode(f"story_{k}") for k in ("scene", "compare", "cause")]


def _told():
    return [(ov, overlay_to_story(ov)) for ov in STORIES]


def _overlay_with_story(ov, story):
    return overlay_from_story(story, status="draft", extensions=dict(ov.extensions))


def _patch_pool(monkeypatch, pairs):
    class _FakeCache:
        def __init__(self):
            self.overlays = tuple(ov for ov, _ in pairs)
            self.all_stories = tuple(st for _, st in pairs)

        def pool(self, kind, *, overlay_id=None):
            del kind, overlay_id
            return tuple(pairs)

    monkeypatch.setattr(story_overlays, "_active_story_cache", lambda override=None: _FakeCache())


def test_every_synthetic_story_carries_a_reading_that_loads_over_its_text():
    assert len(_told()) == len(STORIES)
    assert all(st.sentences and st.entities for _, st in _told())


def test_the_text_kinds_have_stories_and_open_with_utility_46():
    for mode in TEXT:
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
    assert fix.say.count("Now listen again.") == 1
    assert fix.say.index("Now listen again.") > 0
    assert all(not o.feedback.endswith("..") for o in fix.options)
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
        assert not r.read_aloud
        if r.mechanic is Mechanic.SEQUENCE:
            assert len(r.pieces) == len(r.places) >= 3
        else:
            assert sum(o.correct for o in r.options) == 1
            assert r.answer == next(o.id for o in r.options if o.correct)
        assert rounds.generate(mode, 3, seed) == r


@pytest.mark.parametrize("mode", UNBUILT)
def test_a_kind_no_story_can_build_says_so(mode, monkeypatch):
    _patch_pool(monkeypatch, ())
    with pytest.raises(CannotBuild):
        rounds.generate(mode, 3, 1)


@pytest.mark.parametrize("mode", [*UNBUILT, Mode.STORY_SUM, Mode.STORY_DIFFERENCE])
def test_the_held_back_kinds_build_a_valid_round_from_every_seed_of_every_step(mode):
    for level in range(len(rounds.TEMPLATES[mode].levels)):
        for seed in range(300):
            check(rounds.at_level(mode, level, seed))


def test_a_kind_no_story_can_build_is_set_aside():
    assert {Mode(f"story_{k}") for k in story_overlays.DERIVE if not story_overlays.story_pool(k)} <= rounds.DISABLED
    assert not set(BUILT) & rounds.DISABLED


def test_the_kinds_open_with_utility_45_and_credit_listening_to_a_story():
    for mode in [*BUILT, *UNBUILT]:
        assert ("language.listening.story", "primary") in rounds.TEMPLATES[mode].skills
        assert mode in policy.STORY_MORE_KINDS
        assert mode in pathway.STORY_MORE_MODES
    assert not policy.STORY_MORE_KINDS & policy.OFFERS["utility@44"]
    assert policy.OFFERS["utility@45"] >= policy.STORY_MORE_KINDS
    assert not pathway.STORY_MORE_MODES & {m for _, ms in pathway.bands_for(44) for m in ms}


def _pack_stories_from_synth():
    from flashtap.content.model import PackStory, StoryQuestion

    out = []
    for ov in STORIES:
        st = overlay_to_story(ov)
        reading = {
            "entities": [dataclasses.asdict(e) for e in st.entities],
            "events": [dataclasses.asdict(ev) for ev in st.events],
            "quantities": [dataclasses.asdict(q) for q in st.quantities],
            "relations": [dataclasses.asdict(r) for r in st.relations],
            "facts": [dataclasses.asdict(f) for f in st.facts],
            "seeds": [dataclasses.asdict(sd) for sd in st.seeds],
        }
        qs = tuple(
            StoryQuestion(
                id=q.id,
                kind=q.kind,
                skill=q.skill,
                prompt=q.prompt,
                choices=tuple(c.text for c in q.choices),
                key=next(c.text for c in q.choices if c.id == q.key[0]),
                evidence=(1,),
            )
            for q in st.questions
        )
        out.append(
            PackStory(
                id=ov.id,
                title=ov.title,
                band="first-words",
                paragraphs=tuple(s.text for s in st.sentences),
                questions=qs,
                structure=json.dumps(reading),
            )
        )
    return out


def test_a_stories_reading_that_does_not_fit_its_text_is_refused_by_the_content_checks():
    packed = _pack_stories_from_synth()
    text = stories.render_pack(packed, 1)
    assert stories.check_pack(text) == []
    broken = packed[0].model_copy(update={"structure": "not json"})
    assert any("not JSON" in m for m in stories.check_pack(stories.render_pack([broken, *packed[1:]], 1)))
    reading = json.loads(packed[0].structure)
    reading["events"][0]["actor"] = "nobody"
    wrong = packed[0].model_copy(update={"structure": json.dumps(reading)})
    assert any("structure" in m for m in stories.check_pack(stories.render_pack([wrong, *packed[1:]], 1)))
    arr = packed[0].model_copy(update={"structure": "[1]"})
    assert any("JSON object" in m for m in stories.check_pack(stories.render_pack([arr, *packed[1:]], 1)))
    for skill, ok in (("maths.calculation.add", True), ("science.no.such.skill", False)):
        reading = json.loads(packed[0].structure)
        reading["hooks"] = [{"id": "h1", "subject": "maths", "skills": [skill]}]
        hooked = packed[0].model_copy(update={"structure": json.dumps(reading)})
        problems = stories.check_pack(stories.render_pack([hooked, *packed[1:]], 1))
        assert (problems == []) is ok, problems
        assert ok or any("science.no.such.skill" in m for m in problems)
    plain = [s.model_copy(update={"structure": ""}) for s in packed]
    assert stories.check_pack(stories.render_pack(plain, 1)) == []


def _richer():
    ov, st = _told()[0]
    return ov, st


@pytest.mark.parametrize("kind", ["cause", "scene"])
def test_the_matching_kinds_build_once_a_story_has_the_relations(kind, monkeypatch):
    rich = _richer()
    _patch_pool(monkeypatch, (rich,))
    for seed in range(40):
        r = rounds.generate(Mode(f"story_{kind}"), 3, seed)
        assert r.mechanic is (Mechanic.MATCH_PAIRS if kind == "cause" else Mechanic.SORT)
        assert r.pieces
        assert r.places
        assert all(p.takes for p in r.places)
        assert r.say


def test_a_route_with_more_places_than_ordinals_cannot_be_built(monkeypatch):
    long = library.Item("route", "p", (), tuple(f"p{i}" for i in range(len(story_overlays.ORDINALS) + 1)), (), ())
    monkeypatch.setattr(story_overlays, "route_item", lambda story, seed: long)
    with pytest.raises(CannotBuild):
        story_overlays._route(_told()[0][1], random.Random(1), 4)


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
    for _, st in _told():
        facts = {f.text for f in st.facts}
        for kind_seed in range(60):
            try:
                item = story_overlays._truefalse(st, random.Random(kind_seed), 4)
            except CannotBuild:
                break
            if item.key:
                assert item.prompt in facts
            else:
                assert item.prompt not in facts
                assert not any(f in item.prompt and f != item.prompt for f in facts)


def _who_or_none(st, seed=1):
    try:
        return story_overlays._who(st, random.Random(seed), 4)
    except CannotBuild:
        return None


def test_who_asks_for_the_actor_of_an_event_in_its_own_words():
    asked = [(ov, i) for ov, st in _told() if (i := _who_or_none(st))]
    assert asked
    for _, item in asked:
        assert item.prompt.startswith("Who ")
        assert item.prompt.endswith("?")
        assert len({c.text for c in item.cards}) == len(item.cards) >= 2
        assert item.key[0] in {c.id for c in item.cards}


def test_a_tap_round_needs_a_wrong_card_and_a_cause_pair_set_needs_two_different_pairs(monkeypatch):
    ov, _ = _told()[0]
    lone = Item("first", "p", (Card("a", "a"),), ("a",), ())
    monkeypatch.setattr(story_overlays, "_pick_structure", lambda kind, cache_obj, rng, n, overlay_id=None: (ov, lone))
    with pytest.raises(CannotBuild):
        story_overlays.build_story_body("first", random.Random(1), 2)
    shared = Item("cause", "p", (Card("c1", "x"), Card("c2", "y")), (("c1", "e"), ("c2", "e")), (), (Card("e", "z"),))
    monkeypatch.setattr(
        story_overlays, "_pick_structure", lambda kind, cache_obj, rng, n, overlay_id=None: (ov, shared)
    )
    with pytest.raises(CannotBuild):
        story_overlays.build_story_body("cause", random.Random(1), 2)


def test_who_and_true_or_false_say_so_when_the_story_gives_them_nothing():
    _, st = next((ov, st) for ov, st in _told() if _who_or_none(st))
    blind = dataclasses.replace(st, events=tuple(dataclasses.replace(e, caption="Someone does it") for e in st.events))
    with pytest.raises(CannotBuild):
        story_overlays._who(blind, random.Random(1), 4)
    bare = dataclasses.replace(st, facts=())
    with pytest.raises(CannotBuild):
        story_overlays._truefalse(bare, random.Random(1), 4)


def test_a_story_that_fails_every_probe_says_so(monkeypatch):
    pair = _told()[0]
    _patch_pool(monkeypatch, (pair,))

    def refuse(story: object, rng: object, n: int) -> object:
        raise CannotBuild("no")

    monkeypatch.setitem(story_overlays.DERIVE, "first", refuse)
    with pytest.raises(CannotBuild):
        story_overlays._pick_structure("first", story_overlays._active_story_cache(), random.Random(1), 2)


def test_scene_leaves_out_a_thing_the_story_placed_twice(monkeypatch):
    ov, st = _richer()
    positions = [r for r in st.relations if r.kind in ("position", "contains")]
    base = [r for r in st.relations if r.kind not in ("position", "contains")]
    r_a, r_b = positions[0], positions[1]
    third = dataclasses.replace(r_b, id="r5", a="pip", b="pond")
    moved = dataclasses.replace(r_a, id="r6", b="bridge")

    def pair_with(*relations):
        updated = dataclasses.replace(st, relations=(*base, *relations))
        return (_overlay_with_story(ov, updated), updated)

    _patch_pool(monkeypatch, (pair_with(r_a, r_b, third, moved),))
    r = rounds.generate(Mode.STORY_SCENE, 3, 1)
    assert {p.id for p in r.pieces} == {r_b.a, "pip"}
    _patch_pool(monkeypatch, (pair_with(r_a, r_b, moved),))
    with pytest.raises(CannotBuild):
        rounds.generate(Mode.STORY_SCENE, 3, 1)


def test_scene_counts_a_contains_link_by_the_thing_it_places(monkeypatch):
    ov, st = _richer()
    base = [r for r in st.relations if r.kind not in ("position", "contains")]
    r_a = next(r for r in st.relations if r.kind == "position")
    held_a = dataclasses.replace(r_a, id="c1", kind="contains", a="boat", b="pond", detail=None)
    held_b = dataclasses.replace(r_a, id="c2", kind="contains", a="oar", b="pond", detail=None)
    again = dataclasses.replace(r_a, id="c3", kind="contains", a="oar", b="bridge", detail=None)

    def pair_with(*relations):
        updated = dataclasses.replace(st, relations=(*base, *relations))
        return (_overlay_with_story(ov, updated), updated)

    _patch_pool(monkeypatch, (pair_with(held_a, held_b),))
    r = rounds.generate(Mode.STORY_SCENE, 3, 1)
    assert {p.id for p in r.pieces} == {"boat", "oar"}
    held_c = dataclasses.replace(held_a, id="c4", a="pip", b="pond")
    _patch_pool(monkeypatch, (pair_with(held_a, held_b, held_c, again),))
    r = rounds.generate(Mode.STORY_SCENE, 3, 1)
    assert {p.id for p in r.pieces} == {"boat", "pip"}
    _patch_pool(monkeypatch, (pair_with(held_a, held_b, again),))
    with pytest.raises(CannotBuild):
        rounds.generate(Mode.STORY_SCENE, 3, 1)


def test_the_sum_opens_with_utility_47_waits_on_adding_and_is_set_aside_until_a_story_counts_twice():
    assert Mode.STORY_SUM in policy.STORY4_KINDS
    assert Mode.STORY_SUM in pathway.STORY4_MODES
    assert rounds.TEMPLATES[Mode.STORY_SUM].skills == (
        ("maths.calculation.add", "primary"),
        ("language.listening.story", "secondary"),
        ("maths.number.add_sub.one_step_problems", "secondary"),
    )
    assert not policy.STORY4_KINDS & policy.OFFERS["utility@46"]
    assert policy.OFFERS["utility@47"] >= policy.STORY4_KINDS
    assert not pathway.STORY4_MODES & {m for _, ms in pathway.bands_for(46) for m in ms}
    assert Mode.STORY_SUM in policy.STORY_HELD_KINDS


def test_the_sum_builds_once_a_story_counts_one_thing_twice(monkeypatch):
    ov, st = _told()[0]
    ent = st.entities[-1].id
    qs = (
        dataclasses.replace(st.quantities[0], id="q1", entity=ent, value=2, of=None, sentence="s1"),
        dataclasses.replace(st.quantities[0], id="q2", entity=ent, value=3, of=None, sentence="s2"),
    )
    updated = dataclasses.replace(st, quantities=qs)
    _patch_pool(monkeypatch, ((_overlay_with_story(ov, updated), updated),))
    for seed in range(20):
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
        ("maths.number.add_sub.one_step_problems", "secondary"),
    )
    assert not policy.STORY5_KINDS & policy.OFFERS["utility@47"]
    assert policy.OFFERS["utility@48"] >= policy.STORY5_KINDS
    assert not pathway.STORY5_MODES & {m for _, ms in pathway.bands_for(47) for m in ms}
    assert Mode.STORY_DIFFERENCE in policy.STORY_HELD_KINDS


def test_the_difference_builds_once_a_story_counts_two_different_things(monkeypatch):
    ov, st = _told()[0]
    a, b = st.entities[-2].id, st.entities[-1].id
    qs = (
        dataclasses.replace(st.quantities[0], id="q1", entity=a, value=2, of=None, sentence="s1"),
        dataclasses.replace(st.quantities[0], id="q2", entity=b, value=5, of=None, sentence="s2"),
    )
    updated = dataclasses.replace(st, quantities=qs)
    _patch_pool(monkeypatch, ((_overlay_with_story(ov, updated), updated),))
    for seed in range(20):
        r = rounds.generate(Mode.STORY_DIFFERENCE, 3, seed)
        assert "how many more" in r.say.lower()
        assert [o.word for o in r.options if o.correct] == ["3"]
        assert len(r.options) >= 2


def test_how_they_feel_asks_for_the_one_feeling_a_character_has_and_offers_other_families():
    built = 0
    for _, st in story_overlays.story_pool("feelings"):
        item = story_overlays._feelings(st, random.Random(1), 4)
        right = next(c.text for c in item.cards if c.id == "right")
        family = next((f for f in story_overlays.FEELING_FAMILIES if right in f), {right})
        assert item.prompt.startswith("How does ")
        assert item.prompt.endswith(" feel?")
        assert len(item.cards) >= 2
        assert not {c.text for c in item.cards if c.id != "right"} & family
        assert item.evidence
        built += 1
    assert built >= 2


def test_not_in_the_story_puts_one_thing_the_story_never_names_among_ones_it_does():
    peers = [st for _, st in _told()]
    for _, st in story_overlays.story_pool("notin")[:12]:
        item = story_overlays._notin(st, random.Random(2), 4, peers=peers)
        said = story_overlays._words(" ".join(s.text for s in st.sentences))
        odd = next(c.text for c in item.cards if c.id == "right")
        assert not story_overlays._words(odd) & said
        text = " ".join(s.text for s in st.sentences).lower()
        assert all(c.text.lower() in text for c in item.cards if c.id != "right")
        assert len(item.cards) >= 3


def test_what_happens_next_names_the_event_that_followed_the_one_asked_about():
    for _, st in story_overlays.story_pool("next")[:12]:
        for seed in range(6):
            item = story_overlays._next(st, random.Random(seed), 4)
            events = [e for e in st.events if e.caption]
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
    pool = story_overlays.story_pool("problem_fix")
    assert len(pool) >= 2
    for _, st in pool:
        item = story_overlays._problem_fix(st, random.Random(1), 4)
        assert item.prompt.endswith("What did they do about it?")
        assert len(item.cards) >= 2
        assert len({c.text for c in item.cards}) == len(item.cards)
        fixed = {r.b for r in st.relations if r.kind == "fix"}
        assert {c.id for c in item.cards} & fixed == set(item.key)
        assert item.evidence


def test_then_and_now_gives_how_a_thing_was_and_asks_how_it_came_to_be():
    pool = story_overlays.story_pool("change")
    assert len(pool) >= 2
    for _, st in pool:
        item = story_overlays._change(st, random.Random(1), 4)
        text = " ".join(s.text for s in st.sentences).lower()
        assert item.prompt.startswith("Then ")
        assert len(item.cards) >= 2
        assert item.key[0] in {c.id for c in item.cards}
        assert len({c.id for c in item.cards}) == len(item.cards)
        assert len({c.text for c in item.cards}) == len(item.cards)
        assert item.evidence
        assert all(c.text.lower() in text for c in item.cards)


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
    _, st = _richer()
    f1, f2 = st.facts[0], st.facts[1]
    seeds = (
        dataclasses.replace(st.seeds[0], fact=f1.id, wrong=(f"Only {f1.text}", f2.text, "A bear sat on the moon.")),
    )
    story = dataclasses.replace(st, seeds=seeds)
    falses = [s[1] for s in story_overlays._statements(story)]
    assert falses == ["A bear sat on the moon."]


def test_what_happens_next_needs_two_events_besides_the_two_it_asks_about():
    _, st = story_overlays.story_pool("next")[0]
    events = [e for e in st.events if e.caption][:3]
    three = dataclasses.replace(st, events=tuple(events))
    with pytest.raises(CannotBuild):
        story_overlays._next(three, random.Random(1), 4)


def test_a_remedy_and_change_relation_in_the_synthetic_story_link_valid_events():
    told = {pack_id_of(ov): st for ov, st in _told()}
    pond = told[pack_id_of(STORIES[0])]
    events = {e.id: e for e in pond.events}
    remedies = {r.b for r in pond.relations if r.kind == "fix"}
    assert remedies
    assert remedies <= set(events)
    changes = [r for r in pond.relations if r.kind == "change"]
    assert changes
    assert all(">" in (r.detail or "") for r in changes)

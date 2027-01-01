"""The causes the round reviews of 24 December found in the story rounds, each fixed once in the generator
(`flashtap.templates.families.overlays`, docs/story-rounds.md): one test a cause."""

from __future__ import annotations

import dataclasses
import random
from types import SimpleNamespace

import pytest
from strata_python.stories import model as sm
from strata_python.stories.rounds import CannotBuild
from strata_python.templates import Step, VerificationContext, Wording
from strata_python.templates.overlay import overlay_from_story

from flashtap import storypictures
from flashtap.templates.families import overlays as story_overlays
from flashtap.templates.overlays import overlay_to_story
from tests import _synthetic as syn

POND_OV, PARK_OV = syn.synthetic_story_overlays()
POND = overlay_to_story(POND_OV)


def _only(story: sm.Story):
    """A pool of this one story (and the park, for the kinds that need another)."""
    ov = overlay_from_story(story, status="draft", extensions=dict(POND_OV.extensions))
    return story_overlays.use_overlay_pool(stories=(ov, PARK_OV))


def _told(n: int, id: str) -> tuple[SimpleNamespace, None]:
    return (SimpleNamespace(id=id, sentences=tuple(range(n))), None)


def test_the_first_step_tells_the_shortest_stories_and_the_last_any() -> None:
    pairs = [_told(n, f"s{n:02}") for n in range(30, 3, -1)]  # 27 stories of 4 to 30 sentences
    first, second, last = (story_overlays._shorter(pairs, rung) for rung in (0, 1, 2))
    assert [len(p[0].sentences) for p in first] == list(range(4, 13))  # the shortest third
    assert len(second) == 18
    assert max(len(p[0].sentences) for p in second) == 21
    assert list(last) == pairs


def test_a_small_pool_keeps_enough_stories_to_vary() -> None:
    few = [_told(n, f"s{n}") for n in range(4, 12)]
    assert len(story_overlays._shorter(few, 0)) == story_overlays.FEWEST_SHORT
    assert story_overlays._shorter(few[:5], 0) == few[:5]


def test_a_step_reads_its_place_from_its_tiles_unless_told() -> None:
    assert [story_overlays._rung("feelings", n) for n in (2, 3, 4)] == [0, 1, 2]
    assert [story_overlays._rung("order", n) for n in (3, 4, 5)] == [0, 1, 2]
    assert story_overlays.StoryOverlayParams(round_kind="who", top=2).top == 2


def test_more_of_is_not_asked_of_a_thing_counted_twice() -> None:
    assert story_overlays._compare(POND, random.Random(1), 2).round == "compare"
    again = sm.Quantity(id="q9", kind="count", entity="boat", value=5, of="pip", sentence="s4")
    changed = dataclasses.replace(POND, quantities=(*POND.quantities, again))
    with pytest.raises(CannotBuild, match="more than once"):
        story_overlays._compare(changed, random.Random(1), 2)


def test_second_or_third_counts_what_a_listener_hears() -> None:
    assert story_overlays._ordinal(POND, random.Random(1), 2).round == "ordinal"
    aside = sm.Sentence(id="s5", text="The sun was warm all day long.", paragraph="p1")
    late = tuple(dataclasses.replace(e, sentence="s5") if e.id == "e2" else e for e in POND.events)
    gapped = dataclasses.replace(POND, sentences=(*POND.sentences, aside), events=late)
    with pytest.raises(CannotBuild, match="no event"):
        story_overlays._ordinal(gapped, random.Random(1), 2)


def test_what_they_did_about_it_is_something_a_character_did() -> None:
    item = story_overlays._problem_fix(POND, random.Random(1), 2)
    doers = {e.id for e in POND.events if e.actor}
    assert {c.id for c in item.cards} <= doers
    outcome = tuple(dataclasses.replace(e, actor=None) if e.id == "e3" else e for e in POND.events)
    with pytest.raises(CannotBuild, match="character does"):
        story_overlays._problem_fix(dataclasses.replace(POND, events=outcome), random.Random(1), 2)
    states = tuple(dataclasses.replace(e, actor=None) if e.id != "e3" else e for e in POND.events)
    with pytest.raises(CannotBuild, match="another thing"):
        story_overlays._problem_fix(dataclasses.replace(POND, events=states), random.Random(1), 2)


def test_a_wrong_feeling_is_one_the_story_said_of_someone_else() -> None:
    other = sm.Relation(id="r9", kind="feeling", a="bram", b="e2", detail="sad")
    both = dataclasses.replace(POND, relations=(*POND.relations, other))
    for seed in range(20):
        item = story_overlays._feelings(both, random.Random(seed), 3)
        asked = "happy" if "Pip" in item.prompt else "sad"
        assert [c.text for c in item.cards][:2] == [asked, "sad" if asked == "happy" else "happy"]
    alone = story_overlays._feelings(POND, random.Random(1), 3)  # nothing else was said: the stock feelings stand in
    assert alone.cards[0].text == "happy"
    assert len(alone.cards) == 4


def test_put_in_order_lays_out_four_events_at_most_with_capitals() -> None:
    lower = tuple(dataclasses.replace(e, caption=(e.caption or "").lower()) for e in POND.events)
    with _only(dataclasses.replace(POND, events=lower)):
        for choices in (3, 4, 5):
            built = story_overlays._build_story_built("order", random.Random(choices), choices, overlay_id=POND_OV.id)
            assert len(built.places) == len(built.pieces) <= story_overlays.MOST_IN_ORDER
            assert all(p.label[:1].isupper() for p in built.pieces)
            assert [p.id for p in built.pieces] != [pl.takes[0] for pl in built.places]


def test_a_tile_that_tells_an_event_is_short_enough_to_read() -> None:
    wordy = tuple(
        dataclasses.replace(e, caption=f"{e.caption} slowly and very carefully in the rain") for e in POND.events
    )
    with _only(dataclasses.replace(POND, events=wordy)), pytest.raises(CannotBuild):
        story_overlays._build_story_built("first", random.Random(1), 2, overlay_id=POND_OV.id)
    with _only(POND):
        built = story_overlays._build_story_built("first", random.Random(1), 2, overlay_id=POND_OV.id)
        assert max(len(o.label.split()) for o in built.options) <= story_overlays.TILE_WORDS


def test_a_step_that_sets_top_changes_the_round_the_generator_builds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storypictures, "shown", lambda story: f"story:{story}")
    gen = story_overlays.StoryOverlayGenerator()
    step = Step(label="s", scaffolding="independent", choices=2)

    def show(top: int | None) -> str:
        params = story_overlays.StoryOverlayParams(round_kind="who", top=top)
        with story_overlays.use_overlay_pool(stories=(POND_OV, PARK_OV)):
            built = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(2))
        return str(built.stimulus["show"])

    assert show(0).startswith(storypictures.PREFIX)
    assert show(None) == show(0)  # two tiles and nothing said: the kind's first step
    assert show(2) == story_overlays.SPEAKER_ICON

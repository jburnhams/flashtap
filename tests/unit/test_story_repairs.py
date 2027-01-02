"""The causes the round reviews of 24 December found in the story rounds, each fixed once in the generator
(`flashtap.templates.families.overlays`, docs/story-rounds.md): one test a cause."""

from __future__ import annotations

import dataclasses
import random
from types import SimpleNamespace

import pytest
from strata_python.stories import model as sm
from strata_python.stories.rounds import CannotBuild, Item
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
    whole, last = story_overlays.WHOLE, story_overlays.LAST
    assert [story_overlays._place("count", n, None) for n in (2, 3, 4)] == [whole, whole + 1, last]
    assert [story_overlays._place("order", n, None) for n in (3, 4, 5)] == [whole, last, last]
    # A kind's last step draws from every story, whatever its number of tiles (three, for Heard in the story).
    assert [story_overlays._place("heard", n, None) for n in (2, 3)] == [whole, last]
    assert story_overlays._place("route", 3, None) == last
    assert story_overlays._place("who", 2, 0) == 0
    assert story_overlays._place("who", 2, 9) == last
    assert story_overlays._place("ordinal", 2, 0) == whole  # what happened third needs the whole story
    assert story_overlays.StoryOverlayParams(round_kind="who", top=2).top == 2


def test_the_first_places_tell_only_the_sentences_the_question_rests_on() -> None:
    """The rounds before a story round say a sentence or two, so a story kind starts there (the owner, 1 January)."""
    with story_overlays.use_overlay_pool(stories=(POND_OV, PARK_OV)):
        for seed in range(10):
            two, four, whole = (
                story_overlays._build_story_built("who", random.Random(seed), 2, top=top, overlay_id=POND_OV.id)
                for top in (0, 1, 2)
            )
            asked = two.say.rsplit(". ", 1)[-1]
            told = [s.text for s in POND_OV.sentences if s.text in two.say]
            assert 1 <= len(told) <= 2
            assert two.say == f"{' '.join(told)} {asked}"
            assert len(two.say) <= len(four.say) <= len(whole.say)
            assert all(s.text in whole.say for s in POND_OV.sentences)
            assert next(o.label for o in two.options if o.correct).split()[0] in " ".join(told)


def test_a_part_of_a_story_holds_its_evidence_and_never_opens_on_a_word_that_points_back() -> None:
    texts = ("Pip had a boat.", "She pushed it.", "It got wet.", "Bram laughed.", "Then they went home.")
    ov = SimpleNamespace(
        sentences=tuple(SimpleNamespace(id=f"s{i}", text=t) for i, t in enumerate(texts)), extensions={}
    )
    part = story_overlays._part
    assert part(ov, ("s3",), 2) == "Bram laughed."  # told as it is
    assert part(ov, ("s1",), 2) == "Pip had a boat. She pushed it."  # "She" needs the sentence before
    assert part(ov, ("s3",), 4) == "Pip had a boat. She pushed it. It got wet. Bram laughed."  # filled from before
    assert part(ov, ("s0", "s1"), 2) == "Pip had a boat. She pushed it."
    with pytest.raises(CannotBuild, match="more than 2"):
        part(ov, ("s0", "s3"), 2)
    with pytest.raises(CannotBuild, match="points back"):
        part(ov, ("s2", "s3"), 2)
    with pytest.raises(CannotBuild, match="names no sentence"):
        part(ov, (), 2)
    assert part(ov, (), None) == " ".join(texts)


def test_a_detail_question_is_told_with_its_own_sentences_and_heard_with_the_opening() -> None:
    with story_overlays.use_overlay_pool(stories=(POND_OV, PARK_OV)):
        answer = story_overlays._build_story_built("answer", random.Random(1), 2, top=0, overlay_id=POND_OV.id)
        assert answer.say == "Pip had 3 red boats by the pond. What was by the pond?"
        heard = story_overlays._build_story_built("heard", random.Random(1), 2, top=0, overlay_id=POND_OV.id)
        opening = " ".join(s.text for s in POND_OV.sentences[:2])
        assert heard.say == f"{opening} Which of these was in the story?"
        assert next(o.label for o in heard.options if o.correct) in opening


def test_the_shortest_stories_are_chosen_as_stories_not_as_questions() -> None:
    """Counted as questions, one short story with many would fill the first step by itself."""
    q = POND.questions[0]
    many = tuple(dataclasses.replace(q, id=f"q{i}") for i in range(30))
    short = overlay_from_story(dataclasses.replace(POND, id="a-short", questions=many), status="draft")
    longer = [
        overlay_from_story(
            dataclasses.replace(
                POND,
                id=f"long-{i}",
                sentences=(*POND.sentences, *(sm.Sentence(id=f"x{j}", text="The sun was warm.") for j in range(i + 1))),
            ),
            status="draft",
        )
        for i in range(12)
    ]
    with story_overlays.use_overlay_pool(stories=(short, *longer)):
        seen = {
            story_overlays._build_story_built("answer", random.Random(seed), 2, top=2).stimulus["overlay_id"]
            for seed in range(60)
        }
    assert len(seen) >= story_overlays.FEWEST_SHORT - 1


def test_a_step_takes_longer_stories_when_none_of_the_shortest_can_build_its_board() -> None:
    def wordy(story: sm.Story) -> sm.Story:
        return dataclasses.replace(
            story,
            events=tuple(
                dataclasses.replace(e, caption=f"{e.caption} slowly and very carefully") for e in story.events
            ),
        )

    short = [overlay_from_story(wordy(dataclasses.replace(POND, id=f"short-{i}")), status="draft") for i in range(6)]
    extra = tuple(sm.Sentence(id=f"x{j}", text="The sun was warm.") for j in range(3))
    long = overlay_from_story(dataclasses.replace(POND, id="long", sentences=(*POND.sentences, *extra)), status="draft")
    with story_overlays.use_overlay_pool(stories=(*short, long)):
        built = story_overlays._build_story_built("first", random.Random(1), 2, top=2)
    assert built.stimulus["overlay_id"] == "long"


def test_a_step_takes_the_next_place_up_when_no_story_can_be_told_at_its_own() -> None:
    """No part of one or two sentences holds two events of these stories, and a stored template whose first step
    found nothing could not be saved at all (the live library, 1 January)."""
    with story_overlays.use_overlay_pool(stories=(POND_OV, PARK_OV)):
        cache = story_overlays._active_story_cache(None)
        with pytest.raises(CannotBuild):
            story_overlays._build_at("first", cache, random.Random(0), 2, 0, None)
        built = story_overlays._build_story_built("first", random.Random(0), 2, top=0)
        told = [t for ov in (POND_OV, PARK_OV) for t in ov.sentences if t.text in built.say]
        assert 2 < len(told) <= 4
        assert built.say.endswith("Which happened first?")


def test_more_of_is_not_asked_of_a_thing_counted_twice() -> None:
    assert story_overlays._compare(POND, random.Random(1), 2).round == "compare"
    again = sm.Quantity(id="q9", kind="count", entity="boat", value=5, of="pip", sentence="s4")
    changed = dataclasses.replace(POND, quantities=(*POND.quantities, again))
    with pytest.raises(CannotBuild, match="more than once"):
        story_overlays._compare(changed, random.Random(1), 2)
    share = dataclasses.replace(again, kind="share")  # a share of them is not a second count
    shared = dataclasses.replace(POND, quantities=(*POND.quantities, share))
    assert story_overlays._compare(shared, random.Random(1), 2).round == "compare"


def test_more_of_is_not_asked_of_a_thing_the_story_goes_on_to_lose() -> None:
    """Three buns, then one fell and an ant ate it: the key still said buns (the round review, 1 January)."""
    story_overlays._compare(POND, random.Random(0), 4)
    lost = dataclasses.replace(POND, sentences=(*POND.sentences, sm.Sentence(id="s9", text="An oar fell in the pond.")))
    with pytest.raises(CannotBuild, match="goes on to change"):
        story_overlays._compare(lost, random.Random(0), 4)
    # No one rule takes a plural off, so a word is matched on every word it may be the plural of.
    for plural, single in (("shoes", "shoe"), ("houses", "house"), ("foxes", "fox"), ("berries", "berry")):
        assert story_overlays._stems(plural) & story_overlays._stems(single)
    assert not story_overlays._stems("buns") & story_overlays._stems("bus")


def test_right_after_is_asked_only_of_events_told_in_that_order() -> None:
    """In "Pip pushed a green boat because it was wet" the second event is the cause, not what came next."""
    told = [s.id for s in POND.sentences]
    for seed in range(20):
        item = story_overlays._next(POND, random.Random(seed), 4)
        now, after = item.evidence
        assert told.index(now) < told.index(after)
    turned = tuple(
        dataclasses.replace(s, text="Pip pushed a green boat because it was wet.") if s.id == "s3" else s
        for s in POND.sentences
    )
    for seed in range(20):
        item = story_overlays._next(dataclasses.replace(POND, sentences=turned), random.Random(seed), 4)
        assert "s3" not in item.evidence
    one = tuple(dataclasses.replace(e, sentence="s1") for e in POND.events)
    with pytest.raises(CannotBuild, match="one after the other"):
        story_overlays._next(dataclasses.replace(POND, events=one), random.Random(0), 4)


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
    with pytest.raises(CannotBuild):
        story_overlays._problem_fix(dataclasses.replace(POND, events=states), random.Random(1), 2)
    # Two outcomes told before a thing a character did do not push it off the board.
    outcomes = tuple(
        sm.Event(id=f"o{i}", action="was wet", sentence="s1", actor=None, caption=f"The grass was wet {i}")
        for i in range(2)
    )
    item = story_overlays._problem_fix(dataclasses.replace(POND, events=(*outcomes, *POND.events)), random.Random(1), 2)
    assert len(item.cards) >= 2
    assert {c.id for c in item.cards} <= doers


def test_a_wrong_feeling_is_one_the_story_said_of_someone_else() -> None:
    other = sm.Relation(id="r9", kind="feeling", a="bram", b="e2", detail="sad")
    both = dataclasses.replace(POND, relations=(*POND.relations, other))
    for seed in range(20):
        item = story_overlays._feelings(both, random.Random(seed), 3)
        asked = "happy" if "Pip" in item.prompt else "sad"
        assert [c.text for c in item.cards][:2] == [asked, "sad" if asked == "happy" else "happy"]
    with _only(both):  # and the board keeps it, however few tiles it lays out
        for seed in range(30):
            built = story_overlays._build_story_built("feelings", random.Random(seed), 2, overlay_id=POND_OV.id)
            assert {o.label for o in built.options} == {"happy", "sad"}
    # A feeling the story says and the reading gives to nobody may be this character's own: never a wrong tile.
    lonely = dataclasses.replace(POND.sentences[0], text="Pip felt lonely by the pond.")
    untold = dataclasses.replace(POND, sentences=(lonely, *POND.sentences[1:]))
    for seed in range(40):
        assert "lonely" not in {c.text for c in story_overlays._feelings(untold, random.Random(seed), 3).cards}
    alone = story_overlays._feelings(POND, random.Random(1), 3)  # nothing else was said: the stock feelings stand in
    assert alone.cards[0].text == "happy"
    assert len(alone.cards) == 4


def test_put_in_order_lays_out_four_events_at_most_with_capitals() -> None:
    lower = tuple(dataclasses.replace(e, caption=(e.caption or "").lower()) for e in POND.events)
    fifth = sm.Sentence(id="s5", text="Bram waved from the hill.", paragraph="p1")
    waved = sm.Event(id="e5", action="waved", sentence="s5", actor="bram", caption="bram waved from the hill")
    five = dataclasses.replace(POND, sentences=(*POND.sentences, fifth), events=(*lower, waved))
    with _only(five):
        for choices in (3, 4, 5):
            built = story_overlays._build_story_built("order", random.Random(choices), choices, overlay_id=POND_OV.id)
            assert len(built.places) == len(built.pieces) == min(choices, story_overlays.MOST_IN_ORDER)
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
    assert show(story_overlays.WHOLE).startswith(storypictures.PREFIX)
    assert show(story_overlays.LAST) == story_overlays.SPEAKER_ICON
    assert show(None) == show(story_overlays.LAST)  # two tiles are all the kind lays out: its last step


def test_a_route_still_lays_out_five_places() -> None:
    assert len(story_overlays.ORDINALS) == story_overlays.MOST_ON_ROUTE


def test_a_pictured_round_of_a_stored_template_is_credited_with_pictures_too() -> None:
    for skill in ("english.oral.listening_story", "english.comprehension.sequence", storypictures.PLAIN):
        assert storypictures.credited(skill, "story:bear-cave") == storypictures.PICTURED
        assert storypictures.credited(skill, story_overlays.SPEAKER_ICON) == skill
    assert storypictures.credited("maths.calculation.add", "story:bear-cave") == "maths.calculation.add"


def test_the_two_retired_kinds_are_never_offered() -> None:
    from flashtap import rounds
    from flashtap.engine import template_policy

    retired = {rounds.Mode.STORY_FIX, rounds.Mode.STORY_CLUE}
    assert retired <= rounds.DISABLED
    assert not retired & set(rounds.ENABLED_PRACTICE)
    # A live stored template of a retired kind is set aside too (tests/unit/test_engine.py plays that through).
    assert {m.value for m in rounds.DISABLED} == template_policy._RETIRED_KINDS


def test_an_event_that_mends_one_problem_and_is_the_next_keeps_both_askable() -> None:
    """A fix can itself go wrong and be mended. Leaving other problems' fixes out of the wrong tiles must not take away
    the problem being asked about, which is the first problem's fix."""
    mend = next(r for r in POND.relations if r.kind == "fix")
    chained = dataclasses.replace(POND, relations=(*POND.relations, dataclasses.replace(mend, a=mend.b, b="e4")))
    keys: set[str] = set()
    for seed in range(20):
        item = story_overlays._problem_fix(chained, random.Random(seed), 2)
        keys |= story_overlays._key_ids(item)
        assert not ({c.id for c in item.cards} - story_overlays._key_ids(item)) & {mend.b, "e4"}
    assert keys == {mend.b, "e4"}


def test_words_a_character_says_never_change_the_heading() -> None:
    """Only a gap round whose missing piece is two words is headed "tap the missing words"; an event that says "Which
    words were missing?" aloud keeps its own kind's heading."""
    item = story_overlays._next(POND, random.Random(1), 2)
    said = dataclasses.replace(item, prompt=f'Pip asked, "Which words were missing?" {item.prompt}')
    other = story_overlays._tap_built("next", POND_OV, said, random.Random(1), 2)
    assert "missing words" not in other.prompt


def _gap_item() -> Item:
    """A gap as the library words it; no fact of the synthetic stories has a wrong answer close enough to make one."""
    item = story_overlays._next(POND, random.Random(1), 2)
    return dataclasses.replace(item, prompt="Pip had a big ... . Which word was missing?")


def test_a_gap_is_headed_by_how_many_words_are_missing() -> None:
    made = _gap_item()
    key = story_overlays._key_ids(made)

    def missing(text: str, prompt: str) -> str:
        cards = tuple(dataclasses.replace(c, text=text) if c.id in key else c for c in made.cards)
        item = dataclasses.replace(made, cards=cards, prompt=prompt)
        return story_overlays._tap_built("gap", POND_OV, item, random.Random(1), 2).prompt

    assert missing("her room", made.prompt) == "Listen to the story, then tap the missing words."
    # The story's own sentence may say the plural question; one word is still missing.
    assert "missing words" not in missing("red", f'"Which words were missing?" {made.prompt}')


def test_a_gap_of_two_words_asks_for_words(monkeypatch: pytest.MonkeyPatch) -> None:
    made = _gap_item()
    key = story_overlays._key_ids(made)
    cards = tuple(dataclasses.replace(c, text="her room") if c.id in key else c for c in made.cards)
    monkeypatch.setattr(story_overlays, "gap_item", lambda story, seed: dataclasses.replace(made, cards=cards))
    assert "Which word was missing?" in made.prompt
    assert "Which words were missing?" in story_overlays._gap(POND, random.Random(1), 2).prompt


def test_a_problem_that_shares_a_fix_and_mends_another_is_no_wrong_tile() -> None:
    mend = next(r for r in POND.relations if r.kind == "fix")
    others = [r for r in POND.relations if r.kind != "fix"]
    pairs = (("e3", "e4"), ("e2", "e4"), ("e1", "e2"))
    fixes = [dataclasses.replace(mend, id=f"f{i}", a=a, b=b) for i, (a, b) in enumerate(pairs)]
    shared = dataclasses.replace(POND, relations=(*others, *fixes))
    built = 0
    for seed in range(30):
        try:
            item = story_overlays._problem_fix(shared, random.Random(seed), 2)
        except CannotBuild:
            continue  # nothing fair is left to be wrong: another story is drawn
        built += 1
        assert not ({c.id for c in item.cards} - story_overlays._key_ids(item)) & {"e2", "e4"}
    assert built

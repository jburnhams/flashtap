"""The adaptive engine (src/flashtap/engine/): the learner model, the policy's limits, filters, utilities and seeded
draw, scoring, simulated learners, and sessions and replays on a real migrated database. Learners are invented."""

import functools
import random
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from flashtap import content, kindstatus, rounds
from flashtap.content.model import Relation
from flashtap.engine import (
    compare,
    evaluate,
    marks,
    model,
    pathway,
    policy,
    replay,
    sessions,
    simulate,
    template_policy,
)
from flashtap.engine.model import Graph, Knowledge, Params, fold
from flashtap.engine.policy import POLICY, Action, Config, Past, SetAside, Why, decide, explain
from flashtap.learners import db as learner_db
from flashtap.learners import store
from flashtap.learners.evidence import TOLD_P, Event, SkillUse, Told
from flashtap.learners.models import Attempt, Decision, Override, Rating, Sitting
from flashtap.learners.taps import RUSHED_SHUT, RUSHED_WEIGHT, Tap, TapSummary
from flashtap.mechanics import Mode
from flashtap.templates import native_body

T0 = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
G = model.graph()
DATES = policy.TIME_KINDS
CLOCKS = policy.CLOCK_KINDS
FULL_TIME = policy.FULL_TIME_KINDS
NUMBERS = policy.NUMBER_KINDS
COUNTS = policy.COUNTING_KINDS
PHONICS = policy.PHONICS_KINDS
MEASURES = (
    policy.MEASURE_KINDS
    | policy.POSITION_KINDS
    | policy.CHART_KINDS
    | policy.EQUATION_KINDS
    | policy.PHONICS_STEPS
    | policy.PHASE1_STEPS
    | policy.SIZES_STEPS
    | policy.PHASE2_STEPS
    | policy.PRINT_KINDS
    | policy.PHASE4_KINDS
    | policy.SPELL_KINDS
    | policy.FIND_KINDS
    | policy.QUANTITY_KINDS
    | policy.STARTS_KINDS
    | policy.ER_KINDS
    | policy.TH_KINDS
    | policy.STORY_KINDS
    | policy.STORY_MORE_KINDS
    | policy.STORY3_KINDS
    | policy.STORY4_KINDS
    | policy.STORY5_KINDS
    | policy.STORY6_KINDS
    | policy.STORY7_KINDS
    | policy.MAP_KINDS
    | policy.RING_KINDS
    | policy.BUILD_KINDS
    | policy.EXPLORE_KINDS
    | policy.MUSIC_KINDS
    | policy.LESSON_KINDS
)  # every kind after utility@21, except the structured ones (kept since 0.53.0)
CONFIG = Config(choices=4, tries=0)
COUNT = "maths.counting.objects"
LAST = "maths.cardinality.last_number"
GIVE = "maths.cardinality.give_n"
NUMERAL = "maths.numerals.recognise"
ONE_TO_ONE = "maths.counting.one_to_one"
FORWARDS = "maths.verbal_count.forwards"
FIRST_STEPS = (
    "language.matching.picture",
    "language.matching.colour",
    "maths.geometry.same_shape",
    "literacy.letters.same",
    "maths.numerals.same",
)


def started(*more: str) -> list[Told]:
    """A grown-up's "can do it" on the first-steps skills (and `more`), a day before T0: the rounds they open
    (utility@7) are then open, for a test of something other than opening."""
    return [
        Told(id=f"{i:032x}", skill=s, says="can", observer="parent", at=T0 - timedelta(days=1))
        for i, s in enumerate((*FIRST_STEPS, *more))
    ]


def event(
    mode: Mode = Mode.COUNTING,
    *,
    right: bool = True,
    at: datetime = T0,
    session: str = "s1",
    struck: str | None = None,
    received: datetime | None = None,
    struck_at: datetime | None = None,
    level: int | None = None,
) -> Event:
    shape = model.SHAPE[mode]
    choices = 4 if level is None else rounds.TEMPLATES[mode].levels[level].choices
    return Event(
        event_id=uuid.uuid4().hex,
        session_id=session,
        mode=str(mode),
        version=shape.version,
        choices=choices,
        seed=1,
        level=level,
        mechanic=shape.mechanic.value,
        options=shape.options(choices),
        skills=[SkillUse(skill=s, role=r) for s, r in shape.roles],
        asked="next",
        presented_at=at,
        answered_at=at + timedelta(seconds=3),
        first_answer={},
        first_correct=right,
        tries=1,
        outcome="right",
        struck=struck,
        received_at=received,
        struck_at=struck_at,
    )


# The model


def test_graph_closes_strong_prerequisites_over_the_skills_the_rounds_assess() -> None:
    assert FORWARDS in G.before[COUNT]
    assert G.before[GIVE] >= G.before[COUNT] | {COUNT}
    assert not {ONE_TO_ONE, LAST} & G.before[GIVE]  # parts of counting, not steps on the way to it
    assert GIVE in G.after[COUNT]
    assert G.depth(FORWARDS) == 0
    assert G.depth(GIVE) == 2
    small = model.graph(skills=[GIVE, COUNT])  # a chain through a skill left out still links its ends
    assert small.before == {GIVE: frozenset({COUNT}), COUNT: frozenset()}
    assert small.after[COUNT] == frozenset({GIVE})


def test_a_right_answer_places_unseen_prerequisites_and_a_wrong_one_unseen_dependents() -> None:
    k = fold([event(Mode.GIVE)], G)
    assert k.p(GIVE) > 0.5
    assert k.p(FORWARDS) == pytest.approx(0.9 * k.p(GIVE))  # unseen: inferred from the graph
    assert k.state(FORWARDS).own == 0

    k = fold([event(Mode.COUNTING), event(Mode.COUNTING, right=False, at=T0 + timedelta(minutes=1))], G)
    assert k.state(COUNT).own == 2
    assert k.p(GIVE) <= k.p(COUNT)  # unseen dependents fall to it
    # A skill's own evidence is never overwritten from the graph, either way.
    gave = [event(Mode.GIVE)]
    seen = fold([*gave, event(Mode.COUNTING, right=False, at=T0 + timedelta(minutes=1))], G)
    assert seen.state(GIVE).own == 1
    assert seen.p(GIVE) == pytest.approx(fold(gave, G).p(GIVE))
    missed = [
        event(Mode.MISSING),
        event(Mode.COUNTING, right=False, at=T0 + timedelta(minutes=1)),
    ]  # the numeral shown first
    assert fold(missed, G).state(COUNT).own == 1
    lifted = fold([*missed, event(Mode.GIVE, at=T0 + timedelta(minutes=2))], G)
    assert lifted.p(COUNT) == pytest.approx(fold(missed, G).p(COUNT))


def test_a_rushed_miss_moves_the_engines_estimate_less_and_older_versions_take_it_whole():
    hurried = TapSummary(shut=RUSHED_SHUT, opened=1000, taps=[Tap(at=4000, tile="a")], pointer="touch").model_dump()
    first = event(Mode.COUNTING, level=0)
    miss = event(Mode.COUNTING, right=False, at=T0 + timedelta(minutes=1), level=0)
    rushed = miss.model_copy(update={"taps": hurried})
    before, whole = fold([first], G).p(COUNT), fold([first, miss], G).p(COUNT)
    assert fold([first, rushed], G).p(COUNT) == pytest.approx(before + (whole - before) * RUSHED_WEIGHT)
    # A right answer tapped in a rush still counts whole: the mark is about misses.
    quick = first.model_copy(update={"taps": hurried})
    assert fold([quick], G).p(COUNT) == before
    # utility@63 and every version before it fold the miss as they did when they decided, so their decisions replay.
    assert policy.POLICY.params.rushed == RUSHED_WEIGHT
    for old in ("utility@63", "utility@12", "utility@9", "utility@8"):
        params = policy.kept(old).params
        assert params.rushed == 1.0
        assert fold([first, rushed], G, params).p(COUNT) == pytest.approx(fold([first, miss], G, params).p(COUNT))
    # The stair still steps down on it: a learner hurrying is not kept on a step they are missing.
    assert fold([first, rushed], G).stairs[Mode.COUNTING].level == fold([first, miss], G).stairs[Mode.COUNTING].level


def test_a_round_is_predicted_from_every_skill_it_needs() -> None:
    k = Knowledge(G, Params(prior=0.5, slip=0.1))
    one = k.p_right([COUNT], 4)
    assert one == pytest.approx(0.5 * 0.9 + 0.5 * 0.25)
    assert k.p_right([COUNT, LAST], 4) == pytest.approx(0.25 * 0.9 + 0.75 * 0.25)
    assert k.p_right([GIVE], 0) == pytest.approx(0.5 * 0.9 + 0.5 * 0.05)  # an arrangement is rarely right by luck
    assert Params().label() == "prior 0.2, learn 0.1, slip 0.1"


def test_retention_doubles_after_a_spaced_right_answer_and_halves_after_a_miss() -> None:
    k = Knowledge(G)
    assert k.state(COUNT).recall(T0) == 0.0  # never right: nothing to recall
    k.observe(event(Mode.GIVE))  # right: the confounds are shown, so later misses count
    k.observe(event(Mode.COUNTING, at=T0))
    s = k.state(COUNT)
    assert s.half_life == 1.0
    assert s.recall(T0 + timedelta(days=1)) == pytest.approx(0.5)
    k.observe(event(Mode.COUNTING, at=LATER))  # the same day: no spacing
    assert s.half_life == 1.0
    k.observe(event(Mode.COUNTING, at=T0 + timedelta(days=2)))
    assert s.half_life == 2.0
    k.observe(event(Mode.COUNTING, right=False, at=T0 + timedelta(days=3)))
    assert s.half_life == 1.0
    assert s.recall(s.last_right - timedelta(days=1)) == 1.0  # never above 1


def test_a_wrong_answer_held_back_for_an_unseen_confound_moves_nothing() -> None:
    k = fold([event(Mode.COUNTING, right=False)], G)
    assert k.counted == 0
    assert k.p(COUNT) == Params().prior


def test_the_same_log_in_any_order_folds_to_the_same_knowledge() -> None:
    log = [event(random.choice(list(model.SHAPE)), right=i % 3 != 0, at=T0 + timedelta(minutes=i)) for i in range(40)]
    a = fold(log, G)
    b = fold(random.sample(log, len(log)), G)
    assert {s: (x.p, x.own, x.half_life) for s, x in a.skills.items()} == {
        s: (x.p, x.own, x.half_life) for s, x in b.skills.items()
    }


# The policy


def past(*answers: tuple[Mode, bool], breaks: tuple[int, ...] = (), started: datetime = T0) -> Past:
    decisions: list[tuple[Action, Mode | None]] = []
    for i, (m, _) in enumerate(answers):
        if i in breaks:
            decisions.append((Action.BREAK, None))
        decisions.append((Action.ROUND, m))
    return Past(started=started, decisions=decisions, answers=list(answers))


def test_the_session_ends_at_its_rounds_or_minutes() -> None:
    k = Knowledge(G)
    full = past(*[(Mode.MATCHING, True)] * 20)
    c = decide(k, full, CONFIG, "s:20", T0)
    assert (c.action, c.rationale, c.probability, c.candidates) == (Action.END, [Why.CAP_ROUNDS], 1.0, [])
    c = decide(k, past(), CONFIG, "s:0", T0 + timedelta(minutes=15))
    assert (c.action, c.rationale) == (Action.END, [Why.CAP_MINUTES])
    assert explain(c, {}, CONFIG, 3) == "A session is 15 minutes at most."


def test_breaks_are_offered_after_misses_and_every_few_rounds_never_twice_running() -> None:
    k = Knowledge(G)
    missed = past((Mode.MATCHING, True), *[(Mode.COUNTING, False)] * 3)
    c = decide(k, missed, CONFIG, "s:4", T0)
    assert (c.action, c.rationale) == (Action.BREAK, [Why.FRUSTRATION])
    after = Past(T0, [*missed.decisions, (Action.BREAK, None)], missed.answers)
    assert decide(k, after, CONFIG, "s:5", T0).action is Action.ROUND
    ten = past(*[(Mode.MATCHING, True)] * 10)
    c = decide(k, ten, CONFIG, "s:10", T0)
    assert (c.action, c.rationale) == (Action.BREAK, [Why.BREAK_DUE])
    assert explain(c, {}, CONFIG, 10) == "10 rounds played so far."
    assert explain(c, {}, CONFIG, 1) == "1 round played so far."
    assert ten.since_break() == 10
    assert past(*[(Mode.MATCHING, True)] * 3, breaks=(2,)).since_break() == 1
    assert missed.misses() == 3


def test_the_shared_engines_draw_gives_every_candidate_the_chance_the_earlier_formula_did() -> None:
    """utility@53 hands the draw to strata_python.recommend; the chances, which the offline check and a replay read, are
    those of utility@52's softmax and area-balanced uniform share, so a session plays alike."""
    k = Knowledge(G)
    for step in range(3):
        old = decide(k, past(), CONFIG, f"s:{step}", T0, policy.Policy(version=52))
        new = decide(k, past(), CONFIG, f"s:{step}", T0, policy.Policy(version=53))
        assert [(c.mode, c.set_aside) for c in new.candidates] == [(c.mode, c.set_aside) for c in old.candidates]
        assert [c.probability for c in new.candidates] == pytest.approx([c.probability for c in old.candidates])
        assert new.probability == next(c.probability for c in new.candidates if c.mode == new.mode)
        assert new.seed is not None
    a = decide(k, past(), CONFIG, "s:9", T0)
    assert a == decide(k, past(), CONFIG, "s:9", T0)  # the same key draws alike


def test_every_eligible_candidate_has_a_logged_chance_and_the_draw_is_seeded() -> None:
    k = Knowledge(G)
    c = decide(k, past(), CONFIG, "s:0", T0)
    assert c.action is Action.ROUND
    assert len(c.candidates) == len(_ENGINE_SPECS)
    open_ = [x for x in c.candidates if x.set_aside is None]
    assert sum(x.probability for x in open_) == pytest.approx(1.0)
    # utility@17: the uniform share goes to each open area alike, then to each kind in it
    areas = [policy.area(x.skill) for x in open_]
    for x, a in zip(open_, areas, strict=True):
        assert x.probability >= POLICY.epsilon / (len(set(areas)) * areas.count(a))
    assert c.probability == next(x.probability for x in c.candidates if x.mode == c.mode)
    # utility@4 sets the step: a learner with no evidence starts at each kind's easiest, not the grown-up's 4 choices
    assert (c.version, c.level) == (1, 0)
    assert c.mode is not None
    assert c.choices == rounds.TEMPLATES[c.mode].levels[0].choices
    assert c.seed is not None
    assert decide(k, past(), CONFIG, "s:0", T0) == c
    picks = {decide(k, past(), CONFIG, f"s:{i}", T0).mode for i in range(300)}
    assert len(picks) > 3  # exploration: more than the top pick comes up


def test_candidates_are_labelled_by_what_they_would_do_for_their_skill() -> None:
    k = Knowledge(G)
    first = {x.mode: x.action for x in decide(k, past(), CONFIG, "s:0", T0).candidates}
    assert set(first.values()) == {Why.PLACEMENT}
    log = [event(Mode.MATCHING, at=T0 + timedelta(minutes=i)) for i in range(policy.PLACING)]
    k = fold(log, G)
    soon = LATER
    cands = {x.mode: x for x in decide(k, past(started=soon), CONFIG, "s:0", soon).candidates}
    assert cands[Mode.COUNTING].action is Why.INTRODUCE
    assert cands[Mode.MATCHING].action is Why.CONSOLIDATE
    days = T0 + timedelta(days=3)
    later = {x.mode: x for x in decide(k, past(started=days), CONFIG, "s:0", days).candidates}
    assert later[Mode.MATCHING].action is Why.REVIEW
    assert later[Mode.MATCHING].retention > 0.8
    k = fold([*log, event(Mode.COLOURS, right=False, at=T0 + timedelta(minutes=30))], G)
    assert {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates}[Mode.COLOURS].action is Why.PRACTISE


def test_a_known_gap_in_a_prerequisite_sets_a_round_aside() -> None:
    log = [
        event(Mode.MATCHING),
        *(event(Mode.CAPITALS, right=False, at=T0 + timedelta(minutes=i)) for i in range(1, 4)),
    ]
    log += [event(Mode.SORT_SOUNDS, right=False, at=T0 + timedelta(minutes=9))]
    k = fold(log, G, told=started())
    k.state(COUNT).own = 2  # as if seen twice and still not known
    k.state(COUNT).p = 0.1
    cands = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates}
    assert cands[Mode.GIVE].set_aside is SetAside.PREREQUISITE
    assert cands[Mode.GIVE].probability == 0.0
    assert cands[Mode.MATCHING].set_aside is None


def test_after_two_misses_only_likely_rounds_are_offered_and_never_the_same_three_times() -> None:
    log = [event(Mode.MATCHING, at=T0 + timedelta(minutes=i)) for i in range(5)]
    k = fold(log, G, told=started(COUNT))
    two = past((Mode.COUNTING, False), (Mode.COUNTING, False))
    c = decide(k, two, CONFIG, "s:2", T0, policy=policy.kept("utility@57"))
    assert Why.EASIER in c.rationale
    cands = {x.mode: x for x in c.candidates}
    assert cands[Mode.GIVE].set_aside is SetAside.FRUSTRATION
    assert cands[Mode.COUNTING].set_aside in (SetAside.FRUSTRATION, SetAside.REPEAT)
    assert cands[Mode.MATCHING].set_aside is None
    assert c.mode != Mode.COUNTING
    assert "One likely to go right, after a few misses." in explain(
        c, {}, CONFIG, 2
    )  # whether or not the draw was the top pick
    again = past((Mode.MATCHING, True), (Mode.MATCHING, True))
    assert {x.mode: x for x in decide(k, again, CONFIG, "s:2", T0, policy=policy.kept("utility@57")).candidates}[
        Mode.MATCHING
    ].set_aside is SetAside.REPEAT


def test_when_every_round_is_set_aside_the_softer_filters_give_way() -> None:
    k = Knowledge(G)  # nothing known: every round is unlikely to go right
    c = decide(
        k, past((Mode.COUNTING, False), (Mode.COUNTING, False)), CONFIG, "s:2", T0, policy=policy.kept("utility@57")
    )
    assert all(x.set_aside is not None for x in c.candidates)
    assert c.action is Action.ROUND
    assert sum(x.probability for x in c.candidates) == pytest.approx(1.0)
    assert all(x.probability == 0 for x in c.candidates if x.set_aside is SetAside.HELD_OUT)  # never opened
    assert all(x.probability == 0 for x in c.candidates if x.set_aside is SetAside.NOT_YET)  # while others can be


def test_a_new_learner_starts_on_the_first_steps_at_two_tiles() -> None:
    k = Knowledge(G)
    c = decide(k, past(), CONFIG, "s:0", T0, policy=policy.kept("utility@61"))
    assert c.mode in policy.STARTER
    assert (c.level, c.choices) == (0, 2)
    cands = {x.mode: x for x in c.candidates}
    for m in (m for m in rounds.PRACTICE if m in cands):  # utility@60 does not weigh the story and lesson kinds
        assert (cands[m].set_aside is None) == (m in policy.STARTER), m
        if m not in policy.STARTER:
            # Matching by word no longer waits on a first step (picture matching only helps it, the owner 2026-12-03,
            # following the research graph), so what holds it back at the start is its place on the pathway.
            # The ten frame sits in the first band by its skill (counting objects), as Matching does, so the pathway holds it;
            # the tally, the pictogram's numbers, tens and ones and the number line wait on the numerals (Same number),
            # Which has the most on comparing groups and Groups of on Share fairly, as they build on them: not yet.
            held = (
                SetAside.LATER
                if m
                in (
                    Mode.MATCHING,
                    Mode.TEN_FRAME,
                    Mode.REKENREK,  # likewise: it counts beads
                    Mode.NEXT_TO,
                    Mode.WHAT_NEXT,  # no wait of its own (0.58.0): the pathway holds it
                    Mode.SORT_IN_TWO,  # likewise (0.64.0): its skill has no prerequisite, the pathway holds it
                    Mode.STORY_ANSWER,  # likewise (0.88.0): listening to a story has no prerequisite
                    *policy.MUSIC_KINDS,  # likewise (0.102.0): a beat, a sound and a rhythm have no prerequisite
                    *(
                        policy.EXPLORE_KINDS - {Mode.ROBOT_ENDS, Mode.MAKE_MIRROR}
                    ),  # likewise (0.101.0): steering, paints and float have no prerequisite (where the robot ends waits on steering it, a mirror on the shapes: not yet)
                    *(
                        policy.STORY_MORE_KINDS - {Mode.STORY_COUNT}
                    ),  # likewise (0.90.0): the same skill; a count also waits on numerals
                    *policy.STORY3_KINDS,  # likewise (0.95.0): the same skill
                    *policy.STORY6_KINDS,  # likewise (0.103.0): the same skill
                    *policy.STORY7_KINDS,  # likewise (0.105.0): the same skill
                    *policy.LESSON_KINDS,  # likewise (0.106.0): the lessons' skills wait on the pathway's lesson band
                    *policy.MAP_KINDS,  # likewise (0.98.0): the geography skills have no prerequisite
                    *policy.RING_KINDS,  # likewise (0.99.0): the science cycle skills have no prerequisite
                )
                else SetAside.NOT_YET
            )
            assert cands[m].set_aside is (SetAside.DISABLED if m in rounds.DISABLED else held)
            assert cands[m].probability == 0
    # decision after decision, nothing but the first steps while none of them is shown
    assert {decide(k, past(), CONFIG, f"s:{i}", T0).mode for i in range(100)} <= policy.STARTER


NEEDS_ONLY = policy.kept("utility@22")


def test_rounds_open_one_shown_skill_at_a_time_and_only_by_success() -> None:
    def open_(k: Knowledge) -> set[Mode]:
        # utility@22, the last version without the pathway, which would hold these kinds back too (0.44.0)
        return {x.mode for x in decide(k, past(), CONFIG, "s:0", T0, NEEDS_ONLY).candidates if x.set_aside is None}

    start = open_(Knowledge(G))
    rights = [event(Mode.SAME_NUMBER, at=T0 - timedelta(minutes=10 - i)) for i in range(6)]
    k = fold(rights, G)
    assert k.p("maths.numerals.same") >= policy.MASTERED
    after = open_(k)
    assert {Mode.COUNTING, Mode.QUICK_LOOK} <= after - start  # they needed only the numerals matched
    assert Mode.MISSING not in after  # Missing number waits on counting too
    assert Mode.MATCHING in start  # Matching by word waits on no first step now: picture matching only helps it
    # Misses never open anything: a skill is shown by its own answers rated known, not by the graph
    missed = fold([event(Mode.SAME_NUMBER, right=False, at=T0 - timedelta(minutes=i)) for i in range(6)], G)
    assert open_(missed) == start
    counted = fold([*rights, *(event(Mode.COUNTING, at=T0 - timedelta(minutes=3 - i / 2)) for i in range(6))], G)
    assert {Mode.MISSING, Mode.ORDER, Mode.GIVE} <= open_(counted)
    # A grown-up's "can do it" opens what it is the prerequisite of, as answers would
    assert Mode.MATCHING in open_(fold([], G, told=started()))
    # Answers in a kind's own skill do not open it: what it waits on is shown first
    assert Mode.LETTERS not in open_(fold([event(Mode.LETTERS)], G))
    assert policy.needs(model.SHAPE[Mode.SHAPES], G) == {
        "language.matching.colour",
        "language.vocabulary.colours",
        "maths.geometry.same_shape",
    }
    assert all(not policy.needs(model.SHAPE[m], G) for m in policy.STARTER)


def test_letters_wait_on_the_first_words_and_sounds_on_the_letters() -> None:
    """0.15.0: a new learner's rounds are numbers to five, colours, shapes and animals; a letter kind opens only once
    the first words are shown, and a sound kind only once the letters are matched to their capitals too."""

    def open_(k: Knowledge) -> set[Mode]:
        # utility@22, the last version without the pathway, which would hold these kinds back too (0.44.0)
        return {x.mode for x in decide(k, past(), CONFIG, "s:0", T0, NEEDS_ONLY).candidates if x.set_aside is None}

    literacy = {m for m in rounds.PRACTICE if any(s.startswith("literacy.") for s in model.SHAPE[m].skills)}
    assert {Mode.SAME_LETTER, Mode.LETTERS, Mode.SOUNDS, Mode.LISTEN, Mode.CAPITALS, Mode.SORT_SOUNDS} | {
        Mode.SOUND_TALK,
        Mode.BLEND_CONTINUOUS,
        Mode.ONSET_RIME,
        Mode.WHICH_WORD,
        Mode.SOUND_POSITION,
        Mode.BEATS,
        Mode.CHANGE_SOUND,
        Mode.CAPITAL_SOUND,
        Mode.DOUBLE_LETTERS,
        Mode.LETTER_NAME,
        Mode.NEXT_LETTER,
        Mode.BOOK_PARTS,
        Mode.DIGRAPH_SOUNDS,
        Mode.LONG_VOWEL_SOUNDS,
        Mode.R_VOWEL_SOUNDS,
        Mode.DIPHTHONG_SOUNDS,
        Mode.CENTRING_SOUNDS,
        Mode.TWO_SOUNDS_LETTERS,
        Mode.WORD_WITH_LETTERS,
        Mode.RHYME,
        Mode.COUNT_SOUNDS,
        Mode.READ_WORD,
        Mode.TRICKY_WORDS,
        Mode.READ_CLUSTER,
        Mode.COUNT_CLUSTER_SOUNDS,
        Mode.READ_LONG_WORD,
        Mode.SPELL_WORD,
        Mode.ODD_START,
        Mode.OO_SOUND,
        Mode.READ_ER,
        Mode.TH_SOUND,
    } == literacy
    assert not open_(Knowledge(G)) & literacy
    # every first step shown, Same letter among them: still no letters, as the first words are not
    firsts = fold([], G, told=started())
    assert not open_(firsts) & literacy
    # the first words but one: still none
    words = sorted(policy.FIRST_WORDS)
    assert not open_(fold([], G, told=started(*words[:-1]))) & literacy
    # all of them: Same letter, and with it shown Capitals, and Rhyme, which is heard in the pictures' words (0.42.0),
    # but no sound kind
    assert open_(fold([], G, told=started(*words))) & literacy == {Mode.SAME_LETTER, Mode.CAPITALS, Mode.RHYME}
    # Capitals shown too: the sound kinds that wait on nothing else open
    with_caps = open_(fold([], G, told=started(*words, "literacy.letters.case_match")))
    assert {Mode.SOUNDS, Mode.SORT_SOUNDS} <= with_caps
    assert Mode.LETTERS not in with_caps  # it waits on the first sounds too (Sort by sound)
    # utility@7 held letters back by their graph edges only
    assert policy.needs(model.SHAPE[Mode.SAME_LETTER], G, 7) == frozenset()


@pytest.mark.timeout(600)
def test_a_learner_who_gets_everything_right_opens_every_kind_gradually() -> None:
    """Nothing waits on itself: answering every round right opens every practice kind, a few at a time."""
    k, answers, opened = Knowledge(G), list[tuple[Mode, bool]](), dict[Mode, int]()
    endless = Config(choices=4, tries=0, max_rounds=1999, max_minutes=1999, break_every=0)
    # first steps, first words, letters, then sounds: under 100 rounds from utility@9, which steps up on every right
    # answer and puts the next thing to learn first (it was about 250); under 120 from utility@16, whose three clock
    # kinds share the rounds from round 35 (the last sound kinds opened at 107); under 300 from utility@17, which
    # brings in one new skill every few rounds, between familiar ones, keeps each area to a third of a run and has 24
    # more time kinds to open (the last opened at about 260); under 500 from utility@19, with seven more number kinds
    # sharing the number area's third (the last, a station clock, opened at 451); under 650 from 0.60.0, with the spoken
    # sound kinds back on and two more phonics kinds (Two bits, Which word) taking their share of the literacy third;
    # under 900 from 0.64.0, with Phase 2 and 3's eight more sound and letter kinds sharing that third
    # and under 1000 from 0.106.0, with the lesson kinds opened after the story listening skill sharing the draw (the last at 919)
    for n in range(1000):
        now = T0 + timedelta(minutes=n)
        so_far = Past(started=T0, decisions=[(Action.ROUND, m) for m, _ in answers], answers=answers)
        c = decide(k, so_far, endless, f"w:{n}", now, policy=policy.kept("utility@61"))
        assert c.mode is not None
        opened |= {x.mode: n for x in c.candidates if x.set_aside is None and x.mode not in opened}
        k.observe(event(c.mode, at=now, level=c.level))
        answers.append((c.mode, True))
    # Disabled spoken-phoneme kinds stay closed, along with Read the word whose prerequisite is Sound talk.
    # The lesson kinds (0.106.0) are many and open after the story listening skill, so they are left out of the 900: the rounds tests
    # build every one.
    assert set(rounds.PRACTICE) - rounds.DISABLED - {Mode.READ_WORD} - policy.STORY_AND_LESSON_KINDS <= set(opened)
    assert not (rounds.DISABLED & set(opened))
    assert {m for m, n in opened.items() if n == 0} == policy.STARTER - set(rounds.HELD_OUT)
    assert opened[Mode.MISSING] > opened[Mode.COUNTING] > 0
    assert opened[Mode.LETTERS] > opened[Mode.SORT_SOUNDS] > opened[Mode.CAPITALS] > opened[Mode.SAME_LETTER]
    assert opened[Mode.SAME_LETTER] > max(opened[Mode.MATCHING], opened[Mode.COLOURS], opened[Mode.SHAPES]) > 0
    # days and months (utility@15): after Missing number, the week before the year, a neighbour before tomorrow
    assert opened[Mode.DAYS] > opened[Mode.MISSING]
    assert opened[Mode.TOMORROW] > opened[Mode.MISSING_DAY] > opened[Mode.DAYS]
    assert opened[Mode.MISSING_MONTH] > opened[Mode.MONTHS] > opened[Mode.DAYS]


def test_days_and_months_wait_on_the_first_words_and_missing_number() -> None:
    """0.32.0: a day is a word heard and seen, and the day after is the number after on the week, so every time kind
    waits on the first words and Missing number; then each on the one before it (packs/time.toml)."""
    for m in DATES:
        assert policy.needs(model.SHAPE[m], G) >= policy.TIME_WAITS, m
    assert policy.needs(model.SHAPE[Mode.DAYS], G) == policy.TIME_WAITS
    assert "maths.time.days_order" in policy.needs(model.SHAPE[Mode.MISSING_DAY], G)
    assert "maths.time.day_before_after" in policy.needs(model.SHAPE[Mode.TOMORROW], G)
    assert "maths.time.days_order" in policy.needs(model.SHAPE[Mode.MONTHS], G)
    # no kind before them waits on them (the clocks came after), and a decision of utility@14 is remade without
    # their skills
    assert not any(
        policy.needs(model.SHAPE[m], G) & policy.SKILLS_SINCE[15] for m in rounds.TEMPLATES if m not in DATES | CLOCKS
    )
    assert policy.later_skills(14) >= {model.SHAPE[m].primary for m in DATES}
    assert not policy.later_skills(15) & {model.SHAPE[m].primary for m in DATES}


def test_clocks_wait_as_the_days_do_then_each_on_the_one_before() -> None:
    """0.33.0: every clock kind waits on the first words and Missing number, as a time kind; o'clock and half past
    on Same number as well (before reading numerals, which no kind teaches as its own, so the edge from it reaches back
    to the kind that does; the days in order only help), quarters on o'clock and half past, five minutes on quarters."""
    for m in CLOCKS:
        assert policy.needs(model.SHAPE[m], G) >= policy.TIME_WAITS, m
    assert policy.needs(model.SHAPE[Mode.CLOCK_HOURS], G) == policy.TIME_WAITS | {"maths.numerals.same"}
    assert "maths.time.hour_half" in policy.needs(model.SHAPE[Mode.CLOCK_QUARTERS], G)
    assert "maths.time.quarter" in policy.needs(model.SHAPE[Mode.CLOCK_FIVES], G)
    # no kind before them waits on them (only the later time kinds do), and a decision of utility@15 is remade without
    # their skills
    assert not any(
        policy.needs(model.SHAPE[m], G) & policy.SKILLS_SINCE[16]
        for m in rounds.TEMPLATES
        if m not in CLOCKS | FULL_TIME
    )
    assert policy.later_skills(15) - policy.later_skills(16) == {model.SHAPE[m].primary for m in CLOCKS}


def test_telling_the_time_in_full_waits_on_the_clocks_it_builds_on() -> None:
    """0.34.0: every new time kind waits as a time kind does; setting a clock waits on reading the same times, each
    step of setting on the one before; the rest wait on reading o'clock and half past, parts of the day on nothing
    more (they are about the day, not the clock); 24-hour times on reading a digital clock."""
    for m in FULL_TIME:
        assert policy.needs(model.SHAPE[m], G) >= policy.TIME_WAITS, m
    assert policy.needs(model.SHAPE[Mode.SET_HOURS], G) >= {"maths.time.hour_half"}
    assert {"maths.time.quarter", "maths.time.set_hour_half"} <= policy.needs(model.SHAPE[Mode.SET_QUARTERS], G)
    assert {"maths.time.five_minutes", "maths.time.set_quarter"} <= policy.needs(model.SHAPE[Mode.SET_FIVES], G)
    assert policy.needs(model.SHAPE[Mode.DAY_PARTS], G) == policy.TIME_WAITS
    assert "maths.time.digital" in policy.needs(model.SHAPE[Mode.TWENTY_FOUR], G)
    assert "maths.time.later_earlier" in policy.needs(model.SHAPE[Mode.HOW_LONG], G)
    # no kind before them waits on them, and a decision of utility@16 is remade without their skills
    assert not any(
        policy.needs(model.SHAPE[m], G) & policy.SKILLS_SINCE[17] for m in rounds.TEMPLATES if m not in FULL_TIME
    )
    assert (
        policy.later_skills(16)
        == {model.SHAPE[m].primary for m in FULL_TIME}
        | policy.SKILLS_SINCE[18]
        | policy.SKILLS_SINCE[19]
        | policy.SKILLS_SINCE[20]
        | policy.SKILLS_SINCE[21]
        | policy.SKILLS_SINCE[22]
        | policy.SKILLS_SINCE[27]
        | policy.SKILLS_SINCE[28]
        | policy.SKILLS_SINCE[29]
        | policy.SKILLS_SINCE[30]
        | policy.SKILLS_SINCE[31]
        | policy.SKILLS_SINCE[32]
        | policy.SKILLS_SINCE[33]
        | policy.SKILLS_SINCE[35]
        | policy.SKILLS_SINCE[36]
        | policy.SKILLS_SINCE[37]
        | policy.SKILLS_SINCE[40]
        | policy.SKILLS_SINCE[41]
        | policy.SKILLS_SINCE[42]
        | policy.SKILLS_SINCE[43]
        | policy.SKILLS_SINCE[44]
        | policy.SKILLS_SINCE[49]
        | policy.SKILLS_SINCE[50]
        | policy.SKILLS_SINCE[52]
        | policy.SKILLS_SINCE[54]
        | policy.SKILLS_SINCE[58]
    )
    assert (
        policy.later_skills(17)
        == policy.SKILLS_SINCE[18]
        | policy.SKILLS_SINCE[19]
        | policy.SKILLS_SINCE[20]
        | policy.SKILLS_SINCE[21]
        | policy.SKILLS_SINCE[22]
        | policy.SKILLS_SINCE[27]
        | policy.SKILLS_SINCE[28]
        | policy.SKILLS_SINCE[29]
        | policy.SKILLS_SINCE[30]
        | policy.SKILLS_SINCE[31]
        | policy.SKILLS_SINCE[32]
        | policy.SKILLS_SINCE[33]
        | policy.SKILLS_SINCE[35]
        | policy.SKILLS_SINCE[36]
        | policy.SKILLS_SINCE[37]
        | policy.SKILLS_SINCE[40]
        | policy.SKILLS_SINCE[41]
        | policy.SKILLS_SINCE[42]
        | policy.SKILLS_SINCE[43]
        | policy.SKILLS_SINCE[44]
        | policy.SKILLS_SINCE[49]
        | policy.SKILLS_SINCE[50]
        | policy.SKILLS_SINCE[52]
        | policy.SKILLS_SINCE[54]
        | policy.SKILLS_SINCE[58]
    )
    assert not policy.OFFERS["utility@16"] & FULL_TIME
    assert policy.OFFERS["utility@17"] >= FULL_TIME


def test_policies_before_7_neither_offer_the_first_steps_nor_hold_a_kind_back() -> None:
    c = decide(Knowledge(G), past(), CONFIG, "s:0", T0, policy.kept("utility@6"))
    assert not {x.mode for x in c.candidates} & policy.STARTER
    assert all(x.set_aside is not SetAside.NOT_YET for x in c.candidates)


def test_a_missed_round_is_followed_by_contrasts_that_leave_part_of_it_out() -> None:
    k = fold([], G, told=started(COUNT))
    failed = past((Mode.COUNTING, False))
    cands = {x.mode: x for x in decide(k, failed, CONFIG, "s:1", T0).candidates}
    assert cands[Mode.MISSING].contrast  # shares reading the numeral, leaves out counting
    assert cands[Mode.MISSING].diagnostic > 0
    assert not cands[Mode.MATCHING].contrast  # shares nothing
    assert not cands[Mode.COUNTING].contrast  # the same round is not a contrast
    keen = policy.Policy(weights=policy.Weights(diagnostic=50), epsilon=0.0)
    c = decide(k, failed, CONFIG, "s:1", T0, keen)
    assert Why.CONTRAST in c.rationale
    assert "leaves out part of the last round" in explain(c, {}, CONFIG, 1)


def test_a_pick_below_the_top_says_it_was_exploration() -> None:
    k = fold([event(Mode.SAME_NUMBER, at=T0 - timedelta(minutes=1))], G)  # one answer, so the first steps differ
    for i in range(200):
        c = decide(k, past(), CONFIG, f"x:{i}", T0)
        if Why.EXPLORE in c.rationale:
            assert c.probability < max(x.probability for x in c.candidates)
            assert "chosen by chance" in explain(c, {}, CONFIG, 0)
            break
    else:
        pytest.fail("200 draws never explored")


def test_rationale_in_words_names_the_skill() -> None:
    titles = {COUNT: "Count a set of things"}
    for why, said in [
        (Why.PLACEMENT, "Finding where to start, a first look at: Count a set of things."),
        (Why.INTRODUCE, "Something new: Count a set of things."),
        (Why.PRACTISE, "Practising: Count a set of things."),
        (Why.REVIEW, "Back for review, so it is not forgotten: Count a set of things."),
        (Why.CONSOLIDATE, "Keeping it going: Count a set of things."),
    ]:
        c = policy.Choice(policy="utility@1", action=Action.ROUND, skill=COUNT, rationale=[why], probability=0.5)
        assert explain(c, titles, CONFIG, 0) == said
    c = policy.Choice(policy="utility@1", action=Action.END, rationale=[Why.CAP_ROUNDS], probability=1)
    assert explain(c, titles, CONFIG, 20) == "A session is 20 rounds at most."
    assert policy.entropy(0.5) == 1.0
    assert policy.entropy(0.0) == policy.entropy(1.0) == 0.0


# Scoring and simulated learners


def test_scores_are_log_loss_and_brier_best_first() -> None:
    s = evaluate.score("m", "d", [(0.5, True), (0.5, False)])
    assert s.log_loss == pytest.approx(0.693147, abs=1e-6)
    assert s.brier == 0.25
    assert evaluate.score("m", "d", [(1.0, False)]).log_loss == pytest.approx(
        13.815511, abs=1e-5
    )  # clipped, not infinite
    assert evaluate.score("m", "d", []).attempts == 0
    log = [event(Mode.MATCHING, right=i % 4 != 0, at=T0 + timedelta(minutes=i)) for i in range(20)]
    log.append(event(Mode.MATCHING, struck="someone else", at=LATER))
    out = evaluate.scores([log], G)
    assert [x.attempts for x in out] == [20, 20, 20, 20]  # the struck attempt is not predicted
    assert out == sorted(out, key=lambda x: x.log_loss)
    assert evaluate.rule_pairs(log[:1], 5, 0.6)[0] == (0.6, False)  # no answers yet: the base rate
    f = evaluate.fit([log], G)
    assert f.window in evaluate.WINDOWS
    assert f.base == 0.75


def test_bkt_predicts_a_right_answer_as_knowing_without_slipping_or_guessing() -> None:
    """learning-research E7: P(right) = P(known)(1 - slip) + (1 - P(known)) guess, with slip and guess that way round."""
    params = Params(prior=0.25, learn=0.05, slip=0.12)
    one = event()
    [(p, _)] = evaluate.bkt_pairs([one], params)
    assert one.options == 4
    assert p == pytest.approx(0.25 * 0.88 + 0.75 * 0.25)


def test_the_moving_average_leans_to_the_latest_answer() -> None:
    log = [event(right=r, at=T0 + timedelta(hours=i), session=f"s{i}") for i, r in enumerate((True, False, True))]
    assert [p for p, _ in evaluate.average_pairs(log, 0.5, 0.6)] == pytest.approx([0.6, 0.8, 0.4])


def test_fit_chooses_the_moving_averages_weight_that_predicts_best() -> None:
    log = [event(right=i < 10, at=T0 + timedelta(hours=i), session=f"s{i}") for i in range(30)]
    f = evaluate.fit([log], Graph((), {}, {}))
    loss = {a: evaluate.score("", "", evaluate.average_pairs(log, a, f.base)).log_loss for a in evaluate.ALPHAS}
    assert f.alpha == min(loss, key=lambda a: loss[a])
    assert f.alpha != evaluate.DEFAULT.alpha  # so this log tells a fitted weight from the default


def test_simulated_learners_follow_the_graph_and_replay_from_their_seed() -> None:
    rng = random.Random(3)
    sims = [simulate.learner(i, G, rng) for i in range(30)]
    for s in sims:
        assert all(G.before[k] <= s.known for k in s.known)
    log = simulate.play(sims[0], G, 2, None)
    assert {e.asked for e in log} == {"mixed"}
    assert len(log) == 2 * simulate.CONFIG.max_rounds
    a = simulate.report(learners=8, sessions=2, seed=5)
    assert a == simulate.report(learners=8, sessions=2, seed=5)
    assert (a.trained_on, a.held_out) == (5, 3)
    assert [g.policy for g in a.gains] == [POLICY.id, "random"]
    assert a.gains[0].known_before == a.gains[1].known_before
    assert a.beats_rule == (
        next(x for x in a.scores if x.model == "engine").log_loss
        < next(x for x in a.scores if x.model == "rule").log_loss
    )
    lines = simulate.describe(a)
    assert lines[0] == f"8 simulated learners, 2 sessions each, seed 5: {a.attempts} attempts"
    assert lines[-1].startswith("the engine's model ")
    assert (
        simulate.describe(a.model_copy(update={"beats_rule": False}))[-1]
        == "the engine's model does NOT beat the rule baseline"
    )
    with pytest.raises(ValueError, match="at least 4"):
        simulate.report(learners=3)


def test_every_picker_plays_learners_who_can_refuse_and_repeats_from_its_seed() -> None:
    results = [compare.compare(p, "restores", learners=3, sessions=2, seed=2, g=G) for p in compare.PICKERS]
    assert results == [compare.compare(p, "restores", learners=3, sessions=2, seed=2, g=G) for p in compare.PICKERS]
    assert len({r.known_before for r in results}) == 1  # the same learners under each
    for r in results:
        assert 0 < r.rounds <= simulate.CONFIG.max_rounds
        assert 0 <= r.refused < 1
        assert r.picker.startswith("value") or r.rests == 0
    lines = compare.table(results)
    assert len(lines) == 1 + len(compare.PICKERS)
    assert lines[1].split()[:3] == ["restores", "engine", "1"]


def test_a_misspecified_setting_makes_learners_the_model_does_not_know() -> None:
    plain = compare.children(5, 1, "restores", G)
    wrong = compare.children(5, 1, "misspecified", G)
    for a, b in zip(plain, wrong, strict=True):
        assert not a.weak
        assert len(b.weak) == 2
        assert b.sim.slip > a.sim.slip
        assert b.sim.learn == a.sim.learn / 2


def test_the_logistic_model_finds_which_way_a_feature_points() -> None:
    m = compare.Logistic([0.0, 0.0])
    rows = [([1.0, x], x > 0) for x in (-1.0, 1.0) for _ in range(40)]
    m.fit(rows, steps=8)
    assert m.mean[1] > 1.5
    assert abs(m.mean[0]) < 0.5
    draws = [m.draw(random.Random(i))[1] for i in range(50)]
    assert min(draws) < m.mean[1] < max(draws)


def test_value_offers_a_rest_only_when_it_looks_ahead_and_may(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compare, "RANDOM_SHARE", 0.0)  # no uniform slice
    child = compare.children(1, 1, "restores", G)[0]
    k = child.knowledge
    now = simulate.START
    c = decide(k, Past(started=now), simulate.CONFIG, "k", now, POLICY)
    pool = [x for x in c.candidates if x.probability > 0]
    m = compare.Models()
    # A model that says nothing is accepted without a rest first: resting is then worth more than any round.
    m.accept = compare.Logistic([-30.0] + [0.0] * (len(compare.FEATURES) - 2) + [60.0])
    s = compare.State(misses=2)
    assert compare.choose_value(child, pool, s, [], m, look=True, rest=True) is None
    assert compare.choose_value(child, pool, s, [], m, look=True, rest=False) is not None


def test_a_comparison_needs_someone_to_play_and_a_session() -> None:
    for learners, played in ((0, 1), (1, 0)):
        with pytest.raises(ValueError, match="at least 1"):
            compare.compare("uniform", "bores", learners, played, g=G)


# Forty learners x four sessions takes ~176s on Ubuntu 3.13 and exceeds 300s under Windows coverage + xdist contention.
@pytest.mark.timeout(600)
def test_on_simulated_learners_the_engine_predicts_held_out_answers_better_than_the_rule() -> None:
    """The plan's exit criterion for PR 5, at a size the unit suite can afford (`flashtap engine simulate` runs 200)."""
    r = simulate.report(learners=40, sessions=4, seed=1)
    assert r.beats_rule
    by = {x.model: x for x in r.scores}
    assert by["engine"].brier < by["rule"].brier


# Sessions and replay, on the learner records


@pytest.fixture
def fox(db_session: Session) -> str:
    return store.add_learner(db_session, "Fox", at=T0).id


TITLES = {COUNT: "Count a set of things"}


def answer(db: Session, n: sessions.Next, learner: str, *, right: bool, at: datetime | None) -> store.Ack:
    """Answer the decision's round; `at` None stamps it with the clock, as the server does."""
    shown = at or datetime.now(UTC)
    r = n.round
    assert r is not None
    if r.places:
        first = store.FirstAnswer(placement={k: s.id for s in r.places for k in s.takes[: s.holds]} if right else {})
    else:
        first = store.FirstAnswer(option=r.answer if right else next(o.id for o in r.options if not o.correct))
    return store.record(
        db,
        store.AttemptIn(
            event_id=uuid.uuid4().hex,
            learner_id=learner,
            session_id=n.session_id,
            mode=r.mode,
            version=r.version,
            choices=r.choices,
            seed=r.seed,
            level=r.level,
            asked="next",
            presented_at=shown,
            answered_at=shown + timedelta(seconds=4),
            first_answer=first,
            tries=1 if right else 2,
            outcome="right",
            decision_id=n.id,
        ),
        at=at + timedelta(seconds=5) if at else None,
    )


def play_session(
    db: Session,
    learner: str,
    config: Config,
    start: datetime,
    rights: float = 0.7,
    seed: int = 0,
    g: Graph | None = None,
) -> list[sessions.Next]:
    """Ask for decisions until the session ends, answering each round (right with chance `rights`)."""
    rng = random.Random(seed)
    info = sessions.start(db, learner, config, at=start)
    out: list[sessions.Next] = []
    at = start
    for seq in range(100):
        n = sessions.next_decision(db, info.id, seq, g or G, TITLES, at=at)
        out.append(n)
        if n.action is Action.END:
            break
        if n.action is Action.ROUND:
            answer(db, n, learner, right=rng.random() < rights, at=at + timedelta(seconds=1))
        at += timedelta(seconds=30)
    return out


def test_a_session_plans_rounds_breaks_and_its_end(db_session: Session, fox: str) -> None:
    config = Config(choices=3, tries=2, max_rounds=5, break_every=2)
    made = play_session(db_session, fox, config, T0)
    assert [n.action for n in made] == [
        Action.ROUND,
        Action.ROUND,
        Action.BREAK,
        Action.ROUND,
        Action.ROUND,
        Action.BREAK,
        Action.ROUND,
        Action.END,
    ]
    assert [n.seq for n in made] == list(range(8))
    first = made[0]
    assert first.round is not None
    # the session's settings, not today's: 2 tries, kept below the step's options (a 2-tile step allows 1)
    assert first.round.tries == rounds.tries_allowed(2, first.round)
    assert first.round.level == 0  # the engine's step: the easiest, with nothing known yet
    assert first.round.choices == rounds.TEMPLATES[first.round.mode].levels[0].choices
    assert first.skill == model.SHAPE[first.round.mode].primary
    assert first.rationale[0] is Why.PLACEMENT
    assert first.why.startswith("Finding where to start")
    assert made[2].why == "2 rounds played so far."
    assert made[-1].rounds_played == 5
    assert made[-1].why == "A session is 5 rounds at most."
    sitting = db_session.get(Sitting, first.session_id)
    assert sitting is not None
    assert sitting.started_at.replace(tzinfo=UTC) == T0  # an engine session keeps its start
    assert sitting.policy == POLICY.id
    assert sitting.config == {**config.model_dump(), "held": sitting.config["held"]}  # with the hold list as it is


def test_asking_again_returns_the_same_decision_and_the_numbers_are_kept(db_session: Session, fox: str) -> None:
    info = sessions.start(db_session, fox, CONFIG, at=T0)
    a = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    assert sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0 + timedelta(minutes=1)) == a
    with pytest.raises(ValueError, match="number 1, not 3"):
        sessions.next_decision(db_session, info.id, 3, G, TITLES)
    with pytest.raises(KeyError, match="No engine session"):
        sessions.next_decision(db_session, "f" * 32, 0, G, TITLES)
    with pytest.raises(KeyError, match="No learner"):
        sessions.start(db_session, "f" * 32, CONFIG)
    ended = play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=1), T0)
    with pytest.raises(store.Conflict, match="session has ended"):
        sessions.next_decision(db_session, ended[0].session_id, len(ended), G, TITLES)


def test_an_attempt_names_its_decision_once_and_must_match_it(db_session: Session, fox: str) -> None:
    info = sessions.start(db_session, fox, CONFIG, at=T0)
    n = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    assert n.round is not None
    other = n.model_copy(update={"round": rounds.generate(n.round.mode, 4, (n.round.seed + 1) % rounds.SEED_LIMIT)})
    with pytest.raises(ValueError, match="chose a different round"):
        answer(db_session, other, fox, right=True, at=T0)
    with pytest.raises(ValueError, match="No decision"):
        answer(db_session, n.model_copy(update={"id": "b" * 32}), fox, right=True, at=T0)
    owl = store.add_learner(db_session, "Owl").id
    with pytest.raises(ValueError, match="No decision"):
        answer(db_session, n, owl, right=True, at=T0)
    answer(db_session, n, fox, right=True, at=T0)
    with pytest.raises(store.Conflict, match="already answered"):
        answer(db_session, n, fox, right=False, at=T0 + timedelta(seconds=1))


def test_replay_remakes_every_logged_decision_even_after_a_strike(db_session: Session, fox: str) -> None:
    play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=8, break_every=4), T0)
    play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=6), T0 + timedelta(days=2), seed=1)
    first = store.events(db_session, fox)[0]
    store.strike(db_session, first.event_id, "someone else was playing", at=T0 + timedelta(days=5))
    out = sessions.evaluate(db_session, sessions.ReplayIn(learner_id=fox), G)
    assert out.decisions == len(store.decisions(db_session, fox)) > 10
    assert (out.reproduced, out.differences) == (out.decisions, [])
    assert out.simulation is None
    assert {s.model for s in out.scores} == {"engine", "bkt", "rule", "average"}
    assert out.scores[0].attempts == len(store.events(db_session, fox)) - 1

    saved = store.export(db_session, fox, [])
    assert saved.format == "flashtap-learner@9"
    assert saved.sessions[0].config is not None
    starts = {x.id: (x.started_at, x.config) for x in saved.sessions}
    assert replay.replay(saved.events, saved.decisions, starts, G) == (out.decisions, [])


def test_replay_names_a_decision_that_comes_out_different(db_session: Session, fox: str) -> None:
    made = play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=3), T0)
    db_session.execute(update(Decision).where(Decision.id == made[1].id).values(probability=0.123))
    db_session.execute(update(Decision).where(Decision.id == made[2].id).values(candidates=[]))
    db_session.commit()
    out = sessions.evaluate(db_session, sessions.ReplayIn(learner_id=fox), G)
    assert out.reproduced == out.decisions - 2
    assert (
        out.differences[0]
        == f"decision 1 of session {made[1].session_id}: probability was 0.123, remade {made[1].probability!r}"
    )
    assert out.differences[1] == f"decision 2 of session {made[2].session_id}: the candidates differ"

    log = store.events(db_session, fox)
    old = store.decisions(db_session, fox)
    retired = [d.model_copy(update={"policy": "utility@0"}) for d in old[:1]]
    assert replay.replay(log, retired, {}, G) == (
        0,
        [
            f"decision 0 of session {old[0].session_id}: made by utility@0, which is not kept (now utility@1, utility@2, utility@3, utility@4, utility@5, utility@6, utility@7, utility@8, utility@9, utility@10, utility@11, utility@13, utility@14, utility@15, utility@16, utility@17, utility@18, utility@19, utility@20, utility@21, utility@22, utility@23, utility@24, utility@25, utility@26, utility@27, utility@28, utility@29, utility@30, utility@31, utility@32, utility@33, utility@34, utility@35, utility@36, utility@37, utility@38, utility@39, utility@40, utility@41, utility@42, utility@43, utility@44, utility@45, utility@46, utility@47, utility@48, utility@49, utility@50, utility@51, utility@52, utility@53, utility@54, utility@55, utility@56, utility@57, utility@58, utility@59, utility@60, utility@61, utility@62, utility@63, utility@64, utility@65)"
        ],
    )
    assert replay.replay(log, old[:1], {}, G)[1] == [
        f"decision 0 of session {old[0].session_id}: its session's start and settings are not in the log"
    ]
    # A decision from an export made before 0.7.0 names no packs and is still remade and compared on the rest.
    starts = {x.id: (x.started_at, x.config) for x in store.sessions_of(db_session, fox)}
    unrecorded = [x.model_copy(update={"content": None}) for x in old]
    assert replay.replay(log, unrecorded, starts, G) == replay.replay(log, old, starts, G)
    # A decision for a round drawn from packs since changed is reported, not remade: its round cannot be rebuilt.
    d = next(x for x in old if x.mode is not None)
    assert d.content == rounds.content_of(Mode(d.mode))  # recorded as its attempt records it
    moved = d.model_copy(update={"content": {**d.content, "words": 0}})
    now, was = (", ".join(f"{k}@{v}" for k, v in sorted(c.items())) for c in (d.content, moved.content or {}))
    assert replay.replay(log, [moved], {}, G) == (
        0,
        [f"decision {d.seq} of session {d.session_id}: made from {was}, which are not kept (now {now})"],
    )


def test_a_decision_that_served_a_template_version_no_longer_kept_is_reported_not_remade(
    db_session: Session, fox: str
) -> None:
    """Quick look version 1 (before utility@10) had other steps; its round cannot be rebuilt, so a decision that served
    one is reported as one from changed packs is (Codex on #64)."""
    play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=1), T0)
    log, old = store.events(db_session, fox), store.decisions(db_session, fox)
    d = next(x for x in old if x.mode is not None)
    quick = d.model_copy(update={"mode": Mode.QUICK_LOOK, "version": 1, "content": rounds.content_of(Mode.QUICK_LOOK)})
    starts = {x.id: (x.started_at, x.config) for x in store.sessions_of(db_session, fox)}
    assert replay.replay(log, [quick], starts, G) == (
        0,
        [
            f"decision {d.seq} of session {d.session_id}: made a round of Quick look version 1, which is not kept (now 2)"
        ],
    )


def test_a_decision_from_before_the_first_steps_is_remade_on_the_graph_it_was_made_on() -> None:
    """utility@6 decided on a graph with no first-steps skills; their edges change Matching's readiness and reach, so
    a replay on today's graph alone would differ (Codex on #59)."""
    old = G.without(policy.later_skills(6))
    # (Picture matching no longer gates Matching by word; colour matching still gates the colour words.)
    assert old.before["language.vocabulary.colours"] == frozenset()
    assert "language.matching.colour" in G.before["language.vocabulary.colours"]
    assert not set(old.skills) & policy.STARTER_SKILLS
    at = T0 + timedelta(minutes=1)
    config = CONFIG.model_copy(update={"max_rounds": 20})
    made = decide(Knowledge(old), Past(started=T0), config, "s:0", at, policy.kept("utility@6"))
    assert made != decide(Knowledge(G), Past(started=T0), config, "s:0", at, policy.kept("utility@6"))
    d = policy.Logged(**made.model_dump(), id="d" * 32, session_id="s", seq=0, at=at)
    assert replay.remake(d, [], [d], T0, config, G).model_dump() == made.model_dump()


def test_the_log_as_it_stood_counts_only_what_was_received_and_struck_by_then() -> None:
    a = event(at=T0, received=T0 + timedelta(minutes=1))
    b = event(at=T0, struck="not them", struck_at=T0 + timedelta(minutes=5))
    c = event(at=T0)  # an export from before 0.6.0: received when answered
    assert replay.received(c) == c.answered_at
    then = replay.as_of([a, b, c], T0 + timedelta(seconds=30))
    assert [e.event_id for e in then] == [b.event_id, c.event_id]
    assert then[0].struck is None
    assert replay.as_of([b], T0 + timedelta(minutes=6))[0].struck == "not them"


def test_evaluate_refuses_another_policy_and_runs_a_simulation(db_session: Session, fox: str) -> None:
    with pytest.raises(ValueError, match="utility@0 is not kept"):
        sessions.evaluate(db_session, sessions.ReplayIn(policy="utility@0", learner_id=fox), G)
    with pytest.raises(ValueError, match="learner_id or a simulated"):
        sessions.ReplayIn()
    with pytest.raises(KeyError, match="No learner"):
        sessions.evaluate(db_session, sessions.ReplayIn(learner_id="f" * 32), G)
    out = sessions.evaluate(
        db_session, sessions.ReplayIn(simulated=sessions.SimulatedIn(learners=6, sessions=1, seed=2)), G
    )
    assert out.dataset == "simulated: 6 learners, 1 sessions, seed 2"
    assert out.simulation is not None
    assert out.scores == out.simulation.scores


def test_deleting_a_learner_deletes_their_decisions(db_session: Session, fox: str) -> None:
    play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=2), T0)
    assert db_session.scalars(select(Decision)).all()
    store.delete_learner(db_session, fox)
    assert db_session.scalars(select(Decision)).all() == []
    assert db_session.scalars(select(Attempt)).all() == []


def test_a_graph_with_no_edges_is_each_skill_alone() -> None:
    k = Knowledge(Graph((), {}, {}))
    k.observe(event(Mode.GIVE))
    assert k.state(LAST).own == 0
    assert k.p(LAST) == Params().prior


def test_answers_and_decisions_sent_at_once_still_replay_exactly() -> None:
    """Each answer is sent at the same moment as the request for the next decision, on its own connection, as a
    browser that does not wait would. The learner's lock orders them, so every decision replays from the log as it
    stood, whichever came first; and two requests for one number get one decision."""
    bind = learner_db.open_engine()  # the test's own database file (db_env): a connection per thread, as a server has
    from tests import _synthetic as syn

    syn.seed_synthetic_db(
        bind,
        templates=list(_ENGINE_SPECS.values()),
        live_ids=list(_ENGINE_SPECS),
        include_overlays=False,
    )
    with Session(bind) as s:
        fox = store.add_learner(s, "Fox").id
        info = sessions.start(
            s, fox, Config(choices=4, tries=0, max_rounds=12, break_every=50)
        )  # now: decisions use the clock
    with Session(bind) as s:
        n = sessions.next_decision(s, info.id, 0, G, TITLES)
    for seq in range(1, 13):
        if n.action is not Action.ROUND:
            break

        def send(n: sessions.Next = n, seq: int = seq) -> None:
            with Session(bind) as s:
                answer(s, n, fox, right=seq % 3 != 0, at=None)

        def ask(seq: int = seq) -> sessions.Next:
            with Session(bind) as s:
                return sessions.next_decision(s, info.id, seq, G, TITLES)

        with ThreadPoolExecutor(3) as pool:
            sent, a, b = pool.submit(send), pool.submit(ask), pool.submit(ask)
            sent.result()
            n = a.result()
            assert b.result() == n
    assert n.action is Action.END
    with Session(bind) as s:
        out = sessions.evaluate(s, sessions.ReplayIn(learner_id=fox), G)
    bind.dispose()
    assert out.decisions == 13
    assert (out.reproduced, out.differences) == (out.decisions, [])


def _kept(
    learner: str, r: rounds.Round, shown: datetime, *, session: str, asked: str, decision: str | None = None
) -> store.AttemptIn:
    """An answer the device kept while offline: answered (right) at `shown`, sent whenever the test records it."""
    first = (
        store.FirstAnswer(placement={k: s.id for s in r.places for k in s.takes[: s.holds]})
        if r.places
        else store.FirstAnswer(option=r.answer)
    )
    return store.AttemptIn.model_validate(
        {
            "event_id": uuid.uuid4().hex,
            "learner_id": learner,
            "session_id": session,
            "mode": r.mode,
            "version": r.version,
            "choices": r.choices,
            "seed": r.seed,
            "level": r.level,
            "content": r.content,
            "asked": asked,
            "presented_at": shown,
            "answered_at": shown + timedelta(seconds=4),
            "first_answer": first,
            "tries": 1,
            "outcome": "right",
            "decision_id": decision,
        }
    )


def test_answers_kept_offline_and_sent_late_leave_every_decision_replaying_exactly(
    db_session: Session, fox: str
) -> None:
    """The device loses the server after decision 0: its answer and the rounds it plays from its reserve wait on the
    device (asked "offline", their own sitting), and land ten minutes later, one of them twice (an acknowledgement
    lost). A decision made while they waited did not see them, one made after did, and both replay exactly: a decision
    is remade from what had been received by its time, whenever the answers were played."""
    info = sessions.start(db_session, fox, Config(choices=4, tries=0, max_rounds=20, break_every=0), at=T0)
    d0 = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    assert d0.round is not None
    kept = [_kept(fox, d0.round, T0 + timedelta(seconds=1), session=info.id, asked="next", decision=d0.id)]
    away = uuid.uuid4().hex
    for i in range(4):
        r = rounds.generate(d0.round.mode, 4)  # from GET /api/rounds, kept on the device
        kept.append(_kept(fox, r, T0 + timedelta(minutes=1 + i), session=away, asked="offline"))
    d1 = sessions.next_decision(db_session, info.id, 1, G, TITLES, at=T0 + timedelta(minutes=5))  # a flaky moment
    back = T0 + timedelta(minutes=10)
    acks = [store.record(db_session, a, at=back + timedelta(seconds=i)) for i, a in enumerate(kept)]
    assert [a.duplicate for a in acks] == [False] * 5
    assert store.record(db_session, kept[0], at=back + timedelta(minutes=1)).duplicate  # sent again: logged once
    d2 = sessions.next_decision(db_session, info.id, 2, G, TITLES, at=back + timedelta(minutes=2))
    log = store.events(db_session, fox)
    assert [e.asked for e in log] == ["next", "offline", "offline", "offline", "offline"]
    assert all(e.received_at is not None and e.received_at >= back for e in log)
    out = sessions.evaluate(db_session, sessions.ReplayIn(learner_id=fox), G)
    assert (out.decisions, out.reproduced, out.differences) == (3, 3, [])
    # What d1 knew and what d2 knew differ by exactly the late answers.
    assert len(replay.as_of(log, d1.at)) == 0
    assert len(replay.as_of(log, d2.at)) == 5


def test_a_round_the_device_chose_offline_answers_no_decision(db_session: Session, fox: str) -> None:
    info = sessions.start(db_session, fox, CONFIG, at=T0)
    d0 = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    assert d0.round is not None
    with pytest.raises(ValueError, match="answers no engine decision"):
        store.record(db_session, _kept(fox, d0.round, T0, session=info.id, asked="offline", decision=d0.id))


# P4: choices of two, ratings, overrides


def play_choosing(
    db: Session, learner: str, config: Config, start: datetime, pick: int = 0, rate: int | None = None
) -> list[sessions.Next]:
    """Like `play_session`, picking offer `pick` from every choice and, when `rate` is given, rating every round the
    decision asks about with it."""
    info = sessions.start(db, learner, config, at=start)
    out: list[sessions.Next] = []
    at = start
    for seq in range(100):
        n = sessions.next_decision(db, info.id, seq, G, TITLES, at=at)
        if n.action is Action.CHOICE:
            n = sessions.pick(db, info.id, seq, pick, TITLES, at=at + timedelta(seconds=1))
        out.append(n)
        if n.action is Action.END:
            break
        if n.round is not None:
            ack = answer(db, n, learner, right=seq % 3 != 2, at=at + timedelta(seconds=2))
            if rate is not None and n.rate:
                store.rate(db, ack.event_id, store.RatingIn(value=rate), at=at + timedelta(seconds=10))
        at += timedelta(seconds=30)
    return out


def test_every_nth_round_is_a_choice_of_two_kinds_of_different_mechanics(db_session: Session, fox: str) -> None:
    config = Config(choices=4, tries=0, max_rounds=9, break_every=0, choice_every=3, rate_every=2)
    for t in started(COUNT):  # rounds of more than one mechanic open (utility@7)
        store.tell(db_session, fox, store.OverrideIn(skill=t.skill, says="can", observer="parent"), {t.skill}, at=t.at)
    made = play_choosing(db_session, fox, config, T0)
    assert [n.action for n in made] == [Action.ROUND, Action.ROUND, Action.CHOICE] * 3 + [Action.END]
    assert Action.BREAK not in [n.action for n in made]  # break_every 0: no regular breaks
    assert [n.rate for n in made[:-1]] == [False, True] * 4 + [False]  # every second round asks for the faces
    c = made[2]
    assert c.offers is not None
    assert len(c.offers) == 2
    a, b = c.offers
    assert model.SHAPE[a.mode].mechanic is not model.SHAPE[b.mode].mechanic
    assert (c.picked, c.round) == (0, a.round)  # the picked offer is the round played
    assert c.skill == a.skill
    assert c.rationale == [Why.OFFER]
    assert c.why.startswith("Two to pick from, so they choose what comes next.")
    assert a.picture == rounds.PICTURES[a.mode]
    assert a.title == rounds.MODE_NAMES[a.mode][0]
    assert Why.EXPLORE.value not in b.why  # the second is the best of the rest, never put forward by chance
    assert made[-1].rounds_played == 9  # a picked choice is a round played
    out = sessions.evaluate(db_session, sessions.ReplayIn(learner_id=fox), G)
    assert (out.reproduced, out.differences) == (out.decisions, [])


def test_a_pick_is_kept_once_and_only_while_the_choice_is_the_latest(db_session: Session, fox: str) -> None:
    info = sessions.start(db_session, fox, Config(choices=4, tries=0, choice_every=1), at=T0)
    n = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    assert n.action is Action.CHOICE
    assert n.round is None
    assert n.offers is not None
    unpicked = n.model_copy(update={"round": n.offers[1].round})
    with pytest.raises(ValueError, match="nobody has picked from yet"):
        answer(db_session, unpicked, fox, right=True, at=T0)
    p = sessions.pick(db_session, info.id, 0, 1, TITLES, at=T0)
    assert p.picked == 1
    assert p.round == n.offers[1].round
    assert sessions.pick(db_session, info.id, 0, 1, TITLES) == p  # the same pick again is acknowledged
    with pytest.raises(store.Conflict, match="already answered with offer 1"):
        sessions.pick(db_session, info.id, 0, 0, TITLES)
    with pytest.raises(ValueError, match="chose a different round"):
        answer(db_session, p.model_copy(update={"round": n.offers[0].round}), fox, right=True, at=T0)
    answer(db_session, p, fox, right=True, at=T0)
    nxt = sessions.next_decision(db_session, info.id, 1, G, TITLES, at=T0 + timedelta(minutes=1))
    assert nxt.action is Action.CHOICE
    with pytest.raises(KeyError, match="No choice 5"):
        sessions.pick(db_session, info.id, 5, 0, TITLES)
    sessions.next_decision(db_session, info.id, 2, G, TITLES, at=T0 + timedelta(minutes=2))  # 1 left unpicked
    with pytest.raises(store.Conflict, match="moved on past choice 1"):
        sessions.pick(db_session, info.id, 1, 0, TITLES)
    round_info = sessions.start(db_session, fox, CONFIG, at=T0)
    sessions.next_decision(db_session, round_info.id, 0, G, TITLES, at=T0)
    with pytest.raises(KeyError, match="No choice 0"):
        sessions.pick(db_session, round_info.id, 0, 0, TITLES)


def test_the_picks_read_from_their_columns_are_the_picks_read_from_the_decisions(db_session: Session, fox: str) -> None:
    # `store.picks_of` is what each next round reads instead of every decision ever made (it got slower with every
    # round played): it must say what `replay.picks` says of the full log, and nothing of an unanswered choice
    info = sessions.start(db_session, fox, Config(choices=4, tries=0, choice_every=1), at=T0)
    for i in range(4):
        at = T0 + timedelta(minutes=i)
        n = sessions.next_decision(db_session, info.id, i, G, TITLES, at=at)
        assert n.action is Action.CHOICE
        if i < 3:  # the last is left unpicked
            answer(db_session, sessions.pick(db_session, info.id, i, i % 2, TITLES, at=at), fox, right=True, at=at)
    mine = store.picks_of(db_session, fox)
    assert len(mine) == 3
    assert mine == replay.picks(store.decisions(db_session, fox))


def test_what_a_learner_likes_nudges_the_kinds_offered(db_session: Session, fox: str) -> None:
    k = fold([], G, told=started())
    plain = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates}
    liked = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0, likes={"counting": 1.0}).candidates}
    assert liked[Mode.COUNTING].liked == 1.0
    assert liked[Mode.COUNTING].enjoyment == pytest.approx(plain[Mode.COUNTING].enjoyment + POLICY.weights.liked)
    assert liked[Mode.COUNTING].probability > plain[Mode.COUNTING].probability
    assert liked[Mode.LISTEN].liked == 0.0
    # A kind that is often picked here: Counting comes up about once in 150, so a run without one said nothing.
    picks = [decide(k, past(), CONFIG, f"s:{i}", T0, likes={"ten_frame": 1.0}) for i in range(60)]
    assert any(Why.LIKED in c.rationale for c in picks if c.mode == Mode.TEN_FRAME)
    assert all(Why.LIKED not in c.rationale for c in picks if c.mode != Mode.TEN_FRAME)
    assert explain(next(c for c in picks if Why.LIKED in c.rationale), {}, CONFIG, 0).count("They have liked") == 1


def test_ratings_and_picks_replay_as_the_decisions_saw_them(db_session: Session, fox: str) -> None:
    config = Config(choices=4, tries=0, max_rounds=8, choice_every=2, rate_every=1)
    play_choosing(db_session, fox, config, T0, pick=1, rate=1)
    play_choosing(db_session, fox, config, T0 + timedelta(days=1), pick=0, rate=-1)
    rated = store.ratings(db_session, fox)
    assert len(rated) == 16
    assert {r.value for r in rated} == {1, -1}
    made = store.decisions(db_session, fox)
    assert any(c.liked != 0 for d in made for c in d.candidates)  # the second session saw the first's faces
    out = sessions.evaluate(db_session, sessions.ReplayIn(learner_id=fox), G)
    assert (out.reproduced, out.differences) == (out.decisions, [])
    saved = store.export(db_session, fox, [])
    assert saved.ratings == rated
    starts = {x.id: (x.started_at, x.config) for x in saved.sessions}
    assert replay.replay(saved.events, saved.decisions, starts, G, saved.ratings, saved.overrides) == (
        out.decisions,
        [],
    )
    # Without the ratings the second session's decisions come out different: they did depend on them.
    assert replay.replay(saved.events, saved.decisions, starts, G)[1]


def test_a_grown_ups_override_places_a_skill_and_its_neighbours(db_session: Session, fox: str) -> None:
    can = Told(id="a" * 32, skill=COUNT, says="can", observer="parent", at=T0)
    k = fold([], G, told=[can])
    assert k.p(COUNT) == TOLD_P["can"]
    assert k.state(COUNT).told
    assert k.state(COUNT).own == 0
    assert k.p(FORWARDS) == pytest.approx(Params().imply * TOLD_P["can"])  # a prerequisite lifted, as by a right answer
    shown = event(Mode.MISSING, at=T0 - timedelta(hours=1))  # numerals shown, so a miss in Counting counts
    after = fold([shown, event(Mode.COUNTING, right=False, at=T0 + timedelta(minutes=1))], G, told=[can])
    assert after.p(COUNT) < TOLD_P["can"]  # an answer after it moves it on
    before = fold([shown, event(Mode.COUNTING, right=False, at=T0 - timedelta(minutes=1))], G, told=[can])
    assert before.p(COUNT) == TOLD_P["can"]  # an answer before it does not
    cands = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates}
    assert cands[Mode.COUNTING].action is Why.CONSOLIDATE  # said to be known, no answer yet: checked, not reviewed
    no = Told(id="b" * 32, skill=COUNT, says="not_yet", observer="teacher", at=T0)
    k = fold([], G, told=[no])
    assert k.p(GIVE) <= TOLD_P["not_yet"]  # a dependent capped
    cands = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates}
    assert cands[Mode.GIVE].set_aside is SetAside.PREREQUISITE  # a grown-up's "not yet" is a known gap


def test_overrides_replay_as_they_stood(db_session: Session, fox: str) -> None:
    t = store.tell(db_session, fox, store.OverrideIn(skill=COUNT, says="can", observer="parent"), {COUNT}, at=T0)
    play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=4), T0 + timedelta(minutes=1))
    store.withdraw(db_session, fox, t.id, at=LATER)
    play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=4), T0 + timedelta(hours=2), seed=3)
    made = store.decisions(db_session, fox)
    first = next(c for c in made[0].candidates if c.mode == Mode.COUNTING)
    assert first.action is not Why.PLACEMENT  # the first session saw the override
    out = sessions.evaluate(db_session, sessions.ReplayIn(learner_id=fox), G)
    assert (out.reproduced, out.differences) == (out.decisions, [])


def test_decisions_logged_by_utility_1_are_remade_by_the_current_policy(
    db_session: Session, fox: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 0.6.0 or 0.7.0 database: decisions by utility@1 (which had no Sounds round), candidates without `liked`, a
    session config without the choice and rating cadence, made on the graph before the first steps' skills joined it.
    The current code remakes each exactly."""
    monkeypatch.setattr(sessions, "decide", functools.partial(policy.decide, policy=policy.kept("utility@1")))
    before = G.without(policy.later_skills(6))
    play_session(db_session, fox, Config(choices=4, tries=0, max_rounds=6, break_every=3), T0, g=before)
    monkeypatch.undo()
    for d in db_session.scalars(select(Decision)):
        assert d.policy == "utility@1"
        assert Mode.SOUNDS.value not in {c["mode"] for c in d.candidates}
        d.candidates = [{k: v for k, v in c.items() if k != "liked"} for c in d.candidates]
    for x in db_session.scalars(select(Sitting)):
        x.config = {k: v for k, v in (x.config or {}).items() if k not in {"choice_every", "rate_every"}}
    db_session.commit()
    out = sessions.evaluate(db_session, sessions.ReplayIn(policy="utility@1", learner_id=fox), G)
    assert out.policy == POLICY.id
    assert (out.reproduced, out.differences) == (out.decisions, [])
    assert out.decisions == 8


def test_each_policy_version_weighs_the_kinds_it_had() -> None:
    """A new kind changes every decision's candidates, so it comes with a new version and older ones keep their set."""
    LATER = FULL_TIME | FRACTIONS | NUMBERS | COUNTS | PHONICS | MEASURES  # the kinds after utility@16
    assert Mode.SOUNDS not in {s.mode for s in policy.kept("utility@2").shapes}
    assert policy.kept("utility@1").shapes == policy.kept("utility@2").shapes
    assert {s.mode for s in POLICY.shapes} == set(rounds.TEMPLATES)
    assert {s.mode for s in policy.kept("utility@60").shapes} == set(rounds.TEMPLATES) - policy.STORY_AND_LESSON_KINDS
    # no transfer kinds before 6, no first steps before 7
    starts = {m for m in rounds.TEMPLATES if m.value.startswith("same_") or m.value.endswith("_twins")}
    starts -= {Mode.SAME_SOUND}  # a transfer kind of 0.13.0, not a first step
    assert {s.mode for s in policy.kept("utility@5").shapes} == set(rounds.PRACTICE) - starts - DATES - CLOCKS - LATER
    assert {s.mode for s in policy.kept("utility@6").shapes} == set(rounds.TEMPLATES) - starts - DATES - CLOCKS - LATER
    # no Same shape before 8
    assert {s.mode for s in policy.kept("utility@7").shapes} == set(rounds.TEMPLATES) - DATES - CLOCKS - LATER - {
        Mode.SAME_SHAPE,
        Mode.SHAPE_TWINS,
    }
    # no days or months before 15 (no decision was made by 12), no clocks before 16
    assert {s.mode for s in policy.kept("utility@14").shapes} == set(rounds.TEMPLATES) - DATES - CLOCKS - LATER
    assert {s.mode for s in policy.kept("utility@15").shapes} == set(rounds.TEMPLATES) - CLOCKS - LATER
    assert {s.mode for s in policy.kept("utility@16").shapes} == set(rounds.TEMPLATES) - LATER
    assert {s.mode for s in policy.kept("utility@17").shapes} == set(
        rounds.TEMPLATES
    ) - FRACTIONS - NUMBERS - COUNTS - PHONICS - MEASURES
    assert {s.mode for s in policy.kept("utility@18").shapes} == set(
        rounds.TEMPLATES
    ) - NUMBERS - COUNTS - PHONICS - MEASURES
    assert {s.mode for s in policy.kept("utility@19").shapes} == set(rounds.TEMPLATES) - COUNTS - PHONICS - MEASURES
    assert {s.mode for s in policy.kept("utility@20").shapes} == set(rounds.TEMPLATES) - PHONICS - MEASURES
    assert {s.mode for s in policy.kept("utility@21").shapes} == set(rounds.TEMPLATES) - MEASURES
    assert (
        set(policy.REPLAYS)
        == {f"utility@{n}" for n in range(1, 12)}
        | {
            "utility@13",
            "utility@14",
            "utility@15",
            "utility@16",
            "utility@17",
            "utility@18",
            "utility@19",
            "utility@20",
            "utility@21",
            "utility@22",
            "utility@23",
            "utility@24",
            "utility@25",  # 0.53.0: no longer the current version, so it replays (the ten frame, rekenrek and bond came at 26)
            "utility@26",  # 0.55.0: no longer the current version, so it replays (position kinds came at 27)
            "utility@27",  # 0.57.0: no longer the current version, so it replays (the chart kinds came at 28)
            "utility@28",  # 0.58.0: no longer the current version, so it replays (the number sentence kinds came at 29)
            "utility@29",  # 0.62.0: no longer the current version, so it replays (the phonics step kinds came at 30)
            "utility@30",  # 0.63.0: no longer the current version, so it replays (the rest of Phase 1 came at 31)
            "utility@31",  # 0.64.0: no longer the current version, so it replays (the length and sorting kinds came at 32)
            "utility@32",  # 0.65.0: no longer the current version, so it replays (the rest of Phase 2 and 3 came at 33)
            "utility@33",  # 0.67.0: no longer the current version, so it replays (Find the number came at 34)
            "utility@34",  # 0.68.0: no longer the current version, so it replays (Parts of a book came at 35)
            "utility@36",  # 0.70.0: no longer the current version, so it replays (Spell the word came at 37)
            "utility@38",  # 0.71.0: no longer the current version, so it replays (the variety override came at 39)
            "utility@37",  # 0.70.1: no longer the current version, so it replays (stranded skills stopped counting at 38)
            "utility@42",  # 0.77.0: no longer the current version, so it replays (Breathy or voiced th came at 43)
            "utility@41",  # 0.76.0: no longer the current version, so it replays (Read the er word came at 42)
            "utility@52",  # 0.101.0: no longer the current version, so it replays (the shared engine's draw came at 53)
            "utility@53",  # 0.102.0: no longer the current version, so it replays (the beat, pitch, loudness and rhythm kinds came at 54)
            "utility@57",  # 0.105.0: no longer the current version, so it replays (the lesson kinds came at 58)
            "utility@56",  # 0.104.0: no longer the current version, so it replays (what they did about it and then and now came at 57)
            "utility@60",  # 0.108.0: no longer the current version, so it replays (the story and lesson kinds, left out at 60, are offered again at 61 and are drafts)
            "utility@61",  # 0.109.0: frozen legacy replay version before utility@62 DB-backed templates
            "utility@62",  # 0.123.0: frozen DB-backed replay version before utility@63 canary trials
            "utility@63",  # 0.133.0: no longer the current version, so it replays (a rushed miss counts for less from 64)
            "utility@64",  # 0.145.0: no longer the current version, so it replays (two right to leave a two-tile step came at 65)
            "utility@59",  # 0.107.0: no longer the current version, so it replays (the story and lesson kinds stopped being offered at 60)
            "utility@58",  # 0.106.0: no longer the current version, so it replays (a stuck skill, a cap on one kind and a novelty bonus came at 59)
            "utility@55",  # 0.103.0: no longer the current version, so it replays (the five held-back story kinds opened at 56)
            "utility@54",  # 0.103.0: no longer the current version, so it replays (how they feel, not in the story and what happens next came at 55)
            "utility@51",  # 0.101.0: no longer the current version, so it replays (the robot, mirror, paint and float kinds came at 52)
            "utility@50",  # 0.100.0: no longer the current version, so it replays (the chart-building kinds came at 51)
            "utility@49",  # 0.99.0: no longer the current version, so it replays (the ring kinds came at 50)
            "utility@48",  # 0.98.0: no longer the current version, so it replays (find a country or a continent on a map came at 49)
            "utility@47",  # 0.97.0: no longer the current version, so it replays (the difference between a story's counts came at 48)
            "utility@46",  # 0.96.0: no longer the current version, so it replays (the sum a story's counts make came at 47)
            "utility@45",  # 0.95.0: no longer the current version, so it replays (the four text story kinds came at 46)
            "utility@44",  # 0.90.0: no longer the current version, so it replays (the story-structure kinds came at 45)
            "utility@43",  # 0.88.0: no longer the current version, so it replays (Hear a story and answer came at 44)
            "utility@40",  # 0.75.0: no longer the current version, so it replays (Odd one out by start and Long or short oo came at 41)
            "utility@39",  # 0.74.0: no longer the current version, so it replays (the numeral and ten frame kinds came at 40)
            "utility@35",  # 0.69.0: no longer the current version, so it replays (the cluster and long-word kinds came at 36)
            POLICY.id,
        }
    )


def test_deleting_a_learner_deletes_their_ratings_and_overrides(db_session: Session, fox: str) -> None:
    play_choosing(db_session, fox, Config(choices=4, tries=0, max_rounds=2, rate_every=1), T0, rate=0)
    store.tell(db_session, fox, store.OverrideIn(skill=COUNT, says="can", observer="parent"), {COUNT})
    assert db_session.scalars(select(Rating)).all()
    assert db_session.scalars(select(Override)).all()
    store.delete_learner(db_session, fox)
    assert db_session.scalars(select(Rating)).all() == []
    assert db_session.scalars(select(Override)).all() == []


# Steps of difficulty (utility@4)


def steps(mode: Mode, *answers: tuple[int, bool], params: Params | None = None) -> Knowledge:
    k = fold([], G, params, told=started(COUNT))  # every kind these tests step through open (utility@7)
    for i, (level, right) in enumerate(answers):
        k.observe(event(mode, right=right, level=level, at=T0 + timedelta(minutes=i)))
    return k


def test_a_stair_goes_up_after_every_right_answer_and_down_after_every_miss() -> None:
    """utility@9: the owner asked for it to keep stepping up while answers are right, to find the level quickly."""
    assert Mode.COUNTING not in Knowledge(G).stairs  # no step played: no stair
    assert steps(Mode.COUNTING, (0, True)).stairs[Mode.COUNTING].level == 1
    climbed = steps(Mode.COUNTING, (0, True), (1, True), (2, True))
    assert climbed.stairs[Mode.COUNTING].level == 3
    assert steps(Mode.COUNTING, (2, False)).stairs[Mode.COUNTING].level == 1
    assert steps(Mode.COUNTING, (0, True), (1, False)).stairs[Mode.COUNTING].level == 0  # back as quickly
    assert steps(Mode.COUNTING, (0, False), (0, False)).stairs[Mode.COUNTING].level == 0  # the floor
    top = len(rounds.TEMPLATES[Mode.COUNTING].levels) - 1
    assert steps(Mode.COUNTING, *[(top, True)] * 2).stairs[Mode.COUNTING].level == top  # the ceiling
    # Kinds keep their own stairs, and a struck-out or hand-picked round (no step) moves none.
    k = steps(Mode.COUNTING, (0, True))
    k.observe(event(Mode.COUNTING, right=False, level=1, struck="tapped by a sibling", at=T0 + timedelta(minutes=5)))
    k.observe(event(Mode.COUNTING, right=False, at=T0 + timedelta(hours=2)))
    assert (k.stairs[Mode.COUNTING].level, k.stairs[Mode.COUNTING].wrong) == (1, 0)
    assert Mode.MISSING not in k.stairs


def test_a_two_tile_step_needs_two_right_in_a_row_to_leave() -> None:
    """utility@65: one lucky tap of two moved a guesser up."""

    def at_two(*right: bool, params: Params | None = None) -> int:
        k = fold([], G, params, told=started(COUNT))
        for i, ok in enumerate(right):
            e = event(Mode.COUNTING, right=ok, level=0, at=T0 + timedelta(minutes=i))
            k.observe(e.model_copy(update={"choices": 2, "options": 2}))
        return k.stairs[Mode.COUNTING].level

    assert at_two(True) == 0
    assert at_two(True, False, True) == 0  # in a row
    assert at_two(True, True) == 1
    assert at_two(True, params=policy.kept("utility@64").params) == 1  # as it was when those decisions were made
    assert steps(Mode.COUNTING, (1, True)).stairs[Mode.COUNTING].level == 2  # more tiles: one is enough


def test_struggling_in_one_kind_slows_the_climb_in_every_other() -> None:
    """utility@10: the owner found the climb a little fast, and asked that a hard time in one area slow the others."""
    k = steps(Mode.MISSING, *[(0, False)] * 4)  # four missed in another kind
    assert (k.struggling(), k.up()) == (2, 3)
    at = T0 + timedelta(hours=1)
    for i in range(2):
        k.observe(event(Mode.COUNTING, right=True, level=0, at=at + timedelta(minutes=i)))
    assert k.stairs[Mode.COUNTING].level == 0  # two right in a row is not yet enough while struggling
    k.observe(event(Mode.COUNTING, right=True, level=0, at=at + timedelta(minutes=2)))
    assert k.stairs[Mode.COUNTING].level == 1  # three are
    # As right answers fill the last eight the climb speeds up again: a quarter missed needs two, fewer needs one.
    for i in range(3, 7):
        k.observe(event(Mode.COUNTING, right=True, level=k.stairs[Mode.COUNTING].level, at=at + timedelta(minutes=i)))
    assert (k.recent.count(False), k.struggling(), k.up()) == (1, 0, 1)
    for i in range(7, 9):  # two of the last eight missed: a quarter
        k.observe(event(Mode.MISSING, right=False, level=0, at=at + timedelta(minutes=i)))
    assert (k.struggling(), k.up()) == (1, 2)
    # A miss still steps down at once, and a new learner's first misses are not a struggle (half a window first).
    assert steps(Mode.COUNTING, (2, False)).stairs[Mode.COUNTING].level == 1
    assert steps(Mode.COUNTING, (0, False), (0, True)).struggling() == 0
    # utility@9 replays with none of it: up on every right answer whatever went before.
    quick = steps(Mode.MISSING, (0, False), (0, False), (0, True), (0, True), params=Params(**model.QUICK_STAIR))
    assert (quick.struggling(), quick.up()) == (0, 1)


def test_before_utility_9_a_stair_went_up_after_three_right_and_down_after_two_missed() -> None:
    slow = Params(**model.SLOW_STAIR)
    up = steps(Mode.COUNTING, (0, True), (0, True), params=slow)
    assert (up.stairs[Mode.COUNTING].level, up.stairs[Mode.COUNTING].right) == (0, 2)
    up = steps(Mode.COUNTING, (0, True), (0, True), (0, True), params=slow)
    assert (up.stairs[Mode.COUNTING].level, up.stairs[Mode.COUNTING].right) == (1, 0)
    broken = steps(Mode.COUNTING, (0, True), (0, True), (0, False), (0, True), (0, True), params=slow)
    assert broken.stairs[Mode.COUNTING].level == 0  # three in a row, not three in all
    assert steps(Mode.COUNTING, (2, False), (2, False), params=slow).stairs[Mode.COUNTING].level == 1
    assert steps(Mode.COUNTING, (2, False), params=slow).stairs[Mode.COUNTING].level == 2


def test_a_learner_who_can_reaches_the_top_step_of_a_first_step_in_a_few_rounds() -> None:
    k, answers = Knowledge(G), list[tuple[Mode, bool]]()
    for n in range(30):
        now = T0 + timedelta(minutes=n)
        so_far = Past(started=T0, decisions=[(Action.ROUND, m) for m, _ in answers], answers=answers)
        endless = CONFIG.model_copy(update={"max_rounds": 99, "max_minutes": 99, "break_every": 0})
        c = decide(k, so_far, endless, f"q:{n}", now)
        assert c.mode is not None
        k.observe(event(c.mode, at=now, level=c.level))
        answers.append((c.mode, True))
    played = {m for m, _ in answers}
    for m in played & {Mode.SAME_PICTURE, Mode.SAME_COLOUR, Mode.SAME_SHAPE, Mode.SAME_NUMBER}:
        rounds_of = sum(1 for x, _ in answers if x == m)
        top = len(rounds.TEMPLATES[m].levels) - 1
        assert k.stairs[m].level == min(top, rounds_of), m  # one step per right answer, to the top


def test_a_round_at_another_step_moves_the_stair_only_when_it_says_more() -> None:
    slow = Params(**model.SLOW_STAIR)  # the rule is the same at any pace; at three up a single answer moves no stair
    harder = steps(Mode.MISSING, (0, True), (2, True), params=slow)  # right at a harder step: the stair goes there
    assert (harder.stairs[Mode.MISSING].level, harder.stairs[Mode.MISSING].right) == (2, 1)
    easier = steps(Mode.MISSING, (2, True), (0, False), params=slow)  # missed at an easier step: there too
    assert (easier.stairs[Mode.MISSING].level, easier.stairs[Mode.MISSING].wrong) == (0, 1)
    eased = steps(
        Mode.MISSING, (2, True), (1, True), params=slow
    )  # right at an easier step (eased after misses): says nothing new
    assert (eased.stairs[Mode.MISSING].level, eased.stairs[Mode.MISSING].right, eased.stairs[Mode.MISSING].last) == (
        2,
        1,
        1,
    )
    stretched = steps(Mode.MISSING, (1, True), (2, False), params=slow)  # missed at a harder step: nor does that
    assert (stretched.stairs[Mode.MISSING].level, stretched.stairs[Mode.MISSING].wrong) == (1, 0)


def going(started: datetime = T0) -> Past:
    """A session one easy round in, so the next round is played at its stairs, not as a warm-up (utility@13)."""
    return Past(
        started=started, decisions=[(Action.ROUND, Mode.MATCHING)], answers=[(Mode.MATCHING, True)], eased=[True]
    )


def candidate(c: policy.Choice, mode: Mode) -> policy.Candidate:
    return next(x for x in c.candidates if x.mode == mode)


def test_the_engine_sets_each_round_at_its_kinds_step() -> None:
    c = decide(Knowledge(G), past(), CONFIG, "s:0", T0)
    assert {x.level for x in c.candidates} == {0}  # knowing nothing: the easiest step of every kind
    assert all(x.stepped == 0 for x in c.candidates)
    assert c.mode is not None
    assert c.level == 0
    assert c.choices == rounds.TEMPLATES[c.mode].levels[0].choices  # the step's choices, not the grown-up's 4

    k = steps(Mode.COUNTING, (0, True), (0, True), (0, True))
    c = decide(k, going(), CONFIG, "s:1", T0 + timedelta(minutes=5))
    counting = candidate(c, Mode.COUNTING)
    assert (counting.level, counting.stepped) == (1, 1)
    # Fewer tiles at the easiest step make a lucky answer likelier: the prediction uses the step's options.
    two = rounds.TEMPLATES[Mode.MATCHING].levels[0].choices
    assert candidate(c, Mode.MATCHING).p_right == pytest.approx(
        k.p_right(model.SHAPE[Mode.MATCHING].skills, two), abs=1e-6
    )
    lowered = steps(Mode.COUNTING, (2, False), (2, False))
    assert candidate(decide(lowered, past(), CONFIG, "s:2", T0 + timedelta(minutes=5)), Mode.COUNTING).stepped == -1


def test_a_known_skill_starts_halfway_up_and_misses_ease_it_one_step() -> None:
    told = Told(id="t1", skill=COUNT, says="can", observer="parent", at=T0)
    k = fold([], G, told=[told])
    halfway = len(rounds.TEMPLATES[Mode.COUNTING].levels) // 2
    assert candidate(decide(k, going(), CONFIG, "s:0", T0), Mode.COUNTING).level == halfway
    missed = past(*[(Mode.MATCHING, False)] * policy.GUARDED)
    eased = candidate(decide(k, missed, CONFIG, "s:1", T0), Mode.COUNTING)
    assert eased.level == halfway - 1
    assert candidate(decide(Knowledge(G), missed, CONFIG, "s:2", T0), Mode.COUNTING).level == 0  # never below 0


def test_a_step_up_is_said_in_the_rationale_and_in_words() -> None:
    k = steps(Mode.COUNTING, (0, True), (0, True), (0, True))
    # Counting is drawn by the uniform share alone here (Give a number, which it opens, is the pick): 1 in about 270
    # from utility@19, whose number kinds share it too, so the seeds go to 2000
    for i in range(2000):
        c = decide(k, going(), CONFIG, f"s:{i}", T0 + timedelta(minutes=5))
        if c.mode == Mode.COUNTING:
            break
    else:
        pytest.fail("counting never drawn")
    assert Why.STEP_UP in c.rationale
    assert "A step harder than last time: numbers to 5, 4 to pick from." in explain(c, {}, CONFIG, 3)
    down = steps(Mode.ORDER, (1, False), (1, False))
    for i in range(2000):
        c = decide(down, going(), CONFIG, f"t:{i}", T0 + timedelta(minutes=5))
        if c.mode == Mode.ORDER:
            break
    else:
        pytest.fail("order never drawn")
    assert Why.STEP_DOWN in c.rationale
    assert "A step easier than last time: 3 numbers to 5." in explain(c, {}, CONFIG, 3)
    assert policy.step_says(None, None) == ""
    assert policy.step_says(Mode.ORDER, 9) == ""


def test_policies_before_steps_lay_out_the_grown_ups_choices() -> None:
    """utility@3 and before had no steps: kept, they still decide with the grown-up's choices, so their logs replay."""
    k = steps(Mode.COUNTING, (0, True), (0, True), (0, True))
    old = policy.kept("utility@3")
    c = decide(k, past(), CONFIG, "s:0", T0 + timedelta(minutes=5), old)
    assert c.policy == "utility@3"
    assert (c.choices, c.level) == (CONFIG.choices, None)
    assert all(x.level is None and x.stepped == 0 for x in c.candidates)
    chose = decide(k, past(), Config(choices=4, tries=0, choice_every=1), "s:1", T0, old)
    assert chose.offers is not None
    assert all((o.choices, o.level) == (4, None) for o in chose.offers)


# Transfer probes (utility@6): a transfer kind is held out until its skill is known in practice, then checked


LATER = T0 + timedelta(hours=1)


def candidate_of(k: Knowledge, mode: Mode, key: str = "s:0") -> policy.Candidate:
    return next(x for x in decide(k, past(started=LATER), CONFIG, key, LATER).candidates if x.mode == mode)


def counted(*answers: tuple[Mode, bool]) -> list[Event]:
    return [event(m, right=r, at=T0 + timedelta(minutes=i)) for i, (m, r) in enumerate(answers)]


def test_a_transfer_kind_is_held_out_until_its_skill_is_known_in_practice_then_checked_until_it_passes() -> None:
    assert candidate_of(Knowledge(G), Mode.WHICH_GROUP).set_aside is SetAside.HELD_OUT  # nothing known yet
    two = fold(counted(*[(Mode.COUNTING, True)] * 2), G)
    assert two.practised[COUNT] == 2
    assert candidate_of(two, Mode.WHICH_GROUP).set_aside is SetAside.HELD_OUT  # not enough practice yet
    known = counted(*[(Mode.COUNTING, True)] * 6)
    k = fold(known, G)
    assert k.p(COUNT) >= policy.MASTERED
    assert k.practised[COUNT] == 6
    due = candidate_of(k, Mode.WHICH_GROUP)
    assert (due.set_aside, due.action, due.probability > 0) == (None, Why.TRANSFER, True)
    # the bonus is what the transfer weight adds
    zero = next(
        x
        for x in decide(
            k, past(started=LATER), CONFIG, "s:0", LATER, policy.Policy(weights=policy.Weights(transfer=0.0))
        ).candidates
        if x.mode == Mode.WHICH_GROUP
    )
    assert due.utility == pytest.approx(zero.utility + POLICY.weights.transfer, abs=1e-5)
    # a miss leaves the check open; two right in a row pass it, and the kind is held out again
    later = T0 + timedelta(minutes=30)
    missed = fold([*known, event(Mode.WHICH_GROUP, right=False, at=later)], G)
    assert missed.transfers[COUNT] == [False]
    assert not missed.transferred(COUNT)
    assert candidate_of(missed, Mode.WHICH_GROUP).action is Why.TRANSFER
    passed = fold([*known, *(event(Mode.WHICH_GROUP, at=later + timedelta(minutes=i)) for i in range(2))], G)
    assert passed.transferred(COUNT)
    assert passed.practised[COUNT] == 6  # a transfer answer is not practice
    assert candidate_of(passed, Mode.WHICH_GROUP).set_aside is SetAside.HELD_OUT


def test_a_transfer_probe_is_drawn_and_says_why_in_words() -> None:
    k = fold(counted(*[(Mode.COUNTING, True)] * 6), G)
    # 1000 seeds: since utility@19 counting also opens More or fewer and Doubles, which share the probe's small chance
    for i in range(1000):
        c = decide(k, past(started=LATER), CONFIG, f"s:{i}", LATER)
        if c.mode == Mode.WHICH_GROUP:
            break
    else:
        pytest.fail("the transfer probe was never drawn")
    assert c.rationale[0] is Why.TRANSFER
    assert c.skill == COUNT
    assert explain(c, TITLES, CONFIG, 3).startswith(
        "Known in its own kind of round, so checked in a new one, to see that it carries over: Count a set of things."
    )
    assert rounds.at_level(Mode(c.mode), c.level or 0, c.seed).mode is Mode.WHICH_GROUP


def test_policies_before_transfer_never_weigh_a_transfer_kind() -> None:
    k = fold(counted(*[(Mode.COUNTING, True)] * 6), G)
    c = decide(k, past(started=LATER), CONFIG, "s:0", LATER, policy.kept("utility@5"))
    assert not {x.mode for x in c.candidates} & set(rounds.HELD_OUT)


# A balance of areas (utility@17, the owner 2026-11-29: "it's now only showing or mostly only showing time/dates
# questions ... need to ensure a balance of Qs").


def test_every_kind_belongs_to_one_of_six_areas() -> None:
    assert policy.area("maths.time.quarter") == "time"
    assert policy.area("maths.geometry.shapes_2d") == "shapes"
    assert policy.area("maths.counting.objects") == "number"
    assert policy.area("literacy.gpc.s") == "letters and sounds"
    assert policy.area("language.vocabulary.receptive") == "words"
    assert policy.area("geography.location.continents") == "geography"
    assert {policy.area(s.primary) for s in model.SHAPES} == {
        "time",
        "shapes",
        "number",
        "letters and sounds",
        "words",
        "geography",
        "science",
        "computing",
        "art",
        "music",
    }


def test_an_area_with_its_share_of_the_last_rounds_waits_while_another_is_open() -> None:
    k = fold([], G, told=started())
    numbers = [(Mode.SAME_NUMBER, True), (Mode.SAME_NUMBER, True)]
    c = decide(k, past(*numbers), CONFIG, "s:0", T0)
    aside = {x.mode for x in c.candidates if x.set_aside is SetAside.AREA_FULL}
    assert aside
    assert all(policy.area(model.SHAPE[m].primary) == "number" for m in aside)
    assert c.mode is not None
    assert policy.area(model.SHAPE[c.mode].primary) != "number"
    # one round of number in the last six is under its share; utility@16 had no balance
    assert not any(x.set_aside is SetAside.AREA_FULL for x in decide(k, past(numbers[0]), CONFIG, "s:0", T0).candidates)
    old = decide(k, past(*numbers), CONFIG, "s:0", T0, policy.kept("utility@16"))
    assert not any(x.set_aside in (SetAside.AREA_FULL, SetAside.NEW_LATELY) for x in old.candidates)


def test_a_full_area_still_plays_when_it_is_the_only_one_open() -> None:
    k = Knowledge(G)  # a new learner: only the first steps open
    only = [x.mode for x in decide(k, past(), CONFIG, "s:0", T0).candidates if x.set_aside is None]
    one = [m for m in only if policy.area(model.SHAPE[m].primary) == policy.area(model.SHAPE[only[0]].primary)]
    restricted = policy._balance(  # pyright: ignore[reportPrivateUsage]
        [x for x in decide(k, past(), CONFIG, "s:0", T0).candidates if x.mode in one],
        [one[0]] * 6,
        k,
    )
    assert all(x.set_aside is None for x in restricted)


def test_a_new_skill_waits_while_the_last_one_introduced_is_still_new() -> None:
    log = [event(Mode.MATCHING, at=T0 + timedelta(minutes=i)) for i in range(policy.PLACING)]
    k = fold(log, G, told=started())
    fresh = next(
        x.mode for x in decide(k, past(started=LATER), CONFIG, "s:0", LATER).candidates if x.action is Why.INTRODUCE
    )
    k.observe(event(fresh, at=LATER))
    c = decide(k, past((fresh, True), started=LATER), CONFIG, "s:1", LATER + timedelta(minutes=1))
    assert {x.action for x in c.candidates if x.set_aside is SetAside.NEW_LATELY} == {Why.INTRODUCE}
    assert c.mode is not None
    assert next(x for x in c.candidates if x.mode == c.mode).action is not Why.INTRODUCE


def test_a_set_the_clock_round_is_guessed_from_its_whole_grid_of_times() -> None:
    """Its tiles are every time the hands can show, not its `choices` (Codex on #79): the engine's chance of a guess,
    the simulated learners' and the recorded attempt's are the same."""
    shape = model.SHAPE[Mode.SET_QUARTERS]
    assert shape.options(2, 0) == len(rounds.at_level(Mode.SET_QUARTERS, 0, 5).options) == 48
    assert shape.options(2) == len(rounds.generate(Mode.SET_QUARTERS, 2, 5).options)
    assert model.SHAPE[Mode.SET_FIVES].options(2, 0) == 144
    assert model.SHAPE[Mode.CLOCK_QUARTERS].options(3, 1) == 3
    assert model.SHAPE[Mode.GIVE].options(4) == 0


FRACTIONS = policy.FRACTION_KINDS


def test_halves_and_quarters_wait_on_what_they_build_on_and_hold_the_clock_quarters_back() -> None:
    """0.35.0: a half of a shape waits on naming shapes, a quarter on a half, an amount on its shape and on giving a
    number, sharing on giving a number; the clock's quarter past and to wait on a quarter of a shape (the owner: halves
    and quarters first). A decision of utility@17 is remade without their skills, and so without that edge."""
    assert "maths.geometry.name_2d" in policy.needs(model.SHAPE[Mode.HALVES], G)
    assert "maths.fractions.half_shape" in policy.needs(model.SHAPE[Mode.QUARTERS], G)
    # Half of an amount only waits on giving a number: the shape helps it (a `facilitates` edge, the owner 2026-12-03,
    # following the research graph) and so is no longer needed to open it.
    assert "maths.cardinality.give_n" in policy.needs(model.SHAPE[Mode.HALF_OF], G)
    assert "maths.fractions.half_shape" not in policy.needs(model.SHAPE[Mode.HALF_OF], G)
    assert "maths.fractions.half_amount" in policy.needs(model.SHAPE[Mode.QUARTER_OF], G)
    assert "maths.cardinality.give_n" in policy.needs(model.SHAPE[Mode.FAIR_SHARE], G)
    for m in (Mode.CLOCK_QUARTERS, Mode.SET_QUARTERS):
        assert "maths.fractions.quarter_shape" in policy.needs(model.SHAPE[m], G), m
        assert "maths.fractions.quarter_shape" not in policy.needs(model.SHAPE[m], G.without(policy.later_skills(17)))
    assert "maths.fractions.quarter_shape" not in policy.needs(model.SHAPE[Mode.CLOCK_HOURS], G)
    # the older graph is the one with no fraction skills or edges at all, not this one with them only dropped: the
    # chain Shapes -> a quarter of a shape -> the clock's quarters leaves the clock no longer needing Shapes (Codex on #80)
    later = policy.later_skills(17)
    direct: dict[str, set[str]] = {}
    for e in content.load().edges:
        if e.relation is Relation.PREREQUISITE_STRONG and later.isdisjoint((e.source, e.target)):
            direct.setdefault(e.target, set()).add(e.source)

    def needs(s: str) -> set[str]:
        return {q for p in direct.get(s, set()) for q in (p, *needs(p))}

    old = G.without(later)
    assert old.skills == tuple(s for s in G.skills if s not in later)
    assert {s: set(old.before[s]) for s in old.skills} == {s: needs(s) & set(old.skills) for s in old.skills}
    assert "maths.geometry.name_2d" not in old.before["maths.time.quarter"]
    assert policy.SKILLS_SINCE[18] == {model.SHAPE[m].primary for m in FRACTIONS}
    assert (
        later
        == policy.SKILLS_SINCE[18]
        | policy.SKILLS_SINCE[19]
        | policy.SKILLS_SINCE[20]
        | policy.SKILLS_SINCE[21]
        | policy.SKILLS_SINCE[22]
        | policy.SKILLS_SINCE[27]
        | policy.SKILLS_SINCE[28]
        | policy.SKILLS_SINCE[29]
        | policy.SKILLS_SINCE[30]
        | policy.SKILLS_SINCE[31]
        | policy.SKILLS_SINCE[32]
        | policy.SKILLS_SINCE[33]
        | policy.SKILLS_SINCE[35]
        | policy.SKILLS_SINCE[36]
        | policy.SKILLS_SINCE[37]
        | policy.SKILLS_SINCE[40]
        | policy.SKILLS_SINCE[41]
        | policy.SKILLS_SINCE[42]
        | policy.SKILLS_SINCE[43]
        | policy.SKILLS_SINCE[44]
        | policy.SKILLS_SINCE[49]
        | policy.SKILLS_SINCE[50]
        | policy.SKILLS_SINCE[52]
        | policy.SKILLS_SINCE[54]
        | policy.SKILLS_SINCE[58]
    )
    assert not policy.OFFERS["utility@17"] & FRACTIONS
    assert policy.OFFERS["utility@18"] >= FRACTIONS
    assert {policy.area(model.SHAPE[m].primary) for m in FRACTIONS} == {"number"}


# ---------------------------------------------------------------------------------------- the pathway (utility@23)
def band_skills(*bands: int) -> list[str]:
    return sorted({s for b in bands for s in pathway.SKILLS[b]})


def test_the_pathway_places_every_practice_kind_once_after_everything_it_waits_on() -> None:
    placed = [m for _, modes in pathway.BANDS for m in modes]
    assert sorted(placed) == sorted(rounds.PRACTICE)  # every practice kind, once, and no transfer kind
    taught = policy.TAUGHT - {"music.pulse.keep"}  # only the retired Tap the beat practised it
    first = {s: min(b for b, skills in enumerate(pathway.SKILLS) if s in skills) for s in taught}
    for m, b in pathway.BAND_OF.items():
        assert all(first[q] <= b for q in policy.needs(model.SHAPE[m], G)), m  # nothing it needs comes later
    assert not any(w in title.lower() for title, _ in pathway.BANDS for w in ("year", "age", "reception", "stage"))


def test_a_band_opens_once_most_of_the_band_before_is_shown() -> None:
    assert pathway.reached(lambda s: False) == 0
    first = sorted(pathway.SKILLS[0])
    assert pathway.reached(lambda s: s in first[:2]) == 0  # two of four: not yet
    assert pathway.reached(lambda s: s in first[:3]) == 1  # three of four
    # judged from the band before only: one first step forgotten closes nothing further on
    second = band_skills(1)
    assert pathway.reached(lambda s: s in second) == 2


def test_the_voice_is_made_one_band_ahead_of_where_a_learner_is_on_the_pathway() -> None:
    """The owner (2026-12-01): clips "made on an as needed basis - ie within a suitable distance of current learners"."""
    new = policy.within_reach(fold([], G))
    assert {Mode.SAME_PICTURE, Mode.COUNTING, Mode.MISSING} <= new  # the first band, and the next one ahead
    assert rounds.TRANSFER[policy.SHAPE[Mode.COUNTING].primary] in new  # and the checks of their skills
    assert Mode.LETTERS not in new
    assert Mode.CLOCK_MINUTES not in new
    further = policy.within_reach(fold([], G, told=started(*band_skills(0, 1, 2, 3))))
    assert {Mode.FIND_COIN, Mode.TURNS} <= further  # band 4 open, band 5 ahead
    assert Mode.CLOCK_MINUTES not in further  # band 6, two away
    assert new < further


def test_a_topic_further_along_the_pathway_waits_even_when_what_it_needs_is_shown() -> None:
    """The owner (2026-11-30): new topics came "irrespective of difficulty". Find the coin needs only a numeral matched,
    but it is in the fifth band, so it waits until the bands before it are mostly shown; utility@22 opened it at once."""
    k = fold([], G, told=started())
    c = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates}
    assert c[Mode.FIND_COIN].set_aside is SetAside.LATER
    old = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0, policy.kept("utility@22")).candidates}
    assert old[Mode.FIND_COIN].set_aside is None
    # with the bands before it shown it opens
    k = fold([], G, told=started(*band_skills(0, 1, 2, 3)))
    c = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates}
    assert c[Mode.FIND_COIN].set_aside is None
    assert c[Mode.TURNS].set_aside in (SetAside.LATER, SetAside.NOT_YET)  # the band after still waits


def test_a_run_mixes_known_topics_in_and_brings_in_few_new_ones_at_once() -> None:
    """The owner (2026-11-30): "the learner should still be getting the old topics and Qs mixed in, even if thought
    ready for newer stuff, dont go full on". After two of the last three rounds on skills not yet shown, the next is on
    one they know; and while three skills are being learnt, no other is introduced."""
    known = band_skills(0, 1)
    answered = [event(Mode.MATCHING, at=T0 - timedelta(minutes=60 - i)) for i in range(12)]

    def learnt(*modes: Mode) -> list[Event]:  # answered half right: being learnt, not shown
        return [
            event(m, right=i % 2 == 0, at=T0 - timedelta(minutes=40 - 8 * j - i))
            for j, m in enumerate(modes)
            for i in range(6)
        ]

    two = [Mode.CAPITALS, Mode.MORE_FEWER]
    k = fold(answered + learnt(*two), G, told=started(*known))
    assert not any(policy._shown(k, model.SHAPE[m].primary) for m in two)  # pyright: ignore[reportPrivateUsage]
    c = decide(k, past(*((m, True) for m in two)), CONFIG, "s:0", T0, policy=policy.kept("utility@57"))
    opened = [x for x in c.candidates if x.set_aside is None]
    assert opened
    assert all(policy._shown(k, x.skill) for x in opened)  # pyright: ignore[reportPrivateUsage]
    assert {x.mode for x in c.candidates if x.set_aside is SetAside.FAMILIAR_DUE} >= set(two)
    # after a round they know, the ones being learnt come back
    c = decide(
        k,
        past((Mode.CAPITALS, True), (Mode.MATCHING, True), (Mode.COUNTING, True)),
        CONFIG,
        "s:1",
        T0,
        policy=policy.kept("utility@57"),
    )
    assert not any(x.set_aside is SetAside.FAMILIAR_DUE for x in c.candidates)
    # two of the last three still being learnt: one they know again
    c = decide(
        k,
        past((Mode.CAPITALS, True), (Mode.MORE_FEWER, True), (Mode.COUNTING, True)),
        CONFIG,
        "s:1",
        T0,
        policy=policy.kept("utility@57"),
    )
    assert any(x.set_aside is SetAside.FAMILIAR_DUE for x in c.candidates)
    # three skills being learnt: nothing new comes in, and those three and the known ones do
    k = fold(answered + learnt(*two, Mode.DOUBLES), G, told=started(*known))
    c = decide(k, past(), CONFIG, "s:2", T0, policy=policy.kept("utility@57"))
    new = [x for x in c.candidates if x.action in (Why.INTRODUCE, Why.PLACEMENT)]
    assert new
    assert all(x.set_aside is not None for x in new)
    assert any(x.set_aside is SetAside.LEARNING_ENOUGH for x in new)
    # Find the number (utility@33) is the third skill being learnt; utility@32 never counted it, remade or not
    k = fold(answered + learnt(*two, Mode.FIND_NUMBER), G, told=started(*known))
    for version, counted in (("utility@34", True), ("utility@33", False)):
        c = decide(k, past(), CONFIG, "s:2", T0, policy.kept(version))
        new = [x for x in c.candidates if x.action in (Why.INTRODUCE, Why.PLACEMENT)]
        assert any(x.set_aside is SetAside.LEARNING_ENOUGH for x in new) is counted
    # utility@22 mixed nothing in
    old = decide(k, past(*((m, True) for m in two)), CONFIG, "s:0", T0, policy.kept("utility@22"))
    assert not any(x.set_aside in (SetAside.FAMILIAR_DUE, SetAside.LEARNING_ENOUGH) for x in old.candidates)


def test_a_strong_simulated_learner_meets_the_topics_in_the_pathways_order() -> None:
    """A quick simulated learner who knows much at the start: each kind it first plays is never more than one band past
    the furthest band of the kinds it has played before, so no topic comes from far along the pathway."""
    rng = random.Random(3)
    sim = simulate.learner(0, G, rng)
    while sim.theta < 0.9:
        sim = simulate.learner(0, G, rng)
    log = simulate.play(sim, G, 6, POLICY)
    furthest = 0
    for e in log:
        b = pathway.BAND_OF.get(Mode(e.mode))
        if b is None:
            continue
        assert b <= furthest + 1, e.mode
        furthest = max(furthest, b)


def test_sound_talk_waits_until_every_sound_has_a_clip() -> None:
    """The owner (2026-11-30): Sound talk said "the first sound in bus" for a sound with no clip, and the answer was
    bus. A kind that says sounds in a row is set aside while any phonics sound has no clip (`Config.unvoiced`,
    utility@23; from utility@24 those kinds are disabled while recordings are prepared)."""
    known = band_skills(0, 1, 2)
    k = fold([], G, told=started(*known))
    p23 = policy.kept("utility@23")
    voiced = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0, policy=p23).candidates}
    assert voiced[Mode.SOUND_TALK].set_aside is None
    silent = CONFIG.model_copy(update={"unvoiced": ["/b/"]})
    c = {x.mode: x for x in decide(k, past(), silent, "s:0", T0, policy=p23).candidates}
    assert c[Mode.SOUND_TALK].set_aside is SetAside.UNVOICED
    assert c[Mode.SOUNDS].set_aside is None  # one sound said three times, described if it must be, still plays


def test_disabled_spoken_phonics_kinds_are_set_aside_and_never_opened() -> None:
    """utility@24: spoken-phoneme kinds (`rounds.DISABLED`) are always set aside and never picked, even when all
    prerequisites are met and all clips exist; starts-with-letter kinds stay open."""
    known = band_skills(0, 1, 2)
    k = fold([], G, told=started(*known))
    c = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates}
    for m in rounds.DISABLED:  # a retired kind has no template left to be a candidate at all
        assert m not in c or (c[m].set_aside is SetAside.DISABLED and c[m].probability == 0.0)
    for m in (Mode.LETTERS, Mode.LISTEN, Mode.SORT_SOUNDS):
        assert c[m].set_aside is None
        assert c[m].probability > 0.0


def test_skills_stranded_in_closed_kinds_do_not_block_every_new_topic() -> None:
    """The live learner (2026-12-09) was shown the same 25 known kinds for weeks: five skills were answered, not shown
    and now in closed kinds (a later band, waiting on a skill the rule itself held back), so "three being learnt" never
    ended and nothing new was introduced. From utility@38 such a skill is not counted; utility@37 still counts it."""
    known = band_skills(0, 1)
    answered = [event(Mode.MATCHING, at=T0 - timedelta(minutes=60 - i)) for i in range(12)]
    closed = (Mode.FIND_COIN, Mode.TURNS, Mode.CLOCK_HOURS)
    stranded = [
        event(m, right=i % 2 == 0, at=T0 - timedelta(minutes=40 - 8 * j - i))
        for j, m in enumerate(closed)
        for i in range(4)
    ]
    k = fold(answered + stranded, G, told=started(*known))
    for version, blocked in (("utility@37", True), ("utility@38", False)):
        c = decide(k, past(), CONFIG, "s:2", T0, policy.kept(version))
        by = {x.mode: x for x in c.candidates}
        assert all(by[m].set_aside in (SetAside.LATER, SetAside.NOT_YET, SetAside.HELD_OUT) for m in closed)
        new = [x for x in c.candidates if x.action in (Why.INTRODUCE, Why.PLACEMENT)]
        assert any(x.set_aside is SetAside.LEARNING_ENOUGH for x in new) is blocked


def test_with_nothing_to_learn_open_new_topics_the_pacing_held_back_come_in() -> None:
    """The owner (2026-12-09): "an overriding variety rule which always allows new ones to be shown". When every kind to
    learn is closed or held back only by the pacing, those held back by the pacing come in (a later band only if it is
    the next one); what a learner must show first stays closed. With one to learn available, nothing is lifted."""
    known = band_skills(0, 1)
    answered = [event(Mode.MATCHING, at=T0 - timedelta(minutes=60 - i)) for i in range(12)]
    k = fold(answered, G, told=started(*known))
    band = pathway.reached(lambda sk: policy._shown(k, sk), 39)  # pyright: ignore[reportPrivateUsage]
    bands = pathway.band_of(39)
    base = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0).candidates if x.mode in bands}
    near = next(m for m, b in bands.items() if b == band + 1 and base[m].action is Why.INTRODUCE)
    far = next(m for m, b in bands.items() if b >= band + 2 and base[m].action is Why.INTRODUCE)
    enough = next(m for m, b in bands.items() if b <= band and base[m].action is Why.INTRODUCE)
    nope = next(m for m in bands if base[m].action is Why.INTRODUCE and m not in (near, far, enough))

    def shaped(**aside: SetAside | None) -> list[policy.Candidate]:
        out = []
        for c in base.values():
            if c.action is Why.INTRODUCE:  # every kind to learn closed unless named
                c = c.model_copy(update={"set_aside": aside.get(str(c.mode), SetAside.HELD_OUT)})
            out.append(c)
        return out

    cands = shaped(**{near.value: SetAside.LATER, far.value: SetAside.LATER, enough.value: SetAside.LEARNING_ENOUGH})
    cands = [c.model_copy(update={"set_aside": SetAside.NOT_YET}) if c.mode == nope else c for c in cands]
    out, freed = policy._variety(cands, band, 39, CONFIG, 0)  # pyright: ignore[reportPrivateUsage]
    assert freed == {near, enough}
    by = {c.mode: c for c in out}
    assert [by[near].set_aside, by[enough].set_aside] == [None, None]
    assert [by[far].set_aside, by[nope].set_aside] == [SetAside.LATER, SetAside.NOT_YET]
    # one to learn available: nothing is lifted
    cands = shaped(**{near.value: SetAside.LATER, enough.value: SetAside.LEARNING_ENOUGH, far.value: None})
    assert policy._variety(cands, band, 39, CONFIG, 0)[1] == frozenset()  # pyright: ignore[reportPrivateUsage]
    # a next-band kind the frustration guard also holds back (masked behind later_on_path) stays closed
    cands = shaped(**{near.value: SetAside.LATER})
    cands = [c.model_copy(update={"p_right": 0.4}) if c.mode == near else c for c in cands]
    assert policy._variety(cands, band, 39, CONFIG, policy.GUARDED)[1] == frozenset()  # pyright: ignore[reportPrivateUsage]
    assert policy._variety(cands, band, 39, CONFIG, 0)[1] == {near}  # pyright: ignore[reportPrivateUsage]


def test_the_variety_override_shows_in_the_decision_and_only_from_utility_39(monkeypatch: pytest.MonkeyPatch) -> None:
    """Through `decide`: with the pacing holding every kind to learn back, utility@39 plays one of them and says so, in a
    round and in each offer of a choice; utility@38 plays a known kind."""
    known = band_skills(0, 1)
    answered = [event(Mode.MATCHING, at=T0 - timedelta(minutes=60 - i)) for i in range(12)]
    k = fold(answered, G, told=started(*known))

    def hold_back(cands: list[policy.Candidate], *_: object) -> list[policy.Candidate]:
        return [
            c.model_copy(update={"set_aside": SetAside.LEARNING_ENOUGH})
            if c.set_aside is None and c.action in policy.LEARNING
            else c
            for c in cands
        ]

    monkeypatch.setattr(policy, "_pathway", hold_back)
    seen = 0
    for n in range(8):
        c39 = decide(k, past(), CONFIG, f"s:{n}", T0, policy=policy.kept("utility@57"))
        c38 = decide(k, past(), CONFIG, f"s:{n}", T0, policy.kept("utility@38"))
        assert Why.VARIETY not in c38.rationale
        assert c38.mode is not None
        assert next(x for x in c38.candidates if x.mode == c38.mode).action not in policy.LEARNING
        picked = next(x for x in c39.candidates if x.mode == c39.mode)
        assert (Why.VARIETY in c39.rationale) is (picked.action in policy.LEARNING)
        seen += Why.VARIETY in c39.rationale
    assert seen
    choosing = CONFIG.model_copy(update={"choice_every": 1})
    c = decide(k, past(), choosing, "s:0", T0, policy=policy.kept("utility@57"))
    if c.offers:
        for o in c.offers:
            action = next(x.action for x in c.candidates if x.mode == o.mode)
            assert (Why.VARIETY in o.rationale) is (action in policy.LEARNING)


# The shared recommender's copy of each decision (engine/shared.py)


def test_each_round_is_copied_to_the_shared_log_with_its_answer_and_replays_there(
    db_session: Session, fox: str
) -> None:
    from strata_python import recommend
    from strata_python.recommend.store import DecisionLog

    from flashtap.learners.models import RECOMMEND

    made = play_session(db_session, fox, Config(choices=3, tries=2, max_rounds=5, break_every=2), T0)
    log = DecisionLog(db_session.get_bind(), RECOMMEND)  # type: ignore[arg-type]
    copied = log.decisions(person=fox)
    rounds_made = [n for n in made if n.action is Action.ROUND]
    assert len(copied) == len(rounds_made) > 0  # breaks and the end choose nothing and are not copied
    for d, n in zip(copied, rounds_made, strict=True):
        assert d.surface == "flashtap:next"
        assert d.person == fox
        assert [o.activity for o in d.offered] == [n.round.mode.value]
        assert d.offered[0].propensity == pytest.approx(n.probability)
        assert sum(c.chance or 0.0 for c in d.candidates) == pytest.approx(1.0)
        assert all(c.own and c.group for c in d.candidates)
        again = recommend.replay(d)
        for a, b in zip(d.candidates, again.candidates, strict=True):
            assert a == b, (a, b)
        assert again == d  # the shared engine's own record of the draw makes it again
    assert {d.snapshot for d in copied} == {f"flashtap-{T0.date().isoformat()}"}  # the day's stamp, written once
    snap = log.latest_snapshot()
    assert snap is not None
    assert snap.data["fitted"] is False
    assert db_session.execute(select(func.count()).select_from(RECOMMEND.snapshots)).scalar() == 1  # written once
    events = log.events()
    assert [e.name for e in events] == ["answered"] * len(rounds_made)
    assert {e.activity for e in events} == {n.round.mode.value for n in rounds_made}
    assert all(e.value in (0.0, 1.0) for e in events)


def test_a_kept_correction_is_logged_beside_each_chance_and_changes_no_pick(
    db_session: Session, fox: str, tmp_path, monkeypatch
) -> None:
    from strata_python.recommend.store import DecisionLog

    from flashtap import settings
    from flashtap.engine import correction
    from flashtap.learners.models import RECOMMEND

    monkeypatch.setattr(settings.SETTINGS, "home", lambda: str(tmp_path))
    kept = correction.Correction(
        id="c1", at=T0 - timedelta(days=1), base=0.8, weights=[1, 1, 0, 0, 0], rows=1, loss=0.1, engine_loss=0.2
    )
    correction.write(kept, tmp_path)
    made = play_session(db_session, fox, Config(choices=3, tries=2, max_rounds=5, break_every=0), T0)
    rounds_made = [n for n in made if n.action is Action.ROUND]
    copied = DecisionLog(db_session.get_bind(), RECOMMEND).decisions(person=fox)  # type: ignore[arg-type]
    assert [d.offered[0].activity for d in copied] == [n.round.mode.value for n in rounds_made]
    assert [d.offered[0].propensity for d in copied] == pytest.approx([n.probability for n in rounds_made])
    for c in (c for d in copied for c in d.candidates):
        assert c.features["correction"] == "c1"
        assert c.features["p_corrected"] > c.features["p_right"]

    # The fit reads the engine's own recorded chance, and only answers received before each decision.
    rows = correction.answers(db_session)
    assert len(rows) == len(rounds_made) > 0
    assert rows[0].every == ()
    assert rows[-1].every == tuple(r.right for r in rows[:-1])
    assert rows[0].p_right in [c.features["p_right"] for c in copied[0].candidates]
    monkeypatch.setattr(correction, "MIN_ROWS", 2)
    monkeypatch.setattr(correction, "_train", lambda xs, ys: [4.0, 1.0, 0.0, 0.0, 0.0])
    (tmp_path / correction.PATH).unlink()
    said = correction.refit(db_session, tmp_path, T0 + timedelta(days=1))
    fitted = correction.read(tmp_path)
    if fitted is not None:
        assert said.startswith(fitted.id)
    else:
        assert said.startswith("kept as before")
    # A correction fitted after a decision is not written into a later copy of it.
    from flashtap.engine import shared

    correction.write(kept.model_copy(update={"at": T0 + timedelta(days=9)}), tmp_path)
    assert shared._form(db_session, fox, T0) is None

    # A correction that cannot be worked out costs only itself: the decision is still copied.
    def broken(*a: object) -> None:
        raise RuntimeError("no correction")

    monkeypatch.setattr(shared, "_form", broken)
    play_session(db_session, fox, Config(choices=3, tries=2, max_rounds=2, break_every=0), T0 + timedelta(days=2))
    after = DecisionLog(db_session.get_bind(), RECOMMEND).decisions(person=fox)  # type: ignore[arg-type]
    assert len(after) > len(copied)


def test_deleting_a_learner_clears_the_shared_log_of_them(db_session: Session, fox: str) -> None:
    from strata_python.recommend.store import DecisionLog

    from flashtap.learners.models import RECOMMEND

    play_session(db_session, fox, Config(choices=3, tries=2, max_rounds=3, break_every=0), T0)
    log = DecisionLog(db_session.get_bind(), RECOMMEND)  # type: ignore[arg-type]
    assert log.decisions(person=fox)
    assert log.events()
    store.delete_learner(db_session, fox)
    assert log.decisions() == []
    assert log.events() == []


def test_a_failure_of_the_shared_log_never_reaches_the_learner(
    db_session: Session, fox: str, monkeypatch, caplog
) -> None:
    from strata_python.recommend.store import DecisionLog

    def broken(*a, **k):
        raise RuntimeError("log down")

    monkeypatch.setattr(DecisionLog, "record", broken)
    monkeypatch.setattr(DecisionLog, "observe", broken)
    made = play_session(db_session, fox, Config(choices=3, tries=2, max_rounds=3, break_every=0), T0)
    assert [n.action for n in made][-1] is Action.END
    assert "could not copy" in caplog.text


def test_a_choice_of_two_is_copied_with_both_offers_its_pick_and_its_answer(db_session: Session, fox: str) -> None:
    from strata_python import recommend
    from strata_python.recommend.store import DecisionLog

    from flashtap.learners.models import RECOMMEND

    config = Config(choices=3, tries=2, max_rounds=6, break_every=0, choice_every=2)
    info = sessions.start(db_session, fox, config, at=T0)
    at = T0
    for seq in range(6):
        n = sessions.next_decision(db_session, info.id, seq, G, TITLES, at=at)
        if n.action is Action.CHOICE:
            break
        answer(db_session, n, fox, right=True, at=at + timedelta(seconds=1))
        at += timedelta(seconds=30)
    assert n.action is Action.CHOICE
    log = DecisionLog(db_session.get_bind(), RECOMMEND)  # type: ignore[arg-type]
    name = f"{info.id}:{n.seq}"
    (d,) = [x for x in log.decisions() if x.id == name]
    assert len(d.offered) == 2
    assert d.presentation == "chosen"
    assert d.offered[0].propensity == pytest.approx(n.probability)
    assert d.offered[1].propensity == 1.0
    assert recommend.replay(d).offered[:1] == d.offered[:1]
    picked = sessions.pick(db_session, info.id, n.seq, 1, TITLES, at=at)  # the second offer
    chosen = str(picked.offers[1].mode)
    assert [(e.name, e.activity, e.value) for e in log.events(name)] == [("picked", chosen, 1.0)]
    answer(db_session, picked, fox, right=False, at=at + timedelta(seconds=2))
    assert [(e.name, e.activity, e.value) for e in log.events(name)][-1] == ("answered", chosen, 0.0)


def test_a_decision_whose_first_copy_failed_is_made_when_it_is_asked_for_again_or_answered(
    db_session: Session, fox: str, monkeypatch
) -> None:
    from strata_python.recommend.store import DecisionLog

    from flashtap.learners.models import RECOMMEND

    real = DecisionLog.record
    calls = {"n": 0}

    def flaky(self, d):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("log down")
        return real(self, d)

    monkeypatch.setattr(DecisionLog, "record", flaky)
    info = sessions.start(db_session, fox, Config(choices=3, tries=2, max_rounds=4, break_every=0), T0)
    n = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    log = DecisionLog(db_session.get_bind(), RECOMMEND)  # type: ignore[arg-type]
    assert log.decisions() == []  # the first copy failed
    sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)  # the same request again
    assert [d.id for d in log.decisions()] == [f"{info.id}:0"]
    assert n.action is Action.ROUND


def test_an_answer_finds_or_makes_the_copy_of_its_decision(db_session: Session, fox: str, monkeypatch) -> None:
    from strata_python.recommend.store import DecisionLog

    from flashtap.learners.models import RECOMMEND

    real = DecisionLog.record
    calls = {"n": 0}

    def flaky(self, d):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("log down")
        return real(self, d)

    monkeypatch.setattr(DecisionLog, "record", flaky)
    info = sessions.start(db_session, fox, Config(choices=3, tries=2, max_rounds=4, break_every=0), T0)
    n = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    log = DecisionLog(db_session.get_bind(), RECOMMEND)  # type: ignore[arg-type]
    assert log.decisions() == []  # the first copy failed
    answer(db_session, n, fox, right=True, at=T0 + timedelta(seconds=1))  # not asked for again: the answer makes it
    assert [d.id for d in log.decisions()] == [f"{info.id}:0"]
    assert [(e.name, e.value) for e in log.events()] == [("answered", 1.0)]


def test_a_struck_answer_is_marked_struck_in_the_shared_log(db_session: Session, fox: str) -> None:
    from strata_python.recommend.store import DecisionLog

    from flashtap.learners.models import RECOMMEND

    made = play_session(db_session, fox, Config(choices=3, tries=2, max_rounds=2, break_every=0), T0)
    first = store.events(db_session, fox)[0]
    store.strike(db_session, first.event_id, "someone else was playing", at=T0 + timedelta(days=1))
    store.strike(db_session, first.event_id, "twice", at=T0 + timedelta(days=1))  # a second strike adds nothing
    events = DecisionLog(db_session.get_bind(), RECOMMEND).events()  # type: ignore[arg-type]
    assert [e.name for e in events if e.name == "struck"] == ["struck"]
    assert len([e for e in events if e.name == "answered"]) == len([n for n in made if n.action is Action.ROUND])


def test_if_the_shared_log_cannot_be_cleared_the_learner_is_not_deleted(
    db_session: Session, fox: str, monkeypatch
) -> None:
    from flashtap.engine import shared

    play_session(db_session, fox, Config(choices=3, tries=2, max_rounds=2, break_every=0), T0)

    def broken(db, learner_id):
        raise RuntimeError("log down")

    monkeypatch.setattr(shared, "forget", broken)
    with pytest.raises(RuntimeError, match="log down"):
        store.delete_learner(db_session, fox)
    db_session.rollback()
    assert store.get_learner(db_session, fox) is not None
    assert store.events(db_session, fox)
    assert store.decisions(db_session, fox)


def test_the_five_held_back_story_kinds_are_set_aside_to_utility_55_and_open_at_56() -> None:
    """A replay of utility@30 to @55 keeps the scene, cause, comparison, sum and difference set aside; utility@56 opens them."""
    known = band_skills(*range(len(pathway.SKILLS)))
    k = fold([], G, told=started(*known))
    old = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0, policy=policy.kept("utility@55")).candidates}
    new = {x.mode: x for x in decide(k, past(), CONFIG, "s:0", T0, policy=policy.kept("utility@59")).candidates}
    for m in policy.STORY_HELD_KINDS:
        assert old[m].set_aside is SetAside.DISABLED
        assert old[m].probability == 0.0
        assert new[m].set_aside is not SetAside.DISABLED


def _utility59_scene():
    """A learner placed on the first bands, two kinds being learnt and half right, as the mix test above sets up."""
    known = band_skills(0, 1)
    answered = [event(Mode.MATCHING, at=T0 - timedelta(minutes=60 - i)) for i in range(12)]
    learnt = [
        event(m, right=i % 2 == 0, at=T0 - timedelta(minutes=40 - 8 * j - i))
        for j, m in enumerate((Mode.CAPITALS, Mode.MORE_FEWER, Mode.DOUBLES))
        for i in range(6)
    ]
    return fold(answered + learnt, G, told=started(*known))


def test_utility_59_has_no_learning_enough_and_replays_58_and_before() -> None:
    """The owner (2026-12-15): a skill sitting at about 55% counted as "being learnt" and held every new kind back."""
    k = _utility59_scene()
    played = past(*((m, True) for m in (Mode.CAPITALS, Mode.MORE_FEWER, Mode.CAPITALS)))
    old = decide(k, played, CONFIG, "s:0", T0, policy=policy.kept("utility@57"))
    new = decide(k, played, CONFIG, "s:0", T0, policy=policy.kept("utility@59"))
    assert any(x.set_aside is SetAside.LEARNING_ENOUGH for x in old.candidates)
    assert not any(x.set_aside is SetAside.LEARNING_ENOUGH for x in new.candidates)
    assert new.policy == "utility@59"


def test_a_kind_with_two_of_the_last_six_rounds_waits_while_another_is_open() -> None:
    k = _utility59_scene()
    c = decide(k, past(), CONFIG, "s:0", T0)
    open_ = [x for x in c.candidates if x.set_aside is None]
    assert len(open_) >= 2
    first, other = open_[0].mode, open_[1].mode
    held = policy._kinds(open_, [first, other, first], k)  # pyright: ignore[reportPrivateUsage]
    assert next(x for x in held if x.mode == first).set_aside is SetAside.KIND_FULL
    assert next(x for x in held if x.mode == other).set_aside is None
    assert policy._kinds(open_, [first, other], k) == open_  # pyright: ignore[reportPrivateUsage]
    only = [x for x in open_ if x.mode == first]
    assert policy._kinds(only, [first, first], k) == only  # nothing else open: the cap never leaves no round  # pyright: ignore[reportPrivateUsage]


def test_every_fourth_round_is_a_kind_never_given_while_one_is_open() -> None:
    k = _utility59_scene()
    seen = set(k.stairs)
    c = decide(k, past(*((Mode.MATCHING, True) for _ in range(3))), CONFIG, "s:0", T0)
    unseen = {x.mode for x in c.candidates if x.mode not in seen and x.set_aside is None}
    assert unseen
    assert c.mode in unseen  # the turn goes to a kind they have not met
    others = [x for x in c.candidates if x.mode in seen and x.mode != c.mode]
    assert all(x.set_aside is not None for x in others)
    quiet = decide(k, past(*((Mode.MATCHING, True) for _ in range(2))), CONFIG, "s:0", T0)
    assert not any(x.set_aside is SetAside.COVERAGE for x in quiet.candidates)  # not the fourth round
    assert policy.kept("utility@57").version == 57
    old = decide(
        k, past(*((Mode.MATCHING, True) for _ in range(3))), CONFIG, "s:0", T0, policy=policy.kept("utility@57")
    )
    assert not any(x.set_aside is SetAside.COVERAGE for x in old.candidates)


def test_the_chance_of_a_taste_of_a_harder_band_follows_the_results_on_harder_kinds() -> None:
    k = _utility59_scene()
    band = pathway.reached(lambda s: policy._shown(k, s), 59)  # pyright: ignore[reportPrivateUsage]
    base = policy.taste_chance(k, band, 59)
    assert policy.STRETCH_MIN <= base <= policy.STRETCH_MAX
    above = next(m for m, b in pathway.band_of(59).items() if b > band)
    skill = model.SHAPE[above].primary
    right = fold([event(above, at=T0 - timedelta(minutes=i)) for i in range(10)], G, told=started(*band_skills(0, 1)))
    wrong = fold(
        [event(above, right=False, at=T0 - timedelta(minutes=i)) for i in range(10)],
        G,
        told=started(*band_skills(0, 1)),
    )
    assert right.state(skill).own == wrong.state(skill).own == 10
    assert policy.taste_chance(right, band, 59) > base > policy.taste_chance(wrong, band, 59)


def test_misses_in_one_kind_cost_its_utility_even_when_retries_break_the_streak() -> None:
    """The guard needed misses in a row; a first try missed and a retry right never made a row (the owner, 2026-12-15)."""
    k = _utility59_scene()
    missed = [(Mode.CAPITALS, False), (Mode.MATCHING, True), (Mode.CAPITALS, False), (Mode.MATCHING, True)]
    base = decide(k, past(), CONFIG, "s:0", T0)
    after = decide(k, past(*missed), CONFIG, "s:0", T0)
    cap = lambda c: next(x for x in c.candidates if x.mode == Mode.CAPITALS)  # noqa: E731
    assert cap(after).set_aside is not SetAside.FRUSTRATION  # no streak, no guard
    assert cap(after).utility < cap(base).utility
    old = decide(k, past(*missed), CONFIG, "s:0", T0, policy=policy.kept("utility@57"))
    assert cap(old).utility > cap(after).utility - 1.0  # the older rule had no such penalty


def test_a_taste_lifts_the_lowest_closed_band_and_not_while_placing_or_missing() -> None:
    k = _utility59_scene()
    band = pathway.reached(lambda s: policy._shown(k, s), 59)  # pyright: ignore[reportPrivateUsage]
    found = None
    for n in range(400):  # a draw below the taste chance: about one in six
        c = decide(k, past(), CONFIG, f"s:{n}", T0)
        if Why.TASTE in c.rationale:
            found = c
            break
    assert found is not None
    pick = next(x for x in found.candidates if x.mode == found.mode)
    assert pathway.band_of(59).get(found.mode, 0) > band
    assert found.mode not in k.stairs
    assert pick.set_aside is None
    mode_values = {m.value for m in Mode}
    assert all(
        x.set_aside is not None
        for x in found.candidates
        if x.mode != found.mode and x.mode in mode_values and pathway.band_of(59).get(Mode(x.mode), 0) <= band
    )
    lows = {pathway.band_of(59).get(x.mode, 0) for x in found.candidates if x.set_aside is None}
    assert len(lows) == 1  # only the lowest closed band came in
    # a learner still being placed, or one missing twice in a row, is never given one
    fresh = Knowledge(G)
    assert not any(Why.TASTE in decide(fresh, past(), CONFIG, f"s:{n}", T0).rationale for n in range(200))
    two = past((Mode.CAPITALS, False), (Mode.MORE_FEWER, False))
    assert not any(Why.TASTE in decide(k, two, CONFIG, f"s:{n}", T0).rationale for n in range(200))
    assert not any(
        Why.TASTE in decide(k, past(), CONFIG, f"s:{n}", T0, policy=policy.kept("utility@57")).rationale
        for n in range(200)
    )


def test_a_night_is_never_narrowed_to_a_taste_of_a_harder_band() -> None:
    k = _utility59_scene()
    key = next(f"s:{n}" for n in range(400) if Why.TASTE in decide(k, past(), CONFIG, f"s:{n}", T0).rationale)
    one, night = decide(k, past(), CONFIG, key, T0), decide(k, past(), CONFIG, key, T0, taste=False)

    def reasons(c: Any, why: SetAside) -> set[str]:
        return {x.mode for x in c.candidates if x.set_aside is why}

    narrowed = reasons(one, SetAside.STRETCH_OTHER)
    assert narrowed
    assert not reasons(night, SetAside.STRETCH_OTHER)
    assert narrowed <= {x.mode for x in night.candidates if x.set_aside is None}
    assert Why.TASTE not in night.rationale


def test_a_probe_at_a_step_only_a_stored_revision_has_is_left_unsearched() -> None:
    tpl = native_body.load_active_runtime_templates()[Mode.COUNTING.value]
    last = len(rounds.TEMPLATES[Mode.COUNTING].levels)
    longer = replace(tpl, spec=tpl.spec.model_copy(update={"steps": [*tpl.spec.steps, tpl.spec.steps[-1]]}))
    c = next(x for x in decide(Knowledge(G), past(), CONFIG, "s:0", T0).candidates if x.mode == Mode.COUNTING)
    asked = c.model_copy(update={"level": last, "probe": "any"})
    o = template_policy._offer_for(asked, longer, CONFIG, 7, 0, 1.0, "s:0", False, None)  # pyright: ignore[reportPrivateUsage]
    assert (o.level, o.seed, o.probe) == (last, 7, None)


def test_a_draft_on_watch_does_not_lower_the_band_a_learner_has_reached() -> None:
    k = _utility59_scene()
    catalog = native_body.load_active_runtime_templates()
    fresh = [t for t in catalog.values() if t.role != "transfer" and not k.state(t.pack_primary_skill).seen][:40]
    first = {t.id for t in fresh}

    def later(status: str) -> set[str]:
        """The kinds too far up the path when forty never met are of the first band and at `status`."""
        moved = {
            i: replace(t, status=status, spec=_in_first_band(t.spec)) if i in first else t for i, t in catalog.items()
        }
        c = decide(k, past(), CONFIG, "s:0", T0, templates=moved, taste=False)
        return {x.mode for x in c.candidates if x.set_aside is SetAside.LATER}

    assert later(marks.WEIGHED) == later("draft")
    assert later("live") - later("draft")  # once they are live they are part of the path, and hold the learner back


def _in_first_band(spec: Any) -> Any:
    return spec.model_copy(update={"scheduling": spec.scheduling.model_copy(update={"band_override": "L0.1"})})


def test_nothing_decided_means_every_kind_is_live(db_session: Session) -> None:
    assert kindstatus.live_modes(db_session) is None
    assert {x.status for x in kindstatus.statuses(db_session)} == {"live"}


def test_the_first_change_settles_the_others_as_live_and_a_later_kind_is_a_draft(db_session: Session) -> None:
    kindstatus.set_status(db_session, [Mode.COUNTING], "draft", "being reviewed")
    live = kindstatus.live_modes(db_session)
    assert live is not None
    assert Mode.COUNTING.value not in live
    assert len(live) == len(rounds.TEMPLATES) - 1
    kindstatus.set_status(db_session, [Mode.COUNTING], "live")
    assert Mode.COUNTING.value in (kindstatus.live_modes(db_session) or [])


def test_seed_makes_live_only_the_kinds_with_five_right_answers_and_never_a_story_or_lesson(
    db_session: Session, fox: str
) -> None:
    at = T0
    info = sessions.start(db_session, fox, CONFIG, at=at)
    for seq in range(14):
        n = sessions.next_decision(db_session, info.id, seq, G, {}, at=at)
        if n.action is Action.ROUND:
            answer(db_session, n, fox, right=True, at=at + timedelta(seconds=1))
        at += timedelta(seconds=30)
    live, draft = kindstatus.seed(db_session, 1)
    assert live >= 1
    assert live + draft == len(rounds.TEMPLATES)
    marked = kindstatus.live_modes(db_session) or []
    assert marked
    assert not any(m.startswith(("story_", "lesson_")) for m in marked)
    assert all(x.right >= 1 for x in kindstatus.statuses(db_session) if x.status == "live")


def test_a_draft_kind_is_never_chosen_and_says_so() -> None:
    k = Knowledge(G)
    live = [Mode.MATCHING.value, Mode.SAME_PICTURE.value, Mode.SAME_COLOUR.value]
    config = Config(choices=CONFIG.choices, tries=CONFIG.tries, live=live)
    for n in range(40):
        c = decide(k, past(), config, f"s:{n}", T0)
        assert c.mode is not None
        assert c.mode in live
    drafts = [x for x in decide(k, past(), config, "s:0", T0).candidates if x.mode not in live]
    assert drafts
    assert all(x.set_aside is SetAside.DRAFT and x.probability == 0 for x in drafts)


def test_an_older_policy_ignores_the_live_kinds_and_none_means_all() -> None:
    k = Knowledge(G)
    config = Config(choices=CONFIG.choices, tries=CONFIG.tries, live=[Mode.MATCHING.value])
    old = decide(k, past(), config, "s:0", T0, policy=policy.kept("utility@60"))
    assert not any(x.set_aside is SetAside.DRAFT for x in old.candidates)
    new = decide(k, past(), CONFIG, "s:0", T0)
    # Dynamic lesson overlay templates stay `draft` in the unseeded fallback until reviewed/published.
    assert not any(x.set_aside is SetAside.DRAFT for x in new.candidates if not x.mode.startswith("lesson_"))


def test_a_kind_that_cannot_be_built_is_skipped_for_the_session_and_the_session_goes_on(
    db_session: Session, fox: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One broken kind used to end the session at its first pick (an insert or a build that failed); now it is logged,
    set aside as disabled for the rest of the session, and the next kind is decided in its place."""
    real = sessions._out
    failing: list[str] = []

    def broken(db: Session, d: policy.Logged, *a: Any, **kw: Any) -> Any:
        if d.mode is not None and not failing:
            failing.append(d.mode)  # the first kind a decision picks breaks
        if d.mode is not None and d.mode == failing[0]:
            raise ValueError("this kind cannot be built")
        return real(db, d, *a, **kw)

    monkeypatch.setattr(sessions, "_out", broken)
    info = sessions.start(db_session, fox, CONFIG, at=T0)
    got: list[sessions.Next] = []
    at = T0
    for seq in range(10):
        n = sessions.next_decision(db_session, info.id, seq, G, TITLES, at=at)
        got.append(n)
        if n.action is Action.ROUND:
            answer(db_session, n, fox, right=True, at=at + timedelta(seconds=1))
        at += timedelta(seconds=30)
    played = [n for n in got if n.action is Action.ROUND]
    assert len(got) == 10  # the session did not stop
    assert played
    assert all(n.round is not None and n.round.mode is not failing[0] for n in played)
    stored = db_session.get(Sitting, info.id)
    assert stored is not None
    assert stored.config is not None
    assert stored.config["broken"] == [failing[0]]


def test_the_last_live_kind_cannot_be_drafted_and_a_seed_must_leave_one(db_session: Session) -> None:
    kindstatus.set_status(db_session, [m for m in rounds.TEMPLATES if m is not Mode.COUNTING], "draft")
    with pytest.raises(ValueError, match="stay live"):
        kindstatus.set_status(db_session, [Mode.COUNTING], "draft")
    assert kindstatus.live_modes(db_session) == [Mode.COUNTING.value]
    with pytest.raises(ValueError, match="nothing live"):
        kindstatus.seed(db_session, 10_000)


def test_the_right_answers_that_make_a_kind_live_skip_the_ones_a_grown_up_struck(db_session: Session, fox: str) -> None:
    info = sessions.start(db_session, fox, CONFIG, at=T0)
    n = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    first = answer(db_session, n, fox, right=True, at=T0 + timedelta(seconds=1))
    assert n.round is not None
    mode = n.round.mode
    assert next(x for x in kindstatus.statuses(db_session) if x.mode is mode).right == 1
    store.strike(db_session, first.event_id, "someone else was playing", at=T0 + timedelta(days=1))
    assert next(x for x in kindstatus.statuses(db_session) if x.mode is mode).right == 0


def test_a_round_missing_a_picture_sets_its_kind_aside_then_is_shown_anyway(
    db_session: Session, fox: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every kind is short, so three are set aside and the fourth is given out with the bundled drawings."""
    monkeypatch.setattr(sessions.ready, "complete", lambda shown: False)
    info = sessions.start(db_session, fox, CONFIG, at=T0)
    n = sessions.next_decision(db_session, info.id, 0, G, TITLES, at=T0)
    assert n.action is Action.ROUND
    stored = db_session.get(Sitting, info.id)
    assert stored is not None
    assert len(stored.config["broken"]) == sessions.MAX_SKIPS


def test_a_choice_whose_offer_cannot_be_built_names_that_kind_to_skip(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A choice of two has no mode of its own: the offer that fails to build alone is the kind to skip, and one already
    skipped is not named again."""
    config = CONFIG.model_copy(update={"choice_every": 1})
    k = Knowledge(G)
    c = next(
        x
        for n in range(200)
        if (x := decide(k, past(*((Mode.COUNTING, True),) * 3), config, f"s:{n}", T0)).action is Action.CHOICE
    )
    assert c.offers
    bad = c.offers[0].mode
    real = sessions._build_for  # pyright: ignore[reportPrivateUsage]

    def broken(
        db: Session,
        mode: str,
        choices: int,
        seed: int | None,
        version: int | None,
        content: dict[str, int] | None,
        level: int | None,
        cfg: Config,
        template_id: str | None = None,
    ) -> Any:
        if mode == bad:
            raise ValueError("cannot build")
        return real(db, mode, choices, seed, version, content, level, cfg, template_id)

    monkeypatch.setattr(sessions, "_build_for", broken)
    assert sessions._unbuildable(db_session, c, config) == [str(bad)]  # pyright: ignore[reportPrivateUsage]
    skipped = config.model_copy(update={"broken": [str(bad)]})
    assert sessions._unbuildable(db_session, c, skipped) == []  # pyright: ignore[reportPrivateUsage]


def test_a_journey_is_planned_with_the_live_kinds() -> None:
    from flashtap.player import journey

    assert journey.config().live is None
    assert journey.config([Mode.MATCHING.value]).live == [Mode.MATCHING.value]


def test_a_kind_for_review_shows_its_steps_skills_and_how_each_step_has_gone(db_session: Session, fox: str) -> None:
    play_session(db_session, fox, Config(choices=3, tries=2, max_rounds=10, break_every=0), T0, rights=1.0)
    played = {x.mode: x for x in kindstatus.statuses(db_session)}
    mode = next(m for m, x in played.items() if x.played)
    d = kindstatus.detail(db_session, mode)
    assert d.name == rounds.TEMPLATES[mode].name
    assert [s.level for s in d.steps] == list(range(len(rounds.TEMPLATES[mode].levels)))
    assert d.played == played[mode].played
    assert d.played >= sum(s.played for s in d.steps)
    assert d.learners == 1
    assert d.first_played is not None
    assert d.last_played is not None
    assert d.by_engine == d.played
    assert d.by_hand == 0
    assert d.skills
    assert all(s.mean_tries is None for s in d.steps if not s.played)
    unplayed = next(m for m, x in played.items() if not x.played)
    blank = kindstatus.detail(db_session, unplayed)
    assert (blank.played, blank.learners, blank.first_played, blank.last_played) == (0, 0, None, None)
    with pytest.raises(ValueError, match="not a kind of round"):
        kindstatus.detail(db_session, Mode.MIXED)


def test_the_days_stamp_is_written_once_even_out_of_order_and_a_failure_leaves_none(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import timedelta

    from flashtap.engine import shared
    from flashtap.learners.models import RECOMMEND

    assert shared.stamp(db_session, "utility@61", T0) == f"flashtap-{T0.date().isoformat()}"
    yesterday = shared.stamp(db_session, "utility@61", T0 - timedelta(days=1))
    assert (
        shared.stamp(db_session, "utility@61", T0) == f"flashtap-{T0.date().isoformat()}"
    )  # not rewritten after a copy of an earlier day
    assert yesterday
    assert db_session.execute(select(func.count()).select_from(RECOMMEND.snapshots)).scalar() == 2

    def broken(self, *a, **k):
        raise RuntimeError("no")

    monkeypatch.setattr(shared.DecisionLog, "save_snapshot", broken)
    assert shared.stamp(db_session, "utility@61", T0) is None


_SCOPED_MODES = [m for m in Mode if m is not Mode.MIXED and not m.value.startswith("lesson_")]


def _engine_specs():
    from tests import _synthetic as syn

    return syn.synthetic_templates_for_modes(_SCOPED_MODES)


_ENGINE_SPECS = _engine_specs()


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    with (
        native_body.use_template_specs(_ENGINE_SPECS),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        yield


@pytest.fixture(autouse=True)
def _seed_engine_db(request: pytest.FixtureRequest) -> None:
    if "db_session" in request.fixturenames:
        from tests import _synthetic as syn

        db_session = request.getfixturevalue("db_session")
        syn.seed_synthetic_db(
            db_session.get_bind(),
            templates=list(_ENGINE_SPECS.values()),
            live_ids=list(_ENGINE_SPECS),
            include_overlays=False,
        )

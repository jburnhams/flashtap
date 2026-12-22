"""Longer runs when a run is going well (engine/pace.py, utility@11): the usual from a learner's own earlier
sessions, how much a run is stretched against it, and the engine's breaks and end moving with it, replayed exactly."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from flashtap.engine import model, pace, policy, replay, sessions
from flashtap.engine.model import Knowledge
from flashtap.engine.pace import LONGEST, RUN_MIN, Usual, length, stretch, usual
from flashtap.engine.policy import Action, Config, Past, Why, decide, explain
from flashtap.learners import store
from flashtap.learners.evidence import Event, SkillUse
from flashtap.learners.fluency import AWAY
from flashtap.mechanics import Mode

T0 = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
G = model.graph()
USUAL = Usual(seconds=6.0, right=0.7, runs=5)


def event(session: str, at: datetime, *, right: bool = True, seconds: float = 6.0, struck: str | None = None) -> Event:
    shape = model.SHAPE[Mode.MATCHING]
    return Event(
        event_id=uuid.uuid4().hex,
        session_id=session,
        mode=Mode.MATCHING.value,
        version=shape.version,
        choices=4,
        seed=1,
        mechanic=shape.mechanic.value,
        options=shape.options(4),
        skills=[SkillUse(skill=s, role=r) for s, r in shape.roles],
        asked="next",
        presented_at=at,
        answered_at=at + timedelta(seconds=seconds),
        first_answer={},
        first_correct=right,
        tries=1,
        outcome="right",
        struck=struck,
    )


def sessions_of(n: int, answers: int, right_every: int = 10, seconds: float = 6.0) -> list[Event]:
    """`n` earlier sessions of `answers` first answers each, all right but every `right_every`th."""
    out: list[Event] = []
    for s in range(n):
        for i in range(answers):
            at = T0 + timedelta(days=s, seconds=30 * i)
            out.append(event(f"old{s}", at, right=(i + 1) % right_every != 0, seconds=seconds))
    return out


# The usual


def test_there_is_no_usual_until_enough_earlier_runs() -> None:
    assert usual([], "now") is None
    assert usual(sessions_of(2, 10), "now") is None
    assert usual(sessions_of(3, RUN_MIN - 1), "now") is None  # sessions too short to count as runs
    u = usual(sessions_of(3, 10), "now")
    assert u == Usual(seconds=6.0, right=0.9, runs=3)


def test_the_usual_leaves_out_this_session_struck_answers_and_pauses() -> None:
    log = sessions_of(3, 10)
    later = T0 + timedelta(days=9)
    log += [event("now", later + timedelta(seconds=i), right=False, seconds=1.0) for i in range(10)]
    log += [event("old0", later, right=False, seconds=1.0, struck="not them")]
    log += [event("old1", later, seconds=AWAY + 1)]  # a pause: counted right, but not timed
    u = usual(log, "now")
    assert u is not None
    assert u.seconds == 6.0
    assert u.right == (0.9 + (9 + 1) / 11 + 0.9) / 3  # old1 gained one right answer


def test_the_usual_follows_the_latest_runs() -> None:
    """It adjusts itself: only the latest RECENT_RUNS sessions count, so a learner who has got quicker has a quicker usual."""
    slow = sessions_of(pace.RECENT_RUNS, 10, seconds=9.0)
    quick = [
        event(f"new{s}", T0 + timedelta(days=40 + s, seconds=30 * i), seconds=3.0)
        for s in range(pace.RECENT_RUNS)
        for i in range(10)
    ]
    u = usual(slow + quick, "now")
    assert u is not None
    assert (u.seconds, u.right, u.runs) == (3.0, 1.0, pace.RECENT_RUNS)


# A run against it


def test_a_run_better_on_both_is_stretched_in_proportion_up_to_twice() -> None:
    assert stretch([True] * 9 + [False], [6.0] * 10, USUAL) == 0.9 / 0.7
    assert stretch([True] * 10, [5.0] * 10, USUAL) == min(LONGEST, (1 / 0.7) * (6 / 5))
    assert stretch([True] * 10, [2.0] * 10, USUAL) == LONGEST
    assert stretch([True] * 7 + [False] * 3, [6.0] * 10, USUAL) == 1.0  # no better: as it was set


def test_a_run_worse_on_either_or_too_short_or_with_no_usual_is_not_stretched() -> None:
    assert stretch([True] * 10, [7.0] * 10, USUAL) == 1.0  # all right but slower
    assert stretch([True] * 5 + [False] * 5, [2.0] * 10, USUAL) == 1.0  # quick but missing
    assert stretch([True] * (RUN_MIN - 1), [2.0] * (RUN_MIN - 1), USUAL) == 1.0
    assert stretch([True] * 10, [2.0] * 10, None) == 1.0
    assert stretch([True] * 10, [AWAY + 1] * 10, USUAL) == 1.0  # every answer a pause: no time to compare
    assert stretch([True] * 10, [2.0] * 10, Usual(seconds=6.0, right=0.0, runs=3)) == LONGEST


def test_a_length_is_whole_rounds_never_below_its_set_length() -> None:
    assert (length(10, 1.0), length(10, 1.29), length(10, 2.0), length(10, 0.5), length(3, 1.4)) == (10, 12, 20, 10, 4)


# The policy


def past(answers: list[bool], seconds: float, *, breaks: tuple[int, ...] = (), u: Usual | None = USUAL) -> Past:
    decisions: list[tuple[Action, Mode | None]] = []
    for i in range(len(answers)):
        if i in breaks:
            decisions.append((Action.BREAK, None))
        decisions.append((Action.ROUND, Mode.MATCHING))
    return Past(
        started=T0,
        decisions=decisions,
        answers=[(Mode.MATCHING, r) for r in answers],
        seconds=[seconds] * len(answers),
        usual=u,
    )


CONFIG = Config(choices=4, tries=0, max_rounds=20, break_every=10)


def test_a_run_going_well_plays_past_its_break_and_says_why() -> None:
    k = Knowledge(G)
    c = decide(k, past([True] * 10, 4.0), CONFIG, "s:10", T0)
    assert c.action is Action.ROUND
    assert c.rationale[-1] is Why.LONGER
    assert explain(c, {}, CONFIG, 10).endswith("Going better than usual, so this run is longer.")
    # (1/0.7) * (6/4) is past 2: the break comes at twice its set length
    c = decide(k, past([True] * 20, 4.0), Config(choices=4, tries=0, max_rounds=40, break_every=10), "s:20", T0)
    assert (c.action, c.rationale) == (Action.BREAK, [Why.BREAK_DUE, Why.LONGER])
    assert explain(c, {}, CONFIG, 20) == "20 rounds played so far. It went better than usual, so it ran longer."


def test_a_run_that_turns_stops_at_once_and_a_usual_run_stops_where_set() -> None:
    k = Knowledge(G)
    going = [True] * 10 + [False, True]
    c = decide(k, past(going, 4.0), CONFIG, "s:12", T0)  # 11 of 12, quicker than usual: still on
    assert c.action is Action.ROUND
    assert c.rationale[-1] is Why.LONGER
    turned = [True] * 6 + [
        False,
        True,
        False,
        True,
        False,
        True,
        False,
        False,
    ]  # 9 of 14: below the usual share, so it stops
    c = decide(k, past(turned, 4.0), CONFIG, "s:14", T0)
    assert (c.action, c.rationale) == (Action.BREAK, [Why.BREAK_DUE])
    c = decide(k, past([True] * 12, 6.5), CONFIG, "s:12", T0)  # all right but slower than usual
    assert (c.action, c.rationale) == (Action.BREAK, [Why.BREAK_DUE])
    usual_run = [True, True, False] * 3 + [True]  # 7 of 10, as quick as usual
    c = decide(k, past(usual_run, 6.0), CONFIG, "s:10", T0)
    assert (c.action, c.rationale) == (Action.BREAK, [Why.BREAK_DUE])
    c = decide(k, past([True] * 10, 4.0, u=None), CONFIG, "s:10", T0)  # no usual yet
    assert (c.action, c.rationale) == (Action.BREAK, [Why.BREAK_DUE])


def test_the_session_end_stretches_too_and_the_frustration_break_and_minutes_do_not() -> None:
    k = Knowledge(G)
    no_breaks = Config(choices=4, tries=0, max_rounds=10, break_every=0)
    c = decide(k, past([True] * 10, 4.0), no_breaks, "s:10", T0)
    assert c.action is Action.ROUND
    assert Why.LONGER in c.rationale
    c = decide(k, past([True] * 20, 4.0), no_breaks, "s:20", T0)
    assert (c.action, c.rationale) == (Action.END, [Why.CAP_ROUNDS, Why.LONGER])
    assert (
        explain(c, {}, no_breaks, 20) == "A session is 10 rounds at most. It went better than usual, so it ran longer."
    )
    missed = past([True] * 12 + [False] * 3, 2.0)  # still far better than usual over the run, but three missed running
    c = decide(k, missed, Config(choices=4, tries=0, max_rounds=40, break_every=10), "s:15", T0)
    assert (c.action, c.rationale) == (Action.BREAK, [Why.FRUSTRATION])
    c = decide(k, past([True] * 10, 4.0), no_breaks, "s:10", T0 + timedelta(minutes=15))
    assert (c.action, c.rationale) == (Action.END, [Why.CAP_MINUTES])


def test_a_break_starts_a_new_run_and_utility_10_stops_where_set() -> None:
    k = Knowledge(G)
    after = past([False] * 10 + [True] * 10, 4.0, breaks=(10,))
    c = decide(k, after, CONFIG, "s:21", T0)  # the second run is going well, the session as a whole is not
    assert (c.action, c.rationale) == (Action.END, [Why.CAP_ROUNDS])
    c = decide(k, after, Config(choices=4, tries=0, max_rounds=40, break_every=10), "s:21", T0)
    assert c.action is Action.ROUND
    assert c.rationale[-1] is Why.LONGER
    old = decide(k, past([True] * 10, 4.0), CONFIG, "s:10", T0, policy.kept("utility@10"))
    assert (old.action, old.rationale) == (Action.BREAK, [Why.BREAK_DUE])


def test_a_past_without_times_is_never_stretched() -> None:
    p = Past(
        started=T0, decisions=[(Action.ROUND, Mode.MATCHING)] * 10, answers=[(Mode.MATCHING, True)] * 10, usual=USUAL
    )
    assert p.stretch() == 1.0


# On the learner records


def test_a_session_going_better_than_usual_runs_longer_and_replays_exactly(db_session: Session) -> None:
    fox = store.add_learner(db_session, "Fox", at=T0).id
    config = Config(choices=4, tries=0, max_rounds=6, break_every=0)
    at = T0

    def play(right: bool, took: float) -> list[sessions.Next]:
        nonlocal at
        info = sessions.start(db_session, fox, config, at=at)
        out: list[sessions.Next] = []
        for seq in range(50):
            n = sessions.next_decision(db_session, info.id, seq, G, {}, at=at)
            out.append(n)
            if n.action is Action.END:
                break
            if n.round is not None:
                r = n.round
                miss = not right and seq % 3 == 2
                if r.places:
                    first = store.FirstAnswer(
                        placement={} if miss else {k: p.id for p in r.places for k in p.takes[: p.holds]}
                    )
                else:
                    first = store.FirstAnswer(option=next(o.id for o in r.options if o.correct != miss))
                store.record(
                    db_session,
                    store.AttemptIn(
                        event_id=uuid.uuid4().hex,
                        learner_id=fox,
                        session_id=n.session_id,
                        mode=r.mode,
                        version=r.version,
                        choices=r.choices,
                        seed=r.seed,
                        level=r.level,
                        asked="next",
                        presented_at=at,
                        answered_at=at + timedelta(seconds=took),
                        first_answer=first,
                        tries=2 if miss else 1,
                        outcome="right",
                        decision_id=n.id,
                    ),
                    at=at + timedelta(seconds=took + 1),
                )
            at += timedelta(seconds=30)
        at += timedelta(days=1)
        return out

    for _ in range(3):  # the usual: two in three right, 8 s an answer
        made = play(right=False, took=8.0)
        assert sum(n.round is not None for n in made) == 6
    made = play(right=True, took=4.0)  # all right in half the time: twice as long
    assert sum(n.round is not None for n in made) == 12
    assert Why.LONGER in made[6].rationale
    assert made[-1].rationale == [Why.CAP_ROUNDS, Why.LONGER]

    log = store.events(db_session, fox)
    sittings = {x.id: (x.started_at, x.config) for x in store.sessions_of(db_session, fox)}
    same, diffs = replay.replay(log, store.decisions(db_session, fox), sittings, G)
    assert diffs == []
    assert same == 4 * 7 + 6


_SCOPED_MODES = [m for m in Mode if m is not Mode.MIXED and not m.value.startswith("lesson_")]


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    with (
        native_body.use_template_specs(syn.synthetic_templates_for_modes(_SCOPED_MODES)),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        yield


@pytest.fixture(autouse=True)
def _seed_db(request: pytest.FixtureRequest) -> None:
    if "db_session" in request.fixturenames:
        from tests import _synthetic as syn

        specs = syn.synthetic_templates_for_modes(_SCOPED_MODES)
        syn.seed_synthetic_db(
            request.getfixturevalue("db_session").get_bind(),
            templates=list(specs.values()),
            live_ids=list(specs),
            include_overlays=False,
        )

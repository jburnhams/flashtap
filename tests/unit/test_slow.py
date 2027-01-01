"""Slow answers and a mix of steps (utility@13): a right first answer's time against the learner's own on the kind
holds or eases its stair, unless similar ones went quickly before (engine/model.py `Knowledge.pace`), and every run
mixes in a round a step below the stairs so it is never hard all the way through (engine/policy.py `Past.breather`)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from flashtap import rounds
from flashtap.engine import model, policy, replay, sessions
from flashtap.engine.model import CALM_STAIR, Knowledge, Params, fold
from flashtap.engine.policy import Action, Config, Logged, Past, Policy, Why, decide, explain
from flashtap.learners import store
from flashtap.learners.evidence import Event, SkillUse, Told
from flashtap.learners.fluency import AWAY
from flashtap.mechanics import Mode

T0 = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
G = model.graph()
CONFIG = Config(choices=4, tries=0)
M = Mode.MATCHING  # five steps, opened by the first steps alone
FIRST_STEPS = (
    "language.matching.picture",
    "language.matching.colour",
    "language.matching.shape",
    "literacy.letters.same",
    "maths.numerals.same",
)


def opened() -> list[Told]:
    """A grown-up's "can do it" on the first steps, so Matching is open (utility@7)."""
    return [
        Told(id=f"{i:032x}", skill=s, says="can", observer="parent", at=T0 - timedelta(days=1))
        for i, s in enumerate(FIRST_STEPS)
    ]


def event(level: int, seconds: float, *, right: bool = True, at: datetime = T0, mode: Mode = M) -> Event:
    shape = model.SHAPE[mode]
    choices = rounds.TEMPLATES[mode].levels[level].choices
    return Event(
        event_id=uuid.uuid4().hex,
        session_id="s1",
        mode=mode.value,
        version=shape.version,
        choices=choices,
        seed=1,
        level=level,
        mechanic=shape.mechanic.value,
        options=shape.options(choices),
        skills=[SkillUse(skill=s, role=r) for s, r in shape.roles],
        asked="next",
        presented_at=at,
        answered_at=at + timedelta(seconds=seconds),
        first_answer={},
        first_correct=right,
        tries=1,
        outcome="right",
    )


def play(*answers: tuple[int, float] | tuple[int, float, bool], params: Params | None = None) -> Knowledge:
    """Matching answered at (step, seconds[, right]), a minute apart."""
    k = fold([], G, params, told=opened())
    for i, a in enumerate(answers):
        k.observe(event(a[0], a[1], right=a[2] if len(a) == 3 else True, at=T0 + timedelta(minutes=i)))
    return k


QUICK = ((0, 4.0), (1, 4.0), (2, 4.0))  # three quick right answers: the stair is at 3, the usual 4 s


def stair(k: Knowledge) -> model.Stair:
    return k.stairs[M]


# The stairs


def test_with_too_few_times_of_their_own_no_answer_is_slow() -> None:
    k = play((0, 4.0), (1, 40.0))  # one time to go on: 40 s is not judged
    assert stair(k).level == 2


def test_an_answer_about_as_quick_as_usual_climbs() -> None:
    assert stair(play(*QUICK, (3, 6.0))).level == 4  # 1.5 times the usual is still quick


def test_a_slow_right_answer_holds_the_step() -> None:
    k = play(*QUICK, (3, 8.0))  # twice the usual
    assert (stair(k).level, stair(k).right, stair(k).slowed) == (3, 0, False)


def test_a_very_slow_answer_at_a_step_never_done_quickly_eases_it_like_a_miss() -> None:
    """The owner: time taken is the strongest clue, so ease back where very slow."""
    k = play(*QUICK, (3, 12.0))  # three times the usual, at a step they have never answered quickly
    assert (stair(k).level, stair(k).slowed) == (2, True)
    assert k.recent[-1] is False  # and it counts as a hard one in the struggle window


def test_a_very_slow_answer_where_similar_went_quickly_is_attention_once_then_difficulty() -> None:
    """The owner: "if similar ones answered quick before then maybe more a clue of lazy"."""
    # quick at steps 0 to 2, missed at 3 twice: two quick right answers at step 2 or harder
    k = play(*QUICK, (3, 4.0, False), (2, 4.0), (3, 4.0, False))
    assert stair(k).level == 2
    held = play(*QUICK, (3, 4.0, False), (2, 4.0), (3, 4.0, False), (2, 12.0))
    assert (stair(held).level, stair(held).dawdled, held.recent[-1]) == (2, True, True)
    again = play(*QUICK, (3, 4.0, False), (2, 4.0), (3, 4.0, False), (2, 12.0), (2, 12.0))
    assert (stair(again).level, stair(again).slowed) == (1, True)  # two in a row: it is the round, not the moment


def test_the_same_steps_times_are_the_reference_once_there_are_enough() -> None:
    # step 1 answered in 10 s three times (no climb: Same picture's skill is told, so its stair moves only Matching)
    k = play((0, 4.0), (1, 10.0, False), (0, 4.0), (1, 10.0), (1, 10.0, False), (0, 4.0), (1, 10.0, False))
    times = [s for lv, s in k.times[M] if lv == 1]
    assert len(times) == 1
    k = play((0, 2.0), (0, 2.0), (0, 2.0), (1, 10.0), (0, 2.0), (1, 10.0), (0, 2.0), (1, 10.0))
    assert [s for lv, s in k.times[M] if lv == 1] == [10.0, 10.0, 10.0]
    # 10 s at step 1 is now their usual there, though five times their step 0
    assert k.pace(event(1, 10.0)) == "quick"
    assert k.pace(event(1, 30.0)) in ("dawdled", "eased")


def test_a_pause_holds_and_is_not_kept_as_a_time() -> None:
    k = play(*QUICK, (3, AWAY + 1))
    assert stair(k).level == 3
    assert len(k.times[M]) == 3


def test_a_miss_steps_down_whatever_its_time() -> None:
    assert stair(play(*QUICK, (3, 1.0, False))).level == 2


def test_before_utility_13_no_time_is_read() -> None:
    k = play(*QUICK, (3, 12.0), params=Params(**CALM_STAIR))
    assert stair(k).level == 4
    assert M not in k.times


def test_a_slow_answer_at_an_easier_step_than_the_stair_speaks_only_when_eased() -> None:
    s = model.Stair(level=3, last=3)
    s.climb(1, True, 5, pace="slow")  # held at an easier step: says nothing new
    assert s.level == 3
    s.climb(1, True, 5, pace="eased")  # eased at an easier step: as a miss there would
    assert (s.level, s.slowed) == (0, True)
    s.climb(2, True, 5, pace="slow")  # held at a harder step: no climb
    assert s.level == 0


# The policy


def test_a_round_eased_after_a_slow_answer_says_so() -> None:
    k = play(*QUICK, (3, 12.0))
    mid = Past(
        started=T0, decisions=[(Action.ROUND, Mode.SAME_COLOUR)], answers=[(Mode.SAME_COLOUR, True)], eased=[True]
    )
    for i in range(4000):
        c = decide(k, mid, CONFIG, f"s:{i}", T0 + timedelta(minutes=10))
        if c.mode == M:
            break
    else:
        pytest.fail("matching never drawn")
    assert (c.level, Why.SLOWER in c.rationale, Why.STEP_DOWN in c.rationale) == (2, True, False)
    assert "took them much longer than usual: 4 to pick from, the word only heard." in explain(c, {}, CONFIG, 1)


# The rounds before: Same number, of another area than Matching, so utility@17's balance never sets Matching aside.
def past(*eased: bool) -> Past:
    return Past(
        started=T0,
        decisions=[(Action.ROUND, Mode.SAME_NUMBER)] * len(eased),
        answers=[(Mode.SAME_NUMBER, True)] * len(eased),
        eased=list(eased),
    )


def test_a_breather_comes_first_and_after_every_two_stretches() -> None:
    assert past().breather()  # the session's first round
    assert not past(True).breather()
    assert not past(True, False).breather()
    assert past(True, False, False).breather()
    assert past(False, False, False).breather()
    # no record of which were easy (a session with none given): not mixed
    assert not Past(started=T0, decisions=[(Action.ROUND, M)], answers=[(M, True)]).breather()


def matching(k: Knowledge, p: Past, policy_: Policy = policy.POLICY) -> policy.Choice:
    for i in range(4000):  # more kinds on the path share the draw, so it takes more tries to hit this one
        c = decide(k, p, CONFIG, f"s:{i}", T0 + timedelta(minutes=10), policy=policy_)
        if c.mode == M:
            return c
    pytest.fail("matching never drawn")


def test_a_breather_is_a_step_below_the_stair_and_says_why() -> None:
    """The owner: each run a mixture of difficulties, and "why this round" says it balances the hard ones out."""
    k = play(*QUICK)  # stair at 3
    c = matching(k, past(True, False, False))
    assert c.level == 2
    assert Why.BREATHER in c.rationale
    assert Why.EXPLORE not in c.rationale
    assert Why.STEP_DOWN not in c.rationale
    said = explain(c, {}, CONFIG, 3)
    assert (
        "The last two rounds were hard ones, so this one is a step easier, to balance them out: 4 to pick from, the word only heard."
        in said
    )
    assert "chosen by chance" not in said
    first = matching(k, past())
    assert (first.level, Why.WARM_UP in first.rationale) == (2, True)
    assert "The first round of the session, so a step easier, to start gently" in explain(first, {}, CONFIG, 0)
    stretch = matching(k, past(True))
    assert (stretch.level, Why.BREATHER in stretch.rationale) == (3, False)


def test_a_breather_leaves_out_the_bonus_for_what_is_not_known_yet() -> None:
    k = play((0, 4.0), (1, 4.0))  # stair at 2, its skill not yet known
    on = {c.mode: c for c in decide(k, past(), CONFIG, "s:0", T0).candidates}
    off = {c.mode: c for c in decide(k, past(True), CONFIG, "s:0", T0).candidates}
    assert on[M].breather
    assert not off[M].breather
    assert k.p(model.SHAPE[M].primary) < policy.MASTERED
    # on a breather turn the bonus is not added: the same as a policy with no such bonus at all
    none = Policy(weights=policy.Weights(ahead=0.0))
    assert decide(k, past(), CONFIG, "s:0", T0, policy=none).candidates == list(on.values())
    assert decide(k, past(True), CONFIG, "s:0", T0, policy=none).candidates != list(off.values())


def test_a_step_at_the_bottom_is_no_breather() -> None:
    k = fold([], G, told=opened())
    c = next(x for x in decide(k, past(), CONFIG, "s:0", T0).candidates if x.mode == M)
    assert (c.level, c.breather) == (0, False)


def test_after_misses_the_eased_step_is_the_reason_not_a_breather() -> None:
    k = play(*QUICK)
    missed = Past(
        started=T0,
        decisions=[(Action.ROUND, Mode.SAME_COLOUR)] * 2,
        answers=[(Mode.SAME_COLOUR, False)] * 2,
        eased=[False, False],
    )
    c = next(x for x in decide(k, missed, CONFIG, "s:0", T0).candidates if x.mode == M)
    assert (c.level, c.breather) == (2, False)


def test_utility_11_plays_every_round_at_its_stair() -> None:
    k = play(*QUICK)
    c = matching(k, past(), Policy(version=11))
    assert c.level == 3
    assert Why.WARM_UP not in c.rationale


def test_a_logged_decision_knows_whether_it_was_easy() -> None:
    base = {"id": "d", "session_id": "s", "seq": 0, "at": T0, "policy": "utility@13", "probability": 1.0}
    assert Logged(action=Action.ROUND, mode=M, rationale=[Why.PRACTISE, Why.BREATHER], **base).eased()
    assert Logged(action=Action.ROUND, mode=M, rationale=[Why.CONSOLIDATE], **base).eased()
    assert not Logged(action=Action.ROUND, mode=M, level=2, rationale=[Why.PRACTISE, Why.STEP_UP], **base).eased()
    assert Logged(action=Action.ROUND, mode=M, level=0, rationale=[Why.INTRODUCE], **base).eased()  # the easiest step


# On the learner records


def test_a_session_with_slow_answers_and_breathers_replays_exactly(db_session: Session) -> None:
    fox = store.add_learner(db_session, "Fox", at=T0).id
    config = Config(choices=4, tries=0, max_rounds=20, break_every=0)
    at = T0
    info = sessions.start(db_session, fox, config, at=at)
    made: list[sessions.Next] = []
    for seq in range(40):
        n = sessions.next_decision(db_session, info.id, seq, G, {}, at=at)
        made.append(n)
        if n.action is Action.END:
            break
        if n.round is not None:
            r = n.round
            took = 4.0 if seq % 4 else 14.0  # every fourth very slow
            if r.places:
                first = store.FirstAnswer(placement={k: p.id for p in r.places for k in p.takes[: p.holds]})
            else:
                first = store.FirstAnswer(option=next(o.id for o in r.options if o.correct))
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
                    tries=1,
                    outcome="right",
                    decision_id=n.id,
                ),
                at=at + timedelta(seconds=took + 1),
            )
        at += timedelta(seconds=30)
    assert made[0].round is not None
    assert made[0].round.level == 0  # a new learner starts at the bottom, which is no stretch
    said = {w for n in made for w in n.rationale}
    assert {Why.BREATHER, Why.WARM_UP} & said  # mixed
    # never three stretches in a row
    easy = [d.eased() for d in store.decisions(db_session, fox) if d.action is Action.ROUND]
    assert not any(not (a or b or c) for a, b, c in zip(easy, easy[1:], easy[2:], strict=False))
    log = store.events(db_session, fox)
    sittings = {x.id: (x.started_at, x.config) for x in store.sessions_of(db_session, fox)}
    same, diffs = replay.replay(log, store.decisions(db_session, fox), sittings, G)
    assert diffs == []
    assert same == len(made)


def test_each_version_folds_with_its_own_staircase() -> None:
    """Replay and the simulation take the same numbers, so an older version is remade and scored as it ran (Codex
    on #75: the simulation had scored utility@11 with timing on)."""
    assert Policy(version=65).params == Params()
    assert Policy(version=64).params == Params(**model.LUCKY_TAP)
    assert Policy(version=63).params == Policy(version=13).params == Params(**model.WHOLE_MISS)
    assert Policy(version=11).params == Params(**CALM_STAIR)
    assert Policy(version=9).params == Params(**model.QUICK_STAIR)
    assert Policy(version=8).params == Params(**model.SLOW_STAIR)
    # three quick answers and a 14 s one, as a simulated learner may give: only 13 reads the time
    answers = (*QUICK, (3, 14.0))
    assert stair(play(*answers, params=Policy(version=13).params)).level == 2
    assert stair(play(*answers, params=Policy(version=11).params)).level == 4


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    with (
        native_body.use_template_specs(syn.synthetic_templates_for_modes(syn.scoped_legacy_modes())),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        yield


@pytest.fixture(autouse=True)
def _seed_db(request: pytest.FixtureRequest) -> None:
    if "db_session" in request.fixturenames:
        from tests import _synthetic as syn

        specs = syn.synthetic_templates_for_modes(syn.scoped_legacy_modes())
        syn.seed_synthetic_db(
            request.getfixturevalue("db_session").get_bind(),
            templates=list(specs.values()),
            live_ids=list(specs),
            include_overlays=False,
        )

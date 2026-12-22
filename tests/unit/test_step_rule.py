"""flashtap.player.rule and rehearse: the step rule's Python twin, its fixture for the Worker, and simulated learners."""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from flashtap.learners.store import Move
from flashtap.player import rehearse
from flashtap.player.rule import Moved, Rule, Shape, Walk, _mulberry32, shuffle

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/step-rule.json"
T, F = True, False

# (name, rule numbers, topics as (start, rounds per step), answers, reviews, shuffle seed): the fixture's inputs. Its
# expectations are the twin's own walk, written with UPDATE_FIXTURES=1 and read by eye before committing; the tests
# below pin the parts that matter by hand, so a fixture rewritten from a broken rule fails here first.
CASES: list[tuple[str, dict[str, Any], list[tuple[int, list[int]]], list[bool], list[tuple[int, list[int]]], int]] = [
    (
        "a new learner climbs on every right answer and finishes at the top",
        {"up_after": 1, "top_right": 2},
        [(0, [3, 3, 3]), (1, [3, 3])],
        [T, T, T, T, T, T],
        [],
        0,
    ),
    (
        "two right to step up, two missed to step down",
        {"up_after": 2, "down_after": 2},
        [(1, [4, 4, 4])],
        [T, F, T, T, F, F, T],
        [],
        0,
    ),
    (
        "still failing at the lowest step skips the topic",
        {"skip_wrong": 3, "skip_window": 4},
        [(1, [4, 4]), (0, [4, 4])],
        [F, F, F, F, T],
        [],
        0,
    ),
    (
        "a review round every few rounds moves nothing",
        {"review_every": 2},
        [(0, [5, 5, 5])],
        [T, T, F, T, F, T, T],
        [(2, [0, 0, 3]), (0, [2])],
        0,
    ),
    (
        "a finished journey starts again a step higher, a skipped topic where it was",
        {"topic_rounds": 2, "skip_wrong": 2, "skip_window": 2},
        [(0, [4, 4, 4]), (0, [4, 4, 4])],
        [T, F, F, F, T, T, T, F],
        [],
        0,
    ),
    ("shuffled passes after the first", {"topic_rounds": 1, "order": "shuffled"}, [(0, [9])] * 4, [T] * 12, [], 7),
    (
        "a step whose rounds have all been shown shows them again",
        {"up_after": 5, "topic_rounds": 20},
        [(0, [2, 2])],
        [T, T, T, F],
        [],
        0,
    ),
]


def _walk(
    case: tuple[str, dict[str, Any], list[tuple[int, list[int]]], list[bool], list[tuple[int, list[int]]], int],
) -> dict[str, Any]:
    name, rule, topics, answers, reviews, seed = case
    w = Walk([Shape(s, r) for s, r in topics], [Shape(s, r) for s, r in reviews], Rule(**rule), seed)
    expect: list[dict[str, Any]] = []
    for a in answers:
        p, before = w.next()
        moved = [*before, *w.answer(a)]
        expect.append(
            {
                "play": {"topic": p.topic, "review": p.review, "step": p.step, "index": p.index, "repeat": p.repeat},
                "moves": [
                    {"kind": m.kind.value, "topic": m.topic, "step_from": m.step_from, "step_to": m.step_to}
                    for m in moved
                ],
            }
        )
    return {
        "name": name,
        "rule": Rule(**rule).model_dump(),
        "seed": seed,
        "topics": [{"start": s, "rounds": r} for s, r in topics],
        "reviews": [{"start": s, "rounds": r} for s, r in reviews],
        "answers": answers,
        "expect": expect,
    }


def _fixture() -> dict[str, Any]:
    return {
        "about": (
            "The step rule's Python twin (src/flashtap/player/rule.py) walked through fixed answers: each case's journey"
            " shape, rule and answers, and per answer the round shown and the moves made; and the shuffle's generator."
            " The Worker's rule must give the same (docs/player.md). Written by tests/unit/test_step_rule.py with"
            " UPDATE_FIXTURES=1, checked by it otherwise."
        ),
        "mulberry32": [{"seed": s, "draws": _mulberry32(s, 3)} for s in (0, 1, 123456789, 4294967295)],
        "shuffles": [
            {"seed": s, "items": list(range(n)), "out": shuffle(list(range(n)), s)}
            for s, n in ((0, 4), (8, 4), (123456789, 6), (4294967295, 5))
        ],
        "cases": [_walk(c) for c in CASES],
    }


def test_the_fixture_is_the_twins_walk() -> None:
    want = _fixture()
    if os.environ.get("UPDATE_FIXTURES"):
        FIXTURE.write_text(json.dumps(want, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == want


def test_mulberry32_gives_the_numbers_javascript_does() -> None:
    # Taken from the reference JavaScript (Math.imul) under Node 26, seeds 0 and 2**32 - 1.
    assert _mulberry32(0, 2) == [0.26642920868471265, 0.0003297457005828619]
    assert _mulberry32(4294967295, 1) == [0.8964226141106337]
    assert sorted(shuffle(list(range(6)), 123456789)) == list(range(6))


def _moves(w: Walk, answers: list[bool]) -> list[list[tuple[Move, int, int | None, int | None]]]:
    out: list[list[tuple[Move, int, int | None, int | None]]] = []
    for a in answers:
        _, before = w.next()
        out.append([(m.kind, m.topic, m.step_from, m.step_to) for m in [*before, *w.answer(a)]])
    return out


def test_up_and_down_by_the_runs() -> None:
    w = Walk([Shape(1, [4, 4, 4])], [], Rule(up_after=2, down_after=2))
    assert _moves(w, [T, F, T, T, F, F]) == [[], [], [], [(Move.STEP_UP, 0, 1, 2)], [], [(Move.STEP_DOWN, 0, 2, 1)]]


def test_never_past_the_top_or_below_the_first_step() -> None:
    w = Walk([Shape(2, [9, 9, 9])], [], Rule(top_right=9, topic_rounds=9, skip_wrong=9))
    assert _moves(w, [T, T]) == [[], []]
    assert w.step == 2
    w = Walk([Shape(0, [9, 9])], [], Rule(skip_wrong=9))
    assert _moves(w, [F, F]) == [[], []]


def test_skip_needs_the_misses_at_the_lowest_step() -> None:
    w = Walk([Shape(1, [4, 4]), Shape(0, [4])], [], Rule(skip_wrong=3, skip_window=4))
    moves = _moves(w, [F, F, F, F])
    assert moves[0] == [(Move.STEP_DOWN, 0, 1, 0)]  # the miss at step 1 is not counted at the lowest
    assert moves[3] == [(Move.SKIP, 0, 0, 0)]
    assert w.topic == 1


def test_a_restart_goes_a_step_higher_but_a_skipped_topic_does_not() -> None:
    w = Walk([Shape(0, [4, 4, 4]), Shape(0, [4, 4])], [], Rule(topic_rounds=2, skip_wrong=2, skip_window=2))
    moves = _moves(w, [T, F, F, F])
    assert moves[-1] == [(Move.SKIP, 1, 0, 0), (Moved(Move.RESTART, -1).kind, -1, None, None)]
    assert (w.passes, w.topic, w.step) == (1, 0, 1)  # topic 0 ended at step 0, so it starts again at 1
    _moves(w, [T, T])  # topic 0 done; topic 1, skipped, starts where it was
    assert (w.topic, w.step) == (1, 0)


def test_reviews_come_every_few_rounds_in_turn_and_move_nothing() -> None:
    w = Walk([Shape(0, [5, 5])], [Shape(1, [0, 2]), Shape(0, [2])], Rule(review_every=2, topic_rounds=50, top_right=50))
    shown = []
    for a in [T, T, F, T, T, F]:
        p, _ = w.next()
        shown.append((p.review, p.topic, p.step))
        assert w.answer(a) == [] or not p.review
    assert shown == [(False, 0, 0), (False, 0, 1), (True, 0, 1), (False, 0, 1), (False, 0, 1), (True, 1, 0)]


def test_misuse_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one topic"):
        Walk([], [], Rule())
    w = Walk([Shape(0, [0])], [], Rule())
    with pytest.raises(ValueError, match="answer comes after next"):
        w.answer(True)
    with pytest.raises(ValueError, match="no rounds at step 0"):
        w.next()


def test_simulated_learners_play_their_journeys(monkeypatch: pytest.MonkeyPatch) -> None:
    from flashtap.engine import simulate
    from flashtap.mechanics import Mode
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    scoped = [m for m in Mode if m is not Mode.MIXED and not m.value.startswith("lesson_")]
    monkeypatch.setattr(simulate, "CONFIG", simulate.CONFIG.model_copy(update={"live": [m.value for m in scoped]}))
    with (
        native_body.use_template_specs(syn.synthetic_templates_for_modes(scoped)),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        r = rehearse.rehearse(learners=6, sessions_before=1, rounds=30, seed=3)
        assert [g.band for g in r.groups] == ["lower", "middle", "higher"]
        assert sum(g.learners for g in r.groups) == 6
        for g in r.groups:
            assert 0 <= g.right <= 1
            assert 0 <= g.height <= 1
        assert sum(g.step_ups for g in r.groups) > 0
        # the same seed, the same report; one rule for every learner is said so
        assert rehearse.rehearse(learners=6, sessions_before=1, rounds=30, seed=3) == r
        fixed = rehearse.rehearse(learners=3, sessions_before=1, rounds=10, seed=3, rule=Rule(up_after=3))
        assert "one rule for all" in rehearse.describe(fixed)[0]
        assert rehearse.describe(r)[2].startswith("lower")

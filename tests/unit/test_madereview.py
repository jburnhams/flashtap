"""The review of made rounds (engine/madereview.py): which rounds a model reads, what it is shown, and what a
finding does. The model is passed in for the many cases; one test asks it over HTTP through the plugin's stand-in."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from strata_python.client import Unavailable

from flashtap import jobs
from flashtap.engine import made, madereview, model
from flashtap.engine.policy import Config
from flashtap.learners import db as learner_db
from flashtap.learners import store
from flashtap.learners.models import MadeRound
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from tests import _synthetic as syn

NOW = datetime(2026, 6, 1, 3, 0, tzinfo=UTC)
SHARES = made.parse_shares(made.DEFAULT_SHARES)
MODES = [Mode.COUNTING, Mode.COLOURS, Mode.SHAPES, Mode.MATCHING]


@pytest.fixture
def db(db_env: str) -> Iterator[Session]:
    specs = syn.synthetic_templates_for_modes(MODES)
    engine = create_engine(db_env)
    syn.seed_synthetic_db(engine, templates=list(specs.values()), live_ids=list(specs), include_overlays=False)
    with native_body.use_template_specs(specs), Session(engine) as s:
        yield s
    engine.dispose()


def _make(db: Session, learner: str, now: datetime = NOW) -> made.Made:
    config = Config(choices=3, tries=0, live=[m.value for m in MODES])
    return made.make(db, learner, model.graph(), config, now, factor=2, floor=6, shares=SHARES)


def _rounds(db: Session, learner: str) -> list[MadeRound]:
    cur = made.current(db, learner)
    assert cur is not None
    return made.rounds_of(db, cur.id)


def _says(*found: tuple[str, str]) -> madereview.Ask:
    def ask(_prompt: str) -> dict[str, Any]:
        return {"json": {"findings": [{"severity": s, "text": t} for s, t in found]}, "model": "reader"}

    return ask


def test_every_round_of_a_kind_nobody_has_answered_is_drawn(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    out = _make(db, learner)
    rows = _rounds(db, learner)
    assert len(rows) == out.made > 0
    assert {r.review for r in rows} == {madereview.DUE}


def test_one_in_ten_of_the_rest_is_drawn(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    rows = _rounds(db, learner)
    for r in rows:
        r.review = None
    played = rows[0].mode
    n = madereview.choose(db, rows[0].set_id, {played})
    rest = [r for r in rows if r.mode == played]
    fresh = [r for r in rows if r.mode != played]
    assert all(r.review == madereview.DUE for r in fresh)
    drawn = [r for r in rest if r.review == madereview.DUE]
    assert len(drawn) == -(-len(rest) // madereview.ONE_IN)
    assert n == len(fresh) + len(drawn)
    assert madereview.choose(db, rows[0].set_id, {played}) == -(-(len(rest) - len(drawn)) // madereview.ONE_IN)
    assert madereview.choose(db, "no such set") == 0


def test_the_reader_is_given_the_round_as_words() -> None:
    text = madereview.view(
        {
            "round": {
                "mode": "counting",
                "level": 1,
                "mechanic": "choose",
                "skills": [{"id": "maths.number.count"}],
                "prompt": "How many?",
                "say": "How many apples?",
                "lead": ["Look at the apples."],
                "show": "noto:red-apple noto:red-apple",
                "options": [
                    {"id": "2", "word": "two", "correct": True, "feedback": "Yes, two."},
                    {"id": "3", "word": "three", "correct": False, "caption": "3"},
                ],
            }
        }
    )
    assert "How many apples?" in text
    assert "- two; RIGHT; says 'Yes, two.'" in text
    assert "- three; caption '3'" in text
    assert "not given" not in text
    blind = madereview.view(
        {
            "template_round": {
                "template_id": "t",
                "interaction": "place",
                "prompt": "p",
                "say": "s",
                "options": [{"id": "a", "label": "ant", "correct": False}],
                "pieces": [{"id": "x", "label": "one"}],
                "answer": "ant",
            }
        }
    )
    assert "Which tile is right is not given" in blind
    assert "Pieces: one" in blind
    assert "Answer: 'ant'" in blind


def test_a_clean_and_a_minor_round_stay_and_a_major_one_is_withdrawn(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    rows = _rounds(db, learner)
    answers = iter([[], [("minor", "Awkward wording.")], [("major", "Two tiles are right.")]])

    def ask(_prompt: str) -> dict[str, Any]:
        return _says(*next(answers, []))("")

    done = madereview.review(db, NOW, ask)
    assert done.counts() == {"clean": len(rows) - 2, "minor": 1, "major": 1, "left": 0}
    rows = _rounds(db, learner)
    bad = [r for r in rows if r.review == madereview.MAJOR]
    assert [r.state for r in bad] == [made.WITHDRAWN]
    assert bad[0].review_notes == {
        "model": "reader",
        "findings": [{"severity": "major", "text": "Two tiles are right."}],
    }
    assert done.dropped == {bad[0].template_id or bad[0].mode: ["Two tiles are right."]}
    assert all(r.state == made.UNPLAYED for r in rows if r.review != madereview.MAJOR)
    # nothing is read twice
    assert madereview.review(db, NOW, _says(("major", "again"))).counts()["major"] == 0


def test_a_template_with_a_major_finding_sits_out_the_next_night_only(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    first = _rounds(db, learner)[0]
    key = first.template_id or first.mode
    seen: list[str] = []

    def ask(prompt: str) -> dict[str, Any]:
        seen.append(prompt)
        return _says(("major", "Wrong key.") if len(seen) == 1 else ("minor", "Fine."))("")

    madereview.review(db, NOW, ask)
    assert madereview.held(db, NOW + timedelta(hours=24)) == {key}
    _make(db, learner, NOW + timedelta(hours=24))
    assert key not in {r.template_id or r.mode for r in _rounds(db, learner)}
    assert madereview.held(db, NOW + timedelta(hours=48)) == set()
    _make(db, learner, NOW + timedelta(hours=48))
    assert key in {r.template_id or r.mode for r in _rounds(db, learner)}


def test_with_the_model_away_the_rounds_stay_due_and_in_play(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    n = len(_rounds(db, learner))
    calls = 0

    def ask(_prompt: str) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise Unavailable("strata-models is not reachable")
        return _says()("")

    done = madereview.review(db, NOW, ask)
    assert (done.clean, done.left, done.away) == (1, n - 1, "strata-models is not reachable")
    assert all(r.state == made.UNPLAYED for r in _rounds(db, learner))


def test_an_answer_that_cannot_be_read_leaves_the_round_due(db: Session) -> None:
    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    n = len(_rounds(db, learner))
    done = madereview.review(db, NOW, lambda _p: {"json": {"findings": [{"severity": "huge", "text": "x"}]}})
    assert done.counts() == {"clean": 0, "minor": 0, "major": 0, "left": n}
    assert {r.review for r in _rounds(db, learner)} == {madereview.DUE}
    assert madereview.review(db, NOW, _says(), learner_id="nobody").counts()["clean"] == 0


def test_the_job_asks_strata_models_and_asks_again_while_it_is_away(db: Session, fake_models: Any) -> None:
    """The real path: `ask_default` over HTTP to the plugin's stand-in, through the job."""
    from strata_python.tasks.retry import RetryLater

    learner = store.add_learner(db, "Fox").id
    _make(db, learner)
    n = len(_rounds(db, learner))
    asked: list[dict[str, Any]] = []

    def read(params: dict[str, Any]) -> dict[str, Any]:
        asked.append(params)
        return {"text": "", "json": {"findings": []}, "model": "fake"}

    fake_models.results[madereview.ROLE] = read
    engine = learner_db.open_engine()
    q = jobs.queue(engine)
    q.enqueue(jobs.ROUNDS_REVIEW)
    q.step(jobs.HANDLERS)
    job = q.page().items[0]
    assert job.result == {"clean": n, "minor": 0, "major": 0, "left": 0, "dropped": {}}
    assert asked[0]["system"] == madereview.SYSTEM
    assert "Said aloud" in asked[0]["prompt"]
    assert "Fox" not in str(asked)  # nothing of a learner goes to the model
    db.expire_all()
    for r in db.scalars(select(MadeRound)):
        r.review = madereview.DUE
    db.commit()
    fake_models.down = True
    from types import SimpleNamespace

    with pytest.raises(RetryLater, match="still to read"):
        jobs.rounds_review(SimpleNamespace(options={}))  # pyright: ignore[reportArgumentType]
    engine.dispose()

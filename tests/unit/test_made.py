"""The night job (engine/made.py): a learner's next day of rounds, made ahead, checked, shared out and carried over."""

import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session
from strata_python.templates import RoundTemplate
from strata_python.templates.store import TemplateStore

from flashtap.content import bundle
from flashtap.engine import made, marks, model, picker, sessions, template_policy, waits
from flashtap.engine.policy import Candidate, Config, SetAside, Why
from flashtap.engine.template_policy import step_counts_of
from flashtap.learners import models, store
from flashtap.learners.models import MadeRound, MadeSet
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from flashtap.templates.runtime import RuntimeTemplate, load_runtime_templates
from flashtap.templates.seed import pack_skill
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


def _config() -> Config:
    return Config(choices=3, tries=0, live=[m.value for m in MODES])


def _learner(db: Session, nickname: str = "Fox") -> str:
    return store.add_learner(db, nickname).id


def _make(db: Session, learner: str, **kw: Any) -> made.Made:
    now = kw.pop("now", NOW)
    args: dict[str, Any] = {"factor": 2, "floor": 6, "shares": SHARES} | kw
    return made.make(db, learner, model.graph(), _config(), now, **args)


def _cand(mode: str, skill: str, utility: float = 1.0, level: int | None = 1) -> Candidate:
    zero = dict.fromkeys(
        ("p_right", "learning", "information", "retention", "enjoyment", "frustration", "repetition", "diagnostic"), 0.5
    )
    return Candidate(
        mode=mode,
        skill=skill,
        action=Why.INTRODUCE,
        contrast=False,
        level=level,
        utility=utility,
        probability=0.1,
        set_aside=None,
        **zero,
    )


def test_a_set_is_made_stored_and_fixed(db: Session) -> None:
    learner = _learner(db)
    out = _make(db, learner)
    assert out.status == made.GOOD
    assert out.made >= 6
    cur = made.current(db, learner)
    assert cur is not None
    assert cur.id == out.set_id
    assert cur.counts == out.counts()
    rows = made.rounds_of(db, cur.id)
    assert len(rows) == out.made
    for r in rows:
        assert r.state == made.UNPLAYED
        assert made.problems(r.payload) == []
        shown = r.payload.get("round") or r.payload["template_round"]
        assert shown["seed"] == r.seed
        assert shown["level"] == r.level
        assert r.area == made.area_of(r.skill)
    # no round twice
    assert len({repr(r.payload) for r in rows}) == len(rows)


def test_a_night_with_too_few_rounds_fails_and_the_last_set_stays(db: Session) -> None:
    learner = _learner(db)
    good = _make(db, learner)
    failed = _make(db, learner, now=NOW + timedelta(days=1), pictures=lambda _: False)
    assert failed.status == made.FAILED
    assert failed.counts()["dropped"] > 0
    assert failed.reason is not None
    assert "stays" in failed.reason
    cur = made.current(db, learner)
    assert cur is not None
    assert cur.id == good.set_id
    assert len(made.rounds_of(db, cur.id, made.UNPLAYED)) == good.made
    kept = db.scalars(select(MadeSet).where(MadeSet.status == made.FAILED)).all()
    assert [k.id for k in kept] == [failed.set_id]
    assert made.rounds_of(db, failed.set_id) == []


def test_unplayed_rounds_are_carried_and_played_ones_keep_their_set(db: Session) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    rows = made.rounds_of(db, first.set_id)
    rows[0].state, rows[0].played_at = made.PLAYED, NOW
    db.commit()
    played = rows[0].id
    second = _make(db, learner, now=NOW + timedelta(days=1))
    assert second.status == made.GOOD
    assert second.carried > 0  # nothing about the learner changed, so last night's rounds still fit
    assert second.carried + second.made >= 6
    assert db.get_one(MadeRound, played).set_id == first.set_id
    assert [r.id for r in made.rounds_of(db, first.set_id)] == [played]
    now = made.rounds_of(db, second.set_id)
    assert len(now) == second.carried + second.made
    assert all(r.state == made.UNPLAYED for r in now)


def test_a_round_that_fails_a_check_is_dropped_and_named(db: Session) -> None:
    learner = _learner(db)
    out = _make(db, learner, floor=1, pictures=lambda p: (p.get("round") or p["template_round"])["level"] != 0)
    assert out.status == made.GOOD
    assert out.dropped
    assert all("A picture it draws is missing." in why for why in out.dropped.values())
    assert all(r.level != 0 for r in made.rounds_of(db, out.set_id))


def test_who_is_due(db: Session) -> None:
    new = _learner(db, "Fox")
    assert made.due(db, NOW) == [new]  # no set yet
    _make(db, new)
    assert made.due(db, NOW) == []  # it has a set, and nothing has been played since


def test_wanted_is_twice_the_busiest_day_and_never_under_the_floor() -> None:
    assert made.wanted([], NOW, factor=2, floor=40) == 40


def test_day_runs_from_four_to_four() -> None:
    local = datetime(2026, 6, 2, 3, 59).astimezone()
    assert made.day_of(local) == "2026-06-01"
    assert made.day_of(local + timedelta(minutes=2)) == "2026-06-02"


def test_plan_gives_each_area_its_share_and_passes_on_what_one_cannot_fill() -> None:
    cands = [_cand(f"r{i}", f"literacy.r{i}") for i in range(10)] + [_cand(f"n{i}", f"maths.n{i}") for i in range(10)]
    cands.append(_cand("w0", "science.w0"))
    slots = made.plan(cands, {}, made.parse_shares("reading=50,number=25,world=25"), 40)
    by = Counter(s.area for s in slots)
    assert len(slots) == 40
    assert by["world"] == 6  # one kind at three steps, two rounds each
    assert by["reading"] > by["number"] > by["world"]


def test_plan_takes_a_kinds_own_step_first_and_stays_inside_its_steps() -> None:
    cands = [_cand("a", "maths.a", utility=2, level=0), _cand("b", "maths.b", utility=1, level=2)]
    slots = made.plan(cands, {"a": 3, "b": 3}, SHARES, 100, per=2)
    assert [(s.cand.mode, s.level) for s in slots[:2]] == [("a", 0), ("b", 2)]
    assert {(s.cand.mode, s.level) for s in slots} == {("a", 0), ("a", 1), ("b", 2), ("b", 1)}
    assert len(slots) == 8
    # with few kinds open, each gives as many rounds as a full set takes
    assert Counter((s.cand.mode, s.level) for s in made.plan(cands, {"a": 3, "b": 3}, SHARES, 100)) == dict.fromkeys(
        [("a", 0), ("a", 1), ("b", 2), ("b", 1)], 25
    )
    assert made.plan(cands, {}, SHARES, 3)[2].cand.mode == "a"  # the second round of the best kind


def test_a_draft_is_first_met_at_its_first_step_and_only_where_likely() -> None:
    hard = _cand("new", "count_to_5", level=2).model_copy(update={"p_right": 0.22})
    met = made.first_met(hard, 0.1)
    assert met is not None
    assert (met.level, round(met.p_right, 2)) == (0, 0.42)  # two steps easier than it was weighed at
    assert made.first_met(hard.model_copy(update={"level": 1}), 0.1) is None
    one = made.first_met(hard.model_copy(update={"level": None, "p_right": 0.7}), 0.1)  # a kind with no steps
    assert one is not None
    assert one.level is None


def test_plan_makes_no_harder_step_of_a_kind_never_answered_right() -> None:
    cands = [_cand("new", "maths.a", level=0), _cand("met", "maths.b", level=1)]
    slots = made.plan(cands, {"new": 3, "met": 3}, SHARES, 100, unmet={"new"})
    assert {(s.cand.mode, s.level) for s in slots} == {("new", 0), ("met", 1), ("met", 0), ("met", 2)}


def test_plan_uses_an_area_with_no_share_only_when_the_rest_run_out() -> None:
    cands = [_cand("a", "maths.a", level=None), _cand("m", "music.m", level=None)]
    shares = made.parse_shares("number=1")
    assert [s.area for s in made.plan(cands, {}, shares, 2)] == ["number", "number"]
    assert [s.area for s in made.plan(cands, {}, shares, 4)] == ["number", "number", "other", "other"]


def test_shares_are_read_and_refused_in_words() -> None:
    assert made.parse_shares("reading=1, number=3")["number"] == 3
    assert made.parse_shares("reading=1")["world"] == 0
    for bad in ("reading", "sums=3", "reading=lots", "reading=-1", "reading=0"):
        with pytest.raises(ValueError, match="share"):
            made.parse_shares(bad)


def test_problems_names_what_is_wrong() -> None:
    tile = {"id": "a", "picture": "noto:cow", "word": "cow", "correct": True}
    ok = {"mechanic": "choose", "prompt": "Find the cow", "say": "Find the cow"}
    dog = tile | {"id": "b", "picture": "noto:dog", "word": "dog", "correct": False}
    assert made.problems({"round": ok | {"options": [tile, dog]}}) == []
    # the word is read out, never printed: two cows with different words are one tile to look at
    twin = made.problems({"round": ok | {"options": [tile, dog | {"picture": "noto:cow"}]}})
    assert twin == ["Two tiles look the same."]
    assert made.problems({"round": ok | {"options": [tile, dog | {"picture": "noto:cow", "caption": "2"}]}}) == []
    # a drawing is drawn in place of the picture, so two tiles with one drawing are the same whatever their pictures
    coin = {"kind": "coin", "value": 5}
    drawn = [tile | {"drawing": coin}, dog | {"drawing": coin}]
    assert made.problems({"round": ok | {"options": drawn}}) == ["Two tiles look the same."]
    assert made.problems({"round": ok | {"options": [drawn[0], dog | {"drawing": coin | {"value": 10}}]}}) == []
    words = [{"id": "a", "word": "cat"}, {"id": "b", "word": "dog"}]  # nothing else to show: the word is the tile
    assert made.problems({"template_round": ok | {"options": words}}) == []
    both = made.problems({"round": ok | {"options": [tile, tile]}})
    assert both == [
        "Two tiles have the same id.",
        "Two tiles look the same.",
        "2 tiles are right; a choose round has exactly one.",
    ]
    assert made.problems({"template_round": {"prompt": " ", "say": ""}}) == ["It has no prompt.", "It says nothing."]


def test_the_night_job_makes_every_due_set_and_is_due_once_a_night(
    db: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from strata_python.tasks.queue import Job

    from flashtap import cli, jobs
    from flashtap.server.app import create_app, job_queue

    monkeypatch.setenv("FLASHTAP_MADE_FLOOR", "6")
    fox = _learner(db, "Fox")
    q = job_queue(create_app())

    def ran() -> Job:
        step = q.step(jobs.HANDLERS)
        assert step is not None
        job = q.get(step.id)
        assert job is not None
        return job

    assert jobs.last_made() is None
    night = datetime(2026, 12, 1, 3, 5).astimezone()
    jobs.queue_rounds_make(q, night)
    done = ran()
    assert (done.state, done.error) == ("done", None)
    assert done.result["learners"] == 1
    assert done.result["made"] >= 6
    assert done.result["failed"] == []
    assert done.result["voice"] == {"checked": False}  # no strata-models here: the rounds are made all the same
    db.expire_all()
    assert made.current(db, fox) is not None
    last = jobs.last_made()
    assert last is not None
    # The stamp is the real clock's, so asked at the stamp's own instant: any time after it can cross 03:00.
    jobs.queue_rounds_make(q, last)
    assert q.step(jobs.HANDLERS) is None  # made once tonight
    assert not jobs.make_due(night.replace(hour=2) + timedelta(days=1), night)  # not before three
    assert jobs.make_due(night + timedelta(days=1), night)
    assert jobs.make_due(night.replace(hour=14) + timedelta(days=1), night)  # the server was off at three
    assert not jobs.make_due(night.replace(hour=23, minute=5), night)  # the same evening is the same night
    assert not jobs.make_due(night + timedelta(days=1), night.replace(hour=23) + timedelta(hours=4, minutes=1))

    # by hand: nobody is due, then one learner by name, then the list
    assert cli.main(["rounds", "make"]) == 0
    assert "no learner is due a set" in capsys.readouterr().out
    assert cli.main(["rounds", "make", "--learner", "Fox"]) == 0
    assert "Fox: good, " in capsys.readouterr().out
    assert cli.main(["rounds", "make", "--learner", "Owl"]) == 1
    assert "no learner Owl" in capsys.readouterr().err
    _learner(db, "Hen")
    assert cli.main(["rounds", "made"]) == 0
    shown = capsys.readouterr().out
    assert "Fox: made " in shown
    assert "unplayed (" in shown
    assert "Hen: no set yet" in shown
    assert "; review: " in shown

    # a set that fails is named in the job's result, and the set before stays
    monkeypatch.setenv("FLASHTAP_MADE_FLOOR", "500")
    monkeypatch.setattr(made.ready, "answer", lambda _shown: False)
    q.enqueue(jobs.ROUNDS_MAKE, {"learners": [fox]})
    failed = ran()
    assert failed.state == "done"
    assert failed.result["failed"] == ["Only 0 of 500 rounds could be made; the set before stays in play."]
    assert jobs.last_made() == last  # a job for named learners is not the night's run
    assert cli.main(["rounds", "make", "--learner", "Fox"]) == 1
    assert "the set before stays in play" in capsys.readouterr().out


def test_the_shares_setting_is_checked_when_saved() -> None:
    from flashtap import settings

    assert settings.SETTINGS.save({"made_shares": " number = 3, reading=1 "})["made_shares"] == "number=3,reading=1"
    assert made.parse_shares(settings.made_shares())["number"] == 3
    assert (settings.made_floor(), settings.made_factor()) == (40, 2)
    for bad in ("reading", "sums=3", "reading=lots", "reading=-1", "reading=0"):
        with pytest.raises(ValueError, match="share"):
            settings.SETTINGS.save({"made_shares": bad})


def test_kinds_that_do_not_build_are_dropped_and_the_rest_fill_the_set(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flashtap.engine import sessions
    from flashtap.templates.runtime import TemplateRoundOut

    real = sessions.build_round

    def build(s: Session, mode: str, choices: int, seed: int | None, *rest: Any, **kw: Any) -> Any:
        if mode == Mode.COUNTING.value:
            raise ValueError("no pool")
        if mode == Mode.COLOURS.value:
            return None, None
        if mode == Mode.MATCHING.value:
            # a template that ignores the step asked for, and is sent in a template round's shape
            r, _ = real(s, mode, 2, seed, None, None, 0, rest[3])  # its first step lays out two tiles
            assert r is not None
            return None, TemplateRoundOut(
                template_id=mode,
                template_version=7,
                content_hash="h",
                snapshots={},
                seed=r.seed,
                level=0,
                choices=r.choices,
                scoring="option_match",
                interaction="choose",
                skills=r.skills,
                prompt=r.prompt,
                say=r.say,
            )
        return real(s, mode, choices, seed, *rest, **kw)

    monkeypatch.setattr(sessions, "build_round", build)
    learner = _learner(db)
    out = _make(db, learner, floor=2)
    assert out.status == made.GOOD
    assert out.dropped[Mode.COUNTING.value][0] == "ValueError: no pool"
    assert out.dropped[Mode.COLOURS.value][0] == "ValueError: colours built no round"
    rows = made.rounds_of(db, out.set_id)
    assert {r.mode for r in rows} <= {Mode.MATCHING.value, Mode.SHAPES.value}
    held = [r for r in rows if r.mode == Mode.MATCHING.value]
    assert held
    assert {(r.level, r.version) for r in held} == {(0, 7)}
    assert all("template_round" in r.payload for r in held)
    # asked for more than the kinds' own steps can give, the steps beside are tried, and the stuck template is named
    more = _make(db, learner, floor=200, now=NOW + timedelta(days=1))
    assert "It was built at step 0, not 1." in more.dropped[Mode.MATCHING.value]


def test_a_round_that_no_longer_builds_the_same_is_made_again_not_carried(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flashtap.engine import sessions

    learner = _learner(db)
    first = _make(db, learner)
    before = {r.id for r in made.rounds_of(db, first.set_id)}
    real = sessions.build_round

    def reworded(*args: Any, **kw: Any) -> Any:
        r, tr = real(*args, **kw)
        assert r is not None
        return r.model_copy(update={"prompt": r.prompt + "!"}), tr

    monkeypatch.setattr(sessions, "build_round", reworded)
    second = _make(db, learner, now=NOW + timedelta(days=1))
    assert (second.status, second.carried) == (made.GOOD, 0)
    assert made.rounds_of(db, first.set_id) == []
    now = made.rounds_of(db, second.set_id)
    assert before.isdisjoint(r.id for r in now)
    assert all(r.payload["round"]["prompt"].endswith("!") for r in now)


def test_one_learners_failure_leaves_the_others_their_sets(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    fox, owl = _learner(db), _learner(db, "Owl")
    real = made.make

    def make(s: Session, learner_id: str, *a: Any, **kw: Any) -> made.Made:
        if learner_id == fox:
            raise RuntimeError("the log could not be read")
        return real(s, learner_id, *a, **kw)

    monkeypatch.setattr(made, "make", make)  # the clock aside, the one thing a night cannot be made to do on demand
    now = datetime(2026, 3, 2, 3, 0, tzinfo=UTC)
    done = made.make_all(
        db, model.graph(), _config(), now, factor=2, floor=10, shares=SHARES, only=[fox, "nobody", owl]
    )
    assert [d.status for d in done] == [made.FAILED, made.FAILED, made.GOOD]
    assert "RuntimeError: the log could not be read" in (done[0].reason or "")
    assert made.current(db, fox) is None
    assert made.current(db, owl) is not None
    assert db.scalars(select(MadeSet.status).where(MadeSet.learner_id == fox)).all() == [made.FAILED]


def test_deleting_a_learner_deletes_their_sets_and_rounds(db: Session) -> None:
    fox = _learner(db)
    assert _make(db, fox).status == made.GOOD
    store.delete_learner(db, fox)
    assert db.scalars(select(MadeSet)).all() == []
    assert db.scalars(select(MadeRound)).all() == []


def test_the_setting_and_the_job_name_the_same_areas_and_default() -> None:
    from flashtap import settings

    assert settings.made_shares() == made.DEFAULT_SHARES
    assert set(made.parse_shares(made.DEFAULT_SHARES)) == set(made.AREA_NAMES)


def test_answers_dated_ahead_of_now_are_no_day_of_the_last_thirty() -> None:
    from types import SimpleNamespace

    # `wanted` reads only when an answer was given and whether it was struck out
    log: Any = [SimpleNamespace(struck=None, answered_at=NOW + timedelta(days=365, seconds=i)) for i in range(100)]
    assert made.wanted(log, NOW, factor=2, floor=40) == 40


def test_etch_not_answering_is_not_a_picture_being_there(db: Session) -> None:
    learner = _learner(db)
    out = _make(db, learner, pictures=lambda _: None)
    assert out.status == made.FAILED
    assert "strata-etch did not say its pictures are there." in next(iter(out.dropped.values()))


def test_rounds_another_build_carried_are_not_taken_from_it(db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    real = made.problems

    def meanwhile(payload: Any) -> list[str]:
        # another build commits its carry while this one is still building: the rounds, still unplayed, are in its set
        if db.get(MadeSet, "other") is None:
            db.add(
                MadeSet(id="other", learner_id=learner, made_at=NOW + timedelta(days=2), status=made.GOOD, counts={})
            )
            db.flush()
            for row in db.scalars(select(MadeRound).where(MadeRound.set_id == first.set_id)):
                row.set_id = "other"
            db.commit()
        return real(payload)

    monkeypatch.setattr(made, "problems", meanwhile)
    done = made.make_all(
        db, model.graph(), _config(), NOW + timedelta(days=1), factor=2, floor=6, shares=SHARES, only=[learner]
    )
    assert done[0].status == made.FAILED
    assert "another build carried" in (done[0].reason or "")
    current = made.current(db, learner)
    assert current is not None
    assert current.id == "other"
    assert len(made.rounds_of(db, "other", made.UNPLAYED)) == first.made  # every round stays where it was carried


def test_the_night_is_counted_from_three_by_the_local_clock_when_the_clocks_change() -> None:
    from zoneinfo import ZoneInfo

    from flashtap import jobs

    london = ZoneInfo("Europe/London")
    ran = datetime(2026, 10, 24, 3, 15, tzinfo=london)  # summer time; the clocks go back the next morning
    assert not jobs.make_due(datetime(2026, 10, 25, 2, 30, tzinfo=london), ran, london)
    assert jobs.make_due(datetime(2026, 10, 25, 3, 0, tzinfo=london), ran, london)
    # where the clocks go forward over three o'clock (02:45 to 03:45), the night still starts once
    chatham = ZoneInfo("Pacific/Chatham")
    before = datetime(2026, 9, 26, 3, 5, tzinfo=chatham)
    assert not jobs.make_due(datetime(2026, 9, 27, 2, 40, tzinfo=chatham), before, chatham)
    assert jobs.make_due(datetime(2026, 9, 27, 3, 45, tzinfo=chatham), before, chatham)
    assert not jobs.make_due(
        datetime(2026, 9, 27, 4, 0, tzinfo=chatham), datetime(2026, 9, 27, 3, 46, tzinfo=chatham), chatham
    )


# Ready drafts on watch, the hold list and negative rounds.

CLEAN = {
    "ok": True,
    "verify_errors": 0,
    "verify_warnings": 0,
    "render_defects": 0,
    "review_findings": [],
    "sanity_ok": True,
    "model_families": ["one", "two"],
}
LIVE = ["counting", "colours", "shapes", "colours_odd", "matching_odd", "matching_duo"]


@pytest.fixture
def drafts(db_env: str) -> Iterator[Session]:
    """Beside three live kinds: a ready draft (`colours_new`), a draft with no review (`colours_raw`), and two live
    negative rounds, one whose skill has a positive round (`colours_odd`) and two whose skill has none, one of them
    with two tiles (`matching_duo`)."""
    specs = syn.synthetic_templates_for_modes(MODES)
    negative = {"extensions": {"negative": True}}
    two = specs["matching"].steps
    extra = [
        specs["colours"].model_copy(update={"id": "colours_new"}),
        specs["colours"].model_copy(update={"id": "colours_raw"}),
        specs["colours"].model_copy(update={"id": "colours_odd"} | negative),
        specs["matching"].model_copy(update={"id": "matching_odd"} | negative),
        specs["matching"].model_copy(
            update={"id": "matching_duo", "steps": tuple(s.model_copy(update={"choices": 2}) for s in two)} | negative
        ),
    ]
    native = {k: v for k, v in specs.items() if k != "matching"}
    engine = create_engine(db_env)
    syn.seed_synthetic_db(engine, templates=[*native.values(), *extra], live_ids=LIVE, include_overlays=False)
    v = models.TEMPLATES.versions
    with engine.begin() as c:
        c.execute(update(v).where(v.c.template_id == "colours_new").values(review_summary=json.dumps(CLEAN)))
    with native_body.use_template_specs(native), Session(engine) as s:
        yield s
    engine.dispose()


def _night(db: Session, learner: str, **kw: Any) -> tuple[made.Made, list[MadeRound]]:
    out = made.make(
        db,
        learner,
        model.graph(),
        Config(choices=3, tries=0, live=LIVE),
        NOW,
        factor=2,
        floor=20,
        shares=SHARES,
        pictures=lambda _: True,
        **kw,
    )
    return out, made.rounds_of(db, out.set_id)


def test_a_ready_draft_is_made_on_watch_within_its_limits(drafts: Session) -> None:
    out, rows = _night(drafts, _learner(drafts))
    assert out.status == made.GOOD
    watch = [r for r in rows if r.watch]
    assert {r.mode for r in watch} == {"colours_new"}
    assert 1 <= len(watch) <= made.WATCH_PER  # three of a template until it has six answers
    assert len(watch) <= out.wanted // made.WATCH_SHARE
    assert not any(r.mode == "colours_raw" for r in rows)  # no review, not ready
    assert not any(r.watch for r in rows if r.mode != "colours_new")
    assert out.counts()["watch"] == len(watch)
    current = made.current(drafts, out.learner_id)
    assert current is not None
    assert current.counts["watch"] == len(watch)


def test_a_draft_waits_for_the_skills_before_its_own_though_no_live_kind_teaches_them(drafts: Session) -> None:
    """The draft asks for tch, dge and ge, which come after Phase 3's letters; only another draft teaches those."""
    spec = made.load_runtime_templates(made.sessions.engine_of(drafts))["colours_new"].spec
    for name, skill in (("late", "read_tch_dge_ge"), ("first", "gpc_phase3")):
        raw = spec.model_dump(mode="json")
        raw["id"] = name
        raw["curriculum"]["skills"] = [{"skill": f"english.word_reading.{skill}", "role": "primary"}]
        store = TemplateStore(made.sessions.engine_of(drafts), models.TEMPLATES)
        store.save_version(RoundTemplate.model_validate(raw), author="human", review_summary=CLEAN)
    learner = _learner(drafts)
    config = Config(choices=3, tries=0, live=LIVE)
    night = made._night(drafts, learner, model.graph(), config, NOW, "k", lambda _: True, ())
    assert {"late", "first", "colours_new"} <= night.on_watch
    aside = {c.mode: c.set_aside for c in night.weighed}
    assert aside["late"] is SetAside.NOT_YET
    assert aside["first"] is not SetAside.NOT_YET  # nothing here asks for what comes before it
    assert aside["colours_new"] is None


def test_a_waiting_draft_opens_once_the_skills_before_it_are_shown() -> None:
    tpl = syn.synthetic_templates_for_modes(MODES)["colours"]
    raw = tpl.model_dump(mode="json")
    raw["curriculum"]["skills"] = [{"skill": "english.word_reading.read_tch_dge_ge", "role": "primary"}]
    draft = RuntimeTemplate(
        id="late", version=1, status="draft", content_hash="", spec=RoundTemplate.model_validate(raw), snapshots={}
    )
    phase3 = "english.word_reading.gpc_phase3"
    assert phase3 in waits.before("english.word_reading.read_tch_dge_ge")  # through Phase 5, which has no round
    assert waits.unmet(draft, frozenset({phase3}), lambda _: False) == [phase3]
    assert waits.unmet(draft, frozenset({phase3}), lambda _: True) == []
    assert waits.unmet(draft, frozenset(), lambda _: False) == []  # nothing asks for it, so nobody could show it


def test_a_draft_waits_in_teaching_order_and_never_in_a_circle() -> None:
    """The curriculum's `facilitates` counts where it runs in band order, and no two skills wait for each other."""
    # usual order, not a need: a learner could read "sh" from shop signs first
    assert "literacy.gpc.grapheme_from_sound" in waits.before("literacy.gpc.consonant_digraphs")
    skills = bundle.load().skills
    band = {s.id: s.band for s in skills}
    track = "maths.number.numerals.number_track"
    assert band[track] > band["maths.number.verbal.one_more_less"]
    assert track not in waits.before("maths.verbal_count.one_more")  # from a later band: a help only
    names = {pack_skill(s.id) for s in skills}
    assert not [(s, p) for s in names for p in waits.before(s) if s in waits.before(p)]


def test_steps_a_review_named_count_as_negative_when_the_writer_left_the_mark_out(drafts: Session) -> None:
    v = models.TEMPLATES.versions
    summary = json.dumps({**CLEAN, "negative_steps": [0, 1, 2, 3, 4]})
    drafts.execute(update(v).where(v.c.template_id == "colours_new").values(review_summary=summary))
    drafts.commit()
    _, rows = _night(drafts, _learner(drafts))
    assert made.found_negative(drafts, made.load_runtime_templates(made.sessions.engine_of(drafts))) == {
        "colours_new": frozenset(range(5))
    }
    # its skill has a positive round the learner is not steady on yet, so it waits, as `colours_odd` does
    assert not any(r.mode == "colours_new" for r in rows)


def test_negative_rounds_are_a_tenth_at_most_and_wait_for_the_positive_round(drafts: Session) -> None:
    out, rows = _night(drafts, _learner(drafts))
    negative = [r for r in rows if r.negative]
    # `colours_odd` waits until the learner is steady on `colours`; nothing asks `matching_odd`'s skill positively;
    # `matching_duo` has two tiles, and a negative question needs three
    assert {r.mode for r in negative} == {"matching_odd"}
    assert len(negative) == out.wanted // made.NEGATIVE_SHARE == out.counts()["negative"]
    assert all(len(r.payload["template_round"]["options"]) >= marks.NEGATIVE_TILES for r in negative)


def test_nothing_on_the_hold_list_is_made_whatever_its_review(drafts: Session) -> None:
    _, rows = _night(drafts, _learner(drafts), hold=marks.parse_hold("colours_new,matching_*,counting"))
    assert rows
    assert not {r.mode for r in rows} & {"colours_new", "matching_odd", "counting"}
    assert made.watching(drafts.get_bind(), {}, ()) == set()  # pyright: ignore[reportArgumentType]


def test_a_carried_round_keeps_tonights_marks(drafts: Session) -> None:
    learner = _learner(drafts)
    _, first = _night(drafts, learner)
    for r in first:
        r.watch = r.negative = False  # as a set made before the marks existed
    drafts.commit()
    out, rows = _night(drafts, learner)
    assert out.carried
    assert {r.mode for r in rows if r.watch} == {"colours_new"}
    assert {r.mode for r in rows if r.negative} == {"matching_odd"}


def test_steady_on_the_positive_round_or_there_is_none() -> None:
    def answer(mode: str, right: bool, i: int) -> picker.Answer:
        at = NOW - timedelta(minutes=30 - i)
        return picker.Answer(mode=mode, level=0, right=right, at=at, weight=1.0, area="reading", options=3)

    def said(history: list[picker.Answer]) -> bool:
        return made.steady_from({"colours"}, history)

    assert made.steady_from(set(), [])
    assert not said([])
    assert not said([answer("colours", True, i) for i in range(4)])  # too few answers yet
    assert said([answer("colours", True, i) for i in range(5)])
    assert not said([answer("colours", False, i) for i in range(5)])
    assert not said([answer("shapes", True, i) for i in range(5)])  # another kind's answers


# The stuck rule, a first set, and the rebuild by hand.


def _missed(mode: str, n: int = 12) -> Any:
    from types import SimpleNamespace

    # what `picker.answers` reads of an event: twelve first answers at the lowest step, every one wrong
    return [
        SimpleNamespace(
            mode=mode,
            level=0,
            first_correct=False,
            answered_at=NOW - timedelta(days=1, minutes=i),
            taps=None,
            skills=[SimpleNamespace(skill="maths.b", role="primary")],
            options=3,
            struck=None,
            decision_id=None,
            trial=False,
        )
        for i in range(n)
    ]


def test_a_stuck_kind_is_not_made_and_the_kinds_it_rests_on_take_its_place() -> None:
    from flashtap.engine.policy import SetAside

    g = model.Graph(
        skills=("maths.a", "maths.b", "maths.c", "maths.z"),
        before={"maths.b": frozenset({"maths.a", "maths.z"})},
        after={"maths.a": frozenset({"maths.b"}), "maths.z": frozenset({"maths.b"})},
    )
    cands = [
        _cand("b", "maths.b", 5.0, level=0),
        _cand("a", "maths.a", 1.0).model_copy(update={"set_aside": SetAside.REPEAT}),  # only spaced out
        _cand("a2", "maths.a", 7.0),
        _cand("z", "maths.z", 1.0).model_copy(update={"set_aside": SetAside.DISABLED}),  # closed stays closed
        _cand("a3", "maths.a", 1.0).model_copy(update={"set_aside": SetAside.LATER}),  # whatever its band
        _cand("c", "maths.c", 1.0).model_copy(update={"set_aside": SetAside.REPEAT}),  # nothing stuck rests on it
        _cand("d", "maths.c", 2.0),
    ]
    open_, stuck = made.without_stuck(cands, _missed("b"), g, NOW)
    assert stuck == ["b"]
    assert [(c.mode, c.utility, c.set_aside) for c in open_] == [
        ("a", 5.0, None),
        ("a2", 7.0, None),
        ("a3", 5.0, None),
        ("d", 2.0, None),
    ]
    # too few answers to call it stuck: the plan is the engine's open candidates, as before
    open_, stuck = made.without_stuck(cands, _missed("b", 11), g, NOW)
    assert (stuck, [c.mode for c in open_]) == ([], ["b", "a2", "d"])


def _answer(db: Session, shown: MadeRound, n: int, *, right: bool, top: int = 0, sitting: str = "a") -> None:
    """`n` first answers to the kind of `shown` at its lowest step, or a step up each time as far as `top`, a minute
    apart, eight hours after the night."""
    from flashtap.learners.models import Attempt, Sitting

    at = NOW + timedelta(hours=8)
    db.add(Sitting(id=sitting * 32, learner_id=shown.learner_id, started_at=at, last_at=at))
    db.flush()
    for i in range(n):
        when = at + timedelta(minutes=i)
        db.add(
            Attempt(
                event_id=f"{sitting}{i:031x}",
                learner_id=shown.learner_id,
                session_id=sitting * 32,
                mode=shown.mode,
                version=shown.version,
                choices=3,
                seed=i,
                level=min(i, top),
                content={},
                mechanic="choose",
                options=3,
                skills=shown.payload["round"]["skills"],
                asked="next",
                presented_at=when,
                answered_at=when,
                received_at=when,
                first_answer={"option": "a"},
                first_correct=right,
                tries=1,
                outcome="correct" if right else "missed",
            )
        )
    db.commit()


def test_a_set_names_the_kinds_left_out_as_stuck(db: Session) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    kind = _most(db, first.set_id)
    shown = next(r for r in made.rounds_of(db, first.set_id) if r.mode == kind)
    _answer(db, shown, 12, right=False)  # twelve first answers at the kind's lowest step, every one wrong
    out = _make(db, learner, now=NOW + timedelta(days=1))
    assert out.status == made.GOOD
    assert out.stuck == [kind]
    assert out.counts()["stuck"] == 1
    assert kind not in {r.mode for r in made.rounds_of(db, out.set_id)}
    # Held as well, it is left out for the hold: it is not named as stuck and nothing is made in its place.
    held = _make(db, learner, now=NOW + timedelta(days=1, hours=1), hold=(kind,))
    assert (held.status, held.stuck) == (made.GOOD, [])
    assert kind not in {r.mode for r in made.rounds_of(db, held.set_id)}
    again = _make(db, learner, now=NOW + timedelta(days=9))  # the week over, it is made again
    assert again.stuck == []


def _play(db: Session, row: MadeRound) -> None:
    row.state, row.played_at = made.PLAYED, NOW
    db.commit()


def test_withdraw_takes_named_kinds_out_of_the_set_in_play_and_makes_nothing(db: Session) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    kind = _most(db, first.set_id)
    counting = [r for r in made.rounds_of(db, first.set_id) if r.mode == kind]
    assert len(counting) >= 2
    played = counting[0].id
    _play(db, counting[0])
    others = len(made.rounds_of(db, first.set_id)) - len(counting)
    out = made.withdraw(db, learner, [kind])
    assert (out.size, out.withdrawn, out.made) == (made.WITHDRAW, len(counting), 0)
    left = made.rounds_of(db, first.set_id)
    assert len(left) == others + 1
    kept = next(r for r in left if r.mode == kind)
    assert (kept.id, kept.state) == (played, made.WITHDRAWN)  # its record stays; it cannot be picked again
    assert made.withdraw(db, learner, [kind]).withdrawn == 0
    with pytest.raises(ValueError, match="Name the templates"):
        made.withdraw(db, learner, [])
    with pytest.raises(KeyError, match="No learner"):
        made.withdraw(db, "nobody", [kind])
    assert made.withdraw(db, _learner(db, "Hen"), ["counting"]).withdrawn == 0  # no set: nothing to take out


def _most(db: Session, set_id: str) -> str:
    """The kind a set holds most rounds of."""
    return Counter(r.mode for r in made.rounds_of(db, set_id)).most_common(1)[0][0]


def _quick(db: Session, learner: str, **kw: Any) -> made.Made:
    args: dict[str, Any] = {"factor": 2, "floor": 6, "shares": SHARES} | kw
    return made.quick(db, learner, model.graph(), _config(), NOW + timedelta(hours=6), **args)


def test_quick_makes_again_only_what_no_longer_builds_as_it_was_made(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flashtap.engine import sessions

    learner = _learner(db)
    first = _make(db, learner)
    before = {r.id: r.payload for r in made.rounds_of(db, first.set_id)}
    same = _quick(db, learner)
    assert (same.size, same.made, same.carried, same.dropped) == (made.QUICK, 0, len(before), {})
    assert {r.id for r in made.rounds_of(db, first.set_id)} == set(before)

    kind = _most(db, first.set_id)
    shapes = [r for r in made.rounds_of(db, first.set_id) if r.mode == kind]
    assert len(shapes) >= 2
    shown = shapes[0].id
    _play(db, shapes[0])
    real = sessions.build_round

    def build(s: Session, mode: str, *rest: Any, **kw: Any) -> Any:
        r, tr = real(s, mode, *rest, **kw)
        if mode == kind and r is not None:
            r = r.model_copy(update={"prompt": f"{r.prompt} {added[0]}"})  # the template's line was fixed
        return r, tr

    added = ["Look closely."]
    heard: list[Any] = []

    def voiced(payload: Any) -> list[str]:
        heard.append(payload)
        return []

    monkeypatch.setattr(sessions, "build_round", build)
    out = _quick(db, learner, voiced=voiced)
    assert out.status == made.GOOD
    # Only the rounds that came out changed have their clips checked, each once.
    assert len(heard) == len(shapes) - 1
    assert all(p["round"]["prompt"].endswith("Look closely.") for p in heard)
    assert out.made == len(shapes) - 1
    assert out.carried == len(before) - len(shapes)
    rows = made.rounds_of(db, first.set_id)  # the same set: play carries on through it
    assert made.current(db, learner).id == first.set_id  # type: ignore[union-attr]
    for r in rows:
        if r.mode != kind:
            assert (r.quick, r.payload) == (False, before[r.id])
        elif r.id == shown:
            assert (r.state, r.payload) == (made.PLAYED, before[shown])  # a played round is never touched
        else:
            assert r.quick
            assert r.payload["round"]["prompt"].endswith("Look closely.")
            assert r.id not in before

    # the next night makes a quick rebuild's rounds again and carries the rest
    night = _make(db, learner, now=NOW + timedelta(days=1))
    assert night.carried > 0
    assert not any(r.quick for r in made.rounds_of(db, night.set_id))
    # The line changes again and its clips cannot be checked: its unplayed rounds go, and the result says why.
    added[0] = "Look again."
    gone = _quick(db, learner, voiced=lambda _p: [str(1 / 0)])
    assert gone.made == 0
    assert "Its voice could not be checked: ZeroDivisionError" in gone.dropped[kind][0]
    assert [r.id for r in made.rounds_of(db, first.set_id) if r.mode == kind] == [shown]


def test_quick_for_named_kinds_makes_rounds_of_one_the_set_has_none_of(db: Session) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    kind = _most(db, first.set_id)
    made.withdraw(db, learner, [kind])
    others = len(made.rounds_of(db, first.set_id))
    out = _quick(db, learner, names=[kind])
    assert out.made >= 1
    assert out.carried == 0  # only the named kind was looked at
    rows = made.rounds_of(db, first.set_id)
    new = [r for r in rows if r.mode == kind]
    assert len(rows) == others + out.made == others + len(new)
    assert all(r.quick and r.spread == 0 and made.problems(r.payload) == [] for r in new)


def test_quick_drops_a_round_that_no_longer_passes_and_a_kind_no_longer_played(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    n = len(made.rounds_of(db, first.set_id))
    kind = _most(db, first.set_id)
    counting = sum(1 for r in made.rounds_of(db, first.set_id) if r.mode == kind)
    gone = made.quick(
        db,
        learner,
        model.graph(),
        Config(choices=3, tries=0, live=[m.value for m in MODES if m.value != kind]),
        NOW + timedelta(hours=6),
        factor=2,
        floor=6,
        shares=SHARES,
    )
    assert gone.dropped[kind][0] == "It is not played now."
    assert len(made.rounds_of(db, first.set_id)) == n - counting
    out = _quick(db, learner, pictures=lambda _: False)
    assert out.made == 0
    assert made.rounds_of(db, first.set_id, made.UNPLAYED) == []
    assert "A picture it draws is missing." in next(iter(out.dropped.values()))


def test_a_new_learners_first_set_is_the_quick_size(db: Session) -> None:
    learner = _learner(db)
    out = _quick(db, learner)
    assert (out.size, out.status) == (made.QUICK, made.GOOD)
    rows = made.rounds_of(db, out.set_id)
    assert len(rows) == out.made >= 6
    assert all(r.quick for r in rows)
    # The clips of a first set are checked as the night's are: with none that pass, no round is made.
    heard: list[Any] = []

    def voiced(payload: Any) -> list[str]:
        heard.append(payload)
        return ["Its clip is not there."]

    none = _quick(db, _learner(db, "Hen"), voiced=voiced)
    assert (none.status, none.made) == (made.FAILED, 0)
    assert heard
    # A set checked again makes no new round, so it asks for no clip.
    heard.clear()
    assert _quick(db, learner, voiced=voiced).made == 0
    assert heard == []


def test_rebuild_runs_each_size_and_a_failure_leaves_the_set_as_it_was(db: Session) -> None:
    learner = _learner(db)
    args: dict[str, Any] = {"factor": 2, "floor": 6, "shares": SHARES}
    g, later = model.graph(), NOW + timedelta(hours=6)
    full = made.rebuild(db, g, _config(), NOW, made.FULL, **args)
    assert [(d.size, d.status) for d in full] == [(made.FULL, made.GOOD)]
    held = {r.id for r in made.rounds_of(db, full[0].set_id)}
    with pytest.raises(ValueError, match="withdraw, quick, full"):
        made.rebuild(db, g, _config(), later, "huge", **args)
    with pytest.raises(ValueError, match="Name the templates"):
        made.rebuild(db, g, _config(), later, made.WITHDRAW, **args)
    failed = made.rebuild(db, g, _config(), later, made.QUICK, only=["nobody", learner], **args)
    assert [(d.status, d.size) for d in failed] == [(made.FAILED, made.QUICK), (made.GOOD, made.QUICK)]
    assert "The quick rebuild failed and the set stays as it was" in (failed[0].reason or "")
    assert {r.id for r in made.rounds_of(db, full[0].set_id)} == held
    out = made.rebuild(db, g, _config(), later, made.WITHDRAW, names=[_most(db, full[0].set_id)], **args)
    assert out[0].withdrawn > 0
    gone = made.rebuild(db, g, _config(), later, made.WITHDRAW, names=["counting"], only=["nobody"], **args)
    assert [(d.status, d.size) for d in gone] == [(made.FAILED, made.WITHDRAW)]


def test_adding_a_learner_queues_their_first_set_and_the_rebuild_runs_by_hand(
    db: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from fastapi.testclient import TestClient

    from flashtap import cli, jobs
    from flashtap.server.app import create_app, job_queue

    monkeypatch.setenv("FLASHTAP_MADE_FLOOR", "6")
    app = create_app()
    with TestClient(app) as client:
        fox = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    q = job_queue(app)
    # Only this kind is run: the other jobs a server start queues (the voice build, the sync) are not this test's,
    # and run in the test's own process they took its worker down on Windows.
    only = {jobs.ROUNDS_MAKE: jobs.HANDLERS[jobs.ROUNDS_MAKE]}
    done = None
    while (step := q.step(only)) is not None:  # the night job is queued beside it
        job = q.get(step.id)
        if job is not None and job.kind == jobs.ROUNDS_MAKE and job.options.get("learners") == [fox]:
            assert job.options["size"] == made.QUICK
            done = job
            break
    assert done is not None
    assert (done.state, done.result["size"], done.result["failed"]) == ("done", made.QUICK, [])
    assert done.result["made"] >= 6
    db.expire_all()
    cur = made.current(db, fox)
    assert cur is not None
    assert all(r.quick for r in made.rounds_of(db, cur.id))

    assert cli.main(["rounds", "rebuild", "withdraw"]) == 1
    assert "Name the templates to withdraw." in capsys.readouterr().err
    assert cli.main(["rounds", "rebuild", "quick", "--learner", "Fox"]) == 0
    assert "Fox: good, 0 made, " in capsys.readouterr().out
    assert cli.main(["rounds", "rebuild", "withdraw", "--template", _most(db, cur.id)]) == 0
    assert "Fox: good, " in (said := capsys.readouterr().out)
    assert "withdrawn" in said
    assert cli.main(["rounds", "rebuild", "full", "--learner", "Fox"]) == 0
    assert "carried" in capsys.readouterr().out

    q.enqueue(jobs.ROUNDS_MAKE, {"size": "huge"})
    step = q.step(only)
    assert step is not None
    bad = q.get(step.id)
    assert bad is not None
    assert (bad.state, bad.result["failed"]) == ("done", ["A rebuild is one of withdraw, quick, full, not 'huge'."])


def _answers(kind: str, rights: list[bool], level: int | None = 2) -> list[picker.Answer]:
    return [
        picker.Answer(kind, level, r, NOW - timedelta(days=2, minutes=len(rights) - i), 1.0, "number", 3)
        for i, r in enumerate(rights)
    ]


def test_a_known_kind_is_one_at_its_top_step_with_nearly_every_late_answer_right() -> None:
    steps = {"counting": 3}
    top = _cand("counting", "maths.number.count").model_copy(update={"level": 2})
    nineteen = _answers("counting", [False] * 5 + [True] * 9 + [False] + [True] * 10)  # 19 of the last 20
    assert made.fully_known(top, nineteen, steps)
    assert not made.fully_known(top, _answers("counting", [True] * 18 + [False, False]), steps)  # 18 of 20
    assert not made.fully_known(top, _answers("counting", [True] * 19), steps)  # too few to say
    assert not made.fully_known(top.model_copy(update={"level": 1}), nineteen, steps)  # a step still to climb
    assert not made.fully_known(top, nineteen, {})  # how many steps it has is not known
    assert made.fully_known(top.model_copy(update={"level": None}), nineteen, {})  # a kind with no steps


def test_a_known_kind_is_made_only_when_its_review_is_due() -> None:
    steps = {"counting": 3, "shapes": 3}
    known = _cand("counting", "maths.number.count", 2.0).model_copy(update={"level": 2, "action": Why.CONSOLIDATE})
    other = _cand("shapes", "maths.shape.name").model_copy(update={"level": 0})
    history = _answers("counting", [True] * 20) + _answers("shapes", [True] * 20, level=0)
    kept, gone = made.without_known([known, other], history, steps)
    assert ([c.mode for c in kept], [c.mode for c in gone]) == (["shapes"], ["counting"])
    due = known.model_copy(update={"action": Why.REVIEW})
    assert made.without_known([due, other], history, steps) == ([due, other], [])


def _top(db: Session, mode: str) -> int:
    templates = load_runtime_templates(sessions.engine_of(db))
    return step_counts_of(list(templates.values()))[mode] - 1


def test_a_night_leaves_out_a_known_kind_and_says_so(db: Session) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    top = made.rounds_of(db, first.set_id)
    kind = _most(db, first.set_id)
    shown = next(r for r in top if r.mode == kind)
    _answer(db, shown, 40, right=True, top=_top(db, kind))  # right every time, from the lowest step to the top
    out = _make(db, learner, now=NOW + timedelta(days=1))
    cur = made.current(db, learner)
    assert cur is not None
    assert (out.status, out.known, cur.counts["known"]) == (made.GOOD, [kind], 1)
    assert all(r.opener for r in made.rounds_of(db, out.set_id) if r.mode == kind)  # only to open a sitting with
    # Asked for by name, it is made.
    named = _quick(db, learner, names=[kind])
    assert (named.status, named.made) == (made.GOOD, made.PER_STEP)
    # When no other kind can fill the set, the known one does, and is not named as left out.
    others = [m.value for m in MODES if m.value != kind]
    alone = _make(db, learner, now=NOW + timedelta(days=2), hold=others)
    assert (alone.status, alone.known) == (made.GOOD, [])
    assert {r.mode for r in made.rounds_of(db, alone.set_id)} == {kind}
    # Tried for that and failing its checks, it is named as dropped and not as left out.
    broken = _make(db, learner, now=NOW + timedelta(days=3), hold=others, pictures=lambda _: False)
    assert (broken.status, broken.known, set(broken.dropped)) == (made.FAILED, [], {kind})


def test_a_set_is_made_at_the_learners_step_and_not_the_warm_ups(db: Session) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    kind = _most(db, first.set_id)
    _answer(db, next(r for r in made.rounds_of(db, first.set_id) if r.mode == kind), 1, right=True)
    out = _make(db, learner, now=NOW + timedelta(days=1), floor=40)
    own = {r.level for r in made.rounds_of(db, out.set_id) if r.mode == kind and r.spread == 0}
    assert own == {1}  # up a step after the right answer, and not laid out a step easier


def test_a_known_kind_a_stuck_one_rests_on_is_still_made(db: Session) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    kind = _most(db, first.set_id)
    shown = next(r for r in made.rounds_of(db, first.set_id) if r.mode == kind)
    _answer(db, shown, 40, right=True, top=_top(db, kind))
    other = next(r for r in made.rounds_of(db, first.set_id) if r.skill != shown.skill)
    graph = model.graph()
    under = replace(graph, before={**graph.before, other.skill: frozenset({shown.skill})})
    assert _make(db, learner, now=NOW + timedelta(days=1)).known == [kind]
    _answer(db, other, 12, right=False, sitting="b")  # the real rule: twelve first answers, every one wrong
    out = made.make(db, learner, under, _config(), NOW + timedelta(days=1, hours=1), factor=2, floor=6, shares=SHARES)
    assert (out.stuck, out.known) == ([other.mode], [])
    assert kind in {r.mode for r in made.rounds_of(db, out.set_id)}


def test_a_set_holds_rounds_to_open_with_on_what_the_learner_knows(db: Session) -> None:
    learner = _learner(db)
    first = _make(db, learner)
    assert first.openers == 0  # a new learner knows nothing yet
    kind = _most(db, first.set_id)
    _answer(db, next(r for r in made.rounds_of(db, first.set_id) if r.mode == kind), 20, right=True)
    out = _make(db, learner, now=NOW + timedelta(days=1), floor=40)
    rows = [r for r in made.rounds_of(db, out.set_id) if r.opener]
    assert out.openers == out.counts()["openers"] == len(rows) == made.OPENERS
    assert {(r.mode, r.level, r.spread) for r in rows} == {
        (kind, 0, -1)
    }  # the step last played, not the harder one next
    assert not any(r.watch or r.negative for r in rows)
    # Carried to the next night they are still the ones to open with, and a small set keeps room for the rest.
    later = _make(db, learner, now=NOW + timedelta(days=2), floor=8, factor=1)
    kept = [r for r in made.rounds_of(db, later.set_id) if r.opener]
    assert len(kept) == later.openers == later.wanted // made.OPENERS_MOST
    assert {r.id for r in kept} <= {r.id for r in rows}
    held = _make(db, learner, now=NOW + timedelta(days=2, hours=1), hold=(kind,))
    assert held.openers == 0


# What a ready draft does to the other kinds while it is weighed.


def _tpl(tid: str, primary: str, *also: str, status: str = "live", wait: tuple[str, ...] = ()) -> Any:
    from types import SimpleNamespace

    return SimpleNamespace(
        id=tid, status=status, pack_primary_skill=primary, pack_skills=(primary, *also), pack_wait_on_skills=wait
    )


def test_a_draft_on_watch_closes_no_live_kind_and_no_two_drafts_close_each_other() -> None:
    g = model.graph()
    whole, ten = "maths.composition.part_whole", "maths.composition.bonds_to_10"
    assert whole in g.before[ten]
    watched = frozenset({whole, ten})

    def waits(tpl: Any, taught: frozenset[str] = frozenset(), seen: frozenset[str] = watched) -> frozenset[str]:
        return template_policy._needs(tpl, g, taught, {}, 0, seen)  # pyright: ignore[reportPrivateUsage]

    split = _tpl("split", whole, ten, status=marks.WEIGHED)  # credits bonds to 10 as well
    bonds = _tpl("bonds", ten, status=marks.WEIGHED)
    assert ten not in waits(split)
    assert whole in waits(bonds)  # new rounds still come in the graph's order
    assert not waits(_tpl("live", ten))  # a live kind waits on nothing only a draft teaches
    assert whole in waits(_tpl("live", ten), frozenset({whole}), frozenset())  # as on any live kind


def test_a_night_is_never_narrowed_to_a_taste_of_a_harder_band(
    drafts: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[bool] = []
    real = made.decide

    def spy(*a: Any, **kw: Any) -> Any:
        asked.append(kw["taste"])
        return real(*a, **kw)

    monkeypatch.setattr(made, "decide", spy)
    _night(drafts, _learner(drafts))
    assert asked == [False]

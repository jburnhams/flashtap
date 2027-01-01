"""The night job (engine/made.py): a learner's next day of rounds, made ahead, checked, shared out and carried over."""

import json
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from flashtap.engine import made, marks, model, picker
from flashtap.engine.policy import Candidate, Config, Why
from flashtap.learners import models, store
from flashtap.learners.models import MadeRound, MadeSet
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
    # the stamp is the real clock's: an hour on from it is the next night when the suite runs in the hour before three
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

    def build(s: Session, mode: str, choices: int, seed: int | None, *rest: Any) -> Any:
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
        return real(s, mode, choices, seed, *rest)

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

    def reworded(*args: Any) -> Any:
        r, tr = real(*args)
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

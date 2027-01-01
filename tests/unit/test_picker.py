"""The picker (engine/picker.py): the predicted chance, the scored choice, and play served from the made set."""

import json
from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session
from strata_python.db.web import database

from flashtap import cli, settings
from flashtap.engine import correction, held, made, madereview, model, picker, policy, sessions, template_policy
from flashtap.engine.picker import Answer, Day
from flashtap.engine.policy import Config, SetAside
from flashtap.learners import store
from flashtap.learners.models import TEMPLATES, Attempt, Decision, MadeRound, Sitting
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import native_body
from tests import _synthetic as syn

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
MODES = [Mode.COUNTING, Mode.COLOURS, Mode.SHAPES, Mode.MATCHING]
SHARES = made.parse_shares(made.DEFAULT_SHARES)
WEIGHTS = picker.parse_weights("")


def _a(mode: str = "counting", right: bool = True, ago: timedelta = timedelta(minutes=5), **kw: Any) -> Answer:
    args: dict[str, Any] = {"level": 1, "weight": 1.0, "area": "number", "options": 3} | kw
    return Answer(mode=mode, right=right, at=NOW - ago, **args)


def _row(id_: str, mode: str = "counting", level: int | None = 1, area: str = "number", p: float = 0.6) -> MadeRound:
    return MadeRound(
        id=id_,
        set_id="s",
        learner_id="l",
        mode=mode,
        template_id=None,
        target_skill=None,
        version=1,
        choices=3,
        seed=1,
        level=level,
        skill="maths.number.count",
        area=area,
        spread=0,
        p_right=p,
        payload={"round": {"options": [1, 2, 3]}},
    )


# The two numbers.


def test_weights_are_read_and_bad_ones_refused() -> None:
    assert picker.parse_weights("rate=2, miss = 0")["rate"] == 2
    assert picker.parse_weights("rate=2")["learning"] == 1  # one not named keeps its default
    for bad in ("speed=1", "rate", "rate=fast", "rate=-1", "rate=inf"):
        with pytest.raises(ValueError, match="weight"):
            picker.parse_weights(bad)
    assert settings.SETTINGS.save({"picker_weights": " rate = 2 "})["picker_weights"] == "rate=2"
    with pytest.raises(ValueError, match="factor"):
        settings.SETTINGS.save({"picker_weights": "speed=1"})
    assert settings.picker()


def test_the_starting_guess_joins_the_kinds_record_and_is_never_under_a_lucky_tap() -> None:
    assert picker.guess(0.6, None, 3) == 0.6
    assert picker.guess(0.6, (10, 0), 3) == 0.6  # too few answers to say
    assert picker.guess(0.6, (20, 20), 3) == 0.8
    assert picker.guess(0.1, None, 4) == 0.25
    assert picker.guess(0.1, None, 0) == 0.1  # a placing round has no lucky tap


def test_the_chance_follows_recent_answers_the_latest_most() -> None:
    assert picker.predicted(0.6, 1, [], NOW) == 0.6
    up = picker.predicted(0.6, 1, [_a(right=True)] * 4, NOW)
    down = picker.predicted(0.6, 1, [_a(right=False)] * 4, NOW)
    assert down < 0.6 < up
    late_right = picker.predicted(0.6, 1, [_a(right=False), _a(right=True)], NOW)
    late_wrong = picker.predicted(0.6, 1, [_a(right=True), _a(right=False)], NOW)
    assert late_wrong < late_right


def test_a_rushed_miss_counts_for_less_than_a_considered_one() -> None:
    considered = picker.predicted(0.6, 1, [_a(right=False)] * 3, NOW)
    rushed = picker.predicted(0.6, 1, [_a(right=False, weight=picker.RUSHED_WEIGHT)] * 3, NOW)
    assert considered < rushed < 0.6


def test_the_chance_moves_for_a_step_and_for_time_away() -> None:
    same = [_a(level=1)]
    at = picker.predicted(0.6, 1, same, NOW)
    assert picker.predicted(0.6, 2, same, NOW) < at < picker.predicted(0.6, 0, same, NOW)
    old = [_a(level=1, ago=timedelta(days=5))]
    assert picker.predicted(0.6, 1, old, NOW) == pytest.approx(at - 0.05)
    ancient = [_a(level=1, ago=timedelta(days=90))]
    assert picker.predicted(0.6, 1, ancient, NOW) == pytest.approx(at - picker.MOST_LOST)
    assert picker.predicted(0.01, 1, [_a(right=False)] * 9, NOW) == 0.02
    assert picker.predicted(0.99, 1, [_a()] * 9, NOW) == 0.98


def test_a_kind_is_stuck_at_its_lowest_step_when_no_better_than_chance() -> None:
    misses = [_a(right=i % 3 == 0, level=0, ago=timedelta(days=1)) for i in range(12)]
    assert picker.stuck(misses, 0, NOW)
    assert not picker.stuck(misses[:11], 0, NOW)  # too few to say
    assert not picker.stuck(misses, 1, NOW)  # not its lowest step
    assert not picker.stuck([_a(right=True, level=0)] * 12, 0, NOW)
    assert not picker.stuck([_a(right=False, level=0, ago=timedelta(days=8))] * 12, 0, NOW)  # the week is over
    assert not picker.stuck([_a(right=False, level=0, options=0)] * 12, 0, NOW)  # placing: no chance to compare


def test_a_stuck_kind_rests_a_whole_week_from_the_answer_that_showed_it() -> None:
    # Twelve misses over thirteen days: the fortnight is counted back from the last of them, so the first growing
    # older than a fortnight does not end the rest early.
    misses = [_a(right=False, level=0, ago=timedelta(days=5 + i)) for i in range(13, 1, -1)]
    assert picker.stuck(misses, 0, NOW)  # the first is 18 days back, the last 7: the week runs from the last
    assert not picker.stuck(misses, 0, NOW + timedelta(hours=1))
    # Answers since, too few to say anything themselves, do not end the rest early.
    since = [_a(right=True, level=0, ago=timedelta(hours=h)) for h in (3, 2, 1)]
    assert picker.stuck([*misses, *since], 0, NOW)


def test_the_day_so_far_and_time_away() -> None:
    history = [
        _a(ago=timedelta(days=2)),
        _a(right=True, ago=timedelta(minutes=30)),
        _a(
            mode="colours",
            right=False,
            ago=timedelta(minutes=20),
            weight=picker.RUSHED_WEIGHT,
            area="other",
            rushed=True,
        ),
    ]
    today = picker.day(history, NOW)
    assert today.modes == ("counting", "colours")
    assert today.areas == ("number", "other")
    assert today.rate == pytest.approx(1 / 1.3)
    assert not today.missed_last  # a rushed miss is not answered with an easier round
    assert picker.day(history[:1], NOW).rate is None
    assert picker.day([*history, _a(right=False, ago=timedelta(minutes=1))], NOW).missed_last
    assert not picker.away(history, NOW)
    assert picker.away(history[:1], NOW)
    assert picker.away([], NOW)


def test_each_factor_of_the_score() -> None:
    new = picker.score(_row("a"), 0.6, [], Day(), SHARES, WEIGHTS, NOW)
    assert new.factors["learning"] == 1.0
    assert not new.known
    unsteady = picker.score(_row("a"), 0.6, [_a(right=False)] * 5, Day(), SHARES, WEIGHTS, NOW)
    assert unsteady.factors["learning"] == 0.7
    fresh = picker.score(_row("a"), 0.6, [_a()] * 5, Day(), SHARES, WEIGHTS, NOW)
    rested = picker.score(_row("a"), 0.6, [_a(ago=timedelta(days=2))] * 5, Day(), SHARES, WEIGHTS, NOW)
    assert fresh.known
    assert (fresh.factors["learning"], rested.factors["learning"]) == (0.1, 0.4)
    # The day's rate: behind the target, a likely right answer scores higher; ahead of it, a harder round does.
    behind = Day(n=4, right=1)
    ahead = Day(n=4, right=4)
    assert (
        picker.score(_row("a"), 0.9, [], behind, SHARES, WEIGHTS, NOW).factors["rate"]
        > picker.score(_row("a"), 0.4, [], behind, SHARES, WEIGHTS, NOW).factors["rate"]
    )
    assert (
        picker.score(_row("a"), 0.9, [], ahead, SHARES, WEIGHTS, NOW).factors["rate"]
        < picker.score(_row("a"), 0.4, [], ahead, SHARES, WEIGHTS, NOW).factors["rate"]
    )
    # An area that has had more than its share scores lower.
    full = Day(areas=("number",) * 4, modes=("x",) * 4)
    assert picker.score(_row("a"), 0.6, [], full, SHARES, WEIGHTS, NOW).factors["area"] < 0
    assert picker.score(_row("a", area="reading"), 0.6, [], full, SHARES, WEIGHTS, NOW).factors["area"] > 0
    assert picker.score(_row("a"), 0.6, [], Day(), {}, WEIGHTS, NOW).factors["area"] == 0
    # Variety: not the same kind within three rounds, and none over 8% of a long day.
    assert picker.score(_row("a"), 0.6, [], Day(modes=("counting", "x")), SHARES, WEIGHTS, NOW).factors["variety"] == -1
    spaced = Day(modes=("counting", "x", "y", "z"))
    assert picker.score(_row("a"), 0.6, [], spaced, SHARES, WEIGHTS, NOW).factors["variety"] == 0
    long_day = Day(modes=("counting", "counting", *("x",) * 10))
    assert picker.score(_row("a"), 0.6, [], long_day, SHARES, WEIGHTS, NOW).factors["variety"] == -1
    # After a miss, the easier round.
    missed = Day(missed_last=True)
    assert picker.score(_row("a"), 0.9, [], missed, SHARES, WEIGHTS, NOW).factors["miss"] > 0
    assert picker.score(_row("a"), 0.3, [], missed, SHARES, WEIGHTS, NOW).factors["miss"] < 0
    assert new.score == pytest.approx(sum(WEIGHTS[k] * v for k, v in new.factors.items()))


def test_the_first_question_after_time_away_is_a_likely_one_on_a_known_kind() -> None:
    rows = [_row("new", "colours", p=0.95), _row("known", "counting", p=0.6), _row("other", "shapes", p=0.5)]
    history = [_a(ago=timedelta(hours=3))] * 6
    found = picker.choose(rows, history, NOW, "k", shares=SHARES, weights=WEIGHTS)
    assert found is not None
    pick, probability, opener, scored = found
    assert opener
    assert pick.id == "known"  # the only kind they know, though another has the higher chance
    assert probability == 1.0
    assert {s.id for s in scored} == {"new", "known", "other"}
    # With no kind known, the highest chances of any.
    found = picker.choose(rows, [], NOW, "k", shares=SHARES, weights=WEIGHTS)
    assert found is not None
    assert found[1] == pytest.approx(1 / 3)


def test_a_round_made_to_open_with_is_kept_for_it() -> None:
    kept = _row("kept", "counting", p=0.5)
    kept.opener = True
    rows = [kept, _row("known", "counting", p=0.9), _row("new", "colours", p=0.3)]
    away, here = [_a(ago=timedelta(hours=3))] * 6, [_a()] * 6

    def picked(rows: list[MadeRound], history: list[Answer], **kw: Any) -> tuple[set[str], bool]:
        found = [picker.choose(rows, history, NOW, f"k{i}", shares=SHARES, weights=WEIGHTS, **kw) for i in range(20)]
        return {f[0].id for f in found if f is not None}, any(f is not None and f[2] for f in found)

    assert picked(rows, away) == ({"kept"}, True)
    assert picked(rows, here) == ({"known", "new"}, False)
    assert picked([kept], here) == ({"kept"}, False)  # with nothing else new, it is played before the set goes round
    assert picked(rows, here, again=True) == ({"kept"}, False)  # going round is by the order played, kept or not


def test_the_draw_is_among_the_best_few_and_can_be_made_again() -> None:
    rows = [_row(f"r{i}", f"kind{i}", p=0.3 + i / 20) for i in range(8)]
    history = [_a(mode="other", ago=timedelta(minutes=3))]
    record = {("kind0", 1): (40, 40)}
    a = picker.choose(rows, history, NOW, "s:1", shares=SHARES, weights=WEIGHTS, record=record)
    b = picker.choose(rows, history, NOW, "s:1", shares=SHARES, weights=WEIGHTS, record=record)
    assert a is not None
    assert b is not None
    assert a[0].id == b[0].id
    assert not a[2]
    opened = picker.choose(rows, history, NOW + picker.GAP, "s:1", shares=SHARES, weights=WEIGHTS)
    assert opened is not None
    assert opened[2]  # gentle by time away alone, not by where a sitting starts
    best = [s.id for s in a[3][: picker.BEST]]
    assert a[0].id in best
    assert a[1] == pytest.approx(1 / picker.BEST)
    assert [s.score for s in a[3]] == sorted((s.score for s in a[3]), reverse=True)
    drawn = {
        found[0].id
        for i in range(40)
        if (found := picker.choose(rows, history, NOW, f"s:{i}", shares=SHARES, weights=WEIGHTS, record=record))
    }
    assert drawn == set(best)  # every one of the best few can come up, and nothing else


def test_a_stuck_kind_is_left_out_and_nothing_left_is_no_pick() -> None:
    stuck = [_a(right=False, level=0, ago=timedelta(minutes=9))] * 12
    rows = [_row("low", level=0), _row("up", level=1), _row("free", "colours", level=None)]
    found = picker.choose(rows, stuck, NOW, "k", shares=SHARES, weights=WEIGHTS)
    assert found is not None
    assert [s.id for s in found[3]] == ["free"]
    assert picker.choose(rows[:2], stuck, NOW, "k", shares=SHARES, weights=WEIGHTS) is None
    # With the lowest step's round gone from the set, the kind is stuck all the same.
    assert picker.choose(rows[1:2], stuck, NOW, "k", shares=SHARES, weights=WEIGHTS) is None


def test_going_round_again_takes_the_first_that_may_be_played_and_is_no_gentle_opener() -> None:
    stuck = [_a(right=False, level=0, ago=timedelta(hours=3))] * 12  # away long enough for a gentle opener
    rows = [_row("stuck", level=0), _row("hard", "colours", p=0.3), _row("easy", "shapes", p=0.9)]
    found = picker.choose(rows, stuck, NOW, "k", shares=SHARES, weights=WEIGHTS, again=True)
    assert found is not None
    row, _, opener, scored = found
    assert (row.id, opener) == ("hard", False)  # by its place, not the likeliest
    assert {s.id for s in scored} == {"hard", "easy"}
    assert picker.choose([], [], NOW, "k", shares=SHARES, weights=WEIGHTS) is None


# Play served from the set.


@pytest.fixture
def client(db_env: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("FLASHTAP_GAMES_EVERY", "0")
    specs = syn.synthetic_templates_for_modes(MODES)
    syn.seed_synthetic_db(
        create_engine(db_env), templates=list(specs.values()), live_ids=list(specs), include_overlays=False
    )
    with native_body.use_template_specs(specs), TestClient(create_app()) as c:
        yield c


def _db(client: TestClient) -> Session:
    return Session(database(client.app).engine())  # pyright: ignore[reportArgumentType]


def _learner(client: TestClient, nickname: str = "Fox") -> str:
    return client.post("/api/learners", json={"nickname": nickname}).json()["id"]


def _set(client: TestClient, learner: str, floor: int = 6) -> list[str]:
    """A made set for `learner`; the ids of its rounds."""
    with _db(client) as db:
        config = Config(choices=4, tries=0, live=[m.value for m in MODES])
        out = made.make(
            db,
            learner,
            model.graph(),
            config,
            store.now(),
            factor=2,
            floor=floor,
            shares=SHARES,
            pictures=lambda _: True,
        )
        assert out.status == made.GOOD
        return [r.id for r in made.rounds_of(db, out.set_id)]


def _session(client: TestClient, learner: str) -> str:
    return client.post("/api/v1/sessions", json={"learner_id": learner}).json()["id"]


def _next(client: TestClient, session: str, seq: int) -> dict[str, Any]:
    r = client.post(f"/api/v1/sessions/{session}/next", json={"seq": seq})
    assert r.status_code == 200, r.text
    return r.json()


def _answer(
    client: TestClient, learner: str, d: dict[str, Any], right: bool, taps: dict[str, Any] | None = None
) -> None:
    r = d["round"]
    first = {"option": next(o["id"] for o in r["options"] if o["correct"] is right)}
    body = {k: r[k] for k in ("mode", "version", "content", "choices", "seed", "level")}
    now = store.now().isoformat()
    sent = client.post(
        "/api/attempts",
        json=body
        | {"event_id": f"e-{d['id']}"[:36], "learner_id": learner, "session_id": d["session_id"], "asked": "next"}
        | {"presented_at": now, "answered_at": now, "first_answer": first, "tries": 1}
        | {"outcome": "right" if right else "missed", "decision_id": d["id"]}
        | ({"taps": taps} if taps else {}),
    )
    assert sent.status_code == 200, sent.text


def _decision(client: TestClient, id_: str) -> Decision:
    with _db(client) as db:
        return db.get_one(Decision, id_)


def test_a_round_is_played_from_the_made_set_and_its_choice_is_logged(client: TestClient) -> None:
    learner = _learner(client)
    ids = _set(client, learner)
    session = _session(client, learner)
    d = _next(client, session, 0)
    assert d["policy"] == picker.POLICY
    assert d["rationale"] == ["made_ahead", "gentle_opener"]
    assert "made ready for today" in d["why"]
    row = _decision(client, d["id"])
    kept = row.picker
    assert kept is not None
    assert kept["made"] in ids
    assert kept["opener"]
    assert not kept["again"]
    assert kept["day_rate"] is None
    assert {c["made"] for c in kept["candidates"]} == set(ids)
    assert set(kept["factors"]) == set(picker.FACTORS)
    assert "factors" in kept["candidates"][0]
    with _db(client) as db:
        shown = db.get_one(MadeRound, kept["made"])
        assert shown.state == made.PLAYED
        assert shown.played_at is not None
        stored = dict(shown.payload["round"])
        sent = dict(d["round"])
        stored.pop("tries")
        sent.pop("tries")
        assert stored == sent  # the record made at night is what the learner sees
        assert d["probability"] == pytest.approx(1 / min(picker.BEST, len(ids)))
    assert _next(client, session, 0)["id"] == d["id"]  # asked again: the same decision
    # A rushed miss is logged, read at a lower weight, and the next round is another of the set.
    _answer(client, learner, d, right=False, taps={"shut": 3, "opened": 100, "taps": [], "pointer": "touch"})
    with _db(client) as db:
        history = picker.answers(store.events(db, learner))
        assert [a.weight for a in history] == [picker.RUSHED_WEIGHT]
        assert history[0].area == shown.area
    e = _next(client, session, 1)
    assert e["policy"] == picker.POLICY
    missed = (d["round"]["mode"], d["round"]["level"])
    with _db(client) as db:  # which round opens is a draw, so whether the set has another like it is not fixed
        more = [i for i in ids if i != kept["made"] and (r := db.get_one(MadeRound, i)) and (r.mode, r.level) == missed]
    assert e["rationale"] == (["made_ahead", "same_after_miss"] if more else ["made_ahead"])
    assert ((e["round"]["mode"], e["round"]["level"]) == missed) is bool(more)
    second = _decision(client, e["id"]).picker
    assert second is not None
    assert second["made"] != kept["made"]
    assert kept["made"] not in {c["made"] for c in second["candidates"]}  # shown once
    assert second["day_rate"] == 0
    _answer(client, learner, e, right=True)


def test_a_made_round_the_engine_sets_aside_only_for_its_band_is_still_played(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = _learner(client)
    _set(client, learner)
    session, decide, why = _session(client, learner), sessions.decide, SetAside.LATER

    def closed(*a: Any, **kw: Any) -> Any:
        c = decide(*a, **kw)
        return c.model_copy(update={"candidates": [x.model_copy(update={"set_aside": why}) for x in c.candidates]})

    monkeypatch.setattr(sessions, "decide", closed)
    d = _next(client, session, 0)
    assert d["policy"] == picker.POLICY  # the night worked its band out for its own area
    _answer(client, learner, d, right=True)
    with monkeypatch.context() as gone:  # a sound it needs was taken back since the night
        gone.setattr(template_policy, "unvoiced", lambda *_: True)
        e = _next(client, session, 1)
        assert e["policy"].startswith("utility@")
    _answer(client, learner, e, right=True)
    why = SetAside.PREREQUISITE
    assert _next(client, session, 2)["policy"].startswith("utility@")  # a gap found since the night still stops it


def test_with_no_set_or_the_picker_off_the_engine_chooses(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    learner = _learner(client)
    session = _session(client, learner)
    d = _next(client, session, 0)
    assert d["policy"].startswith("utility@")
    assert _decision(client, d["id"]).picker is None
    _answer(client, learner, d, right=True)
    _set(client, learner)
    monkeypatch.setenv("FLASHTAP_PICKER", "off")
    assert _next(client, session, 1)["policy"].startswith("utility@")


def _spoil(client: TestClient, ids: list[str]) -> None:
    with _db(client) as db:
        rows = [db.get_one(MadeRound, i) for i in ids]
        for r in rows:
            r.payload = {"round": dict(r.payload["round"]) | {"prompt": "something else"}}
        if rows:
            rows[0].seed = -1  # this one will not build at all
        db.commit()


def test_a_made_round_that_no_longer_builds_as_stored_is_withdrawn(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = _learner(client)
    ids = _set(client, learner)
    good = ids[-1]
    _spoil(client, ids[:-1])
    monkeypatch.setattr(sessions, "PICK_TRIES", len(ids))
    kept = _decision(client, _next(client, _session(client, learner), 0)["id"]).picker
    assert kept is not None
    assert kept["made"] == good
    with _db(client) as db:
        states = {r.id: r.state for r in db.scalars(select(MadeRound))}
    assert states[good] == made.PLAYED
    assert set(states.values()) <= {made.PLAYED, made.WITHDRAWN, made.UNPLAYED}
    assert made.PLAYED not in {s for i, s in states.items() if i != good}


def test_after_a_few_spoiled_rounds_the_engine_plays_its_own(client: TestClient) -> None:
    learner = _learner(client)
    ids = _set(client, learner)
    _spoil(client, ids)
    d = _next(client, _session(client, learner), 0)
    assert d["policy"].startswith("utility@")
    with _db(client) as db:
        states = [r.state for r in db.scalars(select(MadeRound))]
    assert states.count(made.WITHDRAWN) == sessions.PICK_TRIES  # kept with the decision that was logged


def test_a_kind_taken_back_since_the_night_is_not_played(client: TestClient) -> None:
    learner = _learner(client)
    ids = _set(client, learner)
    with _db(client) as db:
        modes = {db.get_one(MadeRound, i).mode for i in ids}
    keep = sorted(modes)[0]
    gone = sorted(modes - {keep})
    assert gone
    with _db(client) as db:  # as taking each back to draft does
        db.execute(update(TEMPLATES.templates).where(TEMPLATES.templates.c.id.in_(gone)).values(status="draft"))
        db.commit()
    session = _session(client, learner)
    played: list[str] = []
    for seq in range(4):
        d = _next(client, session, seq)
        if d["action"] != "round":
            break
        assert d["round"]["mode"] not in gone
        played += [d["policy"]]
        _answer(client, learner, d, right=True)
    assert picker.POLICY in played  # the kind still live is played from the set


def test_the_engines_forecasts_are_fitted_only_on_its_own_rounds(client: TestClient) -> None:
    learner = _learner(client)
    _set(client, learner)
    session = _session(client, learner)
    d = _next(client, session, 0)
    assert d["policy"] == picker.POLICY
    _answer(client, learner, d, right=True)
    with _db(client) as db:
        assert correction.answers(db) == []
        row = db.get_one(Decision, d["id"])
        row.policy = d["policy"].replace("picker@", "utility@")
        db.commit()
        assert len(correction.answers(db)) == 1


def test_a_picked_round_is_not_a_difference_when_decisions_are_remade(
    client: TestClient, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    learner = _learner(client)
    _set(client, learner)
    session = _session(client, learner)
    d = _next(client, session, 0)
    assert d["policy"] == picker.POLICY
    export = client.get(f"/api/learners/{learner}/export").json()
    saved = tmp_path / "fox.json"
    saved.write_text(json.dumps(export), encoding="utf-8")
    assert cli.main(["learners", "rebuild", str(saved)]) == 0
    said = capsys.readouterr().out
    assert "ok: 0 engine decision(s) remade exactly" in said
    assert "1 picked round(s) not remade" in said
    out = client.post("/api/v1/evaluations/replay", json={"learner_id": learner})
    assert out.status_code == 200, out.text
    assert out.json()["differences"] == []
    assert out.json()["reproduced"] == 0


def test_a_set_played_through_goes_round_least_recently_played_first(client: TestClient) -> None:
    learner = _learner(client)
    ids = _set(client, learner)
    assert len(ids) > picker.AGAIN_AFTER
    with _db(client) as db:
        for i, id_ in enumerate(ids):
            r = db.get_one(MadeRound, id_)
            r.state, r.played_at = made.PLAYED, store.now() - timedelta(hours=len(ids) - i)
        db.commit()
    session = _session(client, learner)
    d = _next(client, session, 0)
    assert d["rationale"] == ["made_ahead", "seen_again"]
    assert "come round again" in d["why"]
    kept = _decision(client, d["id"]).picker
    assert kept is not None
    assert kept["made"] == ids[0]
    assert kept["again"]
    assert d["probability"] == 1.0


def test_a_set_with_nothing_to_play_leaves_the_engine_to_choose(client: TestClient) -> None:
    learner = _learner(client)
    ids = _set(client, learner)
    with _db(client) as db:
        for id_ in ids:
            db.get_one(MadeRound, id_).state = made.WITHDRAWN
        db.commit()
    assert _next(client, _session(client, learner), 0)["policy"].startswith("utility@")


def test_a_picker_that_fails_does_not_stop_play(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    learner = _learner(client)
    _set(client, learner)

    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("no")

    monkeypatch.setattr(picker, "pick", broken)
    assert _next(client, _session(client, learner), 0)["policy"].startswith("utility@")


def test_the_kinds_record_is_read_across_all_play(client: TestClient) -> None:
    learner = _learner(client)
    _set(client, learner)
    session = _session(client, learner)
    d = _next(client, session, 0)
    _answer(client, learner, d, right=True)
    key = (d["round"]["mode"], d["round"]["level"])
    other = _learner(client, "Owl")
    with _db(client) as db:  # the same round answered by another learner, missed
        first = db.scalars(select(Decision).where(Decision.id == d["id"])).one()
        row = db.get_one(MadeRound, first.picker["made"])  # pyright: ignore[reportOptionalSubscript]
        for r in made.rounds_of(db, row.set_id):  # the one round is all that is left of the set, now the other's
            r.state, r.played_at, r.learner_id = made.WITHDRAWN, None, other
        row.state = made.UNPLAYED
        db.get_one(made.MadeSet, row.set_id).learner_id = other
        db.commit()
    again = _next(client, _session(client, other), 0)
    assert (again["round"]["mode"], again["round"]["level"]) == key
    _answer(client, other, again, right=False)
    with _db(client) as db:
        assert picker.records(db, {key, ("none", 0)}) == {key: (2, 1)}
        assert picker.records(db, set()) == {}


def test_a_round_that_cannot_be_built_now_is_withdrawn_like_a_changed_one(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = _learner(client)
    _set(client, learner)
    build = sessions.build_round
    calls = {"n": 0}

    def once_broken(*a: Any, **kw: Any) -> Any:
        calls["n"] += 1
        if calls["n"] == 1:
            raise ValueError("its pack moved on")
        return build(*a, **kw)

    monkeypatch.setattr(sessions, "_build_for", once_broken)
    d = _next(client, _session(client, learner), 0)
    assert d["policy"] == picker.POLICY
    with _db(client) as db:
        states = [r.state for r in db.scalars(select(MadeRound))]
    assert (states.count(made.WITHDRAWN), states.count(made.PLAYED)) == (1, 1)


def test_what_was_stored_is_compared_with_what_builds_now() -> None:
    class Built(BaseModel):
        prompt: str
        tries: int | None = None

    as_made = sessions._as_made  # pyright: ignore[reportPrivateUsage]
    shown: Any = Built(prompt="How many?", tries=2)
    assert as_made({"round": {"prompt": "How many?", "tries": None}}, shown, None)  # tries are the sitting's
    assert as_made({"template_round": {"prompt": "How many?"}}, None, shown)
    assert not as_made({"round": {"prompt": "How many now?"}}, shown, None)
    assert not as_made({"round": {"prompt": "How many?"}}, None, shown)  # stored as one shape, built as the other
    assert not as_made({"round": {"prompt": "How many?"}}, None, None)


def test_a_kept_correction_and_a_round_with_no_step_start_the_chance(client: TestClient) -> None:
    fitted = correction.Correction(
        id="c", at=NOW, base=0.7, weights=[2.0, 1.0, 0.0, 0.0, 0.0], rows=300, loss=0.5, engine_loss=0.6
    )
    rows = [_row("a", level=None, p=0.5)]
    plain = picker.choose(rows, [], NOW, "k", shares=SHARES, weights=WEIGHTS)
    moved = picker.choose(rows, [], NOW, "k", shares=SHARES, weights=WEIGHTS, form=(fitted, {}, []))
    assert plain is not None
    assert moved is not None
    assert moved[0].p > plain[0].p
    assert picker.predicted(0.6, None, [_a(level=None)], NOW) == picker.predicted(0.6, None, [_a(level=3)], NOW)
    with _db(client) as db:
        assert picker.pick(db, _learner(client, "Hen"), [], NOW, "k", shares=SHARES, weights=WEIGHTS) is None


# Marks: rounds on watch and negative rounds.


def _marked(id_: str, mode: str, *, watch: bool = False, negative: bool = False, p: float = 0.6) -> MadeRound:
    row = _row(id_, mode, p=p)
    row.watch, row.negative = watch, negative
    return row


def test_neither_a_round_on_watch_nor_a_negative_one_is_the_first_question() -> None:
    rows = [
        _marked("watch", "new_kind", watch=True, p=0.97),
        _marked("odd", "odd_kind", negative=True, p=0.96),
        _marked("plain", "counting", p=0.4),
    ]
    found = picker.choose(rows, [], NOW, "k", shares=SHARES, weights=WEIGHTS)
    assert found is not None
    assert (found[0].id, found[2]) == ("plain", True)  # the only one that may open, though the least likely
    assert {s.id for s in found[3]} == {"watch", "odd", "plain"}  # all are logged as weighed
    assert [(s.watch, s.negative) for s in sorted(found[3], key=lambda s: s.id)] == [
        (False, True),
        (False, False),
        (True, False),
    ]
    # With nothing else in the set a marked round is played, since nothing is built during play.
    only = picker.choose(rows[:2], [], NOW, "k", shares=SHARES, weights=WEIGHTS)
    assert only is not None
    assert only[0].id == "watch"


def test_a_round_waiting_for_its_review_is_no_candidate_while_rounds_are_held() -> None:
    waiting = _row("waiting", "counting", p=0.97)
    waiting.review = madereview.DUE
    rows = [waiting, _row("plain", "shapes", p=0.3)]
    for i in range(20):
        found = picker.choose(rows, [], NOW, f"k{i}", shares=SHARES, weights=WEIGHTS, hold=True)
        assert found is not None
        assert (found[0].id, found[0].waiting) == ("plain", False)
        assert {s.id: s.waiting for s in found[3]} == {"waiting": True, "plain": False}  # still logged as weighed
    # A quick rebuild's round is the one exception: it may be played before its review.
    waiting.quick = True
    quick = picker.choose(rows[:1], [], NOW, "k", shares=SHARES, weights=WEIGHTS, hold=True)
    assert quick is not None
    assert (quick[0].id, quick[0].waiting) == ("waiting", False)
    waiting.quick = False
    # Alone it is no pick while held (`pick` then looks at rounds seen before), and with no reviewer at work it was
    # never kept back.
    assert picker.choose(rows[:1], [], NOW, "k", shares=SHARES, weights=WEIGHTS, hold=True) is None
    free = picker.choose(rows, [], NOW, "k", shares=SHARES, weights=WEIGHTS)
    assert free is not None
    assert free[0].id == "waiting"  # the likelier opener


def _waiting(client: TestClient, ids: Sequence[str]) -> None:
    with _db(client) as db:
        for r in (db.get_one(MadeRound, i) for i in ids):
            r.review = madereview.DUE
        db.commit()


def _picked(client: TestClient, learner: str, session: str, seq: int) -> dict[str, Any]:
    kept = _decision(client, _play_one(client, learner, session, seq, right=True)["id"]).picker
    assert kept is not None
    return kept


def test_rounds_wait_for_their_review_only_while_a_reviewer_is_at_work(client: TestClient) -> None:
    learner = _learner(client)
    ids = _set(client, learner, floor=12)
    session = _session(client, learner)
    _waiting(client, ids)
    with _db(client) as db:
        assert not madereview.at_work(db, store.now())
    first = _picked(client, learner, session, 0)
    assert (first["hold"], first["waiting"]) == (False, True)  # no review has ever come back, so nothing waits
    # A review comes back clean on one round not yet played: it is the next one, whatever the others score.
    clean = next(i for i in ids if i != first["made"])
    with _db(client) as db:
        row = db.get_one(MadeRound, clean)
        row.review, row.reviewed_at = madereview.CLEAN, store.now()
        db.commit()
        assert madereview.at_work(db, store.now())
        assert not madereview.at_work(db, store.now() + madereview.HOLD + timedelta(hours=1))
    second = _picked(client, learner, session, 1)
    assert (second["made"], second["waiting"], second["hold"]) == (clean, False, True)
    assert sum(1 for c in second["candidates"] if c.get("waiting")) == len(ids) - 2  # who was kept back is logged
    # Every new round left is waiting and too few have been played for the set to go round: one is shown, and logged
    # as shown before its review.
    third = _picked(client, learner, session, 2)
    assert (third["waiting"], third["hold"], third["again"]) == (True, True, False)


def test_a_round_seen_before_is_played_ahead_of_one_waiting_for_its_review(client: TestClient) -> None:
    learner = _learner(client)
    ids = _set(client, learner, floor=12)
    session = _session(client, learner)
    played = [_picked(client, learner, session, seq)["made"] for seq in range(picker.AGAIN_AFTER + 1)]
    with _db(client) as db:
        for r in (db.get_one(MadeRound, i) for i in played):
            r.review, r.reviewed_at = madereview.CLEAN, store.now()
        db.commit()
    _waiting(client, [i for i in ids if i not in played])
    nxt = _picked(client, learner, session, len(played))
    assert (nxt["made"], nxt["again"], nxt["waiting"]) == (played[0], True, False)
    assert sorted(nxt["held"]) == sorted(i for i in ids if i not in played)  # the new rounds passed over are logged


def test_negative_rounds_are_kept_apart_and_not_straight_after_a_miss() -> None:
    rows = [_marked("odd", "odd_kind", negative=True, p=0.75), _marked("plain", "shapes", p=0.1)]

    def drawn(history: list[Answer], rows: list[MadeRound] = rows) -> set[str]:
        return {
            found[0].id
            for i in range(30)
            if (found := picker.choose(rows, history, NOW, f"s:{i}", shares=SHARES, weights=WEIGHTS))
        }

    def past(*negative: bool, right: bool = True) -> list[Answer]:
        """Answers a minute apart, the latest last."""
        n = len(negative)
        return [
            _a(mode=f"k{i}", ago=timedelta(minutes=n - i), negative=neg, right=right or i < n - 1)
            for i, neg in enumerate(negative)
        ]

    assert "odd" in drawn(past(*[False] * 6))  # nothing in the way
    assert drawn(past(True, *[False] * 4)) == {"plain"}  # a negative round four rounds back
    assert "odd" in drawn(past(True, *[False] * 5))  # five rounds back: far enough
    assert drawn(past(*[False] * 6, right=False)) == {"plain"}  # the last answer was a miss
    assert drawn(past(True), rows[:1]) == {"odd"}  # nothing else to play
    # Going round again keeps the same rule: the first in order that may be played.
    again = picker.choose(rows, past(True), NOW, "k", shares=SHARES, weights=WEIGHTS, again=True)
    assert again is not None
    assert again[0].id == "plain"


def test_an_answer_is_negative_by_its_kind_or_by_the_made_rounds_mark() -> None:
    class E(BaseModel):
        mode: str
        level: int | None = 0
        first_correct: bool = True
        answered_at: datetime = NOW
        taps: None = None
        skills: list[Any] = []
        options: int = 3
        struck: None = None
        trial: bool = False
        decision_id: None = None

    log: Any = [E(mode="odd_start"), E(mode="colours_odd", level=1), E(mode="colours_odd", level=0), E(mode="counting")]
    got = picker.answers(log, frozenset({("colours_odd", 1)}))
    assert {(a.mode, a.level): a.negative for a in got} == {
        ("odd_start", 0): True,
        ("colours_odd", 1): True,
        ("colours_odd", 0): False,
        ("counting", 0): False,
    }


CLEAN = {
    "ok": True,
    "verify_errors": 0,
    "verify_warnings": 0,
    "render_defects": 0,
    "review_findings": [],
    "sanity_ok": True,
    "model_families": ["one", "two"],
}


@pytest.fixture
def watched(db_env: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """The four live kinds and a ready draft, `colours_new`, that has never been live."""
    monkeypatch.setenv("FLASHTAP_GAMES_EVERY", "0")
    monkeypatch.setenv("FLASHTAP_SESSION_ROUNDS", "60")
    monkeypatch.setenv("FLASHTAP_BREAK_EVERY", "0")
    monkeypatch.setenv("FLASHTAP_TRIAL_MAX_ACTIVE", "0")  # the engine's canary would claim the draft and play it
    specs = syn.synthetic_templates_for_modes(MODES)
    new = specs["colours"].model_copy(update={"id": "colours_new"})
    engine = create_engine(db_env)
    syn.seed_synthetic_db(engine, templates=[*specs.values(), new], live_ids=list(specs), include_overlays=False)
    with engine.begin() as c:
        c.execute(
            update(TEMPLATES.versions)
            .where(TEMPLATES.versions.c.template_id == "colours_new")
            .values(review_summary=json.dumps(CLEAN))
        )
    with native_body.use_template_specs(specs), TestClient(create_app()) as c:
        yield c


def _watch_set(client: TestClient, learner: str) -> None:
    with _db(client) as db:
        config = Config(choices=4, tries=0, live=[m.value for m in MODES])
        out = made.make(
            db, learner, model.graph(), config, store.now(), factor=2, floor=20, shares=SHARES, pictures=lambda _: True
        )
        assert (out.status, out.watch) == (made.GOOD, made.WATCH_PER)


def _answer_template(client: TestClient, learner: str, d: dict[str, Any]) -> None:
    tr = d["template_round"]
    now = store.now().isoformat()
    sent = client.post(
        "/api/attempts",
        json={"mode": tr["candidate_key"], "version": tr["template_version"], "template_id": tr["template_id"]}
        | {k: tr[k] for k in ("choices", "seed", "level")}
        | {"content": {}, "event_id": f"e-{d['id']}"[:36], "learner_id": learner, "session_id": d["session_id"]}
        | {"asked": "next", "presented_at": now, "answered_at": now, "first_answer": {"option": tr["answer"]}}
        | {"tries": 1, "outcome": "right", "decision_id": d["id"]},
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["first_correct"]


def _play(client: TestClient, learner: str, session: str, seqs: range) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for seq in seqs:
        d = _next(client, session, seq)
        assert d["action"] == "round"
        out.append(d)
        if d.get("template_round"):
            _answer_template(client, learner, d)
        else:
            _answer(client, learner, d, right=True)
    return out


def test_a_ready_draft_is_played_on_watch_never_first_and_its_answer_is_judged(watched: TestClient) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    session = _session(watched, learner)
    played = _play(watched, learner, session, range(20))  # the whole set
    on_watch = [d for d in played if "on_watch" in d["rationale"]]
    assert len(on_watch) == made.WATCH_PER
    assert "on_watch" not in played[0]["rationale"]
    assert all(d["template_round"]["template_id"] == "colours_new" for d in on_watch)
    assert "being watched" in on_watch[0]["why"]
    kept = _decision(watched, on_watch[0]["id"]).picker
    assert kept is not None
    assert kept["watch"]
    assert not kept["negative"]
    assert any(c.get("watch") for c in kept["candidates"])
    with _db(watched) as db:
        assert made.answered(db, {"colours_new"}) == {"colours_new": made.WATCH_PER}
        assert made.answered(db, set()) == {}


def test_a_round_on_watch_is_not_played_once_its_template_is_held_or_changed(
    watched: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    learner = _learner(watched)
    _watch_set(watched, learner)
    monkeypatch.setenv("FLASHTAP_MADE_HOLD", "colours_new")
    session = _session(watched, learner)
    played = _play(watched, learner, session, range(17))  # every round but the three on watch
    assert not any("on_watch" in d["rationale"] for d in played)
    assert all(d["policy"] == picker.POLICY for d in played)


# A missed round coming back, rounds seen before, and one session a day.


def _play_one(client: TestClient, learner: str, session: str, seq: int, right: bool) -> dict[str, Any]:
    d = _next(client, session, seq)
    assert d["action"] == "round", d
    _answer(client, learner, d, right=right)
    return d


def test_a_missed_round_is_due_back_after_five_others_the_same_day(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLASHTAP_TRIES", "1")  # each round gives one try, so a miss had no second go
    learner = _learner(client)
    _set(client, learner)
    session = _session(client, learner)
    missed = _play_one(client, learner, session, 0, right=False)
    assert missed["policy"] == picker.POLICY
    assert missed["round"]["tries"] == 1
    kept = _decision(client, missed["id"]).picker
    assert kept is not None
    for seq in range(1, picker.BACK_AFTER):
        _play_one(client, learner, session, seq, right=True)
    with _db(client) as db:
        log, showings = store.events(db, learner), picker.shown(db, learner)
        assert picker.due_back(log, showings, store.now()) == []  # four others so far
    _play_one(client, learner, session, picker.BACK_AFTER, right=True)
    with _db(client) as db:
        log, showings = store.events(db, learner), picker.shown(db, learner)
        assert picker.due_back(log, showings, store.now()) == [kept["made"]]
        assert picker.due_back(log, showings, store.now() + timedelta(days=1)) == []  # only the same day
        again = [picker.Shown("d", kept["made"], True)]  # once it has been back it is not due again
        assert picker.due_back(log, [*showings, *again], store.now()) == []
        two_tries = [e.model_copy(update={"tries": 2}) for e in log]  # a second try was given: it does not come back
        assert picker.due_back(two_tries, showings, store.now()) == []
        assert picker.first_showings([*showings, *again]) == frozenset(s.decision for s in showings)


def _use_up(client: TestClient, ids: Sequence[str]) -> None:
    """Leaves nothing in the set to play for the first time."""
    with _db(client) as db:
        for r in (db.get_one(MadeRound, i) for i in ids):
            if r.state == made.UNPLAYED:
                r.state = made.WITHDRAWN
        db.commit()


def _missed_then_five(client: TestClient, learner: str, session: str) -> tuple[dict[str, Any], str]:
    """A one-try miss and five right answers after it; the missed decision and its made round's id."""
    missed = _play_one(client, learner, session, 0, right=False)
    kept = _decision(client, missed["id"]).picker
    assert kept is not None
    for seq in range(1, picker.BACK_AFTER + 1):
        _play_one(client, learner, session, seq, right=True)
    return missed, kept["made"]


def test_a_round_due_back_is_played_once_more_and_its_answer_counts_for_less(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLASHTAP_TRIES", "1")
    learner = _learner(client)
    ids = _set(client, learner)
    session = _session(client, learner)
    missed = _play_one(client, learner, session, 0, right=False)
    kept = _decision(client, missed["id"]).picker
    assert kept is not None
    for seq in range(1, picker.BACK_AFTER + 1):
        _play_one(client, learner, session, seq, right=True)
    with _db(client) as db:  # nothing else is left to play for the first time
        for r in (db.get_one(MadeRound, i) for i in ids):
            if r.state == made.UNPLAYED:
                r.state = made.WITHDRAWN
        db.commit()
    back = _next(client, session, picker.BACK_AFTER + 1)
    assert back["rationale"] == ["made_ahead", "missed_before"]
    assert "back once more" in back["why"]
    log = _decision(client, back["id"]).picker
    assert log is not None
    assert (log["made"], log["back"], log["again"]) == (kept["made"], True, False)
    assert (back["round"]["mode"], back["round"]["seed"]) == (missed["round"]["mode"], missed["round"]["seed"])
    _answer(client, learner, back, right=False)
    # The next decision reads the day as the picker does: the answer to the round that came back counted half, and
    # as a considered miss all the same.
    after = _decision(client, _next(client, session, picker.BACK_AFTER + 2)["id"]).picker
    assert after is not None
    assert after["day_answers"] == 1 + picker.BACK_AFTER + picker.REPEAT_WEIGHT
    assert after["day_rate"] == round(picker.BACK_AFTER / after["day_answers"], 4)
    assert after["again"] is True
    with _db(client) as db:
        showings = picker.shown(db, learner)
        repeats = frozenset(s.decision for s in showings if s.repeat)
        assert back["id"] in repeats
        history = picker.answers(store.events(db, learner), repeats=repeats)
        assert history[-1].weight == picker.REPEAT_WEIGHT
        assert {a.weight for a in history[:-1]} == {1.0}
        assert picker.day(history, store.now()).missed_last  # not rushed, so the next round leans easier
        assert picker.due_back(store.events(db, learner), showings, store.now()) == []


def test_the_set_goes_round_when_the_round_due_back_is_of_a_stuck_kind(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLASHTAP_TRIES", "1")
    learner = _learner(client)
    ids = _set(client, learner, floor=12)
    session = _session(client, learner)
    missed, made_id = _missed_then_five(client, learner, session)
    with _db(client) as db:  # the rest of the set was played on an earlier day
        for r in (db.get_one(MadeRound, i) for i in ids):
            if r.state == made.UNPLAYED:
                r.state, r.played_at = made.PLAYED, store.now() - timedelta(days=2)
        db.commit()
    with _db(client) as db:  # the missed kind is now stuck: a run of misses at its lowest step
        first = db.scalars(select(Attempt).where(Attempt.decision_id == missed["id"])).one()
        first.level = 0
        for i in range(picker.STUCK_ANSWERS):
            copy = {c.name: getattr(first, c.name) for c in Attempt.__table__.columns if c.name != "id"}
            db.add(Attempt(**(copy | {"event_id": f"stuck-{i}", "decision_id": None})))
        db.commit()
        log, showings = store.events(db, learner), picker.shown(db, learner)
        assert picker.due_back(log, showings, store.now()) == [made_id]
    nxt = _next(client, session, picker.BACK_AFTER + 1)
    log = _decision(client, nxt["id"]).picker
    assert nxt["policy"] == picker.POLICY  # the round due back may not be played: the set goes round
    assert log is not None
    assert (log["again"], log["back"]) == (True, False)
    assert nxt["round"]["mode"] != missed["round"]["mode"]


def test_a_round_due_back_that_was_made_ahead_and_never_shown_is_still_due(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FLASHTAP_TRIES", "1")
    learner = _learner(client)
    ids = _set(client, learner)
    session = _session(client, learner)
    _, made_id = _missed_then_five(client, learner, session)
    _use_up(client, ids)
    with _db(client) as db:
        first_shown = db.get_one(MadeRound, made_id).played_at
    ahead = _next(client, session, picker.BACK_AFTER + 1)
    assert "missed_before" in ahead["rationale"]
    with _db(client) as db:
        before = db.get_one(MadeRound, made_id).played_at
        held.ahead(db, learner)
        late = store.now() + picker.GAP + timedelta(minutes=1)
        assert held.resume(db, learner, lambda _d, _c: True, at=late) == (None, [])
        db.commit()
    with _db(client) as db:
        row = db.get_one(MadeRound, made_id)
        assert row.state == made.PLAYED
        assert row.played_at != before
        assert first_shown is not None
        assert picker.utc(row.played_at) == picker.utc(first_shown)  # as it was after its first showing
        kept = db.get_one(Decision, ahead["id"]).picker
        assert kept is not None
        assert kept["unseen"] is True
        showings = picker.shown(db, learner)
        assert ahead["id"] not in {s.decision for s in showings}  # the decision showed nothing
        assert picker.due_back(store.events(db, learner), showings, store.now()) == [made_id]


def test_a_sitting_soon_after_the_last_answer_carries_on_without_a_gentle_opener(client: TestClient) -> None:
    learner = _learner(client)
    _set(client, learner)
    first = _play_one(client, learner, _session(client, learner), 0, right=True)
    assert "gentle_opener" in first["rationale"]  # nothing answered before: a session opens
    second = _next(client, _session(client, learner), 0)
    assert second["policy"] == picker.POLICY
    assert "gentle_opener" not in second["rationale"]  # the day's session carries on


def test_a_round_made_ahead_is_made_again_when_it_opens_a_session_after_time_away(client: TestClient) -> None:
    learner = _learner(client)
    _set(client, learner)
    _play_one(client, learner, _session(client, learner), 0, right=True)
    ahead = _next(client, _session(client, learner), 0)  # chosen while the learner had not been away
    assert "gentle_opener" not in ahead["rationale"]
    log = _decision(client, ahead["id"]).picker
    assert log is not None
    with _db(client) as db:
        held.ahead(db, learner)
        assert db.get_one(MadeRound, log["made"]).state == made.PLAYED
        soon = store.now() + timedelta(minutes=30)
        info, _ = held.resume(db, learner, lambda _d, _c: True, at=soon)
        assert info is not None  # back within two hours: the round made ahead is played
    with _db(client) as db:
        held.ahead(db, learner)
        late = store.now() + picker.GAP + timedelta(minutes=1)
        assert held.resume(db, learner, lambda _d, _c: True, at=late) == (None, [])
        assert db.get_one(MadeRound, log["made"]).state == made.UNPLAYED  # never shown, so still to play


def test_a_round_made_ahead_in_a_session_that_offered_choices_is_still_to_play(client: TestClient) -> None:
    learner = _learner(client)
    _set(client, learner)
    session = _session(client, learner)
    ahead = _next(client, session, 0)
    log = _decision(client, ahead["id"]).picker
    assert log is not None
    with _db(client) as db:
        sitting = db.get_one(Sitting, session)
        sitting.config = {**(sitting.config or {}), "choice_every": 5}  # planned before 0.169.0
        held.ahead(db, learner)
        assert held.resume(db, learner, lambda _d, _c: True) == (None, [])
    with _db(client) as db:
        assert db.get_one(MadeRound, log["made"]).state == made.UNPLAYED
        assert ahead["id"] not in {s.decision for s in picker.shown(db, learner)}


def test_a_round_seen_before_that_was_made_ahead_stays_played_when_made_again(client: TestClient) -> None:
    learner = _learner(client)
    _set(client, learner)
    _play_one(client, learner, _session(client, learner), 0, right=True)
    ahead = _next(client, _session(client, learner), 0)
    with _db(client) as db:
        row = db.get_one(Decision, ahead["id"])
        assert row.picker is not None
        made_id = row.picker["made"]
        before = store.now() - timedelta(hours=5)
        row.picker = row.picker | {"again": True, "before": before.isoformat()}  # as when the set had gone round
        db.commit()
        held.ahead(db, learner)
        late = store.now() + picker.GAP + timedelta(minutes=1)
        assert held.resume(db, learner, lambda _d, _c: True, at=late) == (None, [])
        shown_before = db.get_one(MadeRound, made_id)
        assert shown_before.state == made.PLAYED  # it had been shown before
        assert picker.utc(shown_before.played_at) == before  # and keeps its place as the set goes round


def test_a_log_from_before_the_last_showing_was_kept_leaves_a_round_seen_before_played(client: TestClient) -> None:
    learner = _learner(client)
    _set(client, learner)
    _play_one(client, learner, _session(client, learner), 0, right=True)
    ahead = _next(client, _session(client, learner), 0)
    with _db(client) as db:
        row = db.get_one(Decision, ahead["id"])
        assert row.picker is not None
        made_id = row.picker["made"]
        row.picker = {k: v for k, v in row.picker.items() if k != "before"} | {"again": True}  # as 0.130.0 wrote it
        db.commit()
        held.ahead(db, learner)
        late = store.now() + picker.GAP + timedelta(minutes=1)
        assert held.resume(db, learner, lambda _d, _c: True, at=late) == (None, [])
        assert db.get_one(MadeRound, made_id).state == made.PLAYED
        kept = db.get_one(Decision, ahead["id"]).picker
        assert kept is not None
        assert kept["unseen"] is True


def test_a_miss_is_followed_by_another_round_of_the_same_kind_and_step() -> None:
    rows = [_row("same", "shapes", p=0.2), _row("other", "counting", p=0.75), _row("more", "colours", p=0.75)]
    rows[0].level = 1

    def drawn(history: list[Answer]) -> set[str]:
        return {
            found[0].id
            for i in range(30)
            if (found := picker.choose(rows, history, NOW, f"s:{i}", shares=SHARES, weights=WEIGHTS))
        }

    def a(mode: str, level: int | None, right: bool, minutes: int, negative: bool = False) -> Answer:
        return replace(_a(mode=mode, ago=timedelta(minutes=minutes), right=right, negative=negative), level=level)

    ok = a("counting", None, True, 9)
    assert drawn([ok, a("shapes", 1, False, 1)]) == {"same"}  # the least likely by score, and still the pick
    assert picker.follows([ok, a("shapes", 1, False, 1)], NOW) == ("shapes", 1)
    assert picker.follows([ok, a("shapes", 1, True, 1)], NOW) is None  # a right answer is followed by nothing
    assert drawn([ok, a("shapes", 0, False, 1)]) != {"same"}  # another step of the kind is not the same question
    # One follow-up to a miss: a second miss of the kind and step lets the day move on.
    assert picker.follows([a("shapes", 1, False, 2), a("shapes", 1, False, 1)], NOW) is None
    # A miss at the end of an earlier sitting was followed by nothing, so it does not use up this one's.
    assert picker.follows([a("shapes", 1, False, 180), a("shapes", 1, False, 1)], NOW) == ("shapes", 1)
    # A set played through keeps the rule: another of the kind and step, though it was not the longest unplayed.
    missed = [ok, a("shapes", 1, False, 1)]
    found = picker.choose([rows[1], rows[2], rows[0]], missed, NOW, "s:0", shares=SHARES, weights=WEIGHTS, again=True)
    assert found is not None
    assert found[0].id == "same"
    # Not across sittings, and never a negative round, which does not follow a miss.
    assert picker.follows([a("shapes", 1, False, 180)], NOW) is None
    assert picker.follows([a("shapes", 1, False, 1, negative=True)], NOW) is None
    # With no round of that kind and step in the set the day carries on as it would.
    found = picker.choose(rows[1:], [ok, a("shapes", 1, False, 1)], NOW, "k", shares=SHARES, weights=WEIGHTS)
    assert found is not None
    assert found[0].id in {"other", "more"}


def test_a_session_begun_before_the_trial_was_retired_has_its_slots_ended_at_its_next_decision(
    watched: TestClient,
) -> None:
    session = _session(watched, _learner(watched))
    slot = policy.TrialSlotSnapshot(
        template_id="colours_new", version=1, stage="ramp", band=0, primary_skill="", steps_count=1
    )
    past = slot.model_copy(update={"revoked_at_seq": 7})
    with _db(watched) as db:
        sitting = db.get_one(Sitting, session)
        sitting.config = {**sitting.config, "trial_candidates": [slot.model_dump(), past.model_dump()]}
        db.commit()
    _next(watched, session, 0)
    with _db(watched) as db:
        kept = db.get_one(Sitting, session).config["trial_candidates"]
    assert [s["revoked_at_seq"] for s in kept] == [0, 7]

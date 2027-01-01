"""The learned part of the scheduler (utility@14): each candidate's features (engine/features.py), the fit, its offline
check and its play-off on simulated learners, and how a session plays and replays with a fit (engine/learned.py)."""

import json
import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from strata_python.db.web import database

from flashtap import cli, jobs, settings
from flashtap.engine import learned, model, policy, replay, sessions, simulate
from flashtap.engine.features import EXTRA, FEATURES, HAND, STATE, Learned, prior, score
from flashtap.engine.learned import Row
from flashtap.engine.model import Knowledge
from flashtap.engine.policy import Action, Config, Past, Policy, decide
from flashtap.learners import store
from flashtap.mechanics import Mode
from flashtap.server.app import create_app

T0 = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
G = model.graph()
CONFIG = Config(choices=4, tries=0)
POLICY = Policy(
    version=57
)  # the hand-set utility these tests check the prior against (utility@59 adds terms the fit does not weigh)
HAND_W = prior(asdict(POLICY.weights))


def first(k: Knowledge | None = None, config: Config = CONFIG, p: Policy = POLICY, key: str = "s:0"):
    seen: dict[str, dict[str, float]] = {}
    c = decide(k or Knowledge(G), Past(started=T0), config, key, T0, p, seen=seen)
    return c, seen


# --- features -----------------------------------------------------------------------------------------------------


def test_every_feature_is_named_once_and_the_state_ones_are_features():
    assert len(set(FEATURES)) == len(FEATURES) == len(HAND) + len(EXTRA)
    assert set(FEATURES) >= STATE
    assert set(HAND.values()) <= set(asdict(POLICY.weights))


def test_the_prior_scores_each_candidate_as_the_hand_set_learning_terms():
    c, seen = first()
    w = POLICY.weights
    assert set(seen) == {x.mode for x in c.candidates}  # every candidate, set aside or not
    for x in c.candidates:
        f = seen[x.mode]
        assert set(f) == set(FEATURES)
        rest = w.enjoyment * x.enjoyment - w.frustration * x.frustration - w.repetition * x.repetition
        assert score(HAND_W, f) + rest == pytest.approx(x.utility, abs=1e-4)


def test_asking_for_features_changes_nothing():
    plain = decide(Knowledge(G), Past(started=T0), CONFIG, "s:0", T0, POLICY)
    assert first()[0] == plain


def test_a_fit_with_the_prior_weights_decides_as_none_and_another_moves_the_chances():
    plain, _ = first()
    same, _ = first(config=CONFIG.model_copy(update={"fit": Learned(id="f", weights=HAND_W)}))
    assert same.mode == plain.mode
    assert [x.probability for x in same.candidates] == pytest.approx(
        [x.probability for x in plain.candidates], abs=1e-4
    )
    # a fit that thinks the step's share is everything: the chances follow it
    loud = {**HAND_W, "level_share": 50.0, "p_right": -50.0}
    moved, _ = first(config=CONFIG.model_copy(update={"fit": Learned(id="g", weights=loud)}))
    assert [x.utility for x in moved.candidates] != [x.utility for x in plain.candidates]


def test_a_version_before_14_never_reads_the_fit():
    loud = Learned(id="g", weights={**HAND_W, "p_right": -50.0})
    old = Policy(version=13)
    a, _ = first(config=CONFIG, p=old)
    b, _ = first(config=CONFIG.model_copy(update={"fit": loud}), p=old)
    assert a.candidates == b.candidates


# --- the fit ------------------------------------------------------------------------------------------------------


def rows(n: int, effect: str = "sweet", size: float = 1.0, seed: int = 1, hand: float = 1.0) -> list[Row]:
    """Decisions of three candidates each, picked by a fixed chance, whose reward is `hand` times the hand-set
    learning terms plus `size` times one extra feature of the candidate picked, plus a little noise."""
    import random

    rng = random.Random(seed)
    out: list[Row] = []
    for i in range(n):
        xs = tuple(
            {**dict.fromkeys(FEATURES, 0.0), "bias": 1.0, "learning": rng.random(), effect: rng.random()}
            for _ in range(3)
        )
        rests = (0.0, 0.0, 0.0)  # only the learning terms
        # picked as the hand-set policy would pick them
        chances = tuple(learned.chances(Row("", xs, rests, (1.0,) * 3, 0, 0.0), HAND_W))
        picked = rng.choices(range(3), weights=chances)[0]
        x = xs[picked]
        y = hand * score(HAND_W, x) + size * x[effect] + rng.gauss(0, 0.05)
        out.append(Row(group=f"s{i // 10}", xs=xs, rests=rests, chances=chances, picked=picked, reward=y))
    return out


def test_the_fit_finds_an_extra_feature_and_holds_the_hand_set_terms():
    m = learned.fit(rows(800), HAND_W)
    assert m is not None
    assert m.scale == pytest.approx(1.0, abs=0.2)
    w = m.weights()
    assert w["sweet"] > 0.5  # found
    assert w["learning"] == pytest.approx(HAND_W["learning"], abs=1e-3)  # held where the hand set it
    assert abs(w["switch"]) < 1e-3  # a feature that never varies stays at 0


def test_no_fit_without_rows_or_a_sound_start():
    assert learned.fit([], HAND_W) is None
    assert learned.fit(rows(300, hand=-1.0, size=0.0), HAND_W) is None  # the hand-set terms predict less progress
    flat = [Row("g", (dict.fromkeys(FEATURES, 0.0),), (0.0,), (1.0,), 0, 1.0)] * 5
    assert learned.fit(flat, HAND_W) is None  # nothing varies


def test_the_check_scores_the_logged_policy_as_played_and_a_better_one_higher():
    rs = rows(600)
    same = learned.Model(beta=dict(HAND_W), scale=1.0)
    c = learned.check(rs, same, HAND_W, Policy(tau=1.0, epsilon=0.0))
    assert c.held_out == 600
    assert c.effective > 0
    m = learned.fit(rows(800, seed=2), HAND_W)
    assert m is not None
    better = learned.check(rs, m, HAND_W)
    assert better.dr > better.logged
    assert learned.check([], m, HAND_W).held_out == 0


def test_make_serves_a_fit_only_when_its_check_passes(tmp_path: Path):
    few = learned.make(rows(50), T0)
    assert not few.passed
    assert "needs 200" in few.reason
    assert few.weights == HAND_W
    good = learned.make(rows(2000, size=2.0), T0)
    assert good.passed, good.reason
    assert good.learned() == Learned(id=good.id, weights=good.weights)
    # with nothing to find the estimated gain is noise: above zero on most seeds (the play-off is what refuses those),
    # below it on this one, which the check refuses with its reason
    none = learned.make(rows(400, size=0.0, seed=4), T0)
    assert not none.passed
    assert none.reason.startswith("not better")
    assert none.learned() is None
    bad = learned.make(rows(400, hand=-1.0), T0)
    assert not bad.passed
    assert "no sound start" in bad.reason


def test_make_needs_enough_held_out_and_effective_decisions(monkeypatch):
    monkeypatch.setattr(learned, "MIN_HELD", 10_000)
    assert "the check needs" in learned.make(rows(400, size=2.0), T0).reason
    monkeypatch.setattr(learned, "MIN_HELD", 1)
    monkeypatch.setattr(learned, "MIN_EFFECTIVE", 1e9)
    assert "effective decisions" in learned.make(rows(400, size=2.0), T0).reason


def test_a_fit_is_written_read_and_served_only_if_it_passed(tmp_path: Path):
    assert learned.serving(tmp_path) is None  # none yet
    good = learned.make(rows(2000, size=2.0), T0)
    learned.write(good, tmp_path)
    assert learned.read(tmp_path) == good
    assert learned.serving(tmp_path) == good.learned()
    learned.write(learned.make(rows(50), T0), tmp_path)
    assert learned.serving(tmp_path) is None
    learned.path(tmp_path).write_text("{not json", encoding="utf-8")
    assert learned.read(tmp_path) is None


def test_describe_says_what_moved_and_why_it_is_served_or_not():
    good = learned.make(rows(2000, size=2.0), T0)
    text = "\n".join(learned.describe(good))
    assert "checked on" in text
    assert "sweet" in text
    assert text.endswith(good.reason)
    p = learned.PlayOff(learners=4, sessions=1, before=1.0, hand=2.0, learned=2.5)
    assert "4 simulated learners" in "\n".join(learned.describe(good.model_copy(update={"playoff": p})))
    assert learned.describe(learned.make(rows(5), T0))[-1].startswith("not served")


# --- simulated learners -------------------------------------------------------------------------------------------


# Ten learners x six sessions exceeds 300s under coverage + xdist contention.
@pytest.mark.timeout(600)
def test_the_play_off_refuses_a_fit_that_teaches_simulated_learners_less():
    good = learned.make(rows(2000, size=2.0), T0)
    assert good.passed
    # weights that teach less: a heavy pull back to the kind just played (`switch`), then to shun skills being learnt (`learning`). Easy breathers and shunning unknown
    # skills no longer taught less once the pathway held new skills to their band (0.62.0), nor with the rest of Phase 1
    # among the kinds (0.63.0), nor with Find the number (0.67.0); of every weight pushed to either extreme, shunning
    # what a learner is still learning (`learning`, -100) is the one that still does, over eight sessions.
    worse = good.model_copy(update={"weights": {**HAND_W, "learning": -100.0}})
    out = simulate.guard(
        worse, learners=10, sessions=8
    )  # 3 or more from utility@17; six from Hear a story (0.88.0); ten from utility@62 (recommend draw and hotspot_tap on maps shift the 6-learner sample); eight sessions from the repaired skill graph (0.141.0)
    assert out.playoff is not None
    assert out.playoff.learned < out.playoff.hand
    assert not out.passed
    assert "learnt less" in out.reason
    same = simulate.guard(good.model_copy(update={"weights": HAND_W}), learners=4, sessions=1)
    assert same.passed
    assert same.playoff is not None
    assert same.playoff.learned == same.playoff.hand
    assert "as much or more" in same.reason
    refused = learned.make(rows(5), T0)
    assert simulate.guard(refused) is refused  # nothing to play off


# Double `learned_report` run takes ~184s on Ubuntu 3.13 and exceeds 300s under Windows coverage + xdist contention.
@pytest.mark.timeout(600)
def test_the_simulated_study_fits_checks_and_plays_off():
    r = simulate.learned_report(6, 2, seed=3, horizon=3)
    assert r.proxy
    assert r.fitted.rows > 0
    assert len(r.gains) == 2
    assert r.gains[0].known_before == r.gains[1].known_before  # the same fresh learners under each
    t = simulate.learned_report(6, 2, seed=3, horizon=3, proxy=False)
    assert not t.proxy
    assert t.fitted.rows > 0
    assert "skills truly learnt" in simulate.describe_learned(t)[0]
    assert "estimate of progress" in simulate.describe_learned(r)[0]


def test_a_simulated_learner_plays_and_learns_alike_with_the_prior_as_its_fit():
    a = simulate.learner(0, G, __import__("random").Random(5))
    b = simulate.learner(0, G, __import__("random").Random(5))
    la = simulate.play(a, G, 2, POLICY)
    lb = simulate.play(b, G, 2, POLICY, Learned(id="p", weights=HAND_W))
    assert [e.mode for e in la] == [e.mode for e in lb]
    assert a.known == b.known


# --- the learner records ------------------------------------------------------------------------------------------


def play(db: Session, learner: str, config: Config, at: datetime, rounds: int = 30) -> datetime:
    info = sessions.start(db, learner, config, at=at)
    for seq in range(rounds + 10):
        n = sessions.next_decision(db, info.id, seq, G, {}, at=at)
        if n.action is Action.END:
            break
        if n.round is not None:
            r = n.round
            right = seq % 3 != 2 or bool(r.places)  # every third tap missed (a placing round always right)
            if r.places:
                answer = store.FirstAnswer(placement={k: p.id for p in r.places for k in p.takes[: p.holds]})
            else:
                answer = store.FirstAnswer(option=next(o.id for o in r.options if o.correct == right))
            store.record(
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
                    presented_at=at,
                    answered_at=at + timedelta(seconds=5),
                    first_answer=answer,
                    tries=1 if right else 2,
                    outcome="right",
                    decision_id=n.id,
                ),
                at=at + timedelta(seconds=6),
            )
        at += timedelta(seconds=30)
    return at


def test_rows_from_the_learner_records_and_a_session_with_a_fit_replays_exactly(db_session: Session):
    fox = store.add_learner(db_session, "Fox", at=T0).id
    config = Config(choices=4, tries=0, max_rounds=15, break_every=0)
    at = play(db_session, fox, config, T0)
    rs = learned.rows_from(db_session, G, horizon=3)
    played = [d for d in store.decisions(db_session, fox) if d.action is Action.ROUND]
    assert 0 < len(rs) <= len(played) - 2  # the last two have no three answers from theirs on
    assert all(r.at is not None and 0 <= r.picked < len(r.xs) for r in rs)
    assert all(sum(r.chances) <= 1 + 1e-6 for r in rs)
    # a fit in the session's settings: its decisions differ from the hand-set ones and replay exactly
    fit = Learned(id="f", weights={**HAND_W, "p_right": -8.0, "level_share": 4.0})
    play(db_session, fox, config.model_copy(update={"fit": fit}), at + timedelta(days=1))
    log = store.events(db_session, fox)
    sittings = {x.id: (x.started_at, x.config) for x in store.sessions_of(db_session, fox)}
    assert any(c is not None and c.fit == fit for _, c in sittings.values())
    decisions = store.decisions(db_session, fox)
    same, diffs = replay.replay(log, decisions, sittings, G)
    assert diffs == []
    assert same == len(decisions)
    # every row of the fitted session gives back its logged chances when the fit itself is put back in (Codex on #76)
    # (rows with a choice: a row with one kind open gives it every chance under any weights)
    fitted = [r for r in learned.rows_from(db_session, G, horizon=2) if len(r.chances) > 1 and r.at and r.at > at]
    assert fitted
    for r in fitted:
        assert learned.chances(r, fit.weights) == pytest.approx(list(r.chances), abs=1e-4)
    # and the hand-set weights would not have weighed them all as it did. Not every row: in one where a kind's floor
    # and the explore share carry nearly all of it (0.93 to one kind, 0.017 to the rest), the two sets of weights can
    # agree to 1e-4, and which row came last depended on the session's random ids (a failure on #86's CI).
    assert any(learned.chances(r, HAND_W) != pytest.approx(list(r.chances), abs=1e-4) for r in fitted)


def test_rows_leave_out_what_cannot_be_read_back(db_session: Session):
    fox = store.add_learner(db_session, "Fox", at=T0).id
    play(db_session, fox, Config(choices=4, tries=0, max_rounds=8, break_every=0), T0)
    log, decisions = store.events(db_session, fox), store.decisions(db_session, fox)
    sittings = {x.id: (x.started_at, x.config) for x in store.sessions_of(db_session, fox)}
    full = learned.rows_of(log, decisions, sittings, G, horizon=2)
    assert full
    assert learned.rows_of(log, decisions, {}, G, horizon=2) == []  # no session start or settings
    retired = [d.model_copy(update={"policy": "utility@0"}) for d in decisions]
    assert learned.rows_of(log, retired, sittings, G, horizon=2) == []  # a policy not kept
    moved = [d.model_copy(update={"seed": (d.seed or 0) + 1}) for d in decisions]
    assert learned.rows_of(log, moved, sittings, G, horizon=2) == []  # does not remake exactly
    # the same round, but a candidate's chance changed (as after a pack update): still not the decision it was
    nudged = [
        d.model_copy(update={"candidates": [c.model_copy(update={"utility": c.utility + 1}) for c in d.candidates]})
        for d in decisions
    ]
    assert learned.rows_of(log, nudged, sittings, G, horizon=2) == []
    assert learned.row("g", [], {}, Mode.MATCHING, 1.0, HAND_W) is None


def test_progress_sums_every_skill_before_each_answer_and_leaves_struck_ones_out(db_session: Session):
    fox = store.add_learner(db_session, "Fox", at=T0).id
    play(db_session, fox, Config(choices=4, tries=0, max_rounds=5, break_every=0), T0)
    log = store.events(db_session, fox)
    ids, totals = learned.progress(log, G)
    assert len(totals) == len(ids) + 1 == len(log) + 1
    assert totals[0] == pytest.approx(len(G.skills) * POLICY.params.prior)
    struck = [log[0].model_copy(update={"struck": "a slip"}), *log[1:]]
    assert len(learned.progress(struck, G)[0]) == len(log) - 1


# --- the server, the CLI and the job ------------------------------------------------------------------------------


def home() -> Path:
    return Path(settings.SETTINGS.home())


def test_a_new_session_takes_the_served_fit():
    from tests import _synthetic as syn

    app = create_app()
    specs = syn.synthetic_templates_for_modes(_SCOPED_MODES)
    syn.seed_synthetic_db(database(app).engine(), templates=list(specs.values()), live_ids=list(specs))
    c = TestClient(app)
    fox = c.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    assert c.post("/api/v1/sessions", json={"learner_id": fox}).json()["config"]["fit"] is None
    good = learned.make(rows(2000, size=2.0), T0)
    learned.write(good, home())
    s = c.post("/api/v1/sessions", json={"learner_id": fox}).json()
    assert s["config"]["fit"] == {"id": good.id, "weights": good.weights}
    n = c.post(f"/api/v1/sessions/{s['id']}/next", json={"seq": 0}).json()
    assert n["action"] == "round"
    out = c.post("/api/v1/evaluations/replay", json={"learner_id": fox}).json()
    assert out["differences"] == []
    database(app).close()


def test_engine_fit_prints_and_writes_and_engine_learn_plays_off(capsys):
    assert cli.main(["engine", "fit", "--horizon", "3"]) == 0
    out = capsys.readouterr().out
    assert "0 decisions" in out
    assert "not served" in out
    assert not learned.path(home()).exists()
    assert cli.main(["engine", "fit", "--write", "--json"]) == 0
    printed = capsys.readouterr().out
    assert learned.Fitted.model_validate_json(printed.split("\nwritten to ")[0]).rows == 0
    assert learned.read(home()) is not None
    assert cli.main(["engine", "learn", "--learners", "4", "--sessions", "1", "--horizon", "2"]) == 0
    assert "fresh learners under" in capsys.readouterr().out
    assert cli.main(["engine", "learn", "--learners", "4", "--sessions", "1", "--truth", "--json"]) == 0
    assert not simulate.LearnedReport.model_validate_json(capsys.readouterr().out).proxy


def test_the_engine_fit_job_writes_the_fit(monkeypatch):
    from flashtap.engine import correction
    from tests import _synthetic as syn

    enough = [correction.Answer(T0 + timedelta(minutes=i), 0.3, (True,), (True,), i % 10 != 0) for i in range(300)]
    monkeypatch.setattr(correction, "answers", lambda db: enough)

    app = create_app()
    specs = syn.synthetic_templates_for_modes(_SCOPED_MODES)
    syn.seed_synthetic_db(database(app).engine(), templates=list(specs.values()), live_ids=list(specs))
    c = TestClient(app)
    fox = c.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    s = c.post("/api/v1/sessions", json={"learner_id": fox}).json()
    c.post(f"/api/v1/sessions/{s['id']}/next", json={"seq": 0})
    out = jobs.engine_fit(None)  # pyright: ignore[reportArgumentType]  # the handler reads nothing from its job
    assert out["served"] is False
    assert out["rows"] == 0  # one decision, never answered
    saved = json.loads(learned.path(home()).read_text(encoding="utf-8"))
    assert saved["id"] == out["fit"]
    published = correction.read(home())
    assert published is not None
    assert out["correction"].startswith(published.id)
    database(app).close()


def test_policy_14_is_kept_and_replays():
    assert "utility@14" in policy.REPLAYS
    assert policy.kept("utility@14").version == 14 < POLICY.version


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

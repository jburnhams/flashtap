"""Unit tests for the WIP-capped, easiest-first `trial` canary lifecycle (`utility@63`, `trials.py`, HTTP API)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from strata_python.templates import SchedulingSpec
from strata_python.templates.store import TemplateStore
from strata_python.templates.trial import DEFAULT_T1_EXPOSURE, DEFAULT_T2_EXPOSURE

from flashtap.engine import model, policy, replay, sessions
from flashtap.engine.model import Knowledge
from flashtap.engine.policy import Config, Past, Policy, TrialSlotSnapshot, Why, decide, is_trial_rationale
from flashtap.learners import db as learner_db
from flashtap.learners import misconceptions, models, report
from flashtap.learners import store as learner_store
from flashtap.learners.evidence import Event, SkillUse, judge
from flashtap.learners.models import Attempt, Decision, Rating
from flashtap.learners.store import AttemptIn, FirstAnswer, RatingIn
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import trials
from flashtap.templates.runtime import load_runtime_templates, templates_from_specs
from flashtap.templates.seed import NATIVE_BUILDERS, _apply_engine_defaults, seed_database
from flashtap.templates.track_b import build_track_b_templates

T0 = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


def _perfect_summary() -> dict[str, Any]:
    return {
        "ok": True,
        "perfect_review": True,
        "triage_bucket": "perfect_review",
        "verify_errors": 0,
        "verify_warnings": 0,
        "render_defects": 0,
        "review_findings": [],
        "sanity_ok": True,
        "model_families": ["anthropic", "google"],
    }


def _engine(tmp_path: Path) -> Engine:
    return learner_db.open_engine(f"sqlite:///{tmp_path / 'trials.db'}")


def _plant_spec(template_id: str = "science_plant_parts", band: str = "L0.1"):
    base = next(t for t in build_track_b_templates() if t.id == "science_plant_parts")
    return base.model_copy(
        update={
            "id": template_id,
            "scheduling": SchedulingSpec(band_override=band),
        }
    )


def _make_learner(eng: Engine, nickname: str = "Fox") -> str:
    from sqlalchemy.orm import Session

    with Session(eng) as s:
        return learner_store.add_learner(s, nickname, at=T0).id


def _trial_event(
    mode: str = "matching",
    *,
    trial: bool = True,
    correct: bool = True,
    event_id: str = "a" * 32,
) -> Event:
    return Event(
        event_id=event_id,
        session_id="b" * 32,
        mode=mode,
        version=1,
        choices=4,
        seed=1,
        level=0,
        content={},
        mechanic="select_one",
        options=4,
        skills=[SkillUse(skill="language.vocabulary.receptive", role="primary")],
        asked="next",
        presented_at=T0,
        answered_at=T0 + timedelta(seconds=2),
        first_answer={"option": "opt_a"},
        first_correct=correct,
        tries=1,
        outcome="right" if correct else "missed",
        distractor="near_number" if not correct else "",
        traps={"rev": ["opt_a"]} if not correct else None,
        trial=trial,
    )


def test_trial_attempts_are_strictly_isolated_from_bkt_stairs_misconceptions_and_reports() -> None:
    shown: set[str] = set()
    ev = _trial_event(trial=True, correct=True)
    uses = judge(ev, shown)
    assert len(uses) == 1
    assert uses[0].counted is False
    assert "canary trial" in uses[0].why
    assert shown == set()

    g = model.graph_for_skills({"language.vocabulary.receptive"})
    k = Knowledge(g, step_counts={"matching": 3})
    before_p = k.p("language.vocabulary.receptive")
    k.observe(ev)
    assert k.p("language.vocabulary.receptive") == before_p
    assert k.counted == 0
    assert k.stairs == {}
    assert k.recent == []
    assert k.times == {}
    assert k.mistakes == {}
    assert k.practised == {}

    tallies: dict[str, misconceptions.Tally] = {}
    misconceptions.observe(tallies, _trial_event(trial=True, correct=False))
    assert tallies == {}

    reports = report.skill_reports(
        [ev],
        [
            report.SkillInfo(
                id="language.vocabulary.receptive",
                title="Vocab",
                domain="Language",
                strand="Vocab",
            )
        ],
    )
    assert reports[0].state is report.State.UNOBSERVED
    assert reports[0].counted == 0
    assert reports[0].held == 0
    assert reports[0].last_seen is None


def test_review_provenance_and_anonymized_brief_strip_all_pii() -> None:
    assert trials.review_provenance_of(None) == "unreviewed_legacy"
    assert trials.review_provenance_of({"ok": True, "errors": 0, "warnings": 0}) == "unreviewed_legacy"
    assert trials.review_provenance_of(_perfect_summary()) == "verified_clean"
    no_ok = {k: v for k, v in _perfect_summary().items() if k != "ok"}
    assert trials.review_provenance_of(no_ok) == "reviewed_with_findings"
    assert trials.review_provenance_of({**_perfect_summary(), "verify_warnings": 1}) == "reviewed_with_findings"

    brief = trials.build_refinement_brief(
        "tpl_x",
        2,
        "calibration",
        "mastered_misses",
        [
            {
                "template_id": "tpl_x",
                "version": 2,
                "stage": "calibration",
                "step": 0,
                "seed": 9,
                "response": {"option_id": "bad"},
                "tries": 2,
                "outcome": "missed",
                "latency_ms": 1400,
                "rating": -1,
                "learner_id": "SECRET_LEARNER_ID",
                "nickname": "SecretChild",
                "session_id": "SECRET_SESSION_ID",
                "event_id": "SECRET_EVENT_ID",
            }
        ],
    )
    dumped = json.dumps(brief)
    for forbidden in (
        "SECRET_LEARNER_ID",
        "SecretChild",
        "SECRET_SESSION_ID",
        "SECRET_EVENT_ID",
        "learner_id",
        "nickname",
        "session_id",
        "event_id",
    ):
        assert forbidden not in dumped


def test_utility62_frozen_and_utility63_safeguards_exposure_and_replay() -> None:
    live_spec = _plant_spec("tpl_live", "L0.1")
    trial_spec = _plant_spec("tpl_trial", "L0.1")
    catalog = templates_from_specs([live_spec, trial_spec], status="live")
    catalog["tpl_trial"] = type(catalog["tpl_trial"])(
        id="tpl_trial",
        version=1,
        status="trial",
        spec=trial_spec,
        content_hash="abc",
        snapshots={},
        trial_version=1,
        trial_meta={"stage": "calibration"},
    )
    g = model.graph_for_skills({"science.biology.plant_parts"})
    k = Knowledge(g, step_counts={"tpl_live": 2, "tpl_trial": 2})
    k.state("science.biology.plant_parts").p = 0.95
    k.state("science.biology.plant_parts").own = 5
    cfg = Config(
        choices=4,
        tries=0,
        max_rounds=20,
        trial_max_active=4,
        trial_max_per_band=2,
        trial_candidates=[
            TrialSlotSnapshot(
                template_id="tpl_trial",
                version=1,
                stage="calibration",
                band=0,
                primary_skill="science.biology.plant_parts",
                steps_count=2,
            )
        ],
    )
    # utility@62 stays strictly frozen: zero trial decisions even with active trial_candidates.
    past_ok = Past(
        started=T0, decisions=[(policy.Action.ROUND, "tpl_live")], eased=[True], answers=[("tpl_live", True)]
    )
    for i in range(60):
        c62 = decide(k, past_ok, cfg, f"s:{i}", T0, policy=Policy(version=62), templates=catalog)
        assert not is_trial_rationale(c62.rationale)

    # Safeguards: never first round, never after a trial, never after a miss.
    for i in range(40):
        c_first = decide(k, Past(started=T0), cfg, f"first:{i}", T0, policy=Policy(version=63), templates=catalog)
        assert not is_trial_rationale(c_first.rationale)
        past_done = Past(
            started=T0,
            decisions=[(policy.Action.ROUND, "tpl_live")],
            eased=[True],
            answers=[("tpl_live", True)],
            trials=1,
        )
        assert not is_trial_rationale(
            decide(k, past_done, cfg, f"done:{i}", T0, policy=Policy(version=63), templates=catalog).rationale
        )
        past_miss = Past(
            started=T0,
            decisions=[(policy.Action.ROUND, "tpl_live")],
            eased=[True],
            answers=[("tpl_live", False)],
        )
        assert not is_trial_rationale(
            decide(k, past_miss, cfg, f"miss:{i}", T0, policy=Policy(version=63), templates=catalog).rationale
        )

    # Exposure rates match ~10-15% in T1 (0.12) and ~20-25% in T2 (0.22).
    t1_hits = 0
    trial_decision = None
    trial_key = ""
    for i in range(500):
        c = decide(k, past_ok, cfg, f"t1:{i}", T0, policy=Policy(version=63), templates=catalog)
        if is_trial_rationale(c.rationale):
            t1_hits += 1
            assert c.rationale[0] is Why.TRIAL_CALIBRATION
            assert c.level == 0
            trial_decision = c
            trial_key = f"t1:{i}"
    assert abs(t1_hits / 500 - DEFAULT_T1_EXPOSURE) <= 0.035
    assert trial_decision is not None

    cfg_t2 = cfg.model_copy(
        update={
            "trial_candidates": [
                TrialSlotSnapshot(
                    template_id="tpl_trial",
                    version=1,
                    stage="ramp",
                    band=0,
                    primary_skill="science.biology.plant_parts",
                    steps_count=2,
                )
            ]
        }
    )
    t2_hits = sum(
        1
        for i in range(500)
        if is_trial_rationale(
            decide(k, past_ok, cfg_t2, f"t2:{i}", T0, policy=Policy(version=63), templates=catalog).rationale
        )
    )
    assert abs(t2_hits / 500 - DEFAULT_T2_EXPOSURE) <= 0.04

    # Replay reproduces utility@63 decision identically even after tpl_trial promotes to live (via Config.live + trial_candidates snapshots).
    mastery_events = [
        Event(
            event_id=f"{idx + 1:032x}",
            session_id="prior_s",
            mode="tpl_live",
            version=1,
            choices=4,
            seed=idx,
            level=0,
            content={},
            mechanic="select_one",
            options=4,
            skills=[SkillUse(skill="science.biology.plant_parts", role="primary")],
            asked="next",
            presented_at=T0 - timedelta(minutes=10 - idx),
            answered_at=T0 - timedelta(minutes=10 - idx) + timedelta(seconds=2),
            first_answer={"option": "a"},
            first_correct=True,
            tries=1,
            outcome="right",
        )
        for idx in range(5)
    ]
    prior_answer = Event(
        event_id="9" * 32,
        session_id="t1",
        mode="tpl_live",
        version=1,
        choices=4,
        seed=1,
        level=0,
        content={},
        mechanic="select_one",
        options=4,
        skills=[SkillUse(skill="science.biology.plant_parts", role="primary")],
        asked="next",
        presented_at=T0 - timedelta(seconds=10),
        answered_at=T0 - timedelta(seconds=8),
        first_answer={"option": "a"},
        first_correct=True,
        tries=1,
        outcome="right",
    )
    all_events = [*mastery_events, prior_answer]
    cfg_replay = cfg.model_copy(update={"live": ["tpl_live"]})
    k_real = Knowledge(g, step_counts={"tpl_live": 2, "tpl_trial": 2})
    for mev in all_events:
        k_real.observe(mev)
    assert k_real.p("science.biology.plant_parts") >= 0.80
    past_replay = Past(
        started=T0,
        decisions=[(policy.Action.ROUND, "tpl_live")],
        eased=[True],
        answers=[("tpl_live", True)],
        seconds=[2.0],
        usual=None,
    )
    trial_seq, replay_decision = next(
        (i, c)
        for i in range(1, 500)
        if is_trial_rationale(
            (
                c := decide(
                    k_real, past_replay, cfg_replay, f"t1:{i}", T0, policy=Policy(version=63), templates=catalog
                )
            ).rationale
        )
    )
    promoted_catalog = templates_from_specs([live_spec, trial_spec], status="live")
    logged = policy.Logged(id="d" * 32, session_id="t1", seq=trial_seq, at=T0, **replay_decision.model_dump())
    prior_logged = policy.Logged(
        id="c" * 32,
        session_id="t1",
        seq=0,
        at=T0,
        policy="utility@63",
        action=policy.Action.ROUND,
        mode="tpl_live",
        version=1,
        choices=4,
        seed=1,
        level=0,
        skill="science.biology.plant_parts",
        rationale=[Why.INTRODUCE],
        probability=1.0,
    )
    same, diffs = replay.replay(
        all_events, [prior_logged, logged], {"t1": (T0, cfg_replay)}, g, templates=promoted_catalog
    )
    assert trial_key.startswith("t1:")
    assert same == 1
    assert len(diffs) == 1
    assert "decision 0" in diffs[0]


def test_wip_caps_easiest_first_rotation_promote_quarantine_and_rollback(tmp_path: Path) -> None:
    from sqlalchemy.orm import Session

    eng = _engine(tmp_path)
    try:
        store = TemplateStore(eng, models.TEMPLATES)
        s_b0_live = _plant_spec("b0_live", "L0.1")
        s_b0_live_v2 = s_b0_live.model_copy(update={"title": "B0 live refined"})
        s_b0_new_a = _plant_spec("b0_new_a", "L0.1")
        s_b0_new_b = _plant_spec("b0_new_b", "L0.1")
        s_b3_new = _plant_spec("b3_new", "L1.2")

        store.save_version(s_b0_live, author="human", review_summary=_perfect_summary())
        store.publish("b0_live", 1, note="initial live")
        store.save_version(s_b0_live_v2, author="strata-agent", review_summary=_perfect_summary())
        store.save_version(s_b0_new_a, author="strata-agent", review_summary=_perfect_summary())
        store.save_version(s_b0_new_b, author="strata-agent", review_summary=_perfect_summary())
        store.save_version(s_b3_new, author="strata-agent", review_summary=_perfect_summary())

        # Global cap 2, per-band cap 2 -> b0_live refinement first, then b0_new_a; b0_new_b & b3_new queued.
        started = trials.rotate_trial_slots(eng, max_active=2, max_per_band=2)
        assert started == ["b0_live", "b0_new_a"]
        q = trials.list_trial_queue(eng, max_active=2, max_per_band=2)
        assert [a.id for a in q.active] == ["b0_live", "b0_new_a"]
        assert [item.id for item in q.queued] == ["b0_new_b", "b3_new"]

        # Ahead-of-band direct-T2 fallback when learner exists and none qualifies for T1.
        _make_learner(eng, "Owl")
        with Session(eng) as s:
            started_more = trials.rotate_trial_slots(eng, max_active=4, max_per_band=4, db=s)
        assert started_more == ["b0_new_b", "b3_new"]
        b3 = store.get_template("b3_new")
        assert b3 is not None
        assert b3.trial_version == 1
        assert b3.trial_meta is not None
        assert b3.trial_meta["stage"] == "ramp"
        assert b3.trial_meta["ahead_of_band"] is True

        # Runtime error tripwire quarantines b0_new_b immediately with anonymized brief.
        dec = trials.record_trial_runtime_error(eng, "b0_new_b", version=1, reason="BoomError: bad seed")
        assert dec is not None
        assert dec.action == "quarantine"
        b0_b = store.get_template("b0_new_b")
        assert b0_b is not None
        assert b0_b.status == "draft"
        assert b0_b.trial_version is None
        assert b0_b.trial_meta is not None
        assert b0_b.trial_meta["refinement_brief"]["reason"] == "runtime_error"

        # Promote b0_live v2 and roll back to prior_live_version=1.
        store.promote_trial("b0_live", note="graduated")
        promoted = store.get_template("b0_live")
        assert promoted is not None
        assert promoted.live_version == 2
        assert promoted.trial_meta is not None
        assert promoted.trial_meta["prior_live_version"] == 1
        rolled = store.rollback_live("b0_live", note="rollback test")
        assert rolled.live_version == 1
        assert rolled.trial_meta is not None
        assert rolled.trial_meta["prior_live_version"] == 2
    finally:
        eng.dispose()


def test_live_refinement_serving_telemetry_auto_quarantine_and_http_routes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("STRATA_DB_URL", f"sqlite:///{tmp_path / 'api.db'}")
    app = create_app()
    with TestClient(app) as client:
        eng = learner_db.open_engine(f"sqlite:///{tmp_path / 'api.db'}")
        try:
            seed_database(eng)
            store = TemplateStore(eng, models.TEMPLATES)
            matching_v1 = _apply_engine_defaults(Mode.MATCHING, NATIVE_BUILDERS[Mode.MATCHING](Mode.MATCHING))
            matching_v2 = matching_v1.model_copy(update={"title": "Matching Canary v2"})
            store.publish("matching", 1, note="legacy live")
            saved_v2 = store.save_version(matching_v2, author="strata-agent", review_summary=_perfect_summary())

            # Start trial on legacy-named template `matching` v2 while v1 stays live.
            res_start = client.post(
                "/api/v1/templates/matching/trial",
                json={"version": saved_v2.version, "meta": {"stage": "calibration"}},
            )
            assert res_start.status_code == 200
            assert res_start.json()["status"] == "live"
            assert res_start.json()["live_version"] == 1
            assert res_start.json()["trial_version"] == 2

            # Queue API lists active trial with verified_clean provenance.
            q = client.get("/api/v1/templates/trials")
            assert q.status_code == 200
            active_matching = next(a for a in q.json()["active"] if a["id"] == "matching")
            assert active_matching["review_provenance"] == "verified_clean"
            assert active_matching["live_version"] == 1
            assert active_matching["trial_version"] == 2

            # Rotate route responds cleanly.
            rot = client.post("/api/v1/templates/trials/rotate")
            assert rot.status_code == 200

            # Record a server-derived trial attempt & sad rating and confirm anonymization + quarantine.
            learner = client.post("/api/learners", json={"nickname": "PrivateNick"}).json()
            sess_resp = client.post("/api/v1/sessions", json={"learner_id": learner["id"]})
            assert sess_resp.status_code == 201
            sess_id = sess_resp.json()["id"]

            from sqlalchemy.orm import Session

            with Session(eng) as s:
                dec_id = "d" * 32
                s.add(
                    Decision(
                        id=dec_id,
                        learner_id=learner["id"],
                        session_id=sess_id,
                        seq=0,
                        at=T0,
                        policy="utility@63",
                        action="round",
                        mode="matching",
                        version=2,
                        choices=2,
                        seed=5,
                        content={},
                        skill="language.vocabulary.receptive",
                        rationale=[Why.TRIAL_CALIBRATION.value],
                        probability=0.12,
                        candidates=[],
                        level=0,
                    )
                )
                s.commit()

            # Build trial round from v2 and answer wrongly to trigger T1 miss.
            rnd = client.get("/api/v1/templates/matching/round?version=2&level=0&seed=5").json()
            wrong_opt = next(o["id"] for o in rnd["options"] if not o["correct"])
            ev_id = "e" * 32
            attempt_payload = AttemptIn(
                event_id=ev_id,
                learner_id=learner["id"],
                session_id=sess_id,
                mode="matching",
                version=2,
                choices=rnd["choices"],
                seed=5,
                level=0,
                content={},
                snapshots=rnd["snapshots"],
                asked="next",
                presented_at=T0,
                answered_at=T0 + timedelta(seconds=2),
                first_answer=FirstAnswer(option=wrong_opt),
                tries=2,
                outcome="missed",
                decision_id=dec_id,
            ).model_dump(mode="json")
            att_res = client.post("/api/attempts", json=attempt_payload)
            assert att_res.status_code == 200
            copied_calls: list[str] = []
            monkeypatch.setattr(
                learner_store,
                "_copy_answer",
                lambda _db, _did, eid, *_args: copied_calls.append(eid),
            )
            dup_res = client.post("/api/attempts", json=attempt_payload)
            assert dup_res.status_code == 200
            assert dup_res.json()["duplicate"] is True
            assert copied_calls == []
            with Session(eng) as s:
                saved_att = s.get(Attempt, ev_id)
                assert saved_att is not None
                assert saved_att.trial is True
                # Trial events stay flagged as trial in the learner log (and trial ratings stay filtered out).
                assert learner_store.events(s, learner["id"])[0].trial is True
                assert learner_store.ratings(s, learner["id"], include_trial=False) == []

            # One sad face rating paired with the T1 miss trips auto-quarantine immediately.
            rate_res = client.post(
                f"/api/attempts/{ev_id}/rating",
                json=RatingIn(value=-1, scale="enjoyment").model_dump(mode="json"),
            )
            assert rate_res.status_code == 200
            with Session(eng) as s:
                assert s.get(Rating, (ev_id, "enjoyment")) is not None
                assert learner_store.ratings(s, learner["id"], include_trial=False) == []

            after_q = store.get_template("matching")
            assert after_q is not None
            assert after_q.status == "live"
            assert after_q.live_version == 1
            assert after_q.trial_version is None
            assert after_q.trial_meta is not None
            brief_json = json.dumps(after_q.trial_meta["refinement_brief"])
            assert "sad_rating_with_mastered_miss" in brief_json
            for pii in (learner["id"], "PrivateNick", sess_id, ev_id):
                assert pii not in brief_json

            # Manual start -> promote -> rollback via HTTP routes.
            res_start2 = client.post(
                "/api/v1/templates/matching/trial",
                json={"version": 2, "meta": {"stage": "ramp"}},
            )
            assert res_start2.status_code == 200
            res_prom = client.post(
                "/api/v1/templates/matching/trial/promote",
                json={"note": "ship v2", "expected_version": 2, "seeds": 20},
            )
            assert res_prom.status_code == 200
            assert res_prom.json()["template"]["live_version"] == 2
            assert res_prom.json()["template"]["trial_meta"]["prior_live_version"] == 1
            promoted_ver = store.get_version("matching", 2)
            assert promoted_ver is not None
            assert trials.review_provenance_of(promoted_ver.review_summary) == "verified_clean"

            res_rb = client.post(
                "/api/v1/templates/matching/rollback",
                json={"version": 1, "expected_live_version": 2, "note": "revert", "seeds": 20},
            )
            assert res_rb.status_code == 200
            assert res_rb.json()["template"]["live_version"] == 1

            # Manual quarantine on a newly started trial returns 200 and clears trial_version.
            client.post("/api/v1/templates/matching/trial", json={"version": 2})
            res_q = client.post(
                "/api/v1/templates/matching/trial/quarantine",
                json={"reason": "manual_check", "expected_version": 2},
            )
            assert res_q.status_code == 200
            assert res_q.json()["trial_version"] is None

            # 404 cases
            assert client.post("/api/v1/templates/missing_tpl/trial", json={"version": 1}).status_code == 404
            assert client.post("/api/v1/templates/matching/trial/promote", json={}).status_code == 404
            assert client.post("/api/v1/templates/matching/trial/quarantine", json={"reason": "x"}).status_code == 404
            assert client.post("/api/v1/templates/missing_tpl/rollback", json={}).status_code == 404

            # load_runtime_templates carries trial_version and trial_meta through.
            client.post("/api/v1/templates/matching/trial", json={"version": 2, "meta": {"stage": "ramp"}})
            rt = load_runtime_templates(eng)["matching"]
            assert rt.trial_version == 2
            assert rt.trial_meta is not None
            assert rt.trial_meta["stage"] == "ramp"
            # Pin the current utility@63 policy version.
            assert sessions.POLICY.version == 63
            with eng.connect() as conn:
                assert conn.execute(select(Attempt.trial)).scalars().first() is True
        finally:
            eng.dispose()


def test_review_fixes_sanitization_revocation_idempotency_probability_and_pinning(tmp_path: Path, monkeypatch) -> None:
    from sqlalchemy.orm import Session

    from flashtap import talk, voice
    from flashtap.learners import engagement
    from flashtap.learners.engagement import Rated
    from flashtap.player import journey
    from flashtap.templates import api as templates_api

    # 1. Nested PII fields in responses are stripped; valid fields are kept; private meta keys excluded from queue API.
    brief = trials.build_refinement_brief(
        "clock_set",
        1,
        "calibration",
        "mastered_misses",
        [
            {
                "template_id": "clock_set",
                "version": 1,
                "stage": "calibration",
                "step": 0,
                "seed": 3,
                "response": {
                    "hours": 3,
                    "minutes": 15,
                    "learner_id": "SECRET_NESTED_ID",
                    "nickname": "HiddenKid",
                    "extra_note": "should_drop",
                    "option_id": "a" * 32,
                },
                "tries": 1,
                "outcome": "missed",
                "latency_ms": 900,
            }
        ],
    )
    resp = brief["samples"][0]["response"]
    assert resp == {"hours": 3, "minutes": 15, "option_id": "[redacted]"}
    assert "SECRET_NESTED_ID" not in json.dumps(brief)
    assert "HiddenKid" not in json.dumps(brief)
    assert "extra_note" not in json.dumps(brief)

    # 2. Normal-pick probability scales by (1 - p_trial) when trial slots are eligible.
    live_spec = _plant_spec("tpl_live", "L0.1")
    trial_spec = _plant_spec("tpl_trial", "L0.1")
    catalog = templates_from_specs([live_spec, trial_spec], status="live")
    g = model.graph_for_skills({"science.biology.plant_parts"})
    k = Knowledge(g, step_counts={"tpl_live": 2, "tpl_trial": 2})
    k.state("science.biology.plant_parts").p = 0.95
    k.state("science.biology.plant_parts").own = 5
    past_ok = Past(
        started=T0, decisions=[(policy.Action.ROUND, "tpl_live")], eased=[True], answers=[("tpl_live", True)]
    )
    cfg = Config(
        choices=4,
        tries=0,
        max_rounds=20,
        trial_max_active=4,
        trial_max_per_band=2,
        trial_candidates=[
            TrialSlotSnapshot(
                template_id="tpl_trial",
                version=1,
                stage="calibration",
                band=0,
                primary_skill="science.biology.plant_parts",
                steps_count=2,
                run_id="run-1",
            )
        ],
    )
    normal_choice = next(
        c
        for i in range(100)
        if not is_trial_rationale(
            (c := decide(k, past_ok, cfg, f"prob:{i}", T0, policy=Policy(version=63), templates=catalog)).rationale
        )
    )
    assert abs(sum(c.probability for c in normal_choice.candidates) - round(1.0 - DEFAULT_T1_EXPOSURE, 6)) < 1e-4
    chosen_cand = next(c for c in normal_choice.candidates if c.mode == normal_choice.mode)
    assert normal_choice.probability == chosen_cand.probability

    # Revoked slot at seq 1 is skipped for seq >= 1.
    cfg_revoked = cfg.model_copy(
        update={
            "trial_candidates": [cfg.trial_candidates[0].model_copy(update={"revoked_at_seq": 1})]
            if cfg.trial_candidates
            else []
        }
    )
    for i in range(60):
        c_rev = decide(k, past_ok, cfg_revoked, f"t1:{i}", T0, policy=Policy(version=63), templates=catalog)
        assert not is_trial_rationale(c_rev.rationale)

    # 3. Engagement report excludes trial events & trial ratings.
    ev_normal = _trial_event(mode="matching", trial=False, event_id="1" * 32)
    ev_trial = _trial_event(mode="matching", trial=True, event_id="2" * 32)
    eng_rep = engagement.report(
        [ev_normal, ev_trial],
        [
            Rated(event_id="1" * 32, session_id="b" * 32, mode="matching", value=1, at=T0),
            Rated(event_id="2" * 32, session_id="b" * 32, mode="matching", value=-1, at=T0),
        ],
        [],
        {"matching": "Matching"},
    )
    assert len(eng_rep.kinds) == 1
    assert eng_rep.kinds[0].rounds == 1
    assert eng_rep.kinds[0].liked == 1
    assert eng_rep.kinds[0].disliked == 0

    # 4. End-to-end DB checks: inactive-only claim, decision-stage classification, run_id guard,
    #    idempotency + retry recovery, public queue meta redaction, live revocation, replay/journey/profile isolation,
    #    and promote/rollback pointer pinning.
    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path / "home2"))
    monkeypatch.setenv("STRATA_DB_URL", f"sqlite:///{tmp_path / 'fixes.db'}")
    app = create_app()
    with TestClient(app) as client:
        eng = learner_db.open_engine(f"sqlite:///{tmp_path / 'fixes.db'}")
        try:
            seed_database(eng)
            store = TemplateStore(eng, models.TEMPLATES)
            matching_v1 = _apply_engine_defaults(Mode.MATCHING, NATIVE_BUILDERS[Mode.MATCHING](Mode.MATCHING))
            matching_v2 = matching_v1.model_copy(update={"title": "Matching v2"})
            store.publish("matching", 1, note="live")
            store.save_version(matching_v2, author="strata-agent", review_summary=_perfect_summary())

            # Inactive-only claim refuses overwriting an active run.
            first_started = trials.rotate_trial_slots(eng, max_active=1, max_per_band=1)
            assert first_started == ["matching"]
            row_active = store.get_template("matching")
            assert row_active is not None
            assert row_active.trial_meta is not None
            orig_run_id = row_active.trial_meta["run_id"]
            assert not trials._claim_inactive_trial(eng, "matching", 2, {"stage": "ramp", "run_id": "hijack"}, "nope")
            assert store.get_template("matching").trial_meta["run_id"] == orig_run_id  # type: ignore[union-attr,index]

            # Record a learner + sitting with run_id snapshot.
            learner = client.post("/api/learners", json={"nickname": "Fox"}).json()
            sess_resp = client.post("/api/v1/sessions", json={"learner_id": learner["id"]})
            assert sess_resp.status_code == 201
            sess_id = sess_resp.json()["id"]

            # Advance row to ramp BEFORE a T1 calibration attempt arrives; attempt must still count as t1_pass!
            trials._mutate_trial_meta(eng, "matching", 2, lambda m: m.update({"stage": "ramp"}))
            with Session(eng) as s:
                dec_id = "f" * 32
                s.add(
                    Decision(
                        id=dec_id,
                        learner_id=learner["id"],
                        session_id=sess_id,
                        seq=0,
                        at=T0,
                        policy="utility@63",
                        action="round",
                        mode="matching",
                        version=2,
                        choices=2,
                        seed=5,
                        content={},
                        skill="language.vocabulary.receptive",
                        rationale=[Why.TRIAL_CALIBRATION.value],
                        probability=0.12,
                        candidates=[],
                        level=0,
                    )
                )
                s.commit()

            rnd = client.get("/api/v1/templates/matching/round?version=2&level=0&seed=5").json()
            right_opt = next(o["id"] for o in rnd["options"] if o["correct"])
            ev_id = "7" * 32
            att_body = AttemptIn(
                event_id=ev_id,
                learner_id=learner["id"],
                session_id=sess_id,
                mode="matching",
                version=2,
                choices=rnd["choices"],
                seed=5,
                level=0,
                content={},
                snapshots=rnd["snapshots"],
                asked="next",
                presented_at=T0,
                answered_at=T0 + timedelta(seconds=1),
                first_answer=FirstAnswer(option=right_opt),
                tries=1,
                outcome="right",
                decision_id=dec_id,
            ).model_dump(mode="json")

            # Simulate observer failure after commit, then verify duplicate retry recovers & counts ONCE.
            real_obs = trials.observe_trial_attempt
            monkeypatch.setattr(trials, "observe_trial_attempt", lambda *_a, **_kw: None)
            assert client.post("/api/attempts", json=att_body).status_code == 200
            assert store.get_template("matching").trial_meta.get("t1_pass", 0) == 0  # type: ignore[union-attr]
            monkeypatch.setattr(trials, "observe_trial_attempt", real_obs)
            assert client.post("/api/attempts", json=att_body).json()["duplicate"] is True
            assert client.post("/api/attempts", json=att_body).json()["duplicate"] is True
            meta_after = store.get_template("matching").trial_meta  # type: ignore[union-attr]
            assert meta_after is not None
            assert meta_after["t1_pass"] == 1
            assert meta_after["t2_seen"] == 0

            # Queue API omits private _observed and samples keys.
            q_active = next(a for a in trials.list_trial_queue(eng).active if a.id == "matching")
            assert "_observed" not in q_active.trial_meta
            assert "samples" not in q_active.trial_meta

            # Negative trial rating is excluded from profile, journey, and replay, yet preserved in export.
            assert (
                client.post(
                    f"/api/attempts/{ev_id}/rating",
                    json=RatingIn(value=-1, scale="enjoyment").model_dump(mode="json"),
                ).status_code
                == 200
            )
            with Session(eng) as s:
                prof = learner_store.profile(s, learner["id"], [])
                assert prof.engagement.kinds == []
                journey_ratings: list[Any] = []
                orig_likes_from = journey.likes_from

                def _spy_likes(rs: Any, *args: Any, **kwargs: Any):
                    journey_ratings.extend(rs)
                    return orig_likes_from(rs, *args, **kwargs)

                monkeypatch.setattr(journey, "likes_from", _spy_likes)
                j = journey.build(
                    s,
                    learner["id"],
                    model.graph_for_skills({"language.vocabulary.receptive"}),
                    Config(choices=4, tries=0),
                    now=T0 + timedelta(minutes=1),
                    book=talk.Book(),
                    manifest=voice.Manifest(),
                    titles={},
                )
                assert j is not None
                assert journey_ratings == []
                exp = learner_store.export(s, learner["id"], [])
                assert len(exp.ratings) == 1
                rep = sessions.evaluate(
                    s,
                    sessions.ReplayIn(policy="utility@63", learner_id=learner["id"]),
                    model.graph_for_skills({"language.vocabulary.receptive"}),
                )
                assert rep.decisions == 1

            # Late observation from a superseded run_id is ignored after restart.
            stale_attempt = None
            with Session(eng) as s:
                stale_attempt = s.get(Attempt, ev_id)
                assert stale_attempt is not None
            store.quarantine_trial("matching", reason="restart_test")
            store.start_trial("matching", 2, meta={"stage": "calibration", "run_id": "new-run-999"})
            with Session(eng) as s:
                res_stale = trials.observe_trial_attempt(s, eng, stale_attempt, s.get(Decision, dec_id))
            assert res_stale is None
            assert store.get_template("matching").trial_meta.get("t1_pass", 0) == 0  # type: ignore[union-attr]

            # Active sitting detects withdrawn/restarted trial and records revoked_at_seq in Sitting.config.
            with Session(eng) as s:
                sessions.next_decision(
                    s,
                    sess_id,
                    1,
                    model.graph_for_skills({"language.vocabulary.receptive"}),
                    {"language.vocabulary.receptive": "Vocab"},
                    at=T0 + timedelta(minutes=2),
                )
                updated_sit = s.get(models.Sitting, sess_id)
                assert updated_sit is not None
                slot0 = updated_sit.config["trial_candidates"][0]
                assert slot0["revoked_at_seq"] == 1

            # promote_trial & rollback_live pin resolved versions and run_id even when body omits them.
            seen_prom: dict[str, Any] = {}
            orig_prom = TemplateStore.promote_trial

            def _spy_prom(self: TemplateStore, tid: str, **kw: Any):
                seen_prom.update({"tid": tid, **kw})
                return orig_prom(self, tid, **kw)

            monkeypatch.setattr(TemplateStore, "promote_trial", _spy_prom)
            out_p, rep_p = templates_api.promote_trial(eng, "matching", templates_api.PromoteTrialIn(seeds=20))
            assert out_p is not None
            assert rep_p is not None
            assert rep_p.ok
            assert seen_prom["expected_version"] == 2
            assert seen_prom["expected_run_id"] == "new-run-999"

            seen_rb: dict[str, Any] = {}
            orig_rb = TemplateStore.rollback_live

            def _spy_rb(self: TemplateStore, tid: str, **kw: Any):
                seen_rb.update({"tid": tid, **kw})
                return orig_rb(self, tid, **kw)

            monkeypatch.setattr(TemplateStore, "rollback_live", _spy_rb)
            out_r, rep_r = templates_api.rollback_live(eng, "matching", templates_api.RollbackLiveIn(seeds=20))
            assert out_r is not None
            assert rep_r is not None
            assert rep_r.ok
            assert seen_rb["version"] == 1
            assert seen_rb["expected_live_version"] == 2
        finally:
            eng.dispose()

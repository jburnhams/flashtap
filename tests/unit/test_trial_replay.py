"""The trial draw that is kept for replay. The two-stage trial is retired (0.140.0): no session is given a slot, but
sessions logged under `utility@63` and after drew trial rounds, so the draw and the isolation of `Attempt.trial`
still have to behave as they did."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine
from strata_python.templates import SchedulingSpec
from strata_python.templates.trial import DEFAULT_T1_EXPOSURE, DEFAULT_T2_EXPOSURE

from flashtap.engine import model, policy, replay
from flashtap.engine.model import Knowledge
from flashtap.engine.policy import Config, Past, Policy, TrialSlotSnapshot, Why, decide, is_trial_rationale
from flashtap.learners import db as learner_db
from flashtap.learners import misconceptions, report
from flashtap.learners import store as learner_store
from flashtap.learners.evidence import Event, SkillUse, judge
from flashtap.templates.runtime import templates_from_specs
from tests import _synthetic as syn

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
    base = next(t for t in syn.synthetic_templates_for_all_generators() if t.id == "syn_science_classify")
    s0 = base.steps[0]
    return base.model_copy(
        update={
            "id": template_id,
            "steps": (
                s0.model_copy(update={"label": "Step 1", "choices": 3}),
                s0.model_copy(update={"label": "Step 2", "choices": 4}),
            ),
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


def test_a_logged_slot_that_is_broken_revoked_retired_or_out_of_reach_draws_nothing_and_a_ramp_takes_its_own_tiles() -> (
    None
):
    live_spec = _plant_spec("tpl_live", "L0.1")
    trial_spec = _plant_spec("tpl_trial", "L0.1")
    catalog = templates_from_specs([live_spec, trial_spec], status="live")
    g = model.graph_for_skills({"science.biology.plant_parts"})
    k = Knowledge(g, step_counts={"tpl_live": 2, "tpl_trial": 2})
    k.state("science.biology.plant_parts").p = 0.95
    k.state("science.biology.plant_parts").own = 5
    past = Past(started=T0, decisions=[(policy.Action.ROUND, "tpl_live")], eased=[True], answers=[("tpl_live", True)])
    slot = TrialSlotSnapshot(
        template_id="tpl_trial",
        version=1,
        stage="ramp",
        band=0,
        primary_skill="science.biology.plant_parts",
        steps_count=2,
    )

    def drawn(config: Config, templates: dict[str, Any] = catalog) -> list[Any]:
        made = [
            decide(k, past, config, f"d:{i}", T0, policy=Policy(version=63), templates=templates) for i in range(300)
        ]
        return [c for c in made if is_trial_rationale(c.rationale)]

    base = Config(choices=4, tries=0, max_rounds=20, trial_max_active=4)
    assert drawn(base) == []  # a session given no slots, as every one is now
    assert drawn(base.model_copy(update={"trial_candidates": [slot]}))
    assert drawn(base.model_copy(update={"trial_candidates": [slot], "broken": ["tpl_trial"]})) == []
    revoked = slot.model_copy(update={"revoked_at_seq": 0})
    assert drawn(base.model_copy(update={"trial_candidates": [revoked]})) == []
    gone = {**catalog, "tpl_trial": dataclasses.replace(catalog["tpl_trial"], status="retired")}
    assert drawn(base.model_copy(update={"trial_candidates": [slot]}), gone) == []
    far = slot.model_copy(update={"band": 99})
    assert drawn(base.model_copy(update={"trial_candidates": [far]})) == []
    tiles = slot.model_copy(update={"step_choices": [2, 3]})
    assert {c.choices for c in drawn(base.model_copy(update={"trial_candidates": [tiles]}))} <= {2, 3}
    beyond = slot.model_copy(update={"step_choices": [], "steps_count": 9})  # a step the template does not have
    assert {c.choices for c in drawn(base.model_copy(update={"trial_candidates": [beyond]}))} <= {4, 3, 2}

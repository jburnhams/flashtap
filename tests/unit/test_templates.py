"""Unit tests for `flashtap.templates`, `TRANSFER` shadowing fix, and `web/src/api.ts:MODES` parity."""

from __future__ import annotations

import json
import random
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.templates import Step, Wording, verify_template
from strata_python.templates.store import TemplateStore

from flashtap import cli, rounds, specs, voice
from flashtap.learners import db as learner_db
from flashtap.learners import models, transfer
from flashtap.learners.evidence import Event, SkillUse
from flashtap.mechanics import Mode
from flashtap.server.app import create_app
from flashtap.templates import (
    LEGACY_SKILL_ALIASES,
    PARITY_SEEDS,
    LegacyParams,
    PoolPickParams,
    build_verification_context,
    canonical_skill,
    check_parity,
    default_registry,
    export_release_bundle,
    import_release_bundle,
    legacy_to_template,
    seed_database,
    spec_to_template,
    strip_icon_prefix,
)
from flashtap.templates import api as templates_api
from flashtap.templates.registry import (
    LegacyGenerator,
    PoolPickGenerator,
    _pair_from_id,
    _pick_lead,
    _pick_text,
    _picture_or_none,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_transfer_shadowing_fixed_and_nm_preserved() -> None:
    assert rounds.TRANSFER["science.earth.seasons"] is Mode.SEASON_AFTER
    assert rounds.TRANSFER["science.materials.properties"] is Mode.WHICH_FLOATS
    assert rounds.TRANSFERS["science.earth.seasons"] == (
        Mode.SEASON_AFTER,
        Mode.LESSON_NEW_SCIENCE_EARTH_SEASONS,
    )
    assert rounds.TRANSFERS["science.materials.properties"] == (
        Mode.WHICH_FLOATS,
        Mode.LESSON_NEW_SCIENCE_MATERIALS_PROPERTIES,
    )
    now = datetime(2026, 12, 21, tzinfo=UTC)
    for mode_val in ("season_after", "lesson_new_science_earth_seasons"):
        ev = Event(
            event_id="e1",
            session_id="s1",
            mode=mode_val,
            version=1,
            choices=2,
            seed=1,
            mechanic="select_one",
            options=2,
            skills=[SkillUse(skill="science.earth.seasons", role="primary")],
            asked="next",
            presented_at=now,
            answered_at=now,
            first_answer={"option": "a"},
            first_correct=True,
            tries=1,
            outcome="right",
        )
        assert transfer.is_transfer(ev, "science.earth.seasons", "primary") is True


def test_web_modes_match_enabled_practice_plus_mixed() -> None:
    api_ts = (REPO_ROOT / "web" / "src" / "api.ts").read_text(encoding="utf-8")
    m = re.search(r"export const MODES = \[(.*?)\] as const", api_ts, re.S)
    assert m is not None
    web_modes = re.findall(r"'([^']+)'", m.group(1))
    assert len(web_modes) == len(set(web_modes))
    expected = {mode.value for mode in rounds.ENABLED_PRACTICE} | {Mode.MIXED.value}
    assert set(web_modes) == expected


def test_canonical_skill_and_icon_helpers() -> None:
    assert LEGACY_SKILL_ALIASES["language.vocabulary.receptive"] == "english.oral.vocabulary_receptive"
    assert canonical_skill("language.vocabulary.receptive") == "english.oral.vocabulary_receptive"
    assert canonical_skill("english.oral.vocabulary_receptive") == "english.oral.vocabulary_receptive"
    assert strip_icon_prefix("noto:dog-face") == "dog-face"
    assert strip_icon_prefix("lucide:clock") == "clock"
    assert strip_icon_prefix("map:uk-countries") == "map:uk-countries"
    assert _picture_or_none("") is None
    assert _picture_or_none("plain word") is None
    assert _picture_or_none("noto:cat") == "cat"
    assert _picture_or_none("map:uk") == "map:uk"
    assert _pick_text({"a": "alpha"}, "missing") == "alpha"
    assert _pick_lead({"a": ("one",)}, "a") == ("one",)
    assert _pick_lead({"a": ("one",)}, "missing") == ("one",)
    assert _pair_from_id("red") == ("", "")
    assert _pair_from_id("yellow+red") == ("red", "yellow")


@pytest.mark.parametrize("spec_mode", sorted(specs.load()))
def test_every_native_pool_pick_spec_template_verifies(spec_mode: str) -> None:
    tpl = spec_to_template(Mode(spec_mode))
    ctx = build_verification_context()
    report = verify_template(tpl, default_registry(), ctx, mode="draft", seeds=20)
    assert report.ok, f"{spec_mode} failed verification: {[i.model_dump() for i in report.issues]}"
    assert tpl.generator.ref == "flashtap.pool_pick"
    assert all(not link.skill.startswith("language.") for link in tpl.curriculum.skills)


@pytest.mark.parametrize(
    "mode",
    [
        Mode.COUNTING,
        Mode.GIVE,
        Mode.ORDER,
        Mode.SET_HOURS,
        Mode.MAKE_TALLY,
        Mode.MAKE_PICTOGRAM,
        Mode.MAKE_MIRROR,
        Mode.MIX_COLOURS,
        Mode.COPY_RHYTHM,
        Mode.FIND_COUNTRY,
        Mode.ODD_EVEN,
        Mode.PREDICT_FLOAT,
    ],
)
def test_legacy_template_adapter_verifies_across_scoring_modes(mode: Mode) -> None:
    tpl = legacy_to_template(mode)
    ctx = build_verification_context()
    report = verify_template(tpl, default_registry(), ctx, mode="draft", seeds=10)
    assert report.ok, f"{mode.value} failed verification: {[i.model_dump() for i in report.issues]}"


def test_pool_pick_and_legacy_error_and_check_branches() -> None:
    pp = PoolPickGenerator()
    ctx = build_verification_context()
    step = Step(label="Two", scaffolding="supported", choices=2)
    wording = Wording(prompt="Where is {word}?", success="Yes!", wrong="No.")
    assert pp.placeholders(PoolPickParams(pool="no_such_pool"), pp.DataModel()) == pp.placeholders(
        PoolPickParams(pool="no_such_pool"), pp.DataModel()
    )
    with pytest.raises(ValueError, match="Unknown pool"):
        pp.generate(ctx, PoolPickParams(pool="nope"), pp.DataModel(), wording, step, random.Random(1))
    with pytest.raises(ValueError, match="Unknown distractor"):
        pp.generate(
            ctx,
            PoolPickParams(pool="one_category", distractor="nope"),
            pp.DataModel(),
            wording,
            step,
            random.Random(1),
        )
    with pytest.raises(ValueError, match="requires a distractor"):
        pp.generate(ctx, PoolPickParams(pool="one_category"), pp.DataModel(), wording, step, random.Random(1))

    # PoolPick check accepts both option_id and option.
    key: dict[str, Any] = {"option": "cat", "distractors": {"dog": "same_category"}}
    assert pp.check(key, {"option_id": "cat"}).correct is True
    assert pp.check(key, {"option": "cat"}).correct is True
    verdict = pp.check(key, {"option_id": "dog"})
    assert verdict.correct is False
    assert verdict.reason == "same_category"
    assert pp.check(key, {}).correct is False

    # LegacyGenerator edge branches for placement, option, and interactive checks.
    lg = LegacyGenerator()
    built_opt = lg.generate(ctx, LegacyParams(mode="counting"), lg.DataModel(), Wording(), step, random.Random(7))
    assert lg.check(built_opt.key, {"option_id": built_opt.answer}).correct is True
    assert lg.check(built_opt.key, {"option_id": "__wrong__"}).correct is False
    assert lg.sample_responses(built_opt, built_opt.key).valid

    built_plc = lg.generate(ctx, LegacyParams(mode="give", level=0), lg.DataModel(), Wording(), step, random.Random(7))
    assert lg.check(built_plc.key, {}).reason == "missing_placement"
    assert lg.check(built_plc.key, {"placement": {"ghost": "basket"}}).reason == "unknown_piece_or_place"
    assert lg.check(built_plc.key, {"placement": {}}).reason == "wrong_place"
    plc_samples = lg.sample_responses(built_plc, built_plc.key)
    assert lg.check(built_plc.key, plc_samples.valid[0]).correct is True

    for interactive_mode in (
        "set_hours",
        "make_tally",
        "make_mirror",
        "mix_colours",
        "copy_rhythm",
    ):
        built_i = lg.generate(
            ctx, LegacyParams(mode=interactive_mode, level=0), lg.DataModel(), Wording(), step, random.Random(3)
        )
        i_samples = lg.sample_responses(built_i, built_i.key)
        for ok_resp in i_samples.valid:
            assert lg.check(built_i.key, ok_resp).correct is True
        for bad_resp in i_samples.invalid:
            assert lg.check(built_i.key, bad_resp).correct is False
        assert lg.check(built_i.key, {"option_id": "__bad__"}).correct is False

    assert lg.sample_responses(
        built_opt, {"mechanic": "set_clock", "answer": "t_0300", "target_hours": 3, "target_minutes": 0, "step": 30}
    ).valid
    assert lg.sample_responses(built_opt, {"mechanic": "unknown", "answer": "x"}).valid
    assert (
        lg.check({"mechanic": "set_clock", "answer": "t_0300", "distractors": {}}, {"option_id": "t_0300"}).correct
        is True
    )


def test_seed_export_import_and_snapshots(db_backend: str, tmp_path: Path) -> None:
    with scratch_database(db_backend == "postgres") as src_url, scratch_database(db_backend == "postgres") as dst_url:
        src_eng = scratch_engine(src_url)
        dst_eng = scratch_engine(dst_url)
        try:
            learner_db.PROJECT.upgrade(src_eng)
            learner_db.PROJECT.upgrade(dst_eng)
            counts = seed_database(src_eng, include_legacy=True)
            assert counts["native"] == len(specs.load())
            assert counts["legacy"] == len(rounds.PLAYABLE) - len(specs.load())
            assert counts["snapshots"] == 3
            again = seed_database(src_eng, include_legacy=False)
            assert again["native"] == 0
            assert again["skipped"] == len(rounds.PLAYABLE)

            # Build verification context using pinned DB snapshots + voice store.
            vs = voice.Store(tmp_path / "voice")
            ctx = build_verification_context(src_eng, voice_store=vs)
            assert ctx.available_clips == frozenset()
            assert "etch_manifest" in ctx.snapshots

            store = TemplateStore(src_eng, models.TEMPLATES)
            store.publish("matching", 1, note="ready")
            # Also publish a template with an input picture ref to cover export asset collection.
            map_tpl = spec_to_template(Mode.COLOURS).model_dump(mode="json")
            map_tpl["id"] = "colours_with_pic"
            map_tpl["inputs"]["map"] = {"source": "etch", "picture": "map:uk", "look": "early"}
            from strata_python.templates import RoundTemplate

            ver = store.save_version(RoundTemplate.model_validate(map_tpl), author="human")
            store.publish("colours_with_pic", ver.version)

            # Test export with a template that has a voice clip entry in the manifest.
            vs.root.mkdir(parents=True, exist_ok=True)
            vs.manifest_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "clips": {
                            "hi": {
                                "file": "clips/abc.wav",
                                "source": "generated",
                                "voice": "bf_emma",
                                "seconds": 0.5,
                                "made": "2026-12-21T00:00:00Z",
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            exported = export_release_bundle(src_eng, release_id="test-rel-1", voice_store=vs)
            assert export_release_bundle(src_eng, release_id="test-rel-no-voice")["voice_manifest"] == {}
            assert len(exported["templates"]) == 2
            assert exported["voice_manifest"] == {"hi": "voice/clips/abc.wav"}
            asset_names = {a["name"] for a in exported["etch_assets"]}
            assert {"cow", "map:uk"} <= asset_names

            # Seed dst with a draft matching version so import promotes existing latest instead of duplicating.
            dst_store = TemplateStore(dst_eng, models.TEMPLATES)
            dst_store.save_version(spec_to_template(Mode.MATCHING), author="migration")
            imported = import_release_bundle(dst_eng, exported)
            assert imported["templates"] == 1
            assert imported["skipped"] == 1
            assert imported["snapshots"] == 3
            tpl = dst_store.get_template("matching")
            assert tpl is not None
            assert tpl.status == "live"
            assert tpl.live_version == 1

            reimported = import_release_bundle(dst_eng, exported)
            assert reimported["templates"] == 0
            assert reimported["skipped"] == 2
            # Mutate content_hash in bundle to exercise re-importing a new revision over an existing template.
            updated_bundle = {
                **exported,
                "templates": [{**exported["templates"][0], "content_hash": "changed"}],
            }
            assert import_release_bundle(dst_eng, updated_bundle)["templates"] == 1
        finally:
            src_eng.dispose()
            dst_eng.dispose()


def test_templates_api_and_routes_unit() -> None:
    app = create_app()
    with TestClient(app) as client:
        caps = client.get("/api/v1/templates/capabilities")
        assert caps.status_code == 200
        assert "flashtap.pool_pick" in {g["ref"] for g in caps.json()["generators"]}

        tpl = spec_to_template(Mode.MATCHING).model_dump(mode="json")
        v_resp = client.post("/api/v1/templates/verify", json={"spec": tpl, "mode": "draft", "seeds": 5})
        assert v_resp.status_code == 200
        assert v_resp.json()["ok"] is True

        bad = {**tpl, "wording": {**tpl["wording"], "prompt": "Where is the {nope}?"}}
        bad_save = client.post("/api/v1/templates/matching/versions", json={"spec": bad, "seeds": 5})
        assert bad_save.status_code == 400
        assert bad_save.json()["ok"] is False

        mismatch = client.post("/api/v1/templates/other_id/versions", json={"spec": tpl, "seeds": 5})
        assert mismatch.status_code == 400

        saved = client.post("/api/v1/templates/matching/versions", json={"spec": tpl, "seeds": 5})
        assert saved.status_code == 201
        assert saved.json()["version"]["version"] == 1

        assert len(client.get("/api/v1/templates?status=draft").json()) == 1
        assert client.get("/api/v1/templates/matching").status_code == 200
        assert client.get("/api/v1/templates/nope").status_code == 404
        assert client.post("/api/v1/templates/matching/versions/1/verify", json={"seeds": 5}).status_code == 200
        assert client.post("/api/v1/templates/matching/versions/99/verify", json={"seeds": 5}).status_code == 404
        assert client.post("/api/v1/templates/matching/publish", json={"version": 99, "seeds": 5}).status_code == 404

        # Publishing a version whose publish-mode check fails returns 400 with the report.
        unpublishable = spec_to_template(Mode.MATCHING).model_dump(mode="json")
        unpublishable["id"] = "bad_pub"
        unpublishable["scheduling"]["requires_audio_clips"] = True
        assert (
            client.post("/api/v1/templates/bad_pub/versions", json={"spec": unpublishable, "seeds": 5}).status_code
            == 201
        )
        fail_pub = client.post("/api/v1/templates/bad_pub/publish", json={"version": 1, "seeds": 5})
        assert fail_pub.status_code == 400
        assert fail_pub.json()["ok"] is False

        pub = client.post("/api/v1/templates/matching/publish", json={"version": 1, "note": "live", "seeds": 5})
        assert pub.status_code == 200
        assert pub.json()["template"]["status"] == "live"
        eng = learner_db.open_engine()
        try:
            assert templates_api.get_template(eng, "matching") is not None
        finally:
            eng.dispose()


def test_templates_cli_in_process(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tpl_path = tmp_path / "matching.json"
    bad_path = tmp_path / "bad.json"
    bundle_path = tmp_path / "bundle.json"
    valid_spec = spec_to_template(Mode.MATCHING).model_dump(mode="json")
    bad_spec = {**valid_spec, "wording": {**valid_spec["wording"], "prompt": "Bad {oops}?"}}
    tpl_path.write_text(json.dumps(valid_spec), encoding="utf-8")
    bad_path.write_text(json.dumps(bad_spec), encoding="utf-8")

    assert cli.main(["templates", "capabilities"]) == 0
    assert "flashtap.pool_pick" in capsys.readouterr().out
    assert cli.main(["templates", "capabilities", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["input_sources"]

    assert cli.main(["templates", "verify", "--file", str(tpl_path), "--seeds", "5"]) == 0
    assert ": ok" in capsys.readouterr().out
    assert cli.main(["templates", "verify", "--file", str(bad_path), "--seeds", "5"]) == 1
    assert "WORDING_UNKNOWN_PLACEHOLDER" in capsys.readouterr().out
    assert cli.main(["templates", "verify", "--file", str(tpl_path), "--seeds", "5", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    assert cli.main(["templates", "seed", "--native-only"]) == 0
    assert "seeded" in capsys.readouterr().out
    assert cli.main(["templates", "seed", "--native-only", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["skipped"] == len(specs.load())

    assert cli.main(["templates", "export", "--out", str(bundle_path), "--release-id", "r1"]) == 0
    assert "exported" in capsys.readouterr().out
    assert cli.main(["templates", "import", str(bundle_path)]) == 0
    assert "imported" in capsys.readouterr().out
    assert cli.main(["templates", "import", str(bundle_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["snapshots"] == 3

    assert cli.main(["templates", "parity", "--mode", "matching", "--seeds", "10"]) == 0
    assert "matching (flashtap.pool_pick@1): ok" in capsys.readouterr().out
    assert (
        cli.main(["templates", "parity", "--mode", "matching", "--file", str(tpl_path), "--seeds", "10", "--json"]) == 0
    )
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert cli.main(["templates", "parity", "--mode", "matching", "--file", str(bad_path), "--seeds", "5"]) == 1
    assert "mismatch" in capsys.readouterr().out


@pytest.mark.parametrize("spec_mode", sorted(specs.load()))
def test_every_native_pool_pick_spec_matches_legacy_parity(spec_mode: str) -> None:
    mode = Mode(spec_mode)
    report = check_parity(spec_to_template(mode), mode, seeds=PARITY_SEEDS)
    assert report.ok, f"{spec_mode} parity mismatch: {[m.model_dump() for m in report.mismatches]}"
    assert report.verdicts_checked > 0


def test_parity_detects_mismatches_and_checks_arrangement_and_verifier_modes() -> None:
    from flashtap.templates.parity import _legacy_option_to_response

    assert _legacy_option_to_response(rounds.Mechanic.SET_CLOCK, "t_0315") == {
        "hours": 3,
        "minutes": 15,
    }
    assert _legacy_option_to_response(rounds.Mechanic.BUILD_CHART, "2,4") == {"counts": [2, 4]}
    assert _legacy_option_to_response(rounds.Mechanic.STAMP_GRID, "#./.#") == {"grid": [[True, False], [False, True]]}
    assert _legacy_option_to_response(rounds.Mechanic.MIX_PAINTS, "yellow+red") == {"paints": ["red", "yellow"]}
    assert _legacy_option_to_response(rounds.Mechanic.STEP_PATTERN, "#..#") == {"pattern": "#..#"}
    assert _legacy_option_to_response(rounds.Mechanic.SELECT_ONE, "opt1") == {"option_id": "opt1"}

    # Mismatched wording, metadata, and step count are caught.
    bad = spec_to_template(Mode.MATCHING).model_dump(mode="json")
    bad["role"] = "transfer"
    bad["curriculum"]["skills"] = [{"skill": "wrong.skill", "role": "primary"}]
    bad["curriculum"]["transfer_for"] = ["wrong.skill"]
    bad["wording"]["prompt"] = "Find something else {word}?"
    bad["steps"] = bad["steps"][:1]
    from strata_python.templates import RoundTemplate

    rep = check_parity(RoundTemplate.model_validate(bad), Mode.MATCHING, seeds=(0, 1))
    assert not rep.ok
    fields = {m.field for m in rep.mismatches}
    assert {"role", "curriculum.skills", "steps.count", "prompt"} <= fields

    # Check parity across option_match, arrangement_match, and verifier_check using deterministic mirror generators.
    from strata_python.exercises import Verdict
    from strata_python.templates import BuiltOption, BuiltPiece, BuiltPlace, BuiltRound, EmptyModel, GeneratorRegistry

    class MirrorParams(EmptyModel):
        idx: int = 0
        seed: int = 0

    class MirrorGen:
        ref = "test.mirror"
        version = 1
        ParamsModel = MirrorParams
        DataModel = EmptyModel
        ExtensionsModel = EmptyModel
        allowed_mechanics = frozenset({"select_one", "give_n", "set_clock"})
        allowed_scoring = frozenset({"option_match", "arrangement_match", "verifier_check"})

        def __init__(self, target_mode: Mode, mode_kind: str, *, corrupt: str = "") -> None:
            self.target_mode = target_mode
            self.mode_kind = mode_kind
            self.corrupt = corrupt

        def placeholders(self, params: Any, data: Any) -> frozenset[str]:
            return frozenset()

        def generate(self, ctx: Any, params: Any, data: Any, wording: Any, step: Any, rng: Any) -> BuiltRound:
            idx = int(step.params.get("idx", 0))
            seed = int(step.params.get("seed", 0))
            r = rounds.at_level(self.target_mode, idx, seed)
            if self.mode_kind == "option_match":
                bad = self.corrupt == "fields"
                short = self.corrupt == "short"
                opts = tuple(
                    BuiltOption(
                        id=("bad_id" if bad else o.id),
                        label=o.word,
                        word=("bad_w" if bad else o.word),
                        picture="bad_pic" if bad else strip_icon_prefix(o.picture),
                        correct=(not o.correct if bad else o.correct),
                        feedback=("bad_fb" if bad else o.feedback),
                        distractor=("bad_d" if bad else (o.distractor or None)),
                        reveal=("bad_r" if bad else (o.reveal or None)),
                    )
                    for o in r.options
                )
                return BuiltRound(
                    prompt=r.prompt,
                    say=("bad_say" if bad else r.say),
                    lead=(("bad_lead",) if bad else tuple(r.lead)),
                    hear=("bad_hear" if bad else r.hear),
                    options=opts[:1] if short else opts,
                    answer="wrong" if bad else r.answer,
                    key={"right": r.answer, "dists": {o.id: o.distractor for o in r.options if o.distractor}},
                )
            if self.mode_kind == "arrangement_match":
                pieces = tuple(
                    BuiltPiece(
                        id=p.id,
                        word=p.word,
                        picture=strip_icon_prefix(p.picture)
                        if p.picture.lower().startswith(("noto:", "lucide:"))
                        else None,
                    )
                    for p in r.pieces
                )
                places = tuple(BuiltPlace(id=p.id, word=p.word, takes=tuple(p.takes), holds=p.holds) for p in r.places)
                return BuiltRound(
                    prompt=r.prompt,
                    say=r.say,
                    lead=tuple(r.lead),
                    hear=r.hear,
                    pieces=() if self.corrupt else pieces,
                    places=() if self.corrupt else places,
                    done_feedback="wrong_fb" if self.corrupt else r.done_feedback,
                    key={"places": [{"id": p.id, "takes": list(p.takes), "holds": p.holds} for p in r.places]},
                )
            return BuiltRound(
                prompt=r.prompt,
                say=r.say,
                lead=tuple(r.lead),
                hear=r.hear,
                answer="t_9999" if self.corrupt else r.answer,
                key={"answer": r.answer},
            )

        def check(self, key: Any, response: Any) -> Verdict:
            if self.mode_kind == "option_match":
                oid = response.get("option_id")
                if self.corrupt == "fields":
                    return Verdict(False, 0.0, reason="wrong_reason")
                if oid == key["right"]:
                    return Verdict(True, 1.0)
                return Verdict(False, 0.0, reason=key["dists"].get(oid))
            if self.mode_kind == "arrangement_match":
                if self.corrupt:
                    return Verdict(True, 1.0)
                pl = response.get("placement", {})
                ok = all(
                    sum(1 for pid, loc in pl.items() if loc == p["id"] and pid in p["takes"]) == p["holds"]
                    and all(pid in p["takes"] for pid, loc in pl.items() if loc == p["id"])
                    for p in key["places"]
                )
                return Verdict(ok, 1.0 if ok else 0.0)
            chosen = f"t_{int(response['hours']):02d}{int(response['minutes']):02d}"
            ok = (chosen != key["answer"]) if self.corrupt else (chosen == key["answer"])
            return Verdict(ok, 1.0 if ok else 0.0)

    def _mirror_tpl(mode: Mode, scoring: str) -> RoundTemplate:
        base = legacy_to_template(mode).model_dump(mode="json")
        base["generator"] = {"ref": "test.mirror", "version": 1, "params": {}, "data": {}}
        base["mechanics"]["scoring"] = scoring
        base["steps"] = [{**s, "params": {"idx": i, "seed": 0}} for i, s in enumerate(base["steps"])]
        return RoundTemplate.model_validate(base)

    for mode, scoring in (
        (Mode.MATCHING, "option_match"),
        (Mode.GIVE, "arrangement_match"),
        (Mode.SET_HOURS, "verifier_check"),
    ):
        reg_ok = GeneratorRegistry()
        reg_ok.register(MirrorGen(mode, scoring))
        assert check_parity(_mirror_tpl(mode, scoring), mode, registry=reg_ok, seeds=(0,)).ok

        reg_bad = GeneratorRegistry()
        reg_bad.register(MirrorGen(mode, scoring, corrupt="fields"))
        rep_bad = check_parity(_mirror_tpl(mode, scoring), mode, registry=reg_bad, seeds=(0,), max_mismatches=50)
        assert not rep_bad.ok
        assert rep_bad.mismatches

    reg_short = GeneratorRegistry()
    reg_short.register(MirrorGen(Mode.MATCHING, "option_match", corrupt="short"))
    rep_short = check_parity(_mirror_tpl(Mode.MATCHING, "option_match"), Mode.MATCHING, registry=reg_short, seeds=(0,))
    assert any(m.field == "options.count" for m in rep_short.mismatches)

    # Check cap stop (`max_mismatches=1`) across steps and seeds.
    rep_cap = check_parity(
        _mirror_tpl(Mode.MATCHING, "option_match"),
        Mode.MATCHING,
        registry=reg_short,
        seeds=(0, 1),
        max_mismatches=1,
    )
    assert len(rep_cap.mismatches) == 1

    class BadReasonGen(MirrorGen):
        def check(self, key: Any, response: Any) -> Verdict:
            oid = response.get("option_id")
            if oid == key["right"]:
                return Verdict(False, 0.0)
            return Verdict(False, 0.0, reason="wrong_reason")

    reg_r = GeneratorRegistry()
    reg_r.register(BadReasonGen(Mode.MATCHING, "option_match"))
    rep_r = check_parity(_mirror_tpl(Mode.MATCHING, "option_match"), Mode.MATCHING, registry=reg_r, seeds=(0,))
    assert not rep_r.ok
    assert any("verdict" in m.field for m in rep_r.mismatches)

    bad_aids = _mirror_tpl(Mode.MATCHING, "option_match").model_dump(mode="json")
    bad_aids["steps"][0]["aids"]["read_aloud"] = True
    bad_aids["steps"][0]["aids"]["say_on_hover"] = True
    bad_aids["steps"][0]["aids"]["hide_cue"] = True
    reg_ok2 = GeneratorRegistry()
    reg_ok2.register(MirrorGen(Mode.MATCHING, "option_match"))
    rep_aids = check_parity(RoundTemplate.model_validate(bad_aids), Mode.MATCHING, registry=reg_ok2, seeds=(0,))
    assert {"aids.hide_cue", "aids.read_aloud", "aids.say_on_hover"} <= {m.field for m in rep_aids.mismatches}

    # HTTP parity endpoint works for registered native mode, explicit spec, and rejects unregistered mode.
    app = create_app()
    with TestClient(app) as client:
        ok_resp = client.post("/api/v1/templates/parity", json={"mode": "matching", "seeds": 5})
        assert ok_resp.status_code == 200
        assert ok_resp.json()["ok"] is True
        no_native = client.post("/api/v1/templates/parity", json={"mode": "counting", "seeds": 5})
        assert no_native.status_code == 400

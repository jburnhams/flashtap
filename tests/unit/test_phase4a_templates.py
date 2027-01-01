"""Phase 4A unit tests: `utility@62` DB-backed scheduling, runtime serving, review-kit, kitsources, and CLI."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from strata_python.templates import (
    CurriculumSpec,
    GeneratorSpec,
    IconRef,
    InputBinding,
    MechanicsSpec,
    RoundTemplate,
    SchedulingSpec,
    SkillLink,
    Step,
    StimulusSpec,
    Wording,
)
from strata_python.templates.store import TemplateStore

from flashtap import cli, kitsources, reviewkit, voice
from flashtap.engine import model, policy, replay
from flashtap.engine.model import Knowledge
from flashtap.engine.policy import Config, Past, SetAside, Why, decide, explain
from flashtap.engine.template_policy import band_of_template, step_counts_of
from flashtap.learners import db as learner_db
from flashtap.learners import models
from flashtap.learners.evidence import Event, SkillUse
from flashtap.server.app import create_app
from flashtap.templates import (
    build_template_round,
    candidate_key,
    check_template_response,
    expand_candidates,
    has_db_templates,
    load_runtime_templates,
    native_body,
    split_candidate_key,
)
from flashtap.templates.runtime import RuntimeTemplate, blind_built_round, built_round_to_api, templates_from_specs
from tests import _synthetic as syn

T0 = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


def _plant_tpl() -> RoundTemplate:
    return syn.synthetic_template(
        "science_plant_parts",
        "flashtap.science_classify",
        data=syn.synthetic_science_data(),
        steps=(
            Step(label="pick plant part", scaffolding="supported", choices=3),
            Step(label="pick plant part hard", scaffolding="independent", choices=4),
        ),
        skills=(SkillLink(skill="science.biology.plant_parts", role="primary"),),
        area="science",
    )


def _animal_tpl() -> RoundTemplate:
    return syn.synthetic_template(
        "science_animal_needs",
        "flashtap.science_classify",
        data=syn.synthetic_science_data(),
        steps=(Step(label="pick animal need", scaffolding="supported", choices=3),),
        skills=(SkillLink(skill="science.biology.animal_food_water", role="primary"),),
        area="science",
    )


def _pyramid_tpl() -> RoundTemplate:
    return syn.synthetic_template(
        "number_pyramid",
        "strata.maths.number_pyramid",
        params={"height": 3, "min_base": 1, "max_base": 5},
        mechanic="encode_compose",
        scoring="verifier_check",
        steps=(Step(label="fill pyramid", scaffolding="supported", choices=None),),
        skills=(SkillLink(skill="maths.number.cardinality.count_objects", role="primary"),),
        area="number",
    )


def _bar_model_tpl() -> RoundTemplate:
    return syn.synthetic_template(
        "bar_model_missing",
        "strata.maths.bar_model",
        params={"min_whole": 4, "max_whole": 10, "parts_count": 2},
        mechanic="encode_compose",
        scoring="verifier_check",
        steps=(Step(label="bar model", scaffolding="supported", choices=None),),
        skills=(SkillLink(skill="maths.number.cardinality.count_objects", role="primary"),),
    )


def _legacy_specs() -> dict[str, RoundTemplate]:
    return syn.synthetic_legacy_mode_templates()


def _engine(tmp_path: Path) -> Engine:
    return learner_db.open_engine(f"sqlite:///{tmp_path / 'phase4a.db'}")


def test_candidate_key_collapses_for_fixed_skills_and_splits_for_dynamic() -> None:
    assert candidate_key("matching", "english.oral.vocabulary_receptive", dynamic=False) == "matching"
    assert candidate_key("lesson_detail", None, dynamic=True) == "lesson_detail"
    assert (
        candidate_key("lesson_detail", "science.biology.plant_parts", dynamic=True)
        == "lesson_detail:science.biology.plant_parts"
    )
    assert split_candidate_key("matching") == ("matching", None)
    assert split_candidate_key("lesson_detail:science.biology.plant_parts") == (
        "lesson_detail",
        "science.biology.plant_parts",
    )


def test_load_runtime_templates_respects_db_authority_and_lifecycle(tmp_path: Path) -> None:
    eng = _engine(tmp_path)
    try:
        assert not has_db_templates(eng)
        assert load_runtime_templates(eng) == {}

        syn.seed_synthetic_db(eng, templates=[_plant_tpl()], include_overlays=False)
        assert has_db_templates(eng)
        loaded_all = load_runtime_templates(eng, include_drafts=True)
        assert "science_plant_parts" in loaded_all
        assert "matching" not in loaded_all  # DB is authoritative once non-empty
        assert loaded_all["science_plant_parts"].status == "draft"
        assert load_runtime_templates(eng, include_drafts=False) == {}

        store = TemplateStore(eng, models.TEMPLATES)
        store.publish("science_plant_parts", 1, note="ready")
        loaded_live = load_runtime_templates(eng, include_drafts=False)
        assert list(loaded_live) == ["science_plant_parts"]
        assert loaded_live["science_plant_parts"].status == "live"

        store.set_status("science_plant_parts", "retired", note="done")
        assert "science_plant_parts" not in load_runtime_templates(eng, include_drafts=True, include_retired=False)
        assert "science_plant_parts" in load_runtime_templates(eng, include_drafts=True, include_retired=True)
    finally:
        eng.dispose()


def test_utility62_uses_db_metadata_dynamic_stairs_and_transfer_for() -> None:
    plant = _plant_tpl()
    pyramid = _pyramid_tpl()
    # Build a dynamic multi-skill template and an N:M transfer template probing plant_parts' skill.
    dynamic = plant.model_copy(
        update={
            "id": "dyn_probe",
            "area": "science",
            "curriculum": CurriculumSpec(
                skills=(
                    SkillLink(skill="science.biology.plant_parts", role="primary"),
                    SkillLink(skill="science.biology.animal_food_water", role="secondary"),
                ),
                dynamic_skills=True,
            ),
            "scheduling": SchedulingSpec(band_override="L0.1"),
        }
    )
    transfer = plant.model_copy(
        update={
            "id": "plant_parts_transfer",
            "role": "transfer",
            "curriculum": CurriculumSpec(
                skills=(SkillLink(skill="science.biology.plant_parts", role="primary"),),
                transfer_for=("science.biology.plant_parts",),
            ),
            "scheduling": SchedulingSpec(band_override="L0.1"),
        }
    )
    gated_audio = plant.model_copy(
        update={
            "id": "audio_needed",
            "scheduling": SchedulingSpec(band_override="L0.1", requires_audio_clips=True),
        }
    )
    live_plant = plant.model_copy(update={"scheduling": SchedulingSpec(band_override="L0.1")})
    live_pyr = pyramid.model_copy(update={"scheduling": SchedulingSpec(band_override="L0.1")})
    catalog = templates_from_specs([live_plant, live_pyr, dynamic, transfer, gated_audio], status="live")
    # Add a draft template to verify SetAside.DRAFT.
    draft_only = plant.model_copy(update={"id": "draft_science", "scheduling": SchedulingSpec(band_override="L0.1")})
    catalog["draft_science"] = RuntimeTemplate(
        id="draft_science",
        version=1,
        status="draft",
        spec=draft_only,
        content_hash="abc",
        snapshots={},
    )
    expanded = expand_candidates(catalog)
    keys = {t.key for t in expanded}
    assert "dyn_probe:science.biology.plant_parts" in keys
    assert "dyn_probe:science.biology.animal_food_water" in keys

    g = model.graph_for_skills({s for t in expanded for s in t.pack_skills})
    k = Knowledge(g, step_counts=step_counts_of(expanded))
    config = Config(choices=4, tries=0, max_rounds=10, unvoiced=["/p/"])
    c = decide(k, Past(started=T0), config, "s:0", T0, policy=policy.POLICY, templates=catalog)
    by_mode = {cand.mode: cand for cand in c.candidates}
    assert by_mode["draft_science"].set_aside is SetAside.DRAFT
    assert by_mode["audio_needed"].set_aside is SetAside.UNVOICED
    assert by_mode["plant_parts_transfer"].set_aside is SetAside.HELD_OUT
    assert by_mode["science_plant_parts"].group == "science"
    assert by_mode["number_pyramid"].group == "number"
    assert "dyn_probe:science.biology.plant_parts" in by_mode
    assert "dyn_probe:science.biology.animal_food_water" in by_mode

    # Observe dynamic key stair progression independently from non-dynamic template.
    ev = Event(
        event_id="1" * 32,
        session_id="a" * 32,
        mode="dyn_probe:science.biology.plant_parts",
        version=1,
        choices=4,
        seed=1,
        level=0,
        content={},
        mechanic="select_one",
        options=4,
        skills=[SkillUse(skill="science.biology.plant_parts", role="primary")],
        asked="next",
        presented_at=T0,
        answered_at=T0 + timedelta(seconds=3),
        first_answer={"option": "a"},
        first_correct=True,
        tries=1,
        outcome="right",
    )
    k.observe(ev)
    assert k.stairs["dyn_probe:science.biology.plant_parts"].level == 1
    assert "dyn_probe:science.biology.animal_food_water" not in k.stairs

    # Once plant_parts' skill is mastered with >= 3 right practice answers, N:M transfer probe opens.
    for i in range(6):
        k.observe(
            Event(
                event_id=f"{i + 2:032x}",
                session_id="a" * 32,
                mode="science_plant_parts",
                version=1,
                choices=4,
                seed=i,
                level=0,
                content={},
                mechanic="select_one",
                options=4,
                skills=[SkillUse(skill="science.biology.plant_parts", role="primary")],
                asked="next",
                presented_at=T0 + timedelta(minutes=i + 1),
                answered_at=T0 + timedelta(minutes=i + 1, seconds=2),
                first_answer={"option": "a"},
                first_correct=True,
                tries=1,
                outcome="right",
            )
        )
    c2 = decide(k, Past(started=T0), config, "s:1", T0 + timedelta(minutes=10), policy=policy.POLICY, templates=catalog)
    tr_cand = next(x for x in c2.candidates if x.mode == "plant_parts_transfer")
    assert tr_cand.action is Why.TRANSFER
    assert tr_cand.set_aside is None
    assert band_of_template(catalog["science_plant_parts"]) == 0
    assert explain(c2, {}, config, 0, templates=catalog)

    # Replay reproduces utility@62 decision identically against the DB template catalog.
    logged = policy.Logged(id="d" * 32, session_id="s", seq=0, at=T0, **c.model_dump())
    same, diffs = replay.replay([], [logged], {"s": (T0, config)}, g, templates=catalog)
    assert (same, diffs) == (1, [])


def test_runtime_round_and_verifier_check_for_track_b_and_mep(tmp_path: Path) -> None:
    eng = _engine(tmp_path)
    try:
        syn.seed_synthetic_db(eng, templates=[_plant_tpl(), _pyramid_tpl()], include_overlays=False)

        b_sci = build_template_round(eng, "science_plant_parts", level=0, seed=11)
        assert b_sci.built.options
        api_sci = built_round_to_api(b_sci, tries=2)
        assert api_sci.template_id == "science_plant_parts"
        assert api_sci.tries == 2
        right_opt = next(o.id for o in b_sci.built.options if o.correct)
        assert check_template_response(eng, "science_plant_parts", level=0, seed=11, response={"option_id": right_opt})[
            0
        ].correct

        b_pyr = build_template_round(eng, "number_pyramid", level=0, seed=7)
        assert b_pyr.spec.mechanics.scoring == "verifier_check"
        assert b_pyr.built.options == ()
        blind = blind_built_round(b_pyr.built)
        assert "key" not in blind
        assert "solution" not in json.dumps(blind)

        sol: list[int] = b_pyr.built.key["solution"]
        assert check_template_response(eng, "number_pyramid", level=0, seed=7, response={"values": sol})[0].correct
        wrong = [v + 99 for v in sol]
        assert not check_template_response(eng, "number_pyramid", level=0, seed=7, response={"values": wrong})[
            0
        ].correct
    finally:
        eng.dispose()


def test_reviewkit_and_kitsources_for_db_and_file_templates(tmp_path: Path) -> None:
    assert reviewkit.parse_template_ref("science_plant_parts@2") == ("science_plant_parts", 2)
    assert reviewkit.parse_template_ref("science_plant_parts") == ("science_plant_parts", None)
    for bad in ("", "@1", "x@0", "x@abc"):
        with pytest.raises(ValueError, match="template"):
            reviewkit.parse_template_ref(bad)

    eng = _engine(tmp_path)
    try:
        spec = _plant_tpl()
        syn.seed_synthetic_db(eng, templates=[spec], include_overlays=False)
        folder = reviewkit.make_template(
            spec,
            tmp_path / "kits",
            version=1,
            seeds=2,
            store=voice.Store(tmp_path / "voice"),
            engine=eng,
        )
        doc = json.loads((folder / "kit.json").read_text(encoding="utf-8"))
        assert doc["kit_version"] == reviewkit.KIT_VERSION
        assert doc["kind"]["template_id"] == "science_plant_parts"
        assert doc["kind"]["template_version"] == 1
        assert len(doc["rounds"]) == len(spec.steps) * 2
        for r in doc["rounds"]:
            assert r["url"].startswith("review/round?template=science_plant_parts&version=1&")
            assert "correct" not in json.dumps(r["blind"])
            assert "feedback" not in json.dumps(r["blind"])
            assert r["key"]["scoring"] == "option_match"

        srcs = kitsources.sources_for_template(spec, version=1)
        assert srcs[0]["name"] == "kind-dossier"
        assert "science_plant_parts" in srcs[0]["text"]
    finally:
        eng.dispose()


def test_cli_templates_save_kit_and_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("FLASHTAP_HOME", str(home))
    spec = _plant_tpl()
    spec_file = tmp_path / "plant_parts.json"
    spec_file.write_text(spec.model_dump_json(indent=2), encoding="utf-8")

    # Save draft into throwaway FLASHTAP_HOME via CLI.
    assert (
        cli.main(["templates", "save", "--file", str(spec_file), "--author", "strata-agent", "--seeds", "5", "--json"])
        == 0
    )
    # Bad JSON / invalid spec returns non-zero cleanly.
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{}", encoding="utf-8")
    assert cli.main(["templates", "save", "--file", str(bad_file)]) == 2

    bad_spec = spec.model_copy(
        update={
            "id": "bad_tpl",
            "curriculum": CurriculumSpec(skills=(SkillLink(skill="no.such.skill", role="primary"),)),
        }
    )
    bad_spec_file = tmp_path / "bad_spec.json"
    bad_spec_file.write_text(bad_spec.model_dump_json(), encoding="utf-8")
    assert cli.main(["templates", "save", "--file", str(bad_spec_file), "--seeds", "5"]) == 1

    # Kit from saved DB template ref (<id>@<version>) and from --template-file.
    out_db = tmp_path / "kit_db"
    assert cli.main(["kinds", "kit", "--template", "science_plant_parts@1", "--out", str(out_db), "--seeds", "2"]) == 0
    assert (out_db / "science_plant_parts" / "kit.json").is_file()

    out_file = tmp_path / "kit_file"
    assert cli.main(["kinds", "kit", "--template-file", str(spec_file), "--out", str(out_file), "--seeds", "2"]) == 0
    assert (out_file / "science_plant_parts" / "kit.json").is_file()

    # Mutually exclusive / missing errors.
    assert (
        cli.main(
            [
                "kinds",
                "kit",
                "--template",
                "science_plant_parts@1",
                "--template-file",
                str(spec_file),
                "--out",
                str(out_file),
            ]
        )
        == 2
    )
    assert cli.main(["kinds", "kit", "--template", "missing@1", "--out", str(out_file)]) == 2

    # Sources from --template-file and from DB fallback when `<id>` is not a legacy Mode.
    src_file = tmp_path / "src_file"
    assert cli.main(["kinds", "sources", "--template-file", str(spec_file), "--out", str(src_file)]) == 0
    assert json.loads((src_file / "sources.json").read_text(encoding="utf-8"))[0]["name"] == "kind-dossier"

    src_db = tmp_path / "src_db"
    assert cli.main(["kinds", "sources", "science_plant_parts", "--out", str(src_db)]) == 0
    assert json.loads((src_db / "sources.json").read_text(encoding="utf-8"))[0]["name"] == "kind-dossier"

    assert cli.main(["kinds", "sources", "no_such_kind_or_template", "--out", str(src_db)]) == 2


def test_http_template_versions_round_and_check_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path / "home"))
    app = create_app()
    with TestClient(app) as client:
        # Touch DB via capabilities and seed Track B + MEP maths into the same database.
        assert client.get("/api/v1/templates/capabilities").status_code == 200
        eng = learner_db.open_engine()
        try:
            syn.seed_synthetic_db(eng, templates=[_plant_tpl(), _animal_tpl(), _pyramid_tpl(), _bar_model_tpl()])
        finally:
            eng.dispose()

        ver_resp = client.get("/api/v1/templates/science_plant_parts/versions")
        assert ver_resp.status_code == 200
        versions: list[dict[str, Any]] = ver_resp.json()
        assert len(versions) == 1
        assert versions[0]["version"] == 1
        assert client.get("/api/v1/templates/nope/versions").status_code == 404

        rnd_resp = client.get("/api/v1/templates/number_pyramid/round?level=0&seed=9")
        assert rnd_resp.status_code == 200
        rnd = rnd_resp.json()
        assert rnd["template_id"] == "number_pyramid"
        assert rnd["scoring"] == "verifier_check"
        assert client.get("/api/v1/templates/nope/round").status_code == 404

        built = build_template_round(
            None,
            "number_pyramid",
            level=0,
            seed=9,
            spec_override=_pyramid_tpl(),
        )
        sol = built.built.key["solution"]
        ok_resp = client.post(
            "/api/v1/templates/number_pyramid/check",
            json={"level": 0, "seed": 9, "response": {"values": sol}},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["correct"] is True
        assert (
            client.post("/api/v1/templates/nope/check", json={"level": 0, "seed": 9, "response": {}}).status_code == 404
        )

        # Verify minimal custom template save + publish + session live snapshot.
        custom = RoundTemplate(
            schema_version=1,
            id="science_plant_parts",
            role="practice",
            title="Plant parts v2",
            description="Updated plant parts template.",
            icon=IconRef(picture="seedling", look="early"),
            area="science",
            curriculum=CurriculumSpec(skills=(SkillLink(skill="science.biology.plant_parts", role="primary"),)),
            mechanics=MechanicsSpec(
                stimulus=StimulusSpec(stage="none", prompt_modality="spoken_and_text"),
                interaction="select_one",
                scoring="option_match",
                option_renderer="picture_tile",
            ),
            inputs={"items": InputBinding(source="procedural")},
            generator=GeneratorSpec(
                ref="flashtap.science_classify", version=1, params={}, data=versions[0]["spec"]["generator"]["data"]
            ),
            wording=Wording(),
            steps=(Step(label="pick plant part", scaffolding="supported", params={"include_traps": True}),),
        )
        save_resp = client.post(
            "/api/v1/templates/science_plant_parts/versions",
            json={"spec": custom.model_dump(mode="json"), "author": "strata-agent", "seeds": 5},
        )
        assert save_resp.status_code == 201
        assert save_resp.json()["version"]["version"] == 2
        pub_resp = client.post("/api/v1/templates/science_plant_parts/publish", json={"version": 2, "seeds": 5})
        assert pub_resp.status_code == 200
        fox = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
        sess = client.post("/api/v1/sessions", json={"learner_id": fox}).json()
        assert sess["config"]["live"] == ["science_plant_parts"]

        # Play one DB-only template round end-to-end via sessions.next.
        nxt = client.post(f"/api/v1/sessions/{sess['id']}/next", json={"seq": 0})
        assert nxt.status_code == 200
        body = nxt.json()
        assert body["round"] is None
        assert body["template_round"]["template_id"] == "science_plant_parts"

        # Also exercise CHOICE offers over two DB-only templates in the same pathway band (`band=3`).
        assert (
            client.post("/api/v1/templates/science_animal_needs/publish", json={"version": 1, "seeds": 5}).status_code
            == 200
        )
        from sqlalchemy.orm import Session

        from flashtap.engine import sessions as eng_sessions

        eng = learner_db.open_engine()
        try:
            with Session(eng) as db:
                info = eng_sessions.start(
                    db,
                    fox,
                    Config(choices=4, tries=0, choice_every=1, live=["science_plant_parts", "science_animal_needs"]),
                )
                b2 = eng_sessions.next_decision(
                    db,
                    info.id,
                    0,
                    model.graph_for_skills({"science.biology.plant_parts", "science.biology.animal_food_water"}),
                    {},
                )
                assert b2.action is policy.Action.CHOICE
                assert b2.offers is not None
                assert len(b2.offers) == 2
                assert all(o.template_round is not None for o in b2.offers)
        finally:
            eng.dispose()


def test_runtime_edge_cases_and_reviewkit_word_table(tmp_path: Path) -> None:
    from strata_python.templates import BuiltRound

    from flashtap.templates.runtime import built_round_to_key, resolve_template_spec

    plant = _plant_tpl()
    pyramid = _pyramid_tpl()
    rt_plant = RuntimeTemplate(id=plant.id, version=1, status="live", spec=plant, content_hash="h1", snapshots={})
    rt_pyr = RuntimeTemplate(id=pyramid.id, version=1, status="live", spec=pyramid, content_hash="h2", snapshots={})
    assert rt_plant.description == plant.description
    assert rt_plant.icon_picture == plant.icon.picture
    assert rt_plant.step_label(0) == plant.steps[0].label
    assert rt_plant.step_label(99) == ""
    assert rt_plant.options_for_guess(4, 0) == (plant.steps[0].choices or 4)
    assert rt_pyr.options_for_guess(4, 0) == 0

    eng = _engine(tmp_path)
    try:
        syn.seed_synthetic_db(eng, templates=[plant, pyramid], include_overlays=False)
        with pytest.raises(KeyError, match="Unknown template"):
            resolve_template_spec(None, "matching")
        with pytest.raises(KeyError, match="Unknown template"):
            resolve_template_spec(eng, "no_such_tpl")
        with pytest.raises(KeyError, match="no live version"):
            resolve_template_spec(eng, "science_plant_parts", include_draft=False)
        with pytest.raises(KeyError, match="No version 99"):
            resolve_template_spec(eng, "science_plant_parts", version=99)
        store = TemplateStore(eng, models.TEMPLATES)
        store.set_status("science_plant_parts", "retired", note="done")
        with pytest.raises(KeyError, match="retired"):
            resolve_template_spec(eng, "science_plant_parts", include_draft=False)

        with pytest.raises(ValueError, match="not both"):
            build_template_round(eng, "number_pyramid", level=0, choices=4, seed=1)
        with pytest.raises(ValueError, match="out of range"):
            build_template_round(eng, "number_pyramid", level=99, seed=1)
        # level=None with explicit choices on a template whose step has choices.
        b_ch = build_template_round(eng, "science_plant_parts", choices=3, seed=5)
        assert b_ch.choices == 3

        # Mixer stripping in blind_built_round & built_round_to_api + arrangement_match key.
        from strata_python.templates import BuiltPlace

        b_mix = BuiltRound(
            prompt="Mix",
            say="Mix",
            stimulus={"mixer": {"a": "red", "mixes": {"blue": "purple"}}, "round": {"legacy": True}},
        )
        blind = blind_built_round(b_mix)
        assert "mixes" not in blind["stimulus"]["mixer"]
        assert "round" not in blind["stimulus"]

        b_arr = build_template_round(eng, "number_pyramid", level=0, seed=7)
        arr_spec = b_arr.spec.model_copy(
            update={"mechanics": b_arr.spec.mechanics.model_copy(update={"scoring": "arrangement_match"})}
        )
        arr_built = BuiltRound(
            prompt="Place",
            say="Place",
            places=(BuiltPlace(id="p1", label="one", word="one", takes=("a",), holds=1),),
            stimulus={"mixer": {"a": "red", "mixes": {"x": "y"}}},
        )
        arr_round = type(b_arr)(
            template_id=arr_spec.id,
            template_version=1,
            content_hash="h",
            spec=arr_spec,
            built=arr_built,
            level=0,
            choices=2,
            seed=1,
            snapshots={},
        )
        key_arr = built_round_to_key(arr_round)
        assert key_arr["kind"] == "place"
        assert key_arr["places"][0]["id"] == "p1"
        api_arr = built_round_to_api(arr_round)
        assert "mixes" not in api_arr.stimulus["mixer"]

        # Review-kit + kitsources with word-table input & non-bundle skill & explicit seed list.
        word_spec = plant.model_copy(
            update={
                "id": "word_sci",
                "curriculum": CurriculumSpec(skills=(SkillLink(skill="custom.unbundled.skill", role="primary"),)),
                "inputs": {"items": InputBinding(source="taxonomy:learning/picture-words")},
                "steps": (
                    plant.steps[0].model_copy(
                        update={"aids": plant.steps[0].aids.model_copy(update={"read_aloud": True})}
                    ),
                ),
            }
        )
        folder = reviewkit.make_template(
            word_spec, tmp_path / "wk", seeds=[3], store=voice.Store(tmp_path / "wv"), engine=eng
        )
        doc = json.loads((folder / "kit.json").read_text(encoding="utf-8"))
        assert "words" in doc
        assert doc["kind"]["skills"] == [{"id": "custom.unbundled.skill", "role": "primary"}]
        srcs = kitsources.sources_for_template(word_spec)
        assert any(s["name"] == "word-table" for s in srcs)
    finally:
        eng.dispose()


def test_template_policy_end_when_only_drafts_and_cli_error_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plant = _plant_tpl()
    draft_only = {
        "science_plant_parts": RuntimeTemplate(
            id=plant.id, version=1, status="draft", spec=plant, content_hash="h", snapshots={}
        )
    }
    g = model.graph_for_skills({"science.biology.plant_parts"})
    k = Knowledge(g, step_counts=step_counts_of(list(draft_only.values())))
    c_end = decide(
        k, Past(started=T0), Config(choices=4, tries=0), "s:0", T0, policy=policy.POLICY, templates=draft_only
    )
    assert c_end.action is policy.Action.END

    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path / "home"))
    spec_file = tmp_path / "p.json"
    spec_file.write_text(plant.model_dump_json(), encoding="utf-8")
    assert cli.main(["templates", "save", "--file", str(spec_file), "--seeds", "5"]) == 0
    assert cli.main(["templates", "save", "--file", str(tmp_path / "missing.json")]) == 2
    out = tmp_path / "out"
    assert cli.main(["kinds", "kit", "--template", "science_plant_parts", "--out", str(out), "--seeds", "1"]) == 0
    assert cli.main(["kinds", "kit", "--template", "science_plant_parts@99", "--out", str(out)]) == 2
    assert cli.main(["kinds", "kit", "--template", "bad@0", "--out", str(out)]) == 2
    assert cli.main(["kinds", "kit", "--template-file", str(tmp_path / "missing.json"), "--out", str(out)]) == 2
    assert cli.main(["kinds", "sources", "--template-file", str(tmp_path / "missing.json"), "--out", str(out)]) == 2
    assert cli.main(["kinds", "sources", "--out", str(out)]) == 2
    # Wait for `kinds kit --template` non-existent template version error path.
    assert cli.main(["templates", "save", "--file", str(spec_file), "--note", "v2", "--seeds", "5"]) == 0


def test_coverage_for_legacy_policy_taste_coverage_and_template_policy_branches(tmp_path: Path) -> None:
    from flashtap import mistakes
    from flashtap.engine.template_policy import _offer_for, _probe  # pyright: ignore[reportPrivateUsage]
    from flashtap.learners.evidence import Told
    from flashtap.mechanics import Mode

    def _told(skills: set[str] | frozenset[str]) -> list[Told]:
        return [
            Told(id=f"told-{i}", skill=s, says="can", observer="parent", at=T0 - timedelta(days=1))
            for i, s in enumerate(sorted(skills))
        ]

    # `policy.step_says` unknown mode fallback + `utility@61` cap/break/taste/coverage paths.
    assert policy.step_says("no_such_mode", 0) == ""
    g = model.graph()
    k = model.fold([], g, told=_told(policy.FIRST_WORDS | policy.LETTERS_KNOWN | {"maths.numerals.same"}))
    k.counted = policy.PLACING
    # Mark several kinds seen so coverage/taste lift unseen later-band kinds.
    for m in (Mode.SAME_PICTURE, Mode.SAME_COLOUR, Mode.SAME_SHAPE, Mode.SAME_NUMBER):
        k.stairs[m] = model.Stair(level=1, last=1)
    p61 = policy.kept("utility@61")
    cfg = Config(choices=4, tries=0, max_rounds=10, break_every=3)
    # Cap rounds & break due on utility@61.
    full = Past(started=T0, decisions=[(policy.Action.ROUND, Mode.SAME_PICTURE)] * 10)
    assert decide(k, full, cfg, "cap:0", T0, policy=p61).action is policy.Action.END
    brk = Past(started=T0, decisions=[(policy.Action.ROUND, Mode.SAME_PICTURE)] * 3)
    assert decide(k, brk, cfg, "brk:0", T0, policy=p61).action is policy.Action.BREAK
    # Taste lift & coverage turn on utility@61.
    cfg_open = Config(choices=4, tries=0, max_rounds=50, break_every=0)
    tasted_seen = False
    for i in range(60):
        c = decide(
            k,
            Past(started=T0, decisions=[(policy.Action.ROUND, Mode.SAME_PICTURE)] * 4),
            cfg_open,
            f"t:{i}",
            T0,
            policy=p61,
        )
        if any(x.set_aside is SetAside.STRETCH_OTHER for x in c.candidates):
            tasted_seen = True
            break
    assert tasted_seen
    k_cov = model.fold([], g, told=_told(policy.FIRST_WORDS | policy.LETTERS_KNOWN | {"maths.numerals.same"}))
    k_cov.counted = policy.PLACING
    for m in Mode:
        if m is not Mode.SAME_PICTURE:
            k_cov.stairs[m] = model.Stair(level=0, last=0)
    cov_past = Past(
        started=T0,
        decisions=[
            (policy.Action.ROUND, Mode.SAME_SHAPE if i % 2 == 0 else Mode.SAME_COLOUR)
            for i in range(policy.COVER_EVERY - 1)
        ],
    )
    cov_seen = False
    for i in range(40):
        c_cov = decide(k_cov, cov_past, cfg_open, f"cov:{i}", T0, policy=p61)
        if any(x.set_aside is SetAside.COVERAGE for x in c_cov.candidates):
            cov_seen = True
            break
    assert cov_seen

    # Probe + _offer_for probe-seed search + non-Mode key on template_policy.
    assert _probe(k, "counting", None) == (None, 0.0)
    misses = [
        Event(
            event_id=f"{i + 10:032x}",
            session_id="p" * 32,
            mode="counting",
            version=1,
            choices=4,
            seed=i,
            level=3,
            content={},
            mechanic="select_one",
            options=4,
            skills=[SkillUse(skill="maths.counting.objects", role="primary")],
            asked="n9",
            presented_at=T0 - timedelta(minutes=i + 1),
            answered_at=T0 - timedelta(minutes=i),
            first_answer={"option": "n9"},
            first_correct=False,
            tries=1,
            outcome="wrong",
            traps={mistakes.REVERSAL_6_9: ["n9"]},
        )
        for i in range(4)
    ]
    kp = model.fold(misses, g, told=_told(policy.FIRST_WORDS | {"maths.numerals.same"}))
    kp.stairs["counting"] = model.Stair(level=3, last=3)
    assert _probe(kp, "not_a_mode", 3) == (None, 0.0)
    assert _probe(kp, "counting", 3) == (mistakes.REVERSAL_6_9, 1.0)
    tpls = templates_from_specs(list(_legacy_specs().values()), status="live")
    c_probe = decide(kp, Past(started=T0), cfg_open, "pr:0", T0, policy=policy.POLICY, templates=tpls)
    cand_cnt = next(x for x in c_probe.candidates if x.mode == "counting")
    assert cand_cnt.probe == mistakes.REVERSAL_6_9
    with native_body.use_template_specs(_legacy_specs()):
        offer = _offer_for(cand_cnt, tpls["counting"], cfg_open, 1, 0, cand_cnt.utility, "pr:0", True, None)
    assert offer.mode == "counting"

    # Exercise `template_policy` coverage/taste/choice/rate + `reviewkit.make_template(levels=[0])` + `summary` skill.
    assert policy.step_says("counting", 0, templates=tpls) == tpls["counting"].step_label(0)
    assert tpls["counting"].step_choices(99, 4) == 4
    c_rt = decide(
        k,
        Past(started=T0, decisions=[(policy.Action.ROUND, "same_picture")] * (policy.COVER_EVERY - 1)),
        Config(choices=4, tries=0, max_rounds=50, break_every=0, choice_every=1, rate_every=1),
        "cov:1",
        T0,
        policy=policy.POLICY,
        templates=tpls,
    )
    assert c_rt.action in (policy.Action.ROUND, policy.Action.CHOICE)
    assert c_rt.rate is True
    for i in range(60):
        ct = decide(
            k,
            Past(started=T0, decisions=[(policy.Action.ROUND, "same_picture")] * 4),
            cfg_open,
            f"tp:{i}",
            T0,
            policy=policy.POLICY,
            templates=tpls,
        )
        if any(x.set_aside is SetAside.STRETCH_OTHER for x in ct.candidates):
            break
    # Exercise `reviewkit.make_template` with `levels=[0]` and a pack skill present in `summary.skills`.
    plant = _plant_tpl()
    cnt_spec = plant.model_copy(
        update={
            "id": "cnt_dossier_check",
            "curriculum": CurriculumSpec(skills=(SkillLink(skill="maths.counting.objects", role="primary"),)),
        }
    )
    folder = reviewkit.make_template(cnt_spec, tmp_path / "rk", levels=[0], seeds=1, store=voice.Store(tmp_path / "rv"))
    doc = json.loads((folder / "kit.json").read_text(encoding="utf-8"))
    assert len(doc["rounds"]) == 1
    assert doc["kind"]["skills"][0]["title"]
    assert load_runtime_templates(None) == {}
    matching_spec = _legacy_specs()["matching"]
    b_def = build_template_round(None, "matching", seed=3, spec_override=matching_spec)
    assert b_def.choices >= 2
    b_ch = build_template_round(None, "matching", choices=3, seed=3, spec_override=matching_spec)
    assert b_ch.choices == 3


def test_review_fixes_attempts_snapshots_learned_and_upgrades(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy.orm import Session

    from flashtap.engine import learned as eng_learned
    from flashtap.engine import sessions as eng_sessions
    from flashtap.learners import store as learner_store
    from flashtap.mechanics import Mode
    from flashtap.templates.runtime import resolve_template_spec
    from flashtap.templates.seed import build_verification_context

    # 1. `policy.step_says` resolves dynamic keys, and `seen` keeps DB-only + dynamic candidate keys.
    plant = _plant_tpl()
    dyn = plant.model_copy(
        update={
            "id": "dyn_probe",
            "curriculum": CurriculumSpec(
                skills=(
                    SkillLink(skill="science.biology.plant_parts", role="primary"),
                    SkillLink(skill="science.biology.animal_food_water", role="secondary"),
                ),
                dynamic_skills=True,
            ),
            "scheduling": SchedulingSpec(band_override="L0.1"),
        }
    )
    sound_only = plant.model_copy(
        update={
            "id": "custom_sound",
            "scheduling": SchedulingSpec(band_override="L0.1", requires_audio_clips=True),
        }
    )
    catalog = templates_from_specs(
        [plant.model_copy(update={"scheduling": SchedulingSpec(band_override="L0.1")}), dyn, sound_only],
        status="live",
    )
    assert policy.step_says("dyn_probe:science.biology.plant_parts", 0, templates=catalog) == dyn.steps[0].label
    g = model.graph_for_skills({"science.biology.plant_parts", "science.biology.animal_food_water"})
    k = Knowledge(g, step_counts=step_counts_of(expand_candidates(catalog)))
    seen: dict[str, dict[str, float]] = {}
    cfg = Config(choices=4, tries=0, max_rounds=10, unvoiced=["/k.æ.t@70/"])
    c = decide(k, Past(started=T0), cfg, "s1:0", T0, policy=policy.POLICY, templates=catalog, seen=seen)
    assert "science_plant_parts" in seen
    assert "dyn_probe:science.biology.animal_food_water" in seen
    # Blend-only unvoiced clips do not close non-blend sound kinds.
    by_m = {x.mode: x for x in c.candidates}
    assert by_m["custom_sound"].set_aside is not SetAside.UNVOICED

    # 2. `learned.rows_of` reconstructs utility@62 decisions against DB catalog with DB-only/dynamic keys.
    logged = policy.Logged(id="d" * 32, session_id="s1", seq=0, at=T0, **c.model_dump())
    ev = Event(
        event_id="e" * 32,
        session_id="s1",
        decision_id=logged.id,
        mode=c.mode or "science_plant_parts",
        version=1,
        choices=c.choices or 4,
        seed=c.seed or 0,
        level=c.level,
        content={},
        mechanic="select_one",
        options=4,
        skills=[SkillUse(skill="science.biology.plant_parts", role="primary")],
        asked="next",
        presented_at=T0,
        answered_at=T0 + timedelta(seconds=2),
        first_answer={"option": "a"},
        first_correct=True,
        tries=1,
        outcome="right",
    )
    rows = eng_learned.rows_of([ev], [logged], {"s1": (T0, cfg)}, g, horizon=1, templates=catalog)
    assert len(rows) == 1
    assert rows[0].areas

    # 3. `replay.replay` reports template version drift distinctly for DB-only decisions.
    bumped_catalog = {
        k_id: RuntimeTemplate(
            id=v.id,
            version=v.version + 1,
            status=v.status,
            spec=v.spec,
            content_hash=v.content_hash,
            snapshots=v.snapshots,
        )
        for k_id, v in catalog.items()
    }
    same, diffs = replay.replay([], [logged], {"s1": (T0, cfg)}, g, templates=bumped_catalog)
    assert same == 0
    assert any("version 1, which is not kept" in msg for msg in diffs)

    # 4. `reviewkit.template_dossier` merges generator.params with step.params (preserving explicit top=0).
    merged_spec = plant.model_copy(
        update={
            "generator": plant.generator.model_copy(update={"params": {**plant.generator.params, "top": 2}}),
            "steps": (
                plant.steps[0],
                plant.steps[0].model_copy(update={"params": {**plant.steps[0].params, "top": 0}}),
            ),
        }
    )
    from flashtap import content as ft_content
    from flashtap import rounds as ft_rounds

    dossier = reviewkit.template_dossier(
        merged_spec,
        1,
        ft_content.summarise(ft_content.load(), {m.value: ids for m, ids in ft_rounds.MODE_SKILLS.items()}),
    )
    assert dossier["levels"][0]["top"] == 2
    assert dossier["levels"][1]["top"] == 0

    # 5. Native `counting` template honors manual choices request (capped by step 0's `top=5`).
    native_cnt = _legacy_specs()[Mode.COUNTING.value]
    b_cnt = build_template_round(None, "counting", choices=6, seed=3, spec_override=native_cnt)
    assert b_cnt.choices == 6
    assert len(b_cnt.built.options) == 5

    # 6. DB-authority in resolve_template_spec, pinned snapshot loading, empty live snapshot, tries clamping,
    #    dynamic target_skill promotion, and DB-only attempt recording (option_match + verifier_check).
    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path / "home"))
    app = create_app()
    with TestClient(app) as client:
        assert client.get("/api/v1/templates/capabilities").status_code == 200
        eng = learner_db.open_engine()
        try:
            syn.seed_synthetic_db(eng, templates=[_plant_tpl(), _pyramid_tpl()], include_overlays=False)
            with pytest.raises(KeyError, match="Unknown template"):
                resolve_template_spec(eng, "matching")

            # Empty DB live snapshot stays [] instead of falling back to legacy kindstatus.
            fox = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
            sess_empty = client.post("/api/v1/sessions", json={"learner_id": fox}).json()
            assert sess_empty["config"]["live"] == []

            # Pinned snapshot context loads snapshot A even after snapshot B is saved as latest.
            store = TemplateStore(eng, models.TEMPLATES)
            base_ctx = build_verification_context()
            snap_a = store.save_snapshot(
                "etch_manifest",
                "hash-a",
                {"count": 1},
                {"alpha": {"look": "early", "regions": ["r1"]}},
            )
            store.save_snapshot(
                "etch_manifest",
                "hash-b",
                {"count": 1},
                {"beta": {"look": "early", "regions": ["r2"]}},
            )
            pinned_ctx = build_verification_context(eng, snapshot_hashes={"etch_manifest": snap_a.version_hash})
            assert pinned_ctx.snapshots["etch_manifest"] == "hash-a"
            assert "alpha" in pinned_ctx.etch_assets
            assert "beta" not in pinned_ctx.etch_assets
            assert base_ctx.snapshots["etch_manifest"] != "hash-a"

            # Save & publish dynamic template + number_pyramid, verify target_skill promotion and tries clamping.
            store.save_version(dyn, author="strata-agent", note="dyn")
            store.publish("dyn_probe", 1, note="live")
            store.publish("science_plant_parts", 1, note="live")
            store.publish("number_pyramid", 1, note="live")

            with Session(eng) as db:
                _, tr_dyn = eng_sessions._build_for(  # pyright: ignore[reportPrivateUsage]
                    db,
                    "dyn_probe:science.biology.animal_food_water",
                    2,
                    1,
                    1,
                    None,
                    0,
                    Config(choices=4, tries=3, live=["dyn_probe"]),
                    template_id="dyn_probe",
                    target_skill="science.biology.animal_food_water",
                )
                assert tr_dyn is not None
                assert tr_dyn.skills[0].skill == "science.biology.animal_food_water"
                assert tr_dyn.skills[0].role.value == "primary"
                assert tr_dyn.tries == max(1, min(3, max(1, len(tr_dyn.options) - 1)))

                # Attempt recording for option_match DB-only template round linked to a session decision.
                s_info = eng_sessions.start(db, fox, Config(choices=4, tries=2, live=["science_plant_parts"]))
                nxt = eng_sessions.next_decision(db, s_info.id, 0, g, {})
                assert nxt.template_round is not None
                tr = nxt.template_round
                right_opt = next(o.id for o in tr.options if o.correct)
                ack = learner_store.record(
                    db,
                    learner_store.AttemptIn(
                        event_id="1" * 32,
                        learner_id=fox,
                        session_id=s_info.id,
                        mode=tr.template_id,
                        version=tr.template_version,
                        choices=tr.choices,
                        seed=tr.seed,
                        level=tr.level,
                        snapshots=tr.snapshots,
                        asked="next",
                        presented_at=T0,
                        answered_at=T0 + timedelta(seconds=2),
                        first_answer=learner_store.FirstAnswer(option=right_opt),
                        tries=1,
                        outcome="right",
                        decision_id=nxt.id,
                    ),
                    at=T0 + timedelta(seconds=3),
                )
                assert ack.first_correct is True
                assert ack.duplicate is False
                # Duplicate retry returns duplicate=True.
                ack_dup = learner_store.record(
                    db,
                    learner_store.AttemptIn(
                        event_id="1" * 32,
                        learner_id=fox,
                        session_id=s_info.id,
                        mode=tr.template_id,
                        version=tr.template_version,
                        choices=tr.choices,
                        seed=tr.seed,
                        level=tr.level,
                        snapshots=tr.snapshots,
                        asked="next",
                        presented_at=T0,
                        answered_at=T0 + timedelta(seconds=2),
                        first_answer=learner_store.FirstAnswer(option=right_opt),
                        tries=1,
                        outcome="right",
                        decision_id=nxt.id,
                    ),
                    at=T0 + timedelta(seconds=3),
                )
                assert ack_dup.duplicate is True

                # Attempt recording for verifier_check (`number_pyramid`) via `first_answer.response`.
                b_pyr = build_template_round(eng, "number_pyramid", level=0, seed=7)
                sol: list[int] = b_pyr.built.key["solution"]
                ack_pyr = learner_store.record(
                    db,
                    learner_store.AttemptIn(
                        event_id="2" * 32,
                        learner_id=fox,
                        session_id=s_info.id,
                        mode="number_pyramid",
                        version=1,
                        choices=b_pyr.choices,
                        seed=7,
                        level=0,
                        asked="number_pyramid",
                        presented_at=T0 + timedelta(seconds=5),
                        answered_at=T0 + timedelta(seconds=9),
                        first_answer=learner_store.FirstAnswer(response={"values": sol}),
                        tries=1,
                        outcome="right",
                    ),
                    at=T0 + timedelta(seconds=10),
                )
                assert ack_pyr.first_correct is True

            store.save_version(native_cnt, author="human", note="v1")
            store.publish("counting", 1, note="live")
            cnt_row = store.get_template("counting")
            assert cnt_row is not None
            assert cnt_row.live_version == 1
        finally:
            eng.dispose()


def test_template_status_route_and_typed_display_payloads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from flashtap.mechanics import (
        GroupsDisplay,
        Mode,
        PictureRowDisplay,
        RowsDisplay,
        SentenceDisplay,
        TakeAwayDisplay,
    )
    from flashtap.rounds import generate

    display_specs = {
        Mode.MORE_FEWER.value: syn.synthetic_mode_template(
            Mode.MORE_FEWER, "flashtap.calculation", params={"variant": "more_fewer"}
        ),
        Mode.FAIR_SHARE.value: syn.synthetic_mode_template(
            Mode.FAIR_SHARE, "flashtap.fair_share", params={"kind": "fair_share"}
        ),
        Mode.TAKE_AWAY.value: syn.synthetic_mode_template(
            Mode.TAKE_AWAY, "flashtap.calculation", params={"variant": "take_away"}
        ),
        Mode.MORE_OR_SAME.value: syn.synthetic_mode_template(
            Mode.MORE_OR_SAME, "flashtap.calculation", params={"variant": "more_or_same"}
        ),
        Mode.LEFT_RIGHT.value: syn.synthetic_mode_template(
            Mode.LEFT_RIGHT, "flashtap.row_position", params={"kind": "left_right"}
        ),
        Mode.COUNT_GROUPS.value: syn.synthetic_mode_template(
            Mode.COUNT_GROUPS, "flashtap.counting_sequence", params={"variant": "count_groups"}
        ),
        Mode.MISSING_WORD.value: syn.synthetic_mode_template(
            Mode.MISSING_WORD, "flashtap.phonics_words", params={"variant": "missing_word"}
        ),
    }
    with native_body.use_template_specs(display_specs):
        mf = generate(Mode.MORE_FEWER, choices=3, seed=7)
        for o in mf.options:
            assert o.group is not None
            sep = "\u2003\u2003" if o.group.spread else " "
            assert sep.join(o.group.items) == o.picture
        fs = generate(Mode.FAIR_SHARE, choices=3, seed=7)
        for o in fs.options:
            if o.id == "none":
                assert o.plates is None
            else:
                assert o.plates is not None
                assert " | ".join(" ".join(p) for p in o.plates) == o.picture
        assert any(o.plates is not None for o in fs.options)
        ta = generate(Mode.TAKE_AWAY, choices=3, seed=7, level=0)
        assert isinstance(ta.display, TakeAwayDisplay)
        assert " ".join(("\u274c" if it.gone else "") + it.picture for it in ta.display.items) == ta.show
        ms = generate(Mode.MORE_OR_SAME, choices=3, seed=7)
        assert isinstance(ms.display, RowsDisplay)
        assert "\u2003\u2003\u2003".join(" ".join(r) for r in ms.display.rows) == ms.show
        lr = generate(Mode.LEFT_RIGHT, choices=3, seed=7)
        assert isinstance(lr.display, PictureRowDisplay)
        assert "  ".join(lr.display.items) == lr.show
        cg = generate(Mode.COUNT_GROUPS, choices=4, seed=7)
        assert isinstance(cg.display, GroupsDisplay)
        assert " | ".join(" ".join(g) for g in cg.display.groups) == cg.show
        mw = generate(Mode.MISSING_WORD, choices=4, seed=7)
        assert isinstance(mw.display, SentenceDisplay)
        assert mw.display.text == mw.show

    # POST /api/v1/templates/{id}/status toggles live -> draft -> retired and returns 404 for unknown IDs.
    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path / "home"))
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/templates/capabilities").status_code == 200
        eng = learner_db.open_engine()
        try:
            syn.seed_synthetic_db(eng, templates=[_pyramid_tpl(), _bar_model_tpl()], include_overlays=False)
        finally:
            eng.dispose()
        pub = client.post("/api/v1/templates/number_pyramid/publish", json={"version": 1, "note": "live"})
        assert pub.status_code == 200
        assert pub.json()["template"]["status"] == "live"

        # Last-live protection refuses drafting or retiring the only live template.
        assert (
            client.post("/api/v1/templates/number_pyramid/status", json={"status": "draft", "note": "no"}).status_code
            == 400
        )
        assert (
            client.post("/api/v1/templates/number_pyramid/status", json={"status": "retired", "note": "no"}).status_code
            == 400
        )

        # Publish a second template so number_pyramid can move to draft and retired.
        assert client.post("/api/v1/templates/bar_model_missing/publish", json={"version": 1}).status_code == 200

        draft = client.post("/api/v1/templates/number_pyramid/status", json={"status": "draft", "note": "paused"})
        assert draft.status_code == 200
        assert draft.json()["status"] == "draft"
        assert draft.json()["note"] == "paused"

        retired = client.post("/api/v1/templates/number_pyramid/status", json={"status": "retired", "note": "done"})
        assert retired.status_code == 200
        assert retired.json()["status"] == "retired"

        missing = client.post("/api/v1/templates/no_such_tpl/status", json={"status": "draft"})
        assert missing.status_code == 404

        # Atomic paired sync (`sync_legacy=True`) updates both round_templates and kindstatus, and rolls back on error.
        from sqlalchemy.orm import Session

        from flashtap import kindstatus
        from flashtap.learners import models as learner_models
        from flashtap.templates import api as tpl_api

        store = TemplateStore(eng := learner_db.open_engine(), learner_models.TEMPLATES)
        try:
            cnt_spec = _legacy_specs()[Mode.COUNTING.value]
            store.save_version(cnt_spec, author="human", note="v1")
            with Session(eng) as s:
                kindstatus.set_status(s, [Mode.COUNTING], "draft", "init")
            pub_sync = client.post(
                "/api/v1/templates/counting/publish",
                json={"version": 1, "note": "live both", "sync_legacy": True},
            )
            assert pub_sync.status_code == 200
            with Session(eng) as s:
                cnt_row = next(x for x in kindstatus.statuses(s) if x.mode == Mode.COUNTING)
                assert cnt_row.status == "live"
                assert cnt_row.note == "live both"

            draft_sync = client.post(
                "/api/v1/templates/counting/status",
                json={"status": "draft", "note": "draft both", "sync_legacy": True},
            )
            assert draft_sync.status_code == 200
            with Session(eng) as s:
                cnt_row = next(x for x in kindstatus.statuses(s) if x.mode == Mode.COUNTING)
                assert cnt_row.status == "draft"
                assert cnt_row.note == "draft both"

            # Simulate unexpected failure inside kindstatus.set_status -> template row is restored.
            def _boom(*_args: object, **_kwargs: object) -> int:
                raise RuntimeError("legacy boom")

            monkeypatch.setattr(kindstatus, "set_status", _boom)
            with Session(eng) as s, pytest.raises(RuntimeError, match="legacy boom"):
                tpl_api.publish_version(
                    eng,
                    "counting",
                    tpl_api.PublishIn(version=1, note="bad", sync_legacy=True),
                    db=s,
                )
            restored = store.get_template("counting")
            assert restored is not None
            assert restored.status == "draft"
            assert restored.note == "draft both"

            # Intervening withdrawal during verify_version: rollback reads `prior` after verification and preserves draft.
            store.publish("counting", 1, note="live before verify")
            orig_verify = tpl_api.verify_version

            def _verify_with_withdrawal(*args: Any, **kwargs: Any) -> Any:
                out = orig_verify(*args, **kwargs)
                store.set_status("counting", "draft", note="withdrawn during verify")
                return out

            monkeypatch.setattr(tpl_api, "verify_version", _verify_with_withdrawal)
            with Session(eng) as s, pytest.raises(RuntimeError, match="legacy boom"):
                tpl_api.publish_version(
                    eng,
                    "counting",
                    tpl_api.PublishIn(version=1, note="bad2", sync_legacy=True),
                    db=s,
                )
            after_race = store.get_template("counting")
            assert after_race is not None
            assert after_race.status == "draft"
            assert after_race.note == "withdrawn during verify"

            # Intervening change after store.publish: conditional rollback preserves the newer status.
            monkeypatch.setattr(tpl_api, "verify_version", orig_verify)

            def _withdraw_then_boom(*_args: object, **_kwargs: object) -> int:
                store.set_status("counting", "draft", note="withdrawn before rollback")
                raise RuntimeError("legacy boom 2")

            monkeypatch.setattr(kindstatus, "set_status", _withdraw_then_boom)
            with Session(eng) as s, pytest.raises(RuntimeError, match="legacy boom 2"):
                tpl_api.publish_version(
                    eng,
                    "counting",
                    tpl_api.PublishIn(version=1, note="bad3", sync_legacy=True),
                    db=s,
                )
            after_post_race = store.get_template("counting")
            assert after_post_race is not None
            assert after_post_race.status == "draft"
            assert after_post_race.note == "withdrawn before rollback"
        finally:
            eng.dispose()


def test_template_policy_unvoiced_freed_and_probe() -> None:
    from datetime import timedelta

    from flashtap import mistakes
    from flashtap.engine.model import Knowledge, graph
    from flashtap.engine.policy import Action, Config, Past, SetAside, decide
    from flashtap.learners.evidence import Event, SkillUse
    from flashtap.mechanics import Mode
    from flashtap.templates import native_body
    from flashtap.templates.runtime import templates_from_specs

    g = graph()
    specs = syn.synthetic_templates_for_modes([Mode.COUNTING, Mode.SOUNDS])
    specs["sounds"] = specs["sounds"].model_copy(
        update={
            "scheduling": specs["sounds"].scheduling.model_copy(
                update={"band_override": "L0.1", "requires_audio_clips": True}
            )
        }
    )
    catalog = templates_from_specs(list(specs.values()), status="live")
    # 1. `requires_audio_clips` template set aside as UNVOICED when `config.unvoiced` is non-empty.
    k = Knowledge(g)
    cfg = Config(choices=4, tries=0, unvoiced=["/s/"])
    c_uv = decide(k, Past(started=T0), cfg, "s:0", T0, templates=catalog)
    sounds_cand = next(x for x in c_uv.candidates if x.mode == "sounds")
    assert sounds_cand.set_aside is SetAside.UNVOICED

    # 2. All candidates hit frustration (`misses >= HARD_MISSES`) so `freed_list` frees them.
    miss_past = Past(
        started=T0,
        decisions=[*([(Action.ROUND, "counting")] * 4), (Action.BREAK, None)],
        answers=[("counting", False)] * 4,
    )
    c_freed = decide(k, miss_past, Config(choices=4, tries=0), "s:1", T0, templates=catalog)
    assert c_freed.action.value == "round"

    # 3. Suspected misconception probe on `counting` picks a seeded trap round via `_offer`.
    k_probe = Knowledge(g)
    k_probe.observe(
        Event(
            event_id="a" * 32,
            session_id="s1",
            mode="counting",
            version=1,
            choices=4,
            seed=1,
            level=2,
            mechanic="select_one",
            options=4,
            skills=[SkillUse(skill="maths.counting.objects", role="primary")],
            asked="next",
            presented_at=T0,
            answered_at=T0 + timedelta(seconds=2),
            first_answer={"option": "n9"},
            first_correct=False,
            tries=2,
            outcome="right",
            distractor="reversal",
            traps={mistakes.REVERSAL_6_9: ["n9"]},
        )
    )
    with native_body.use_template_specs(specs):
        c_pr = decide(
            k_probe,
            Past(started=T0),
            Config(choices=4, tries=0),
            "s:2",
            T0,
            templates={"counting": catalog["counting"]},
        )
    assert c_pr.mode == "counting"

    # 4. `band_of_template` (with and without `band_override`) and non-`Mode` custom template ID in `decide`.
    from flashtap.engine import template_policy

    counting_rt = catalog["counting"]
    assert isinstance(template_policy.band_of_template(counting_rt), int)
    no_override_spec = specs["counting"].model_copy(
        update={
            "id": "custom_synth",
            "scheduling": specs["counting"].scheduling.model_copy(update={"band_override": None}),
        }
    )
    custom_catalog = templates_from_specs([no_override_spec], status="live")
    assert isinstance(template_policy.band_of_template(custom_catalog["custom_synth"]), int)
    c_custom = decide(k, Past(started=T0), Config(choices=4, tries=0), "s:3", T0, templates=custom_catalog)
    assert c_custom.mode == "custom_synth"


def test_store_record_template_attempts_and_error_paths(tmp_path: Path) -> None:
    from datetime import UTC, datetime, timedelta

    from sqlalchemy.orm import Session

    from flashtap.learners import store as lstore
    from flashtap.learners.models import Decision, Sitting
    from flashtap.mechanics import Mode

    t0 = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
    eng = _engine(tmp_path)
    try:
        opt_tpl = _plant_tpl()
        ver_tpl = _pyramid_tpl()
        arr_tpl = syn.synthetic_mode_template(
            Mode.GIVE,
            "flashtap.arrangement_maths",
            params={"variant": "give", "choices": 3},
        ).model_copy(update={"id": "give_tpl"})
        cmp_tpl = syn.synthetic_template(
            "compare_tpl",
            "flashtap.chart_build",
            params={"kind": "compare"},
            mechanic="select_one",
            scoring="verifier_check",
            steps=(Step(label="compare", scaffolding="supported", choices=None),),
            skills=(SkillLink(skill="maths.number.cardinality.count_objects", role="primary"),),
        )
        syn.seed_synthetic_db(eng, templates=[opt_tpl, ver_tpl, arr_tpl, cmp_tpl], include_overlays=False)

        with Session(eng) as s:
            fox = lstore.add_learner(s, "Fox", at=t0).id

            def _attempt(
                mode: str, *, event_id: str, first: dict[str, Any], tries: int = 1, outcome: str = "right", **kw: Any
            ) -> lstore.AttemptIn:
                return lstore.AttemptIn(
                    event_id=event_id,
                    learner_id=fox,
                    session_id=kw.pop("session_id", "5" * 32),
                    mode=mode,
                    version=1,
                    choices=kw.pop("choices", 3),
                    seed=kw.pop("seed", 7),
                    level=kw.pop("level", 0),
                    asked="next",
                    presented_at=t0,
                    answered_at=kw.pop("answered_at", t0 + timedelta(seconds=2)),
                    first_answer=lstore.FirstAnswer.model_validate(first),
                    tries=tries,
                    outcome=outcome,
                    **kw,
                )

            # Unknown template -> ValueError
            with pytest.raises(ValueError, match="Unknown template"):
                lstore.record(s, _attempt("no_such_tpl", event_id="1" * 32, first={"option": "x"}))

            # Option match template: right, wrong option, bad option, bad tries, bad timestamps
            b_opt = build_template_round(eng, "science_plant_parts", level=0, seed=7)
            right_id = next(o.id for o in b_opt.built.options if o.correct)
            wrong_id = next(o.id for o in b_opt.built.options if not o.correct)
            with pytest.raises(ValueError, match="not one of this round"):
                lstore.record(
                    s,
                    _attempt("science_plant_parts", event_id="2" * 32, first={"option": "nope"}, choices=b_opt.choices),
                )
            with pytest.raises(ValueError, match="one try"):
                lstore.record(
                    s,
                    _attempt(
                        "science_plant_parts",
                        event_id="3" * 32,
                        first={"option": right_id},
                        tries=2,
                        choices=b_opt.choices,
                    ),
                )
            with pytest.raises(ValueError, match="more than one try"):
                lstore.record(
                    s,
                    _attempt(
                        "science_plant_parts",
                        event_id="4" * 32,
                        first={"option": wrong_id},
                        tries=1,
                        outcome="right",
                        choices=b_opt.choices,
                    ),
                )
            with pytest.raises(ValueError, match="before presented_at"):
                lstore.record(
                    s,
                    _attempt(
                        "science_plant_parts",
                        event_id="5" * 32,
                        first={"option": right_id},
                        answered_at=t0 - timedelta(seconds=1),
                        choices=b_opt.choices,
                    ),
                )
            ack = lstore.record(
                s, _attempt("science_plant_parts", event_id="6" * 32, first={"option": right_id}, choices=b_opt.choices)
            )
            assert ack.first_correct is True

            # Arrangement match template: missing placement vs valid placement
            b_arr = build_template_round(eng, "give_tpl", level=0, seed=7)
            with pytest.raises(ValueError, match="placement"):
                lstore.record(s, _attempt("give_tpl", event_id="7" * 32, first={"option": "x"}, choices=b_arr.choices))
            plc = b_arr.built.places[0]
            ack_arr = lstore.record(
                s,
                _attempt(
                    "give_tpl",
                    event_id="8" * 32,
                    first={"placement": dict.fromkeys(plc.takes[: plc.holds], plc.id)},
                    choices=b_arr.choices,
                ),
            )
            assert ack_arr.first_correct is True

            # Verifier check template: requires first_answer.response
            b_ver = build_template_round(eng, "number_pyramid", level=0, seed=7)
            with pytest.raises(ValueError, match=r"first_answer\.response"):
                lstore.record(
                    s, _attempt("number_pyramid", event_id="9" * 32, first={"option": "x"}, choices=b_ver.choices)
                )
            ack_ver = lstore.record(
                s,
                _attempt(
                    "number_pyramid",
                    event_id="a" * 32,
                    first={"response": {"values": b_ver.built.key["solution"]}},
                    choices=b_ver.choices,
                ),
            )
            assert ack_ver.first_correct is True

            # Tiles picked on the choice board are taken as they are, though the round is verifier-checked.
            b_cmp = build_template_round(eng, "compare_tpl", level=0, seed=7)
            ack_cmp = lstore.record(
                s,
                _attempt(
                    "compare_tpl",
                    event_id="f" * 32,
                    first={"option": b_cmp.built.answer},
                    choices=b_cmp.choices,
                ),
            )
            assert ack_cmp.first_correct is True

            # Decision linking: missing, unpicked choice, wrong round, valid, duplicate decision
            s.add(Sitting(id="6" * 32, learner_id=fox, started_at=t0, last_at=t0))
            s.flush()
            s.add(
                Decision(
                    id="d" * 32,
                    learner_id=fox,
                    session_id="6" * 32,
                    seq=0,
                    at=t0,
                    policy="utility@62",
                    action="choice",
                    mode=None,
                    version=None,
                    choices=None,
                    seed=None,
                    content=None,
                    skill=None,
                    rationale=[],
                    probability=1.0,
                    candidates=[],
                )
            )
            s.commit()
            with pytest.raises(ValueError, match="No decision"):
                lstore.record(
                    s,
                    _attempt(
                        "science_plant_parts",
                        event_id="b" * 32,
                        first={"option": right_id},
                        choices=b_opt.choices,
                        decision_id="f" * 32,
                    ),
                )
            with pytest.raises(ValueError, match="nobody has picked"):
                lstore.record(
                    s,
                    _attempt(
                        "science_plant_parts",
                        event_id="c" * 32,
                        first={"option": right_id},
                        choices=b_opt.choices,
                        session_id="6" * 32,
                        decision_id="d" * 32,
                    ),
                )
            dec = s.get(Decision, "d" * 32)
            assert dec is not None
            dec.action = "round"
            dec.mode = "science_plant_parts"
            dec.version = 1
            dec.choices = b_opt.choices
            dec.seed = 999
            dec.level = 0
            dec.snapshots = dict(b_opt.snapshots)
            s.commit()
            with pytest.raises(ValueError, match="different round"):
                lstore.record(
                    s,
                    _attempt(
                        "science_plant_parts",
                        event_id="e" * 32,
                        first={"option": right_id},
                        choices=b_opt.choices,
                        session_id="6" * 32,
                        decision_id="d" * 32,
                    ),
                )
            dec.seed = 7
            s.commit()
            s.add(Sitting(id="7" * 32, learner_id=fox, started_at=t0, last_at=t0))
            s.commit()
            lstore.record(
                s,
                lstore.AttemptIn(
                    event_id="10" * 16,
                    learner_id=fox,
                    session_id="6" * 32,
                    mode="science_plant_parts",
                    version=1,
                    choices=b_opt.choices,
                    seed=7,
                    level=0,
                    asked="next",
                    presented_at=t0,
                    answered_at=t0 + timedelta(seconds=2),
                    first_answer=lstore.FirstAnswer(option=right_id),
                    tries=1,
                    outcome="right",
                    decision_id="d" * 32,
                ),
            )
            with pytest.raises(lstore.Conflict, match="already answered"):
                lstore.record(
                    s,
                    lstore.AttemptIn(
                        event_id="11" * 16,
                        learner_id=fox,
                        session_id="6" * 32,
                        mode="science_plant_parts",
                        version=1,
                        choices=b_opt.choices,
                        seed=7,
                        level=0,
                        asked="next",
                        presented_at=t0,
                        answered_at=t0 + timedelta(seconds=2),
                        first_answer=lstore.FirstAnswer(option=right_id),
                        tries=1,
                        outcome="right",
                        decision_id="d" * 32,
                    ),
                )
    finally:
        eng.dispose()


def test_the_clocks_quarters_wait_until_the_hours_are_steady_at_their_top_step() -> None:
    """utility@65: the quarters opened while half past was still missed, since the hours' first steps alone could rate
    their skill known."""
    from flashtap.learners.evidence import Told

    specs = [
        spec.model_copy(update={"id": name})
        for name, spec in (
            ("clock_hours", _legacy_specs()["counting"]),
            ("clock_quarters", _legacy_specs()["counting"]),
        )
    ]
    tpls = templates_from_specs(specs, status="live")
    cfg = Config(choices=4, tries=0, max_rounds=50, break_every=0)
    g = model.graph()
    told = [
        Told(id=f"{i:032x}", skill=s, says="can", observer="parent", at=T0 - timedelta(days=1))
        for i, s in enumerate(sorted(policy.FIRST_WORDS | {"maths.numerals.same"}))
    ]

    def aside(k: model.Knowledge, version: int = 65, templates: Any = tpls) -> SetAside | None:
        p = policy.Policy(version=version)
        c = decide(k, Past(started=T0), cfg, "h:0", T0, policy=p, templates=templates)
        return next(x for x in c.candidates if x.mode == "clock_quarters").set_aside

    k = model.fold([], g, told=told)
    assert aside(k) is SetAside.NOT_YET
    assert aside(k, version=64) is not SetAside.NOT_YET  # as it was when those decisions were made
    assert aside(k, templates={"clock_quarters": tpls["clock_quarters"]}) is not SetAside.NOT_YET  # nothing to wait for
    top = 3
    stair = k.stairs["clock_hours"] = model.Stair(level=top, last=top)
    stair.climb(top, True, top + 1)
    assert aside(k) is SetAside.NOT_YET  # once right there is not steady
    stair.climb(top, True, top + 1)
    assert aside(k) is not SetAside.NOT_YET
    stair.climb(top, False, top + 1)
    assert stair.level == top - 1
    assert aside(k) is not SetAside.NOT_YET  # steady once is enough: a later miss does not shut what has opened

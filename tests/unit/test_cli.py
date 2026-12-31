import importlib
import json
from pathlib import Path

import pytest
from strata_python.db.web import database
from strata_python.testing import assert_openapi_current

from flashtap import cli
from flashtap.server.app import create_app

ROOT = Path(__file__).resolve().parents[2]


def test_doctor_success_and_missing_module(capsys, monkeypatch):
    assert cli.main(["doctor"]) == 0
    assert "fastapi" in capsys.readouterr().out

    real_import = importlib.import_module

    def fake_import(name, *a):
        if name == "uvicorn":
            raise ImportError("no uvicorn")
        return real_import(name, *a)

    monkeypatch.setattr(importlib, "import_module", fake_import)
    assert cli.main(["doctor"]) == 1


def test_round_prints_the_same_round_for_a_seed(capsys):
    assert cli.main(["round", "--mode", "matching", "--seed", "7"]) == 0
    first = capsys.readouterr().out
    assert "(matching v4, select_one, seed 7)" in first
    assert "(same_category)" in first
    assert first.count("\n  * ") == 1
    assert cli.main(["round", "--mode", "matching", "--seed", "7"]) == 0
    assert capsys.readouterr().out == first


def test_round_prints_what_is_said_and_where_pieces_go(capsys):
    assert cli.main(["round", "--mode", "listen", "--seed", "2"]) == 0
    assert "  said: " in capsys.readouterr().out
    assert cli.main(["round", "--mode", "give", "--seed", "2", "--version", "1"]) == 0
    out = capsys.readouterr().out
    assert "  pieces: " in out
    assert "noto:basket: " in out  # the basket is a picture name now (the catalogue)
    assert " of " in out
    assert cli.main(["round", "--mode", "order", "--seed", "2"]) == 0
    assert "first: " in capsys.readouterr().out


def test_round_json_follows_the_settings(capsys):
    assert cli.main(["set", "mode", "counting"]) == 0
    assert cli.main(["set", "choices", "5"]) == 0
    capsys.readouterr()
    assert cli.main(["round", "--json", "--seed", "3"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["mode"] == "counting"
    assert len(r["options"]) == 5


def test_serve_starts_the_server_on_the_default_port(monkeypatch):
    from flashtap.server import app as server_app

    called = []
    monkeypatch.setattr(server_app, "main", lambda argv: called.append(argv))
    assert cli.main(["serve"]) == 0
    assert called == [["--host", "127.0.0.1", "--port", "8361"]]


def test_content_check_passes_on_the_shipped_packs(capsys):
    assert cli.main(["content", "check"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("ok: 17 packs, ")
    assert "122 objectives from the bundle" in out


def test_content_check_reports_an_unreadable_bundle(tmp_path, capsys, monkeypatch):
    bad = tmp_path / "bundle.json"
    bad.write_text("not json")
    real = cli.bundle.load.__wrapped__
    monkeypatch.setattr(cli.bundle, "load", lambda: real(bad))
    assert cli.main(["content", "check"]) == 1
    assert "error: not a curriculum bundle" in capsys.readouterr().err


def test_content_check_names_each_problem(tmp_path, capsys):
    (tmp_path / "bad.toml").write_text(
        'pack = "bad"\nversion = 1\ntitle = "Bad"\nstatus = "draft"\n'
        '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "x.nowhere"\n',
        encoding="utf-8",
    )
    assert cli.main(["content", "check", "--packs", str(tmp_path)]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "x.a: strand 'x.nowhere' does not exist",
        "1 problem(s) in 1 pack(s)",
    ]


def test_content_list_prints_skills_by_strand(capsys):
    assert cli.main(["content", "list"]) == 0
    out = capsys.readouterr().out
    assert "Mathematics / Counting objects\n" in out
    assert (
        "  maths.counting.objects  Count a set of things  (EYFS, played in counting, played in rekenrek, played in ten_frame, played in which_group)\n"
        in out
    )
    assert (
        "  maths.counting.one_to_one  Touch or tag each thing once  (Early level, played in give, played in half_of, played in number_card,"
        " played in quarter_of)\n" in out
    )
    assert (
        "  maths.numerals.quantity  Match a numeral to a quantity  (EYFS, KS1, played in frame_for_number,"
        " played in frames_and_numbers, played in match_number)\n" in out
    )
    assert (
        "  maths.verbal_count.decades  Count across a decade  (EYFS, KS1, played in count_on, played in next_number)\n"
        in out
    )


def test_content_list_json_is_the_api_shape(capsys):
    assert cli.main(["content", "list", "--json"]) == 0
    s = json.loads(capsys.readouterr().out)
    assert set(s) == {"packs", "skills", "objectives", "phonics"}
    assert len(s["objectives"]) == 122


def test_learners_list_and_rebuild(capsys, tmp_path):
    from fastapi.testclient import TestClient

    from flashtap.server.app import create_app

    assert cli.main(["learners", "list"]) == 0
    assert "no learners yet" in capsys.readouterr().out
    app = create_app()
    c = TestClient(app)
    fox = c.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    assert cli.main(["learners", "list"]) == 0
    assert f"{fox}  Fox  0 round(s), last played never" in capsys.readouterr().out

    export = c.get(f"/api/learners/{fox}/export").json()
    saved = tmp_path / "fox.json"
    saved.write_text(json.dumps(export), encoding="utf-8")
    assert cli.main(["learners", "rebuild", str(saved)]) == 0
    assert "ok: 0 event(s) rebuild the" in capsys.readouterr().out
    assert cli.main(["learners", "rebuild", str(saved), "--current-packs"]) == 0
    capsys.readouterr()

    export["skills"][0]["state"] = "retained"
    saved.write_text(json.dumps(export), encoding="utf-8")
    assert cli.main(["learners", "rebuild", str(saved)]) == 1
    out = capsys.readouterr().out
    assert "state was 'retained', rebuilt 'unobserved'" in out
    assert "1 difference(s) rebuilding 0 event(s)" in out
    database(app).close()


def test_engine_simulate_prints_the_scores_and_exits_1_when_the_rule_wins(capsys):
    from flashtap.engine import simulate

    r = simulate.report(8, 2, 3)
    assert cli.main(["engine", "simulate", "--learners", "8", "--sessions", "2", "--seed", "3"]) == (
        0 if r.beats_rule else 1
    )
    assert capsys.readouterr().out.splitlines() == list(simulate.describe(r))
    cli.main(["engine", "simulate", "--learners", "8", "--sessions", "2", "--seed", "3", "--json"])
    assert simulate.SimReport.model_validate_json(capsys.readouterr().out) == r


def test_engine_compare_prints_a_table_or_json(capsys):
    from flashtap.engine import compare

    args = ["engine", "compare", "--learners", "2", "--sessions", "1", "--picker", "uniform", "--setting", "bores"]
    assert cli.main(args) == 0
    r = compare.compare("uniform", "bores", 2, 1, 1)
    assert capsys.readouterr().out.splitlines() == compare.table([r])
    cli.main([*args, "--json"])
    assert [compare.Result.model_validate(x) for x in json.loads(capsys.readouterr().out)] == [r]


@pytest.mark.parametrize("option", ["--learners", "--sessions", "--seeds"])
def test_engine_compare_refuses_a_count_below_1(option, capsys):
    with pytest.raises(SystemExit):
        cli.main(["engine", "compare", option, "0"])
    assert "must be at least 1" in capsys.readouterr().err


def test_rebuild_remakes_the_engine_decisions_in_an_export(capsys, tmp_path):
    from fastapi.testclient import TestClient

    from flashtap.server.app import create_app
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    app = create_app()
    specs = syn.synthetic_legacy_mode_templates()
    syn.seed_synthetic_db(
        database(app).engine(), templates=list(specs.values()), live_ids=list(specs), include_overlays=False
    )
    c = TestClient(app)
    with (
        native_body.use_template_specs(specs),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        fox = c.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
        sid = c.post("/api/v1/sessions", json={"learner_id": fox}).json()["id"]
        for seq in range(3):
            c.post(f"/api/v1/sessions/{sid}/next", json={"seq": seq})
        export = c.get(f"/api/learners/{fox}/export").json()
        saved = tmp_path / "fox.json"
        saved.write_text(json.dumps(export), encoding="utf-8")
        assert cli.main(["learners", "rebuild", str(saved)]) == 0
        assert "ok: 3 engine decision(s) remade exactly" in capsys.readouterr().out
        export["decisions"][1]["seed"] = 1
        saved.write_text(json.dumps(export), encoding="utf-8")
        assert cli.main(["learners", "rebuild", str(saved)]) == 1
        out = capsys.readouterr().out
        assert f"decision 1 of session {sid}: seed was 1, remade" in out
        assert "1 difference(s) rebuilding 0 event(s) and 3 decision(s)" in out
    database(app).close()


def test_openapi_writes_the_schema_and_the_committed_file_is_current(capsys, tmp_path):
    # web/openapi.json is what the web app's types are generated from (web CI checks that step with --check), so a
    # change to a response model that is not written back fails here, naming the command that fixes it.
    assert_openapi_current(create_app, ROOT / "web" / "openapi.json")
    out = tmp_path / "openapi.json"
    assert cli.main(["openapi", "-o", str(out)]) == 0
    schema = json.loads(out.read_text(encoding="utf-8"))
    assert schema["paths"]["/api/round"]["get"]["responses"]["200"]
    # A round always carries every field, so the generated type has no optional ones to check for.
    assert "options" in schema["components"]["schemas"]["Round"]["required"]
    # The kind of round is a setting with fixed values, so the schema (and the web type) names them.
    assert "mixed" in schema["components"]["schemas"]["FlashtapSettings"]["properties"]["mode"]["enum"]
    assert cli.main(["openapi", "-o", str(out), "--check"]) == 0


def test_voice_lines_status_and_a_build_with_no_service(capsys, monkeypatch, voice_lines):
    """The recorded voice from the CLI with nothing made yet. With no strata-models to reach, `build` names each line
    it could not make and fails; tests/integration runs it against the service's stand-in."""
    from strata_python.testing import sine_wav

    from flashtap import voice

    voice.Store(voice.home()).put("/ʃ/", sine_wav(0.5, rate=24000), source="recorded", voice="recording")
    assert cli.main(["voice", "lines"]) == 0
    out = capsys.readouterr().out
    assert "recorded   /ʃ/" in out
    assert "missing    Find the sound" in out
    assert cli.main(["voice", "lines", "--missing"]) == 0
    assert "/ʃ/" not in capsys.readouterr().out
    assert cli.main(["voice", "status"]) == 0
    out = capsys.readouterr().out
    assert "sounds:    1 of 45 have a clip" in out
    assert "/m/" in out.split("not made yet")[1]
    assert "/ʃ/" not in out.split("not made yet")[1].split("\n")[0]
    assert "recorded on the Sounds screen: /ʃ/" in out
    assert "voices: recording" in out

    monkeypatch.setenv("STRATA_MODELS_URL", "http://127.0.0.1:9")  # the discard port: nothing answers
    assert cli.main(["voice", "build", "--only", "sentences", "--limit", "1"]) == 1
    out = capsys.readouterr().out
    first = next(x for x in voice.lines() if voice.phoneme_of(x) is None)  # `--only sentences` skips blends and sounds
    assert out.startswith(f"FAILED {first}: ")  # the first line sorted, whichever kinds and stories exist
    assert "strata-models is not reachable" in out
    assert cli.main(["voice", "build", "--only", "sounds", "--limit", "1"]) == 1  # /s/: made too, so it fails here
    assert "made 0, kept 0, failed 1" in capsys.readouterr().out


def test_talk_write_list_and_strike(capsys, monkeypatch):
    """The talk from the CLI: with no strata-models to reach, `write` names each moment it could not write and fails;
    `list` shows the fixed and written lines, `strike` takes one out for good. tests/unit/test_jobs.py writes through
    the service's stand-in."""
    from flashtap import talk, voice

    store = talk.Store(voice.home())
    store.edit(lambda b: b.lines.update({"right": [talk.Written(text="Lovely, {name}!", made="2026-11-27")]}))
    assert cli.main(["talk", "list", "right", "retry"]) == 0
    out = capsys.readouterr().out
    assert "right  (fixed: Yes!)\n  Lovely, {name}!" in out
    assert "retry  (fixed: Try again.)" in out
    assert "intro.counting" not in out
    assert cli.main(["talk", "strike", "Lovely, {name}!"]) == 0
    assert "struck from 1 moments" in capsys.readouterr().out
    assert cli.main(["talk", "strike", "Not one."]) == 0
    assert "not a written line" in capsys.readouterr().out
    assert store.read().lines["right"] == []

    monkeypatch.setenv("STRATA_MODELS_URL", "http://127.0.0.1:9")  # the discard port: nothing answers
    assert cli.main(["talk", "write", "right"]) == 1
    assert "FAILED right:" in capsys.readouterr().out


def test_kinds_commands_list_draft_publish_and_refuse(capsys, monkeypatch, tmp_path):
    monkeypatch.setenv("FLASHTAP_HOME", str(tmp_path))
    assert cli.main(["kinds", "status", "--only", "live"]) == 0
    assert "live, 0 draft" in capsys.readouterr().out  # nothing decided: every kind is live
    assert cli.main(["kinds", "draft", "counting", "--note", "check it"]) == 0
    capsys.readouterr()
    assert cli.main(["kinds", "status", "--only", "draft"]) == 0
    out = capsys.readouterr().out
    assert "counting" in out
    assert "1 draft" in out
    assert cli.main(["kinds", "publish", "counting"]) == 0
    capsys.readouterr()
    assert cli.main(["kinds", "status", "--only", "draft"]) == 0
    assert "0 draft" in capsys.readouterr().out
    assert cli.main(["kinds", "draft", "not_a_kind"]) == 2  # a typo is a message, not a traceback
    assert "not_a_kind" in capsys.readouterr().err
    assert cli.main(["kinds", "seed", "--min-right", "5"]) == 1  # nothing has been answered: nothing would be live
    assert "nothing live" in capsys.readouterr().err


def test_kinds_kit_refuses_mixed_and_a_seeds_count_outside_one_to_eight(tmp_path, capsys) -> None:
    assert cli.main(["kinds", "kit", "mixed", "--out", str(tmp_path)]) == 2
    assert "mixed" in capsys.readouterr().err
    for n in ("0", "-1", "9"):
        with pytest.raises(SystemExit):
            cli.main(["kinds", "kit", "counting", "--out", str(tmp_path), "--seeds", n])


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.mechanics import Mode
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [Mode.MATCHING, Mode.LISTEN, Mode.GIVE, Mode.ORDER, Mode.COUNTING, Mode.SOUNDS]
        )
    ):
        yield


def test_kinds_template_and_words_sentences_and_talk_paths(tmp_path: Path, capsys, monkeypatch) -> None:
    from flashtap import sentences, talk
    from flashtap.learners import db as learner_db
    from tests import _synthetic as syn

    specs = syn.synthetic_legacy_mode_templates()
    eng = learner_db.open_engine()
    syn.seed_synthetic_db(eng, templates=[specs["counting"]], live_ids=["counting"], include_overlays=False)
    eng.dispose()

    assert cli.main(["kinds", "kit", "--template", "bad@0", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "kit", "--template", "missing_tpl", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "kit", "--template", "counting", "--out", str(tmp_path), "--seeds", "1"]) == 0
    assert cli.main(["kinds", "kit", "--template", "counting@9", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "sources", "missing_tpl", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "sources", "counting", "--out", str(tmp_path)]) == 0
    assert cli.main(["kinds", "kit", "not_a_kind", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "draft", "not_a_kind"]) == 2

    def fake_write(table, todo, others, per_word=1, kinds=None, say=None):
        from types import SimpleNamespace

        del others, per_word, kinds, say
        return table, SimpleNamespace(added={}, refused=["bad line"], failed={})

    monkeypatch.setattr(sentences, "write", fake_write)
    assert cli.main(["words", "sentences", "cat"]) == 0
    assert "nothing added" in capsys.readouterr().out

    def fake_talk(store_obj, keys, say=None):
        from types import SimpleNamespace

        del store_obj, keys, say
        return SimpleNamespace(added={}, full=[], refused={"right": ["bad"]}, failed={})

    monkeypatch.setattr(talk, "write", fake_talk)
    assert cli.main(["talk", "write"]) == 0
    assert "refused  right: bad" in capsys.readouterr().out

    # `templates save`: invalid JSON types, missing id, verification fail (plain + --json), valid --json.
    not_obj = tmp_path / "list.json"
    not_obj.write_text("[]", encoding="utf-8")
    assert cli.main(["templates", "save", "--file", str(not_obj)]) == 2
    no_id = tmp_path / "noid.json"
    no_id.write_text("{}", encoding="utf-8")
    assert cli.main(["templates", "save", "--file", str(no_id)]) == 2
    bad_tpl = specs["counting"].model_dump(mode="json")
    bad_tpl["generator"]["ref"] = "flashtap.no_such_gen"
    bad_tpl_path = tmp_path / "bad_tpl.json"
    bad_tpl_path.write_text(json.dumps(bad_tpl), encoding="utf-8")
    assert cli.main(["templates", "save", "--file", str(bad_tpl_path)]) in (1, 2)
    assert cli.main(["templates", "save", "--file", str(bad_tpl_path), "--json"]) in (1, 2)
    good_tpl_path = tmp_path / "good_tpl.json"
    good_tpl_path.write_text(json.dumps(specs["counting"].model_dump(mode="json")), encoding="utf-8")
    assert cli.main(["templates", "save", "--file", str(good_tpl_path), "--json"]) == 0
    capsys.readouterr()

    # `kinds kit --template-file` with bad JSON.
    assert cli.main(["kinds", "kit", "--template-file", str(no_id), "--out", str(tmp_path)]) == 2

    # `kinds kit --template` & `--template-file` + `kinds sources` error and DB paths.
    from flashtap import reviewkit
    from flashtap.learners import db as learner_db
    from tests import _synthetic as syn

    assert cli.main(["kinds", "kit", "--template", "bad@ver", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "kit", "--template", "no_such_tpl", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "kit", "--template", "counting@99", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "kit", "--template", "counting", "--out", str(tmp_path)]) == 0
    assert cli.main(["kinds", "sources", "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "sources", "--template-file", str(no_id), "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "sources", "--template-file", str(good_tpl_path), "--out", str(tmp_path)]) == 0
    assert cli.main(["kinds", "sources", "no_such_tpl", "--out", str(tmp_path)]) == 2
    custom_spec = specs["counting"].model_copy(update={"id": "custom_synth_tpl"})
    eng = learner_db.open_engine()
    try:
        syn.seed_synthetic_db(eng, templates=[custom_spec], live_ids=["custom_synth_tpl"])
    finally:
        eng.dispose()
    assert cli.main(["kinds", "sources", "custom_synth_tpl", "--out", str(tmp_path)]) == 0

    orig_make_template = reviewkit.make_template
    monkeypatch.setattr(reviewkit, "make_template", lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("kit boom")))
    assert cli.main(["kinds", "kit", "--template-file", str(good_tpl_path), "--out", str(tmp_path)]) == 2
    assert cli.main(["kinds", "kit", "--template", "counting", "--out", str(tmp_path)]) == 2
    monkeypatch.setattr(reviewkit, "make_template", orig_make_template)

    # `stories describe` on missing story.
    assert cli.main(["stories", "describe", "missing-story"]) == 1

    # `content check --bundle` with drifted bundle returns 1.
    from flashtap.content import bundle as content_bundle

    drifted_data = json.loads(content_bundle.BUNDLE.read_text(encoding="utf-8"))
    drifted_data["meta"]["implementation"] = "flashtap"
    for sk in drifted_data["skills"]:
        sk.pop("aliases", None)
    drifted_path = tmp_path / "drifted.json"
    drifted_path.write_text(json.dumps(drifted_data), encoding="utf-8")
    monkeypatch.setattr(
        content_bundle, "load", lambda path=drifted_path: content_bundle.parse(path.read_text(encoding="utf-8"))
    )
    assert cli.main(["content", "check"]) == 1

    # `voice status` reports blends line when blend lines are present.
    from flashtap import voice

    vp = voice.home() / voice.LINES_FILE
    vp.parent.mkdir(parents=True, exist_ok=True)
    vp.write_text(
        voice.Swept(key=voice.fingerprint(), lines=["Hello.", "/k.æ.t@70/", "/s/"]).model_dump_json(), encoding="utf-8"
    )
    voice.kept.cache_clear()
    try:
        assert cli.main(["voice", "status"]) == 0
        assert "blends:" in capsys.readouterr().out
    finally:
        voice.kept.cache_clear()


def test_cli_error_exits_and_templates_import_json(tmp_path: Path, capsys, monkeypatch) -> None:
    from flashtap import kindstatus, stories, templates
    from flashtap.templates import api as templates_api

    with pytest.raises(SystemExit, match="not both"):
        cli.main(["stories", "choose", "s1", "1", "--clear"])
    with pytest.raises(SystemExit, match="give a candidate or --clear"):
        cli.main(["stories", "choose", "s1"])

    monkeypatch.setattr(stories, "export_stories", lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("no story")))
    with pytest.raises(SystemExit, match="no story"):
        cli.main(["stories", "export", "--out", str(tmp_path / "out.toml")])

    monkeypatch.setattr(kindstatus, "set_status", lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("bad status")))
    assert cli.main(["kinds", "draft", "counting"]) == 1
    monkeypatch.setattr(kindstatus, "seed", lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("bad seed")))
    assert cli.main(["kinds", "seed"]) == 1

    from tests import _synthetic as syn

    good_spec = syn.synthetic_legacy_mode_templates()["counting"].model_dump(mode="json")
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(good_spec), encoding="utf-8")
    monkeypatch.setattr(
        templates_api, "save_version", lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("bad version"))
    )
    assert cli.main(["templates", "save", "--file", str(spec_path)]) == 2

    bundle_path = tmp_path / "bundle.json"
    bundle_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(
        templates,
        "import_release_bundle",
        lambda *_a, **_kw: {
            "templates": 1,
            "published": 0,
            "staged": 0,
            "skipped": 0,
            "snapshots": 0,
            "failed": ["counting"],
            "overlays": 1,
            "overlays_published": 0,
            "overlays_staged": 0,
            "overlays_skipped": 0,
            "overlays_failed": ["story-1"],
        },
    )
    assert cli.main(["templates", "import", str(bundle_path), "--skip-voice-check", "--json"]) == 1
    assert '"overlays_failed"' in capsys.readouterr().out
    assert cli.main(["templates", "import", str(bundle_path), "--skip-voice-check"]) == 1
    out = capsys.readouterr().out
    assert "failed publish verification: counting" in out
    assert "failed overlays: story-1" in out

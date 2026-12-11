"""The CLI end-to-end: in this process and as a real `python -m flashtap` process."""

import json


def test_entry_point_runs_as_a_module(cli_subprocess):
    r = cli_subprocess("round", "--mode", "colours", "--seed", "42", "--json")
    assert json.loads(r.stdout)["prompt"].startswith("Which one is ")
    assert "flashtap" in cli_subprocess("doctor").stdout


def test_a_setting_changed_from_the_cli_reaches_the_api(cli, client):
    cli("set", "mode", "letters")
    assert client.get("/api/round").json()["mode"] == "letters"
    assert cli("set", "mode", "default").stdout.startswith(
        "mode = mixed  (one of: matching, "
    )  # `set` lists the choices
    assert cli("set", "choices", "20", check=False).code != 0


def test_content_check_as_a_process_reads_the_packaged_packs(cli_subprocess, tmp_path):
    assert cli_subprocess("content", "check").stdout.startswith("ok: 14 packs")
    (tmp_path / "cycle.toml").write_text(
        'pack = "cycle"\nversion = 1\ntitle = "Cycle"\nstatus = "draft"\n'
        '[[sources]]\nid = "s.x"\ntitle = "S"\nurl = "https://example.com"\n'
        '[[domains]]\nid = "d"\ntitle = "D"\n[[strands]]\nid = "d.s"\ndomain = "d"\ntitle = "S"\n'
        '[[skills]]\nid = "d.a"\ntitle = "A"\nstrand = "d.s"\n'
        'edges = [{ relation = "prerequisite_strong", from = "d.b", confidence = "low", source = "s.x" }]\n'
        '[[skills]]\nid = "d.b"\ntitle = "B"\nstrand = "d.s"\n'
        'edges = [{ relation = "prerequisite_strong", from = "d.a", confidence = "low", source = "s.x" }]\n',
        encoding="utf-8",
    )
    r = cli_subprocess("content", "check", "--packs", str(tmp_path), check=False)
    assert r.code == 1
    assert "prerequisite_strong cycle: d.a -> d.b -> d.a" in r.stdout


def test_voice_build_makes_clips_through_strata_models_and_the_app_serves_them(
    cli, client, fake_models, tmp_path, voice_lines
):
    """`flashtap voice build` against the strata-models stand-in over real HTTP: each job writes a real WAV where the
        service would, the store keeps it, and the API serves it. Every sound, a consonant too, goes as `sound`
    (strata-models #112 says a consonant pure)."""
    from strata_python.testing import sine_wav

    def speak(params: dict[str, object]) -> dict[str, object]:
        path = tmp_path / f"tts-{len(fake_models.jobs)}.wav"
        path.write_bytes(sine_wav(0.4, rate=24000))
        return {"path": str(path), "voice": params["voice"], "duration_s": 0.4}

    fake_models.results["speak"] = speak
    fake_models.models["speak"] = "kokoro-v1"
    r = cli("voice", "build", "--only", "sounds", "--limit", "33")  # /s/ ... /eɪ/, /iː/, /aɪ/: consonants and vowels
    asked = [j["params"] for j in fake_models.jobs]
    assert len(asked) == 33
    assert all(p.get("sound") == str(p["text"])[1:-1] for p in asked)
    assert {p["voice"] for p in asked} == {"bf_emma"}
    assert {p["text"] for p in asked} >= {"/æ/", "/ɪ/", "/eɪ/", "/s/", "/ʃ/"}
    assert f"made {len(asked)}, kept 0, failed 0" in r.stdout

    voice = client.get("/api/v1/voice").json()
    a = next(s for s in voice["sounds"] if s["line"] == "/æ/")
    assert a["source"] == "generated"
    assert client.get("/" + a["clip"]).content == sine_wav(0.4, rate=24000)
    assert "sentences: 0 of" in cli("voice", "status").stdout
    assert cli("voice", "build", "--only", "sounds", "--limit", "33").stdout.startswith("made 0, kept")  # nothing again
    # the speak role's model changes on the service: every made clip is made again, read from its registry
    fake_models.models["speak"] = "kokoro-v2"
    assert f"made {len(asked)}, kept 0," in cli("voice", "build", "--only", "sounds", "--limit", "33").stdout
    assert cli("voice", "lines", "--missing").stdout.count("missing") > 1000


def test_voice_build_says_which_lines_failed(cli, fake_models, voice_lines):
    fake_models.fail("CUDA out of memory", role="speak")
    r = cli("voice", "build", "--only", "sentences", "--limit", "2", check=False)
    # the first job fails; the next "succeeds" with the stand-in's default answer, a WAV path that is not there
    assert r.code == 1
    assert "FAILED 0: CUDA out of memory" in r.stdout
    assert "No such file" in r.stdout
    assert "made 0, kept 0, failed 2" in r.stdout


def test_a_player_activity_file_imported_as_a_process_reaches_the_api(cli_subprocess, client, tmp_path):
    """`flashtap player import` as a real process: the player's answer is judged and shows in the learner's export
    beside its move, and the same file again changes nothing."""
    fox = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    r = client.get("/api/round", params={"mode": "counting", "seed": 5, "choices": 4}).json()
    at = "2026-11-30T09:00:00Z"
    attempt = {
        "event_id": "a" * 32,
        "learner_id": fox,
        "session_id": "5" * 32,
        "mode": r["mode"],
        "version": r["version"],
        "choices": r["choices"],
        "seed": r["seed"],
        "content": r["content"],
        "asked": "player",
        "presented_at": at,
        "answered_at": "2026-11-30T09:00:04Z",
        "first_answer": {"option": r["answer"]},
        "tries": 1,
        "outcome": "right",
        "player_correct": True,
    }
    move = {
        "event_id": "b" * 32,
        "learner_id": fox,
        "session_id": "5" * 32,
        "journey_id": "c" * 32,
        "kind": "step_up",
        "mode": "counting",
        "step_from": 0,
        "step_to": 1,
        "attempt_id": "a" * 32,
        "rule": {"up_after": 1},
        "at": "2026-11-30T09:00:05Z",
    }
    file = tmp_path / "activity.json"
    file.write_text(json.dumps({"attempts": [attempt], "events": [move]}), encoding="utf-8")
    assert (
        cli_subprocess("player", "import", str(file)).stdout == "1 answer(s) and 1 move(s) logged, 0 already logged\n"
    )
    again = json.loads(cli_subprocess("player", "import", str(file), "--json").stdout)
    assert (again["attempts"], again["events"], again["duplicates"]) == (0, 0, 2)
    export = client.get(f"/api/learners/{fox}/export").json()
    assert [(e["event_id"], e["asked"], e["first_correct"]) for e in export["events"]] == [("a" * 32, "player", True)]
    assert [(p["kind"], p["attempt_id"]) for p in export["path"]] == [("step_up", "a" * 32)]


def test_a_journey_made_as_a_process_plays_back_into_the_log(cli_subprocess, client, tmp_path):
    """`flashtap player journey` as a real process makes a learner's journey (exit 1: no clips are voiced here); its
    first round, answered with the key the journey carries, comes back through `player import` judged right."""
    fox = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    file = tmp_path / "journey.json"
    done = cli_subprocess("player", "journey", fox, "--out", str(file), "--per-step", "2", check=False)
    assert done.code == 1
    assert "missing clip (none): " in done.stdout
    j = json.loads(file.read_text(encoding="utf-8"))
    first = j["topics"][0]
    r = next(s for s in first["steps"] if s["level"] == first["start"])["rounds"][0]
    attempt = {
        "event_id": "d" * 32,
        "learner_id": fox,
        "session_id": "6" * 32,
        "mode": r["mode"],
        "version": r["version"],
        "choices": r["choices"],
        "seed": r["seed"],
        "level": r["level"],
        "content": r["content"],
        "asked": "player",
        "presented_at": "2026-11-30T09:00:00Z",
        "answered_at": "2026-11-30T09:00:04Z",
        "first_answer": {"option": r["answer"]},
        "tries": 1,
        "outcome": "right",
        "player_correct": True,
    }
    activity = tmp_path / "activity.json"
    activity.write_text(json.dumps({"attempts": [attempt]}), encoding="utf-8")
    assert cli_subprocess("player", "import", str(activity)).code == 0
    export = client.get(f"/api/learners/{fox}/export").json()
    assert [(e["mode"], e["level"], e["first_correct"]) for e in export["events"]] == [(r["mode"], r["level"], True)]


def test_stories_written_through_strata_models_are_kept_and_listed_as_a_process(
    cli, cli_subprocess, fake_models, tmp_path
):
    """`flashtap stories write` calls the three story roles, keeps the candidates in the database, and another process reads them back."""
    from pathlib import Path

    fixture = json.loads(
        (Path(__file__).resolve().parents[1] / "fixtures" / "stories.json").read_text(encoding="utf-8")
    )
    for role, key in (("write-story", "story"), ("judge-story", "judge")):
        fake_models.results[role] = {"text": json.dumps(fixture[key]), "json": fixture[key], "model": "fake"}
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps(fixture["spec"]), encoding="utf-8")
    assert "1 candidate(s)" in cli("stories", "write", str(spec), "--id", "hen-seed", "--n", "0").stdout
    assert "hen-seed  draft" in cli_subprocess("stories", "list").stdout

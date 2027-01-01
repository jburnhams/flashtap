"""The CLI end-to-end: in this process and as a real `python -m flashtap` process."""

import json

import pytest

from flashtap.learners import db as learner_db


@pytest.fixture(autouse=True)
def _seed_templates():
    from tests import _synthetic as syn

    engine = learner_db.open_engine()
    specs = syn.synthetic_legacy_mode_templates()
    syn.seed_synthetic_db(engine, templates=list(specs.values()), live_ids=list(specs))
    engine.dispose()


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
    assert cli_subprocess("content", "check").stdout.startswith("ok: 17 packs")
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
    from flashtap import voice

    fake_models.fail("CUDA out of memory", role="speak")
    r = cli("voice", "build", "--only", "sentences", "--limit", "2", check=False)
    # the first job fails; the next "succeeds" with the stand-in's default answer, a WAV path that is not there
    assert r.code == 1
    first = next(
        x for x in voice.lines() if voice.phoneme_of(x) is None
    )  # the first sentence sorted (`--only sentences` skips blends and sounds); which it is changes as stories are added
    assert f"FAILED {first}: CUDA out of memory" in r.stdout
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


def test_stories_are_written_listed_and_chosen_through_the_cli(cli, fake_models, tmp_path):
    """`flashtap stories` against the strata-models stand-in over real HTTP and the real database: write keeps every
    candidate, list and show read them back, choose and clear move the pick, a writer that fails says so."""
    spec = {
        "id": "red-hen",
        "title": "The Red Hen",
        "level": {"id": "start", "name": "listening only, short sentences"},
        "language": "en-GB",
        "key_facts": [{"id": "k1", "text": "The hen has a seed.", "must_say": ["seed"]}],
    }
    draft = {
        "title": "The Red Hen",
        "paragraphs": ["The hen had a seed. She put it in a pot."],
        "questions": [
            {
                "id": "q1",
                "kind": "detail",
                "skill": "detail",
                "prompt": "What did the hen have?",
                "choices": ["a seed", "a bag"],
                "key": "a seed",
                "evidence": [],
            }
        ],
    }
    reading = {
        "answers": [{"id": "q1", "choice": "a seed", "needs_inference": False}],
        "scores": {"vocabulary": 5, "brief_fidelity": 5, "narrative": 4, "distractors": 4},
        "key_facts": [{"id": "k1", "stated": True}],
        "reading_level": {"fits": True},
    }
    fake_models.results["write-story"] = {"text": "", "json": draft}
    fake_models.results["judge-story"] = {"text": "", "json": reading}
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    assert "<- best" in cli("stories", "write", "red-hen", str(path), "--band", "first-words", "-n", "1").stdout
    assert "red-hen" in cli("stories", "list", "--band", "first-words").stdout
    assert cli("stories", "show", "red-hen").stdout.count("draft") == 1  # every candidate is listed with its source
    first = cli("stories", "show", "red-hen").stdout.split()[0].removeprefix("#")
    assert cli("stories", "choose", "red-hen", first).stdout.startswith("chose candidate")
    assert "cleared" in cli("stories", "choose", "red-hen", "--clear").stdout
    assert cli("stories", "choose", "red-hen", check=False).code != 0
    fake_models.results["describe-story"] = {
        "text": "",
        "json": {"entities": [], "events": [], "facts": [], "quantities": [], "relations": [], "seeds": []},
    }
    assert "structure" in cli("stories", "describe", "red-hen").stdout  # a reading of the candidate in use, kept
    assert cli("stories", "describe", "nobody", check=False).code == 1
    fake_models.fail("no GPU", role="write-story")
    other = tmp_path / "other.json"
    other.write_text(json.dumps({**spec, "id": "blue-hen"}), encoding="utf-8")
    failed = cli("stories", "write", "blue-hen", str(other), check=False)
    assert failed.code == 1
    assert "no draft" in failed.stdout


def test_a_structure_reading_is_made_and_read_back_over_http(cli, client, fake_models, tmp_path):
    """The structure routes over the real database: a story the CLI wrote is read by the stand-in's `describe-story`,
    the reading is kept with its candidate, and GET returns the same one; a candidate that is not there is a 404."""
    spec = {
        "id": "red-hen",
        "title": "The Red Hen",
        "level": {"id": "start", "name": "listening only"},
        "language": "en-GB",
    }
    draft = {"title": "The Red Hen", "paragraphs": ["The hen had a seed."], "questions": []}
    fake_models.results["write-story"] = {"text": "", "json": draft}
    fake_models.results["judge-story"] = {"text": "", "json": {"answers": [], "scores": {}, "key_facts": []}}
    path = tmp_path / "spec.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    cli("stories", "write", "red-hen", str(path), "-n", "0")
    empty = {"entities": [], "events": [], "facts": [], "quantities": [], "relations": [], "seeds": []}
    fake_models.results["describe-story"] = {"text": "", "json": empty}
    made = client.post("/api/v1/stories/red-hen/structure")
    assert made.status_code == 200
    got = client.get("/api/v1/stories/red-hen/structure").json()
    assert got == made.json()
    assert got["role"] == "describe-story/story-structure-v2"
    assert client.post("/api/v1/stories/red-hen/structure", params={"candidate": 9999}).status_code == 404


def test_a_research_pack_is_imported_once_and_read_back_through_the_cli(cli, tmp_path):
    """`flashtap stories import` on the real database: a pack becomes one code-scored attempt that list and show read
    back, and a second import says so and adds nothing."""
    pack = {
        "id": "red-hen-pack",
        "title": "The Red Hen",
        "level": {"id": "reception", "name": "listening only"},
        "key_facts": [{"id": "k1", "text": "The hen has a seed.", "must_say": ["seed"]}],
        "sentences": [{"id": "s1", "paragraph": 1, "text": "The hen had a seed."}],
        "questions": [
            {
                "id": "q1",
                "kind": "detail",
                "skill": "detail",
                "prompt": "What did the hen have?",
                "choices": [{"id": "c1", "text": "a seed"}, {"id": "c2", "text": "a bag"}],
                "key": ["c1"],
                "evidence": ["s1"],
            }
        ],
    }
    path = tmp_path / "hen.json"
    path.write_text(json.dumps(pack), encoding="utf-8")
    assert "kept as attempt" in cli("stories", "import", str(path)).stdout
    assert "red-hen-pack" in cli("stories", "list").stdout
    assert cli("stories", "show", "red-hen-pack").stdout.count("manual") == 1
    assert "already has attempts" in cli("stories", "import", str(path)).stdout
    assert cli("stories", "show", "red-hen-pack").stdout.count("manual") == 1


def test_rounds_are_made_ahead_as_a_process(cli_subprocess, client, monkeypatch):
    """`flashtap rounds make` as a real process makes a new learner's set, and `rounds made` lists what is left."""
    client.post("/api/learners", json={"nickname": "Fox"})
    monkeypatch.setenv("FLASHTAP_MADE_FLOOR", "4")
    made = cli_subprocess("rounds", "make", "--learner", "Fox", check=False)
    assert made.code == 0, made.out
    assert "Fox: good, " in made.out
    shown = cli_subprocess("rounds", "made")
    assert shown.code == 0, shown.out
    assert "Fox: made " in shown.out


def test_a_new_learners_first_set_is_queued_and_the_rebuild_runs_as_a_process(cli_subprocess, client, monkeypatch):
    """Adding a learner over HTTP queues their first set, which the worker's handler makes; `flashtap rounds rebuild`
    as a real process then checks it, takes a kind out of it, and refuses a withdraw that names nothing."""
    from flashtap import jobs
    from flashtap.server.app import job_queue

    monkeypatch.setenv("FLASHTAP_MADE_FLOOR", "4")
    fox = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    q = job_queue(client.app)
    # Only this kind is run: the other jobs a server start queues (the voice build, the sync) are not this test's,
    # and run in the test's own process they took its worker down on Windows.
    only = {jobs.ROUNDS_MAKE: jobs.HANDLERS[jobs.ROUNDS_MAKE]}
    first = None
    while first is None and (step := q.step(only)) is not None:
        job = q.get(step.id)
        if job is not None and job.kind == jobs.ROUNDS_MAKE and job.options.get("learners") == [fox]:
            first = job
    assert first is not None
    assert (first.state, first.result["size"], first.result["failed"]) == ("done", "quick", [])
    assert first.result["made"] >= 4
    same = cli_subprocess("rounds", "rebuild", "quick", "--learner", "Fox", check=False)
    assert same.code == 0, same.out
    assert "Fox: good, 0 made, " in same.out
    left = cli_subprocess("rounds", "made").out
    assert "Fox: made " in left
    refused = cli_subprocess("rounds", "rebuild", "withdraw", check=False)
    assert refused.code == 1
    assert "Name the templates to withdraw." in refused.stderr
    gone = cli_subprocess("rounds", "rebuild", "withdraw", "--template", "no_such_kind", check=False)
    assert gone.code == 0, gone.out
    assert "Fox: good, 0 withdrawn" in gone.out

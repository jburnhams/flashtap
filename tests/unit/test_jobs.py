"""Background work (flashtap.jobs) on a real SQLite queue, with strata-models' speak call answered by the plugin's
`fake_models` stand-in (the true external edge): a build makes what is missing, keeps what is there, runs again later
when lines are left unmade or it was stopped, and the served app queues one and stops it with the server.
tests/integration/test_jobs.py runs the same through a served app."""

import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from strata_python.db.web import database
from strata_python.tasks.queue import Queue
from strata_python.testing import sine_wav

from flashtap import jobs, voice
from flashtap.engine import tomorrow
from flashtap.server.app import create_app, job_queue, run_jobs


def until(done: Callable[[], bool], seconds: float = 120.0) -> None:
    end = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < end, "the job did not finish in time"
        time.sleep(0.2)


def speaker(fake_models, tmp_path: Path) -> None:
    def speak(params: dict[str, object]) -> dict[str, object]:
        path = tmp_path / f"tts-{len(fake_models.jobs)}.wav"
        path.write_bytes(sine_wav(0.2, rate=24000))
        return {"path": str(path), "voice": params["voice"], "duration_s": 0.2}

    fake_models.results["speak"] = speak
    fake_models.models["speak"] = "kokoro-v1"


def test_a_short_build_makes_its_lines_and_a_second_finds_nothing_to_make(fake_models, tmp_path, voice_lines):
    speaker(fake_models, tmp_path)
    app = create_app()
    q = job_queue(app)
    expected = len(voice.made(voice.wanted(jobs.nicknames(), jobs.reachable(), jobs.story_lines())[:3]))
    q.enqueue(jobs.VOICE_BUILD, {"limit": 3})
    done = q.step(jobs.HANDLERS)
    assert done is not None
    finished = q.get(done.id)
    assert finished is not None
    assert finished.state == "done"
    assert finished.result == {"made": expected, "kept": 0}
    q.enqueue(jobs.VOICE_BUILD, {"limit": 3})
    again = q.step(jobs.HANDLERS)
    assert again is not None
    kept = q.get(again.id)
    assert kept is not None
    assert kept.result == {"made": 0, "kept": expected}
    assert len(fake_models.jobs) == expected
    database(app).close()


def test_a_build_with_lines_left_unmade_runs_again_later(fake_models, tmp_path, voice_lines):
    speaker(fake_models, tmp_path)
    fake_models.fail("CUDA out of memory", role="speak")
    app = create_app()
    q = job_queue(app)
    expected = len(voice.made(voice.wanted(jobs.nicknames(), jobs.reachable(), jobs.story_lines())[:2]))
    first = q.enqueue(jobs.VOICE_BUILD, {"limit": 2})
    ran = q.step(jobs.HANDLERS)
    assert ran is not None
    later = q.get(first)
    assert later is not None
    assert later.state == "queued"  # to run again, not failed
    assert later.run_after is not None
    assert later.run_after - time.time() > jobs.RETRY_S - 60
    assert later.error is not None
    assert f"1 of {expected} clips" in later.error
    assert "CUDA out of memory" in later.error
    database(app).close()


def test_a_build_asked_to_stop_leaves_the_rest_and_runs_again_at_once(fake_models, tmp_path, voice_lines):
    speaker(fake_models, tmp_path)
    app = create_app()
    q = job_queue(app)
    expected = len(voice.made(voice.wanted(jobs.nicknames(), jobs.reachable(), jobs.story_lines())[:4]))
    jid = q.enqueue(jobs.VOICE_BUILD, {"limit": 4})
    job = q.claim(list(jobs.HANDLERS))
    assert job is not None
    assert job.id == jid
    job.stop_event.set()  # as the worker does when the server shuts down
    q.run(job, jobs.voice_build)
    after = q.get(jid)
    assert after is not None
    assert after.state == "queued"
    assert after.error is not None
    assert f"stopped with {expected} of {expected} clips still to do" in after.error
    assert fake_models.jobs == []  # stopped between clips: none was asked for
    database(app).close()


def test_a_long_build_lets_the_jobs_behind_it_run(fake_models, tmp_path, voice_lines, monkeypatch):
    """A build of over a week had held up the night job and the talk: one job runs at a time."""
    speaker(fake_models, tmp_path)
    monkeypatch.setattr(jobs, "BUILD_S", 0.0)
    app = create_app()
    q = job_queue(app)
    jid = q.enqueue(jobs.VOICE_BUILD, {"limit": 4})
    behind = q.enqueue(jobs.ENGINE_FIT)
    assert q.step(jobs.HANDLERS) is not None
    after = q.get(jid)
    assert after is not None
    assert after.state == "queued"
    assert after.run_after is not None
    assert after.run_after > time.time()
    following = q.claim(list(jobs.HANDLERS))
    assert following is not None
    assert following.id == behind
    database(app).close()


def test_the_time_to_work_out_the_lines_is_part_of_a_builds_half_hour(fake_models, tmp_path, voice_lines, monkeypatch):
    speaker(fake_models, tmp_path)
    now = [0.0]  # the job's clock, moved only by working out the lines
    monkeypatch.setattr(jobs, "time", SimpleNamespace(monotonic=lambda: now[0]))
    real = voice.wanted

    def slow(*args: object) -> list[str]:
        now[0] += jobs.BUILD_S
        return real(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(voice, "wanted", slow)
    app = create_app()
    q = job_queue(app)
    jid = q.enqueue(jobs.VOICE_BUILD, {"limit": 4})
    assert q.step(jobs.HANDLERS) is not None
    after = q.get(jid)
    assert after is not None
    assert after.state == "queued"
    assert fake_models.jobs == []
    database(app).close()


@pytest.mark.parametrize(
    "ask",
    [
        jobs.queue_rounds_make,
        lambda q: jobs.queue_first_set(q, "a-learner"),
        lambda q: tomorrow.rebuild(q, tomorrow.RebuildIn()),
    ],
    ids=["night", "first set", "by hand"],
)
def test_rounds_to_play_are_made_before_the_jobs_already_waiting(ask: Callable[[Queue], object]) -> None:
    app = create_app()
    q = job_queue(app)
    for left in ("one", "two"):  # two unfinished builds used to take turns in front of the night job
        q.enqueue(jobs.VOICE_BUILD, {"after": left})
    ask(q)
    first = q.claim(list(jobs.HANDLERS))
    assert first is not None
    assert first.kind == jobs.ROUNDS_MAKE
    database(app).close()


def test_the_fit_asked_for_at_a_start_goes_before_rounds_left_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app()
    q = job_queue(app)
    jobs.queue_rounds_make(q)  # by the last server, which stopped before it ran
    kinds = list(jobs.HANDLERS)
    monkeypatch.setattr(jobs, "HANDLERS", {})  # the worker takes nothing, so the order is there to read
    jobs.start(q).stop()
    order = [q.claim(kinds), q.claim(kinds)]
    assert [j.kind for j in order if j is not None] == [jobs.ENGINE_FIT, jobs.ROUNDS_MAKE]
    database(app).close()


def test_the_served_app_queues_a_build_at_start_and_stops_its_worker_with_the_server(
    fake_models, tmp_path, voice_lines
):
    speaker(fake_models, tmp_path)
    voice.lines()  # swept once per process (about a minute cold), so the worker starts on the lines at once
    app = run_jobs(create_app(), isolate=False)
    with TestClient(app) as client:
        until(lambda: sum(j["role"] == "speak" for j in fake_models.jobs) >= 2)
        items = {t["kind"]: t for t in client.get("/api/jobs").json()["items"]}
        # the talk is written and the scheduler refitted at every start too
        # and the night job, on a server that has never run it (jobs.make_due)
        assert set(items) == {jobs.SOUNDS_FETCH, jobs.VOICE_BUILD, jobs.TALK_WRITE, jobs.ENGINE_FIT, jobs.ROUNDS_MAKE}
        assert items[jobs.VOICE_BUILD]["state"] == "running"
    build = next(j for j in job_queue(app).page().items if j.kind == jobs.VOICE_BUILD)
    assert build.state == "queued"  # stopped with the server: the rest next start
    database(app).close()


def test_talk_is_written_by_the_write_role_then_voiced(fake_models, tmp_path, voice_lines):
    """The talk job asks strata-models' write role for each moment over HTTP (the plugin's stand-in), keeps what passes
    the checks, and queues a voice build for it; a moment the service refuses is tried again later."""
    from flashtap import talk

    keys = list(talk.moments())

    def write(params: dict[str, object]) -> dict[str, object]:
        prompt = str(params["prompt"])
        if "after the last go" in prompt:  # the missed moment's brief, so it ends with one refused moment
            raise RuntimeError("over budget")
        q = "?" if "Time for a break?" in prompt else "."  # the break moment asks; the others say
        return {"text": "", "json": {"lines": [f"Lovely, {{name}}{q}", f"Super{q}", "Good girl!"]}, "model": "fake"}

    fake_models.results["write"] = write
    app = create_app()
    q = job_queue(app)
    jid = q.enqueue(jobs.TALK_WRITE)
    q.step(jobs.HANDLERS)
    after = q.get(jid)
    assert after is not None
    assert after.state == "queued"  # missed is tried again later
    assert after.error is not None
    assert f"1 of {len(keys)} moments not written yet; missed" in after.error
    assert all(j["role"] == "write" for j in fake_models.jobs)
    assert "Fox" not in str(fake_models.jobs)  # no nickname is ever sent
    book = talk.Store(voice.home()).read()
    assert [w.text for w in book.lines["right"]] == ["Lovely, {name}.", "Super."]  # "Good girl!" refused
    assert [w.text for w in book.lines["break"]] == ["Lovely, {name}?", "Super?"]
    assert "missed" not in book.lines
    assert any(j.kind == jobs.VOICE_BUILD for j in q.page().items)  # what was written is voiced next
    database(app).close()


def test_talk_with_pools_left_short_is_written_again_later(fake_models, tmp_path):
    """The write role answers, but every line fails the checks: the job is not done, it asks again later."""
    fake_models.results["write"] = {"text": "", "json": {"lines": ["Good girl!"]}, "model": "fake"}
    app = create_app()
    q = job_queue(app)
    jid = q.enqueue(jobs.TALK_WRITE)
    q.step(jobs.HANDLERS)
    after = q.get(jid)
    assert after is not None
    assert after.state == "queued"
    assert after.error is not None
    assert "moments not full yet; right" in after.error
    database(app).close()


def test_a_build_makes_the_lines_of_the_kinds_learners_can_reach_and_every_line_when_asked(voice_lines):
    from flashtap.engine import model, policy

    create_app()  # the learner records, empty: a new learner's reach
    reach = jobs.reachable()
    assert reach == set(policy.within_reach(model.fold([], model.graph())))
    assert voice.lines_for(reach) != voice.lines()


def test_job_retry_and_story_edit_error_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:

    from flashtap import soundclips, stories, talk
    from flashtap.learners import db as learner_db

    app = create_app()
    q = job_queue(app)
    eng = database(app).engine()
    try:
        # 1. `sounds_fetch` retries when any sound fails.
        monkeypatch.setattr(
            soundclips,
            "fetch",
            lambda _store: SimpleNamespace(made=[], failed={"/s/": "offline"}),
        )
        jid_s = q.enqueue(jobs.SOUNDS_FETCH)
        q.step(jobs.HANDLERS)
        after_s = q.get(jid_s)
        assert after_s is not None
        assert after_s.state == "queued"
        q.cancel(jid_s)
        monkeypatch.setattr(soundclips, "fetch", lambda _store: SimpleNamespace(made=["/s/"], failed={}))
        jid_s_ok = q.enqueue(jobs.SOUNDS_FETCH)
        q.step(jobs.HANDLERS)
        after_s_ok = q.get(jid_s_ok)
        assert after_s_ok is not None
        assert after_s_ok.state == "done"
        assert after_s_ok.result == {"fetched": 1}

        # 2. `talk_write` retries when stopped early (`w.left`), and returns counts when complete.
        monkeypatch.setattr(
            talk,
            "write",
            lambda *_a, **_kw: SimpleNamespace(added={}, full=[], refused={}, left=["right"], failed={}, short=[]),
        )
        jid_t1 = q.enqueue(jobs.TALK_WRITE)
        q.step(jobs.HANDLERS)
        after_t1 = q.get(jid_t1)
        assert after_t1 is not None
        assert after_t1.state == "queued"
        q.cancel(jid_t1)
        monkeypatch.setattr(
            talk,
            "write",
            lambda *_a, **_kw: SimpleNamespace(added={}, full=["right"], refused={}, left=[], failed={}, short=[]),
        )
        jid_t2 = q.enqueue(jobs.TALK_WRITE)
        q.step(jobs.HANDLERS)
        after_t2 = q.get(jid_t2)
        assert after_t2 is not None
        assert after_t2.state == "done"

        # 3. `story_edit` swallows describe errors and resets `review` -> `draft` on suggest exceptions.
        st = stories.store(eng)
        st.create("edit-me", {"title": "Edit", "key_facts": []})
        st.set_status("edit-me", "review")
        monkeypatch.setattr(stories, "suggest", lambda *_a, **_kw: (1, []))

        def _boom(*_a: object, **_kw: object) -> None:
            raise RuntimeError("describe down")

        monkeypatch.setattr(stories, "describe", _boom)
        jid_e1 = q.enqueue(jobs.STORY_EDIT, {"id": "edit-me", "prompt": "shorter"})
        q.step(jobs.HANDLERS)
        done_e1 = q.get(jid_e1)
        assert done_e1 is not None
        assert done_e1.state == "done"
        assert done_e1.result == {"story": "edit-me", "candidate": 1, "problems": []}
        assert st.get("edit-me").status == "draft"

        st.set_status("edit-me", "review")
        monkeypatch.setattr(stories, "suggest", _boom)
        jid_e2 = q.enqueue(jobs.STORY_EDIT, {"id": "edit-me", "prompt": "shorter"})
        q.step(jobs.HANDLERS)
        done_e2 = q.get(jid_e2)
        assert done_e2 is not None
        assert done_e2.state == "done"
        assert done_e2.result == {"story": "edit-me", "candidate": None, "problems": ["describe down"]}
        assert st.get("edit-me").status == "draft"

        # Already `draft` before `finally`: leaves status untouched.
        monkeypatch.setattr(stories, "suggest", lambda *_a, **_kw: (None, []))
        jid_e3 = q.enqueue(jobs.STORY_EDIT, {"id": "edit-me", "prompt": "shorter"})
        q.step(jobs.HANDLERS)
        done_e3 = q.get(jid_e3)
        assert done_e3 is not None
        assert done_e3.state == "done"
        assert st.get("edit-me").status == "draft"

        # 4. `player_sync` queues a voice build when attempts were pulled and retries on `HttpError`.
        from flashtap.player import sync as psync

        monkeypatch.setattr(psync, "configured", lambda: SimpleNamespace(url="http://x", token="t"))
        monkeypatch.setattr(
            psync,
            "sync",
            lambda *_a, **_kw: SimpleNamespace(
                pulled=SimpleNamespace(attempts=1),
                pushed=None,
                model_dump=lambda mode="json": {"pulled": {"attempts": 1}},
            ),
        )
        monkeypatch.setattr(learner_db, "open_engine", lambda: eng)
        jid_p = q.enqueue(jobs.PLAYER_SYNC, {"full": False})
        q.step(jobs.HANDLERS)
        done_p = q.get(jid_p)
        assert done_p is not None
        assert done_p.state == "done"
        assert any(j.kind == jobs.VOICE_BUILD for j in q.page().items)
        for j in q.page().items:
            if j.kind == jobs.VOICE_BUILD and j.state == "queued":
                q.cancel(j.id)

        from strata_python.http import Reply

        def _http_boom(*_a: object, **_kw: object) -> None:
            raise psync.HttpError(Reply(url="http://x", status=502, body=b"offline", error="offline"))

        monkeypatch.setattr(psync, "sync", _http_boom)
        jid_p2 = q.enqueue(jobs.PLAYER_SYNC, {"full": False})
        q.step(jobs.HANDLERS)
        done_p2 = q.get(jid_p2)
        assert done_p2 is not None
        assert done_p2.state == "queued"
    finally:
        database(app).close()
    del tmp_path


def test_what_a_board_answered_with_no_clip_is_made_once_and_found_next_time(fake_models, tmp_path):
    speaker(fake_models, tmp_path)
    app = create_app()
    q = job_queue(app)
    jobs.queue_lines(q, ["Count the steps from 0. Look again."])
    jobs.queue_lines(q, ["Look again. Count the steps from 0."])  # the same lines, already waiting
    done = q.step(jobs.HANDLERS)
    assert done is not None
    finished = q.get(done.id)
    assert finished is not None
    assert finished.result == {"made": len(fake_models.jobs), "kept": 0}
    assert voice.unmade(voice.Store(voice.home()), ["Look again. Count the steps from 0."]) == []
    assert q.step(jobs.HANDLERS) is None
    jobs.queue_lines(q, ["Look again."])
    assert q.step(jobs.HANDLERS) is None
    database(app).close()


def test_lines_the_voice_could_not_make_are_tried_again_later(fake_models):
    app = create_app()
    q = job_queue(app)
    jobs.queue_lines(q, ["Look again."])
    done = q.step(jobs.HANDLERS)
    assert done is not None
    waiting = q.get(done.id)
    assert waiting is not None
    assert waiting.state == "queued"
    database(app).close()

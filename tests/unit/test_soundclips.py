"""The phonics sound recordings (flashtap.soundclips): fetched once from the clip set's host (the plugin's
`http_server`, real requests, a real ffmpeg), trimmed, levelled and kept as recordings; a person's own recording is
never touched and a second run fetches nothing."""

import io
import subprocess
import wave
from pathlib import Path
from urllib.parse import quote

import pytest
from strata_python import media
from strata_python.db.web import database
from strata_python.http import Http
from strata_python.http_server import ScriptedServer
from strata_python.testing import sine_wav

from flashtap import cli, jobs, soundclips, voice
from flashtap.server.app import create_app, job_queue


def mp3(
    tmp: Path, name: str, *, hz: int = 440, tone: float = 0.2, lead: float = 0.3, tail: float = 0.3, amp: float = 0.5
) -> bytes:
    """A real MP3: `lead` seconds of silence, a tone `tone` seconds long at amplitude `amp`, then `tail` of silence."""
    out = tmp / f"{name}.mp3"
    src = f"sine=frequency={hz}:duration={tone}"
    flt = f"volume={amp},adelay={int(lead * 1000)}:all=1,apad=pad_dur={tail}"
    media.ffmpeg(["-f", "lavfi", "-i", src, "-af", flt, "-ar", "24000", "-ac", "1", out])
    return out.read_bytes()


def serve(server: ScriptedServer, tmp: Path, skip: tuple[str, ...] = ()) -> None:
    for name in sorted({n for p in soundclips.phonemes() for n in soundclips.files_for(p)}):
        if name not in skip:
            server.route("GET", f"/audio/{quote(name)}_isolation.mp3", mp3(tmp, name.encode().hex()))


def seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as r:
        return r.getnframes() / r.getframerate()


def peak(wav: bytes) -> float:
    import array

    with wave.open(io.BytesIO(wav)) as r:
        s = array.array("h", r.readframes(r.getnframes()))
    return max(abs(x) for x in s) / 32767


def run(store: voice.Store, server: ScriptedServer) -> soundclips.Fetched:
    return soundclips.fetch(store, base=f"{server.url}/audio", http=Http("test", min_interval=0.0, attempts=1))


def test_every_sound_of_the_inventory_is_fetched_as_a_trimmed_levelled_recording(
    tmp_path: Path, http_server: ScriptedServer
):
    serve(http_server, tmp_path)
    store = voice.Store(tmp_path / "voice")
    r = run(store, http_server)
    assert r.failed == {}
    assert sorted(r.made) == sorted(f"/{p}/" for p in soundclips.phonemes())
    clip = store.clip("/ʃ/")
    assert clip is not None
    assert (clip.source, clip.voice) == ("recorded", "phoneme_audio")
    wav = (store.root / clip.file).read_bytes()
    assert 0.18 < seconds(wav) < 0.26  # the 0.2 s tone, with its 0.3 s of silence at each end gone
    assert peak(wav) == pytest.approx(soundclips.PEAK, abs=0.02)  # a quiet tone, brought to the common peak


def test_two_sounds_in_one_grapheme_are_two_clips_joined(tmp_path: Path, http_server: ScriptedServer):
    serve(http_server, tmp_path)
    store = voice.Store(tmp_path / "voice")
    run(store, http_server)
    single, double = store.clip("/s/"), store.clip("/ks/")
    assert single is not None
    assert double is not None
    assert double.seconds == pytest.approx(single.seconds * 2, abs=0.05)


def test_a_second_run_fetches_nothing_and_a_persons_recording_stays(tmp_path: Path, http_server: ScriptedServer):
    store = voice.Store(tmp_path / "voice")
    mine = store.put("/b/", sine_wav(0.5), source="recorded", voice="recording")
    made = store.put("/m/", sine_wav(0.5), source="generated", voice="bf_emma", model="kokoro")
    serve(http_server, tmp_path)
    assert "/b/" not in soundclips.missing(store)
    assert "/m/" in soundclips.missing(store)  # a made clip is what the recordings replace
    run(store, http_server)
    assert store.clip("/b/") == mine
    after = store.clip("/m/")
    assert after is not None
    assert after.source == "recorded"
    assert after.file != made.file
    before = len(http_server.requests)
    again = run(store, http_server)
    assert again.made == []
    assert soundclips.missing(store) == []
    assert len(http_server.requests) == before


def test_a_sound_that_cannot_be_fetched_is_named_and_the_others_still_are(tmp_path: Path, http_server: ScriptedServer):
    serve(http_server, tmp_path, skip=("t",))
    http_server.route("GET", "/audio/t_isolation.mp3", b"", status=404)
    store = voice.Store(tmp_path / "voice")
    r = run(store, http_server)
    assert "/t/" in r.failed
    assert "404" in r.failed["/t/"]
    assert "/ks/" not in r.failed  # k and s are there
    assert "/kw/" not in r.failed
    assert "/t/" in soundclips.missing(store)
    assert "/s/" not in soundclips.missing(store)


def test_a_silent_file_is_refused_not_kept(tmp_path: Path, http_server: ScriptedServer):
    serve(http_server, tmp_path, skip=("p",))
    http_server.route("GET", "/audio/p_isolation.mp3", mp3(tmp_path, "quiet", amp=0.0))
    r = run(voice.Store(tmp_path / "voice"), http_server)
    assert "/p/" in r.failed


def test_names_in_the_set_are_the_ipa_symbols():
    assert soundclips.files_for("\u0261") == ["g"]  # the script g the inventory writes
    assert soundclips.files_for("ks") == ["k", "s"]
    assert soundclips.url_of("ʃ").endswith("/%CA%83_isolation.mp3")
    assert subprocess.run(["ffmpeg", "-version"], capture_output=True).returncode == 0


def test_the_start_up_job_fetches_what_is_missing_and_tries_again_later_for_the_rest(
    tmp_path: Path, http_server: ScriptedServer, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("FLASHTAP_SOUNDS_URL", f"{http_server.url}/audio")
    serve(http_server, tmp_path, skip=("t",))
    http_server.route("GET", "/audio/t_isolation.mp3", b"", status=404)
    app = create_app()
    q = job_queue(app)
    q.enqueue(jobs.SOUNDS_FETCH)
    first = q.step(jobs.HANDLERS)
    assert first is not None
    failed = q.get(first.id)
    assert failed is not None
    assert failed.state == "queued"
    assert "/t/" in soundclips.missing(voice.Store(voice.home()))
    assert len(soundclips.missing(voice.Store(voice.home()))) == 1
    database(app).close()


def test_the_command_lists_and_fetches_the_missing_sounds(
    tmp_path: Path, http_server: ScriptedServer, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setenv("FLASHTAP_SOUNDS_URL", f"{http_server.url}/audio")
    assert cli.main(["voice", "sounds", "--missing"]) == 0
    assert "/ʃ/" in capsys.readouterr().out
    serve(http_server, tmp_path, skip=("t",))
    http_server.route("GET", "/audio/t_isolation.mp3", b"", status=404)
    assert cli.main(["voice", "sounds"]) == 1
    out = capsys.readouterr().out
    assert "failed  /t/" in out
    assert "failed 1" in out
    http_server.routes[("GET", "/audio/t_isolation.mp3")].clear()
    http_server.route("GET", "/audio/t_isolation.mp3", mp3(tmp_path, "t"))
    assert cli.main(["voice", "sounds"]) == 0
    assert "fetched 1, failed 0" in capsys.readouterr().out
    assert cli.main(["voice", "sounds", "--missing"]) == 0
    assert "every sound has a recording" in capsys.readouterr().out


def test_a_recording_saved_while_the_sounds_download_is_kept(tmp_path):
    store = voice.Store(tmp_path / "voice")
    mine = store.put("/b/", sine_wav(0.2), source="recorded", voice="recording")  # a person's, saved meanwhile
    got = store.put("/b/", sine_wav(0.3), source="recorded", voice=soundclips.VOICE, replaces=soundclips._replaceable)
    assert got.file == mine.file
    assert store.clip("/b/").voice == "recording"
    store.put("/p/", sine_wav(0.2), source="generated", voice="bf_emma")  # a made clip is replaced by the fetch
    store.put("/p/", sine_wav(0.3), source="recorded", voice=soundclips.VOICE, replaces=soundclips._replaceable)
    assert store.clip("/p/").voice == soundclips.VOICE
    store.put(
        "/p/", sine_wav(0.4), source="recorded", voice=soundclips.VOICE, replaces=soundclips._replaceable
    )  # again
    assert store.clip("/p/").seconds == pytest.approx(0.4, abs=0.02)

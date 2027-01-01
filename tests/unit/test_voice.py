"""The recorded voice (flashtap.voice): how sentences are cut into lines, which lines Flashtap says, the clip store and
`build` with strata-models' speak call passed in (the true external edge; tests/integration runs it through the
`fake_models` service over HTTP)."""

import json
import os
import random
import re
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from strata_python.clients.models import RoleSettings
from strata_python.templates import Step, VerificationContext, Wording
from strata_python.testing import sine_wav
from strata_python.wav import WavError

import tests._synthetic as syn
from flashtap import blend, games, rounds, voice
from flashtap.mechanics import Mode
from flashtap.templates import native_body
from flashtap.templates.domains import choose
from flashtap.templates.registry import default_registry

ROOT = Path(__file__).resolve().parents[2]
# The real sweep's reach: minutes of CPU over two million rounds, so run on one CI leg, not on every test run; the
# rest of these tests check how the lines are made, kept and voiced on a small sweep (tests/conftest.py `SMALL_SWEEP`).
FULL_SWEEP = pytest.mark.skipif(
    not os.environ.get("RUN_FULL_SWEEP"), reason="sweeps two million rounds; set RUN_FULL_SWEEP=1 (ci.yml)"
)
CASES = json.loads((ROOT / "web/tests/fixtures/voice-segments.json").read_text(encoding="utf-8"))["cases"]


@pytest.mark.parametrize(("text", "want"), CASES)
def test_segments_agree_with_the_web_apps_fixture(text: str, want: list[str]):
    assert voice.segments(text) == want


JOINS = json.loads((ROOT / "web/tests/fixtures/voice-segments.json").read_text(encoding="utf-8"))["joins"]


@pytest.mark.parametrize(("line", "have", "want"), JOINS)
def test_a_line_is_said_with_its_clip_or_a_head_and_tail_as_the_web_app_joins_them(
    line: str, have: list[str], want: list[str] | None
):
    assert voice.parts(line, set(have)) == want


@pytest.mark.parametrize(
    ("line", "want"),
    [
        ("Find the cow.", ("Find", "the cow.")),  # the article goes with its noun
        ("No, that’s twenty to nine in the evening.", ("No, that’s", "twenty to nine in the evening.")),
        ("Are there more cows or more ducks, or the same?", ("Are there more cows or more ducks, or the same?",)),
        ("There are 3 ducks.", ("There are", "3 ducks.")),
        ("What number comes after 83?", ("What number comes after", "83?")),
        ("Counting or Listen?", ("Counting or", "Listen?")),  # a choice of two: a head and a tail per kind
        ("eleven minutes past two", ("eleven minutes past two",)),  # all one phrase: never cut inside a time
        ("The right one was 3 and 7.", ("The right one was 3 and 7.",)),  # a head with a number is said once
        ("No, 3 and 4 make 7.", ("No, 3 and 4 make 7.",)),
        ("as in ship, shop and fish.", ("as in ship, shop and fish.",)),  # a list keeps its last item
        ("Try again.", ("Try again.",)),
        ("/ʃ/", ("/ʃ/",)),
    ],
)
def test_a_sentence_that_ends_in_a_noun_is_made_as_its_head_and_the_noun(line: str, want: tuple[str, ...]):
    assert voice.split(line) == want


def test_parts_are_made_with_short_ends_once_each_and_whole_lines_with_the_services():
    edges = voice.clip_edges(["Find the cow.", "Find the duck.", "Try again.", "Listen?", "Counting or Listen?"])
    assert edges == {
        "Find": voice.PART_EDGE,
        "the cow.": voice.PART_EDGE,
        "the duck.": voice.PART_EDGE,
        "Try again.": None,
        "Listen?": voice.PART_EDGE,  # said alone too, and joined here: one clip with the short ends
        "Counting or": voice.PART_EDGE,
    }
    assert voice.made(["Find the cow.", "Find the duck."]) == ["Find", "the cow.", "the duck."]


def test_a_sound_line_is_its_ipa_between_slashes():
    assert voice.phoneme_of("/ʃ/") == "ʃ"
    assert voice.phoneme_of("Listen.") is None
    assert voice.is_vowel("iː")
    assert voice.is_vowel("aɪ")
    assert not voice.is_vowel("ʃ")
    assert not voice.is_vowel("j")


def test_the_browser_describes_a_sound_by_where_it_is_heard_never_by_its_letters():
    assert voice.describe("ʃ") == "the first sound in ship"
    assert voice.describe("ŋ") == "the last sound in ring"
    assert voice.describe("eɪ") == "the sound in rain"
    assert voice.describe("nope") == "a sound"
    assert voice.describe("ks") == "the last two sounds in fox"  # not "the last sound", which is /s/ alone
    assert voice.describe("kw") == "the first two sounds in quiz"
    assert voice.describe("tʃ") == "the first sound in chip"


def test_lines_hold_every_sound_once_after_the_sentences(voice_lines):
    said = voice.lines()
    sounds = [x for x in said if voice.phoneme_of(x) and not blend.parse(x)]  # blends sit among the sentences
    assert said[-len(sounds) :] == sounds
    assert len(sounds) == len(set(sounds)) == 45
    assert {"Try again.", "Counting or Listen?"} <= set(said)  # the app's own sentences and a choice of two
    for mode in (Mode.SOUNDS, Mode.LISTEN, Mode.COUNTING):  # and every line of a round the sweep made
        assert set(voice.round_lines(rounds.generate(mode, 4, 0))) <= set(said)
    assert "/ʃ/" in said
    assert "0" in said
    assert "10" in said
    assert not any(", " in x and " and " in x and x[0].isdigit() for x in said)  # lists are their numbers


def test_lines_are_kept_under_a_hash_of_the_code_and_packs_and_read_back(voice_lines):
    kept = voice.kept()
    said = kept.lines
    path = voice.home() / voice.LINES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text(voice.Swept(key=voice.fingerprint(), lines=["Kept."]).model_dump_json(), encoding="utf-8")
        voice.kept.cache_clear()
        assert voice.lines() == ["Kept."]  # read back, not swept again
        assert len(voice.fingerprint()) == 64
    finally:  # leave the process with the real lines, read back from the file rather than swept a second time
        path.write_text(kept.model_dump_json(), encoding="utf-8")
        voice.kept.cache_clear()
        assert voice.lines() == said


def test_kept_lines_are_made_again_only_when_their_key_changes(tmp_path: Path):
    path = tmp_path / "voice" / voice.LINES_FILE
    made: list[str] = []

    def make(said: str) -> Callable[[], voice.Swept]:
        return lambda: made.append(said) or voice.Swept(key="", lines=[said])

    assert voice.kept_or_made(path, "a", make("First.")).lines == ["First."]  # nothing kept: made and kept
    assert voice.kept_or_made(path, "a", make("Second.")).lines == ["First."]  # kept under the same key: read back
    assert voice.kept_or_made(path, "b", make("Third.")).lines == ["Third."]  # the code or packs changed: made again
    assert made == ["First.", "Third."]
    assert voice.Swept.model_validate_json(path.read_text(encoding="utf-8")).key == "b"


def test_a_build_for_some_kinds_makes_only_their_lines_and_every_sound(voice_lines):
    counting = voice.lines_for([Mode.COUNTING])
    both = voice.lines_for([Mode.COUNTING, Mode.LISTEN])
    every = voice.lines()
    assert set(counting) < set(both) < set(every)
    assert [x for x in every if x in set(both)] == both  # in the full list's order
    assert set(voice.kept().kinds[Mode.COUNTING.value]) <= set(counting)
    assert not set(voice.kept().kinds[Mode.CLOCK_MINUTES.value]) <= set(both)
    assert "Counting or Listen?" in both
    assert "Counting or Listen?" not in counting
    assert {"Try again.", "/ʃ/"} <= set(counting)  # the app's own sentences and every sound, whatever the kinds
    assert voice.wanted([], [Mode.COUNTING])[: len(counting)] == counting  # then the talk


@FULL_SWEEP
@pytest.mark.timeout(600)
def test_rounds_beyond_the_sweep_say_nothing_new(full_sweep: set[str]):
    """The sweep is exhaustive in practice: seeds it never saw add no line, so no line is left to the browser."""
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    with (
        native_body.use_template_specs(syn.synthetic_legacy_mode_templates()),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        assert voice.sweep(range(10**6, 10**6 + 150)) <= full_sweep


def test_the_sweep_says_the_same_in_one_process_as_shared_out(monkeypatch):
    """The sweep shares the kinds out between processes; on a machine with one core it runs them in this one, and
    the two say the same lines (the processes are spawned, so coverage sees the kinds' sweep only here)."""
    shared = voice.sweep(range(3), range(2))
    monkeypatch.setattr(voice.os, "cpu_count", lambda: 1)
    assert voice.sweep(range(3), range(2)) == shared
    monkeypatch.setattr(voice.os, "cpu_count", lambda: None)  # not known: one process
    assert voice.sweep(range(3), range(2)) == shared


def test_a_sweep_leaves_cores_for_the_game(monkeypatch):
    """However many cores there are, the sweep takes no more than SWEEP_WORKERS of them."""
    monkeypatch.setattr(voice.os, "cpu_count", lambda: 64)
    assert voice.sweep_workers(100) == voice.SWEEP_WORKERS == 4
    assert voice.sweep_workers(3) == 3


@FULL_SWEEP
@pytest.mark.timeout(600)
def test_every_step_of_difficulty_is_in_the_lines(full_sweep: set[str]):
    """The engine's steps ask about numbers rounds by hand never do (up to 10 for Give, to 20 for Missing and Order),
    so the sweep walks every step too; rounds at a step from seeds outside the sweep add nothing either."""
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    said = full_sweep
    assert any(re.fullmatch(r"Put 10 \w+ in the basket\.", line) for line in said)
    assert {"19", "20"} <= said  # a number in a list of numbers is a line of its own
    with (
        native_body.use_template_specs(syn.synthetic_legacy_mode_templates()),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
    ):
        expected_modes = sorted(syn.synthetic_legacy_mode_templates())
        checked_modes: list[str] = []
        for mode in (m for m in rounds.PLAYABLE if m not in rounds.DISABLED and voice._is_sweepable(m)):
            checked_modes.append(mode.value)
            for level in range(len(rounds.TEMPLATES[mode].levels)):
                for seed in range(10**6, 10**6 + 40):
                    assert set(voice.segments(rounds.at_level(mode, level, seed).say)) <= said
        assert expected_modes
        assert set(expected_modes) <= set(checked_modes)


def test_the_app_lines_are_the_web_apps_own_wording():
    files = [*sorted((ROOT / "web/play").glob("*.ts*")), ROOT / "web/src/screens/PlayScreen.tsx"]
    web = "".join(f.read_text(encoding="utf-8") for f in files)
    for line in voice.APP_LINES:
        assert line in web, f"{line!r} is no longer said by the web app: update voice.APP_LINES"
    offer = (ROOT / "web/src/games.tsx").read_text(encoding="utf-8")
    assert "`Shall we play ${game.title}, or do more of these?`" in offer
    assert {f"Shall we play {g.title}, or do more of these?" for g in games.GAMES.values()} == set(voice.GAME_LINES)
    assert "The right one was" in web
    assert "You put" in web


def test_a_sounds_round_says_the_sound_again_and_in_words_and_never_its_letters():
    for seed in range(200):
        r = rounds.generate(Mode.SOUNDS, 6, seed)
        right = next(o for o in r.options if o.correct)
        token = next(x for x in voice.segments(r.say) if voice.phoneme_of(x))
        ph = voice.phoneme_of(token)
        words = next(g.words for g in voice.lexicon.words().gpcs if g.grapheme == right.word and g.phoneme == ph)
        assert len(words) == 3
        lines = voice.segments(r.say)
        # the words are the sound's own, in an order the seed picks (that none is spelt like a tile: test_phonics)
        heard = list(words)
        said = lines[4]
        assert said.startswith("as in ")
        assert set(re.findall(r"[a-z]+", said[len("as in ") :].replace(" and ", " "))) <= set(heard)
        assert lines == ["Find the sound", token, token, token, said, "Tap the sound", token]
        assert r.hear == token  # the speaker says the sound alone
        # the letters are never said on their own or shown
        spoken = (
            " ".join(x for x in lines if not voice.phoneme_of(x) and not x.startswith("as in"))
            + " "
            + r.prompt
            + " "
            + r.show
        )
        assert right.word not in re.findall(r"[a-z]+", spoken.lower())
        same = {g.grapheme for g in voice.lexicon.words().gpcs if g.phoneme == ph}
        assert right.word in same
        assert not any(o.word in same for o in r.options if not o.correct)
        assert token == choose.sound_token(str(ph))


# ---- the store ------------------------------------------------------------------------------------------------------


@pytest.fixture
def store(tmp_path: Path) -> voice.Store:
    return voice.Store(tmp_path / "voice")


def test_store_keeps_a_clip_by_its_content_and_replaces_a_line(store: voice.Store):
    a, b = sine_wav(0.5, rate=24000), sine_wav(0.7, rate=24000, hz=330)
    c = store.put("Find the cow.", a, source="generated", voice="bf_emma", model="kokoro-v1", settings_hash="abc")
    assert c.file.startswith("clips/")
    assert (store.root / c.file).read_bytes() == a
    assert c.seconds == 0.5
    assert store.path_of(Path(c.file).name) == store.root / c.file
    assert store.path_of("../manifest.json") is None
    assert store.path_of("nope.wav") is None
    store.put("Find the cow.", b, source="generated", voice="bf_emma")
    assert store.read().clips["Find the cow."].seconds == 0.7
    assert store.remove("Find the cow.")
    assert not store.remove("Find the cow.")
    assert store.read().clips == {}


def test_store_parses_the_manifest_once_until_it_changes(store: voice.Store, monkeypatch: pytest.MonkeyPatch):
    c = store.put("Find the cow.", sine_wav(0.5, rate=24000), source="generated", voice="bf_emma")
    parses = 0
    real = voice.Manifest.model_validate_json

    def counted(*a: Any, **k: Any) -> voice.Manifest:
        nonlocal parses
        parses += 1
        return real(*a, **k)

    monkeypatch.setattr(voice.Manifest, "model_validate_json", counted)
    for _ in range(3):
        assert store.path_of(Path(c.file).name) == store.root / c.file
        assert "Find the cow." in store.read().clips
    assert parses <= 1
    other = voice.Store(store.root)  # another Store on the same folder shares what was parsed
    assert other.path_of(Path(c.file).name) == store.root / c.file
    assert parses <= 1
    d = store.put("Find the hen.", sine_wav(0.7, rate=24000, hz=330), source="generated", voice="bf_emma")
    assert store.path_of(Path(d.file).name) == store.root / d.file  # a write is seen at once
    store.remove("Find the hen.")
    assert store.path_of(Path(d.file).name) is None


def test_store_refuses_what_is_not_a_short_pcm_wav(store: voice.Store):
    with pytest.raises(WavError):
        store.put("/m/", b"RIFF....not a wav", source="recorded", voice="recording")
    with pytest.raises(WavError):
        store.put("/m/", sine_wav(12.0, rate=24000), source="recorded", voice="recording")
    assert store.read().clips == {}


# ---- build ----------------------------------------------------------------------------------------------------------


class Speaker:
    """strata-models' speak as `build` calls it: writes a real WAV where the service would, records the params."""

    def __init__(self, tmp: Path, fail: str = "") -> None:
        self.tmp, self.fail, self.calls = tmp, fail, list[dict[str, Any]]()

    def __call__(self, text: str, **params: Any) -> tuple[dict[str, Any], Any]:
        self.calls.append({"text": text, **params})
        if text == self.fail:
            raise RuntimeError("the job failed")
        path = self.tmp / f"tts-{len(self.calls)}.wav"
        path.write_bytes(sine_wav(0.4, rate=24000, hz=200 + len(self.calls)))
        return {"path": str(path), "voice": params["voice"]}, SimpleNamespace(model="kokoro-v1", settings_hash="h1")


def test_build_makes_sentences_and_every_sound_pure(store: voice.Store, tmp_path: Path):
    """A vowel and a consonant alike go to speak's `sound` (strata-models #112), which cuts a consonant from a carrier
    syllable so no vowel follows it; a sentence goes as text."""
    speak = Speaker(tmp_path)
    r = voice.build(store, ["Listen.", "/iː/", "/ʃ/"], speak=speak)
    assert r.made == ["Listen.", "/iː/", "/ʃ/"]
    assert not r.failed
    assert speak.calls[0] == {"text": "Listen.", "voice": "bf_emma", "language": "en-gb", "seed": 0}
    assert speak.calls[1]["sound"] == "iː"
    assert speak.calls[2]["sound"] == "ʃ"
    assert "phonemes" not in speak.calls[2]
    clip = store.read().clips["Listen."]
    assert (clip.source, clip.voice, clip.model, clip.settings_hash) == ("generated", "bf_emma", "kokoro-v1", "h1")


def test_build_makes_a_sentence_that_ends_in_a_noun_as_two_clips_with_short_ends(store: voice.Store, tmp_path: Path):
    speak = Speaker(tmp_path)
    r = voice.build(store, ["Find the cow.", "Find the duck."], speak=speak)
    assert r.made == ["Find", "the cow.", "the duck."]
    assert [c["edge"] for c in speak.calls] == [voice.PART_EDGE] * 3
    assert store.read().clips["Find"].edge == voice.PART_EDGE
    assert voice.parts("Find the duck.", store.read().clips) == ["Find", "the duck."]
    # a clip made whole before (0.45.0 and earlier) is made again with short ends once it is a part
    store.put("Listen?", sine_wav(0.4, rate=24000), source="generated", voice="bf_emma")
    r = voice.build(store, ["Counting or Listen?", "Find the cow."], speak=speak)
    assert (r.made, r.kept) == (["Counting or", "Listen?"], ["Find", "the cow."])


def test_build_keeps_what_it_has_remakes_another_voice_and_never_a_recording(store: voice.Store, tmp_path: Path):
    store.put("/ʃ/", sine_wav(0.6, rate=24000), source="recorded", voice="recording")
    voice.build(store, ["Listen."], speak=Speaker(tmp_path))
    speak = Speaker(tmp_path)
    assert voice.build(store, ["Listen.", "/ʃ/"], speak=speak).kept == ["Listen.", "/ʃ/"]
    assert speak.calls == []
    r = voice.build(store, ["Listen.", "/ʃ/"], voice="bm_lewis", model="kokoro-v1", speak=speak)
    assert r.made == ["Listen."]
    assert r.kept == ["/ʃ/"]
    assert speak.calls[0]["model"] == "kokoro-v1"
    assert voice.build(store, ["Listen."], voice="bm_lewis", force=True, speak=speak).made == ["Listen."]
    assert store.read().clips["/ʃ/"].source == "recorded"


def test_a_recording_kept_while_build_runs_is_not_undone(store: voice.Store, tmp_path: Path):
    """The build read the clips before the recording was kept; the store checks again under its lock."""
    speaker = Speaker(tmp_path)

    def speak_while_someone_records(text: str, **params: Any) -> tuple[dict[str, Any], Any]:
        store.put(text, sine_wav(0.6, rate=24000), source="recorded", voice="recording")
        return speaker(text, **params)

    said: list[str] = []
    r = voice.build(store, ["/iː/"], speak=speak_while_someone_records, say=said.append)
    assert r.kept == ["/iː/"]
    assert r.made == []
    assert store.read().clips["/iː/"].source == "recorded"
    assert said == ["kept  /iː/ (recorded meanwhile)"]


def test_one_failed_line_does_not_stop_the_rest(store: voice.Store, tmp_path: Path):
    said: list[str] = []
    r = voice.build(store, ["Listen.", "Try again."], speak=Speaker(tmp_path, fail="Listen."), say=said.append)
    assert r.failed == {"Listen.": "the job failed"}
    assert r.made == ["Try again."]
    assert said == ["FAILED Listen.: the job failed", "made  Try again."]


def test_voice_out_lists_every_sound_with_its_letters_and_clip(store: voice.Store):
    store.put("/k/", sine_wav(0.3, rate=24000), source="recorded", voice="recording")
    out = voice.voice_out(store)
    k = next(s for s in out.sounds if s.line == "/k/")
    assert k.graphemes == ["c", "k", "ck"]
    assert k.source == "recorded"
    assert k.clip == out.clips["/k/"]
    assert k.clip.startswith("api/v1/voice/clips/")
    assert not k.vowel
    sh = next(s for s in out.sounds if s.line == "/ʃ/")
    assert sh.clip is None
    assert sh.describe == "the first sound in ship"


def test_build_remakes_a_clip_from_another_model_or_other_settings(store: voice.Store, tmp_path: Path):
    """The Speaker stand-in reports kokoro-v1 under settings h1; `now` is the speak role as the service reports it."""
    voice.build(store, ["Listen."], speak=Speaker(tmp_path))
    speak = Speaker(tmp_path)
    assert voice.build(store, ["Listen."], now=RoleSettings("kokoro-v1", "h1"), speak=speak).kept == ["Listen."]
    assert voice.build(store, ["Listen."], now=RoleSettings("kokoro-v1", None), speak=speak).kept == ["Listen."]
    assert speak.calls == []
    assert voice.build(store, ["Listen."], now=RoleSettings("kokoro-v1", "h2"), speak=speak).made == ["Listen."]
    assert voice.build(store, ["Listen."], now=RoleSettings("kokoro-v2", None), speak=speak).made == ["Listen."]
    assert len(speak.calls) == 2


def test_build_never_remakes_a_recording_for_new_settings(store: voice.Store, tmp_path: Path):
    store.put("/ɪ/", sine_wav(0.6, rate=24000), source="recorded", voice="recording")
    speak = Speaker(tmp_path)
    assert voice.build(store, ["/ɪ/"], now=RoleSettings("kokoro-v2", "h9"), speak=speak).kept == ["/ɪ/"]
    assert speak.calls == []


def test_the_words_play_reads_out_are_made_by_the_voice_build(voice_lines):
    """A run's parts and its gap, and the tiles of a round read aloud (0.32.0), are lines, so they play as clips."""
    said = set(voice.lines())
    assert {voice.RUN_GAP_SAID, "Monday", "December", "second", "7"} <= said
    play = (ROOT / "web/play/turns.ts").read_text(encoding="utf-8")
    assert f"RUN_GAP_SAID = '{voice.RUN_GAP_SAID}'" in play  # said the same in the web app


def test_the_words_the_number_boards_say_are_made(voice_lines):
    """A shape's parts are said as they are pressed to be counted, and a sorting round's boxes as they are pointed at."""
    assert {"corner", "edge", "square", "side"} <= set(voice.lines())
    gen = default_registry().get("strata.maths.classification", 1)
    step = Step(label="s", scaffolding="independent", choices=2)
    for op, boxes in (("odd", {"odd", "even"}), ("prime", {"prime", "not prime"})):
        params = gen.ParamsModel.model_validate({"predicates": [op], "count": 4, "min_value": 2, "max_value": 12})
        r = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(1))
        assert boxes <= set(voice.board_lines(r.stimulus))


def test_a_blend_is_a_line_of_its_kind_not_a_sound_of_every_build(voice_lines):
    """`/k.æ.t@70/` is written like a sound but made from the sounds' clips for the kind that says it (flashtap.blend)."""
    mine = voice.lines_for([Mode.BLEND_CONTINUOUS])
    other = voice.lines_for([Mode.COUNTING])
    assert any(blend.parse(x) for x in mine)
    assert not any(blend.parse(x) for x in other)
    assert "/ʃ/" in other  # every single sound, whatever the kinds


def test_the_packaged_blend_lines_are_what_the_blend_kinds_say() -> None:
    """`blend_lines.txt` is read on every request instead of sweeping the kinds: it must equal the sweep. After a change
    to a blend kind or the pool it draws on, rewrite it with `UPDATE_FIXTURES=1`."""
    swept = voice.sweep_blend_lines()
    if os.environ.get("UPDATE_FIXTURES"):
        voice.BLEND_LINES_FILE.write_text("\n".join(swept) + "\n", encoding="utf-8")
    assert voice.blend_lines() == swept


def test_voice_json_is_the_voice_out_and_follows_a_change(store: voice.Store):
    store.put("Find the cow.", sine_wav(0.5, rate=24000), source="generated", voice="bf_emma")
    first = voice.voice_json(store)
    assert voice.voice_json(store) is first  # made once
    assert json.loads(first) == json.loads(voice.voice_out(store).model_dump_json(by_alias=True))
    assert "Find the cow." in json.loads(first)["clips"]
    store.put("Find the hen.", sine_wav(0.7, rate=24000, hz=330), source="generated", voice="bf_emma")
    assert "Find the hen." in json.loads(voice.voice_json(store))["clips"]


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.BLEND_CONTINUOUS,
                Mode.CLOCK_MINUTES,
                Mode.COUNTING,
                Mode.DAYS,
                Mode.LISTEN,
                Mode.MISSING,
                Mode.MONTHS,
                Mode.SOUNDS,
            ]
        )
    ):
        yield


def test_fingerprint_survives_catalog_and_overlay_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    from flashtap.templates import native_body
    from flashtap.templates.families import overlays as ov_fam

    monkeypatch.setattr(native_body, "load_active_runtime_templates", lambda: (_ for _ in ()).throw(RuntimeError("db")))
    monkeypatch.setattr(ov_fam, "_active_story_cache", lambda override=None: (_ for _ in ()).throw(RuntimeError("ov")))
    assert len(voice.fingerprint()) == 64


def test_is_sweepable_empty_lesson_cache_and_empty_sweep(monkeypatch: pytest.MonkeyPatch) -> None:
    from flashtap import lessonmodes
    from flashtap.templates import native_body
    from flashtap.templates.families import overlays as ov_fam

    monkeypatch.setattr(ov_fam, "_active_lesson_cache", lambda override=None: ov_fam._LessonPoolCache(()))
    lesson_mode = next(Mode(lessonmodes.value("detail", s)) for s in lessonmodes.skills())
    assert voice._is_sweepable(lesson_mode) is False
    with native_body.use_template_specs({}):
        assert voice.sweep_kinds([0]) == {}


# A template that says what fills it (`every`) must list every line its rounds can say: the voice build no longer
# looks for them by drawing rounds, so a line left out there is a line no clip is made for.

DECLARED = [Mode.SPELL_WORD, Mode.SPELLED_RIGHT]


@pytest.mark.parametrize("mode", DECLARED)
def test_every_line_a_drawn_round_says_is_declared(mode: Mode) -> None:
    with native_body.use_template_specs(syn.synthetic_templates_for_modes(DECLARED)):
        declared = native_body.every_native_round(mode)
        assert declared is not None
        lines = {line for r in declared for line in voice.round_lines(r)}
        drawn = [
            rounds.at_level(mode, level, seed)
            for level in range(len(rounds.TEMPLATES[mode].levels))
            for seed in range(150)
        ]
        drawn += [rounds.generate(mode, c, seed) for c in (rounds.MIN_CHOICES, 4) for seed in range(150)]
        assert {line for r in drawn for line in voice.round_lines(r)} <= lines
        assert voice.sweep_kinds(range(3), range(3))[mode] == lines


def test_a_template_with_spare_tiles_declares_every_letter_that_can_be_spare() -> None:
    specs = syn.synthetic_templates_for_modes([Mode.SPELL_WORD])
    spec = specs[Mode.SPELL_WORD.value]
    generator = spec.generator.model_copy(update={"params": {**spec.generator.params, "spare_tiles": 2}})
    with native_body.use_template_specs({Mode.SPELL_WORD.value: spec.model_copy(update={"generator": generator})}):
        declared = native_body.every_native_round(Mode.SPELL_WORD)
        assert declared is not None
        said = {line for r in declared for line in voice.round_lines(r)}
        drawn = [rounds.at_level(Mode.SPELL_WORD, 0, seed) for seed in range(200)]
        assert {line for r in drawn for line in voice.round_lines(r)} <= said


def test_a_kind_that_declares_nothing_or_rewords_after_is_swept() -> None:
    specs = syn.synthetic_templates_for_modes([Mode.COUNTING, Mode.SPELLED_RIGHT])
    spec = specs[Mode.SPELLED_RIGHT.value]
    generator = spec.generator.model_copy(update={"params": {**spec.generator.params, "use_wording": True}})
    specs = {**specs, Mode.SPELLED_RIGHT.value: spec.model_copy(update={"generator": generator})}
    with native_body.use_template_specs(specs):
        assert native_body.every_native_round(Mode.COUNTING) is None
        assert native_body.every_native_round(Mode.SPELLED_RIGHT) is None
    generator = spec.generator.model_copy(
        update={"params": {**spec.generator.params, "wrong_for": {"letter_missing": "Listen again."}}}
    )
    reworded = {Mode.SPELLED_RIGHT.value: spec.model_copy(update={"generator": generator})}
    with native_body.use_template_specs(reworded):
        assert native_body.every_native_round(Mode.SPELLED_RIGHT) is None
        swept = voice.sweep_kinds(range(100), range(100))[Mode.SPELLED_RIGHT]
        assert any("Listen again." in line for line in swept)
    with native_body.use_template_specs({}):
        assert native_body.every_native_round(Mode.SPELL_WORD) is None


def test_a_templates_filters_are_applied_to_what_it_declares() -> None:
    specs = syn.synthetic_templates_for_modes(DECLARED)
    filtered = {
        kind: spec.model_copy(
            update={
                "generator": spec.generator.model_copy(
                    update={
                        "params": {**spec.generator.params, "not_words": ["cat"], "not_mistakes": ["letter_missing"]}
                    }
                )
            }
        )
        for kind, spec in specs.items()
    }
    for mode in DECLARED:
        with native_body.use_template_specs(filtered):
            declared = native_body.every_native_round(mode)
            assert declared is not None
            made = list(declared)
            assert not any(o.distractor == "letter_missing" for r in made for o in r.options)
            lines = {line for r in made for line in voice.round_lines(r)}
            assert not any(re.search(r"\bcat\b", line) for line in lines)
            drawn = [rounds.at_level(mode, 0, seed) for seed in range(150)]
            assert {line for r in drawn for line in voice.round_lines(r)} <= lines


def test_a_templates_filters_drop_spare_tiles_and_rounds_left_without_a_choice() -> None:
    specs = syn.synthetic_templates_for_modes(DECLARED)

    def declared(kind: Mode, **params: object) -> list[rounds.Round]:
        spec = specs[kind.value]
        generator = spec.generator.model_copy(update={"params": {**spec.generator.params, **params}})
        with native_body.use_template_specs({kind.value: spec.model_copy(update={"generator": generator})}):
            made = native_body.every_native_round(kind)
            assert made is not None
            return list(made)

    spare = [p for r in declared(Mode.SPELL_WORD, spare_tiles=2) for p in r.pieces if p.id.startswith("x")]
    banned = spare[0].word
    kept = declared(Mode.SPELL_WORD, spare_tiles=2, not_words=[banned])
    assert kept
    assert not any(p.word == banned for r in kept for p in r.pieces)
    assert any(p.id.startswith("x") for r in kept for p in r.pieces)

    # A short word has no missing-letter spelling, so banning the other slips leaves it nothing wrong to offer.
    narrowed = declared(Mode.SPELLED_RIGHT, not_mistakes=["swapped_sounds", "letter_doubled", "wrong_vowel"])
    assert narrowed
    assert all(len(r.options) >= 2 for r in narrowed)

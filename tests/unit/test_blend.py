"""Sounds run together (flashtap.blend): a word's clip made from its sounds' clips, each starting when a percentage of
the one before has played, made by the voice build with a real ffmpeg and never sent to the speech service."""

import io
import wave
from pathlib import Path

import pytest
from strata_python.testing import sine_wav

from flashtap import blend, voice


def store_with(tmp_path: Path, *phonemes: str) -> voice.Store:
    store = voice.Store(tmp_path / "voice")
    for p in phonemes:
        store.put(f"/{p}/", sine_wav(0.3), source="recorded", voice="recording")
    return store


def seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as r:
        return r.getnframes() / r.getframerate()


def test_a_blend_line_is_its_sounds_and_a_percentage():
    line = blend.line_of(["k", "æ", "t"], 70)
    assert line == "/k.æ.t@70/"
    assert blend.parse(line) == (["k", "æ", "t"], 70)
    assert voice.segments(f"{line}. Which picture is {line}?") == [line, "Which picture is", line]


@pytest.mark.parametrize("line", ["/k/", "/ʃ/", "Which one?", "/k.æ.t/", "/k.@70/x"])
def test_no_other_line_is_a_blend(line):
    assert blend.parse(line) is None


def test_the_more_the_sounds_overlap_the_shorter_the_word(tmp_path):
    store = store_with(tmp_path, "k", "æ", "t")
    lengths = {}
    for pct in (60, 100, 150):
        clip = blend.make_for(
            store,
            blend.line_of(["k", "æ", "t"], pct),
            put=lambda wav, pct=pct: store.put(f"/b{pct}/", wav, source="generated", voice="blend"),
        )
        lengths[pct] = clip.seconds
    assert lengths[60] < lengths[100] < lengths[150]
    assert lengths[100] == pytest.approx(0.9, abs=0.05)  # three 0.3 s sounds end to end
    assert lengths[60] == pytest.approx(0.3 * 0.6 * 2 + 0.3, abs=0.05)


def test_the_voice_build_makes_a_blend_from_the_sounds_clips_and_asks_the_service_for_nothing(tmp_path):
    store = store_with(tmp_path, "m", "æ", "p")
    line = blend.line_of(["m", "æ", "p"], 70)

    def never(*_a, **_k):
        raise AssertionError("the speech service was asked for a blend")

    built = voice.build(store, [line], speak=never)
    assert built.made == [line]
    assert store.clip(line).voice == "blend"
    again = voice.build(store, [line], speak=never)
    assert again.kept == [line]


def test_a_blend_waits_for_a_sound_with_no_clip_and_is_made_the_next_build(tmp_path):
    store = store_with(tmp_path, "m", "æ")
    line = blend.line_of(["m", "æ", "p"], 70)
    built = voice.build(store, [line], speak=lambda *_a, **_k: pytest.fail("spoken"))
    assert list(built.failed) == [line]
    assert "/p/" in built.failed[line]
    store.put("/p/", sine_wav(0.3), source="recorded", voice="recording")
    assert voice.build(store, [line], speak=lambda *_a, **_k: pytest.fail("spoken")).made == [line]

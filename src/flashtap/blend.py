"""Sounds run together: the clip of a word's sounds said with their ends overlapped (Blend continuous).

Letters and Sounds teaches blending by saying the sounds smoothly, "sssaaat", before saying them separately. The
recordings are one clip per sound (`soundclips.py`), played in a row they leave a gap after every sound, so this makes
one clip per word from them: each sound starts when `percent` of the one before it has played, all mixed. The owner
(2026-12-09) listened to 60 to 80 and found 70 about right, so 70 is the easy end and the percentage is what makes the
round harder: past 100 the sounds are apart again, as in Sound talk (`/docs/phonics-clips.md`).

A blend is a line like a sound's, `/k.æ.t@70/` (the phonemes joined with dots, then the percentage), so every player
that already looks a sound line up in the clips finds it; `voice.build` makes it here from the sounds' own clips, never
from the speech service. The sounds must have clips first (`soundclips.fetch` runs before the voice build).
"""

import re
import tempfile
import wave
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from strata_python import media

if TYPE_CHECKING:  # `voice` makes blends with this module, so it is imported only for its types
    from flashtap import voice

SAMPLE_RATE = 24000
_LINE = re.compile(r"^/([^/@\s]+)@(\d+)/$")


def line_of(phonemes: list[str] | tuple[str, ...], percent: int) -> str:
    """`/k.æ.t@70/`: the sounds of a word and how far each is let play before the next starts."""
    return f"/{'.'.join(phonemes)}@{percent}/"


def parse(line: str) -> tuple[list[str], int] | None:
    """The phonemes and the percentage of a blend line, None for any other line."""
    m = _LINE.match(line)
    if m is None or "." not in m.group(1):
        return None
    return m.group(1).split("."), int(m.group(2))


def _seconds(wav: Path) -> float:
    with wave.open(str(wav)) as r:
        return r.getnframes() / r.getframerate()


def make(sounds: list[Path], percent: int) -> bytes:
    """One WAV from the sounds' WAVs, each starting when `percent` of the one before has played (over 100 leaves a gap
    of the difference), mixed at their own levels and limited so overlapping peaks do not clip."""
    with tempfile.TemporaryDirectory() as tmp:
        inputs: list[str | Path] = []
        graph, labels, at = "", "", 0.0
        for i, path in enumerate(sounds):
            inputs += ["-i", path]
            ms = round(at * 1000)
            graph += f"[{i}:a]adelay={ms}|{ms}[d{i}];"
            labels += f"[d{i}]"
            at += _seconds(path) * percent / 100
        graph += f"{labels}amix=inputs={len(sounds)}:normalize=0,alimiter=limit=0.95[o]"
        out = Path(tmp) / "out.wav"
        media.ffmpeg(
            [
                *inputs,
                "-filter_complex",
                graph,
                "-map",
                "[o]",
                "-ac",
                "1",
                "-ar",
                str(SAMPLE_RATE),
                "-c:a",
                "pcm_s16le",
                out,
            ]
        )
        return out.read_bytes()


def make_for(store: "voice.Store", line: str, *, put: "Callable[[bytes], voice.Clip]") -> "voice.Clip":
    """Make a blend line's clip from the store's clips of its sounds; ValueError when a sound has none yet."""
    parsed = parse(line)
    if parsed is None:
        raise ValueError(f"not a blend line: {line}")
    phonemes, percent = parsed
    have = store.read().clips
    paths: list[Path] = []
    for p in phonemes:
        clip = have.get(f"/{p}/")
        if clip is None:
            raise ValueError(f"no clip of /{p}/ yet")
        paths.append(store.root / clip.file)
    return put(make(paths, percent))

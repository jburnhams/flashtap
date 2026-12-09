"""Phonics sound clips from recordings: the sounds are fetched, not made.

A voice made by a model cannot say a phonics sound alone (a consonant comes out with a vowel after it, a vowel is
wrong in a different way), so every sound of the inventory is a recording of the sound itself (the owner, 2026-12-08:
"we will instead use recordings"). The set is the British English isolation clips of
[xiaozhah/phoneme_audio](https://github.com/xiaozhah/phoneme_audio), one MP3 per sound named by its IPA symbol
(`audio/<ipa>_isolation.mp3`). It chose that set over PhonicsFun (Google text-to-speech saying "buh") and
learn-letters (fewer sounds, no IPA names): `docs/phonics-clips.md`.

- **Where they live**: fetched at server start (`jobs.SOUNDS_FETCH`, or `flashtap voice sounds` by hand) into the voice
  folder (`voice.Store.put`, source `recorded`, voice `phoneme_audio`), never in git: the repo is public and the
  recordings are the dictionary publisher's, not ours.
- **Only what is missing**: a sound with a recording, whoever made it (that set earlier, or a person on the Sounds
  screen), is left alone, so a grown-up's own recording always wins and a second run downloads nothing. A made clip is
  replaced, because it is what this exists to get rid of.
- **Pinned**: `REF` is a commit, so a change upstream never changes what a deploy fetches.
- **Made to blend**: each clip is trimmed of the silence at both ends (the files carry about 0.3 s after the sound,
  which would put a gap between sounds said in a row), made mono at the voice's sample rate, and scaled to one peak
  level (their loudness differs by 20 dB between /m/ and /θ/).
- **Two sounds, one grapheme**: x is /ks/ and qu /kw/, which the set has no file for; they are the two clips joined.
"""

import array
import io
import os
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from strata_python import media
from strata_python.http import Http

from flashtap import lexicon, voice

REPO = "xiaozhah/phoneme_audio"
REF = "8729b390d19e8f2bb6da5d6624fa6253e50e66f9"  # the commit the clips are fetched at
BASE_URL = f"https://raw.githubusercontent.com/{REPO}/{REF}/audio"
VOICE = "phoneme_audio"
SAMPLE_RATE = 24000  # Kokoro's, so a fetched sound and a made word are played alike
PEAK = 0.8  # of full scale, for every sound
MAX_GAIN = 30.0  # a clip that is almost silent is not turned into noise
# the symbols this inventory writes differently from the file names (the set writes the stop as a plain g)
_FILE = {"\u0261": "g"}
_PAIRS = {"ks": ("k", "s"), "kw": ("k", "w")}
_TRIM = (
    "silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,areverse,"
    "silenceremove=start_periods=1:start_threshold=-45dB:detection=peak,areverse"
)


def phonemes() -> list[str]:
    """Every sound of the inventory, once, in its order."""
    return list(dict.fromkeys(g.phoneme for g in lexicon.words().gpcs))


def files_for(phoneme: str) -> list[str]:
    """The file names (without `_isolation.mp3`) whose clips make `phoneme`, joined in order."""
    if phoneme in _PAIRS:
        return [_FILE.get(p, p) for p in _PAIRS[phoneme]]
    return [_FILE.get(phoneme, phoneme)]


def url_of(name: str, base: str = BASE_URL) -> str:
    return f"{base}/{quote(name)}_isolation.mp3"


def missing(store: voice.Store) -> list[str]:
    """The sounds (as lines, `/ʃ/`) with no recording yet."""
    have = store.read().clips
    return [f"/{p}/" for p in phonemes() if (c := have.get(f"/{p}/")) is None or c.source != "recorded"]


def render(mp3s: list[bytes]) -> bytes:
    """One WAV from the MP3s, each trimmed at both ends, joined in order, mono, `SAMPLE_RATE`, at the common peak."""
    with tempfile.TemporaryDirectory() as tmp:
        inputs: list[str | Path] = []
        for i, data in enumerate(mp3s):
            path = Path(tmp) / f"{i}.mp3"
            path.write_bytes(data)
            inputs += ["-i", path]
        graph = ";".join(f"[{i}:a]{_TRIM}[t{i}]" for i in range(len(mp3s)))
        joined = "".join(f"[t{i}]" for i in range(len(mp3s)))
        graph += f";{joined}concat=n={len(mp3s)}:v=0:a=1[o]"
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
        return _peak(out.read_bytes())


def _peak(wav: bytes) -> bytes:
    with wave.open(io.BytesIO(wav)) as r:
        params, frames = r.getparams(), r.readframes(r.getnframes())
    samples = array.array("h")
    samples.frombytes(frames)
    top = max((abs(s) for s in samples), default=0)
    if not top:
        raise ValueError("the clip is silent")
    gain = min(PEAK * 32767 / top, MAX_GAIN)
    scaled = array.array("h", (max(-32768, min(32767, round(s * gain))) for s in samples))
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams(params)
        w.writeframes(scaled.tobytes())
    return out.getvalue()


def _replaceable(clip: voice.Clip) -> bool:
    """A made clip, or an earlier fetch, is replaced; a person's recording, saved while the clips downloaded, is not."""
    return clip.source != "recorded" or clip.voice == VOICE


@dataclass
class Fetched:
    made: list[str] = field(default_factory=lambda: [])  # sounds recorded now
    failed: dict[str, str] = field(default_factory=lambda: {})  # sound -> why


def fetch(store: voice.Store, *, base: str | None = None, http: Http | None = None) -> Fetched:
    """Fetch, make and keep the clip of every sound that has no recording; one that fails is named and the rest go on."""
    base = base or os.environ.get("FLASHTAP_SOUNDS_URL") or BASE_URL  # a mirror, or a test's server
    client = http or Http("flashtap sound clips", min_interval=0.0)
    result = Fetched()
    for line in missing(store):
        phoneme = line.strip("/")
        try:
            parts: list[bytes] = []
            for name in files_for(phoneme):
                parts.append(client.get(url_of(name, base)).raise_for_status().body)
            store.put(line, render(parts), source="recorded", voice=VOICE, replaces=_replaceable)
            result.made.append(line)
        except (OSError, ValueError, RuntimeError) as e:  # HttpError and MediaError are RuntimeErrors
            result.failed[line] = str(e)
    return result

"""Words that start the same, and the two sounds of oo (0.75.0): two earliest-band skills with no round
(`literacy.phonological.alliteration`, L0.3, in the packs with no kind; `literacy.gpc.oo_two_sounds`, L0.4, **new**).
Both are heard and tapped over pictures, so neither asks the learner to read. (Odd one out by start and Same start are
spec files now: `src/flashtap/specs/odd_start.toml`, `same_start.toml`, drawn by `flashtap/specs.py`; Same first sound
likewise.)

- **Odd one out by start** (`select_one`): three or four pictures said in turn, all but one starting with the same
  sound, and the learner taps the one that starts differently (the research's `rhyme_and_alliteration_ear`). The ones
  that start alike are the wrong tiles (`SAME_START`). Steps: three pictures; four; four with the odd one starting with a
  sound close to the others' (a /p/ among /b/s). Its held-out form is **Same start**, the first-sound kind the other
  way round (find the picture that starts like the one shown).
- **Long or short oo** (`audio_respond`): the sound /uː/ (moon) or /ʊ/ (book) alone, and the learner taps a picture
  whose word has that oo (`short_and_long_vowels`). Steps: one picture with the sound, one without any oo; then the
  other oo sound beside it; then pictures that all have oo. Its held-out form is **Same oo**: a picture is shown, its
  word said, and the learner taps the one whose oo sounds the same.
"""

import random
from functools import cache

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.lexicon import Thing
from flashtap.templates.domains.choose import sound_token
from flashtap.templates.domains.phonics import picture_options

START_MOST = 4
YOUNG = 6.0  # the oldest age of a sound word in these earliest-band kinds
SIMILAR = 1  # `top` for Odd one out by start: the odd one starts with a sound close to the others'
LONG_OO, SHORT_OO = "uː", "ʊ"
OO_MOST = 3
# `top` for Long or short oo: how much beside the right picture is oo (0: none, 1: one other-sound oo, 2: all oo).
OO_NONE, OO_ONE, OO_ALL = 0, 1, 2


def starters() -> tuple[Thing, ...]:
    words = lexicon.words()
    own = tuple(t for t in words.everything if t.onset is not None and t.category != "shapes")
    return own + tuple(t for t in words.sounding if t.age <= YOUNG)


@cache
def _oo_words() -> tuple[tuple[Thing, ...], tuple[Thing, ...]]:
    """The words with an oo, long (moon) and short (book): every word, the later ones too, since a picture is all the
    round asks for."""
    long: list[Thing] = []
    short: list[Thing] = []
    for t in lexicon.words().all:
        for g in t.sounds:
            if g.grapheme == "oo":
                (long if g.phoneme == LONG_OO else short).append(t)
    return tuple(sorted(long, key=lambda t: t.id)), tuple(sorted(short, key=lambda t: t.id))


def oo_sound(rng: random.Random, choices: int, top: int | None = None) -> Body:
    longs, shorts = _oo_words()
    way = OO_ALL if top is None else top
    want_long = rng.random() < 0.5
    right_pool, other_pool = (longs, shorts) if want_long else (shorts, longs)
    answer = rng.choice(right_pool)
    sound = LONG_OO if want_long else SHORT_OO
    wanted = min(choices, OO_MOST) - 1
    wrong: list[tuple[Thing, str]] = []
    if way >= OO_ONE:
        wrong += [
            (t, dx.SAME_VOWEL) for t in rng.sample(other_pool, min(wanted if way == OO_ALL else 1, len(other_pool)))
        ]
    plain = sorted(
        (t for t in lexicon.words().decodable if all(g.grapheme != "oo" for g in t.sounds)), key=lambda t: t.id
    )
    wrong += [(t, dx.RANDOM) for t in rng.sample(plain, wanted - len(wrong))]
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    token = sound_token(sound)
    return Body(
        prompt="Listen, then tap the picture with that sound.",
        say=f"Find the sound {token} {token} {token}. Tap the picture with {token} in it.",
        hear=token,
        show="noto:speaker-high-volume",  # speaker
        options=picture_options(shown, answer, f"Yes! {answer.word} has that sound."),
        answer=answer.id,
    )


def same_oo(rng: random.Random, choices: int) -> Body:
    """Transfer for Long or short oo: a picture and the one whose oo sounds the same, beside one whose oo does not."""
    longs, shorts = _oo_words()
    pool, other = (longs, shorts) if rng.random() < 0.5 else (shorts, longs)
    cue, answer = rng.sample(pool, 2)
    wrong = rng.sample(other, min(choices, OO_MOST) - 1)
    shown = [(answer, ""), *((t, dx.SAME_VOWEL) for t in wrong)]
    rng.shuffle(shown)
    return Body(
        prompt=f"Which one has the same oo as {cue.word}?",
        say=f"{cue.label}. Which one has the same oo sound as {cue.word}?",
        show=cue.picture,
        options=picture_options(shown, answer, f"Yes! {answer.label} and {cue.word} have the same oo."),
        answer=answer.id,
        read_aloud=True,
        say_on_hover=True,
    )

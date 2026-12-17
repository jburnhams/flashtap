"""Words that start the same, and the two sounds of oo (0.75.0): two earliest-band skills with no round
(`literacy.phonological.alliteration`, L0.3, in the packs with no kind; `literacy.gpc.oo_two_sounds`, L0.4, **new**).
Both are heard and tapped over pictures, so neither asks the learner to read.

- **Odd one out by start** (`select_one`): three or four pictures said in turn, all but one starting with the same
  sound, and the learner taps the one that starts differently (the research's `rhyme_and_alliteration_ear`). The ones
  that start alike are the wrong tiles (`SAME_START`). Steps: three pictures; four; four with the odd one starting with a
  sound close to the others' (a /p/ among /b/s). Its held-out form is **Same start**, the first-sound kind the other
  way round (find the picture that starts like the one shown).
- **Long or short oo** (`audio_respond`): the sound /uː/ (moon) or /ʊ/ (book) alone, and the learner taps a picture
  whose word has that oo (`short_and_long_vowels`). Steps: one picture with the sound, one without any oo; then the
  other oo sound beside it; then pictures that all have oo. Its held-out form is **Same oo**: a picture is shown and the
  learner taps the one whose oo sounds the same.
"""

import random
from functools import cache

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.kinds.choose import sound_token
from flashtap.kinds.phonics import picture_options
from flashtap.lexicon import Thing

START_MOST = 4
SIMILAR = 1  # `top` for Odd one out by start: the odd one starts with a sound close to the others'
LONG_OO, SHORT_OO = "uː", "ʊ"
OO_MOST = 3
# `top` for Long or short oo: how much beside the right picture is oo (0: none, 1: one other-sound oo, 2: all oo).
OO_NONE, OO_ONE, OO_ALL = 0, 1, 2


def _starters() -> tuple[Thing, ...]:
    return tuple(t for t in lexicon.words().everything if t.onset is not None and t.category != "shapes")


def odd_start(rng: random.Random, choices: int, top: int | None = None) -> Body:
    words = _starters()
    by_sound: dict[str, list[Thing]] = {}
    for t in words:
        if t.onset:
            by_sound.setdefault(t.onset.phoneme, []).append(t)
    shared = 2 if choices < 3 else min(choices, START_MOST) - 1  # with two to pick from, one of the pair is the cue
    sound = rng.choice(sorted(p for p, ts in by_sound.items() if len(ts) >= shared))
    same = rng.sample(by_sound[sound], shared)
    others = sorted((t for t in words if t.onset and not t.starts_with(sound)), key=lambda t: t.id)
    close = [t for t in others if t.onset and t.onset.phoneme in dx.phonological_neighbours(sound)]
    odd = rng.choice(close if top == SIMILAR and close else others)
    given = same[0] if choices < 3 else None
    shown = [(odd, ""), *((t, dx.SAME_START) for t in same if t is not given)]
    rng.shuffle(shown)
    options = picture_options(shown, odd, f"Yes! {odd.word} starts with a different sound.")
    for option, (t, _) in zip(options, shown, strict=True):
        if not option.correct:  # it starts like its pair: say so, so a miss names what to listen for
            mate = given if given else next(m for m in same if m is not t)
            option.feedback = f"No, {t.word} and {mate.word} start the same. Find the one that starts differently."
    return Body(
        prompt=f"Which one starts differently from {given.word}?"
        if given
        else "Which one starts with a different sound?",
        say=f"Which one starts differently from {given.word}? {given.word}."
        if given
        else "Listen to how each one starts. Two of them start the same. Which one starts with a different sound?"
        if shared == 2
        else "Listen to how each one starts. Which one starts with a different sound?",
        show=given.picture if given else "noto:musical-note",  # the word to compare, or a musical note
        options=options,
        answer=odd.id,
        read_aloud=True,
        say_on_hover=True,
    )


def same_start(rng: random.Random, choices: int) -> Body:
    """Transfer for Odd one out by start: the picture shown and the one that starts the same way, none of the letters."""
    words = _starters()
    by_sound: dict[str, list[Thing]] = {}
    for t in words:
        if t.onset:
            by_sound.setdefault(t.onset.phoneme, []).append(t)
    sound = rng.choice(sorted(p for p, ts in by_sound.items() if len(ts) >= 2))
    cue, answer = rng.sample(by_sound[sound], 2)
    wrong = rng.sample(
        sorted((t for t in words if t.onset and not t.starts_with(sound)), key=lambda t: t.id),
        min(choices, START_MOST) - 1,
    )
    shown = [(answer, ""), *((t, dx.RANDOM) for t in wrong)]
    rng.shuffle(shown)
    return Body(
        prompt=f"Which one starts like {cue.word}?",
        say=f"{cue.label}. Which one starts like {cue.word}?",
        show=cue.picture,
        options=picture_options(shown, answer, f"Yes! {answer.label} and {cue.word} start the same."),
        answer=answer.id,
        read_aloud=True,
        say_on_hover=True,
    )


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

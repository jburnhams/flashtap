"""The two sounds of th (0.77.0): `literacy.gpc.th_voiced_unvoiced` (L0.4, **new**), heard and tapped over pictures.

- **Breathy or voiced th** (`audio_respond`): the sound /θ/ (thumb) or /ð/ (feather) alone, and the learner taps a picture
  whose word has that th (`th_voiced_unvoiced`). Steps: one picture with the sound, none with any th; then the other th
  sound beside it; then pictures that all have th. Its held-out form is **Same th**: a picture is shown and the learner
  taps the one whose th sounds the same.

The words are every pack word with a th in its sounds, or starting with th (`onset`), later words too, since a picture is
all the round asks for. The voiced th is the rarer one (feather, weather), so the sound is chosen first and the answer
drawn from its words, which keeps the two sounds equally likely however many words each has.
"""

import random
from functools import cache

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.lexicon import Thing
from flashtap.templates.domains.choose import sound_token
from flashtap.templates.domains.phonics import picture_options

BREATHY, VOICED = "θ", "ð"
MOST = 3
# `top` for Breathy or voiced th: how much beside the right picture is th (0: none, 1: one other-sound th, 2: all th).
NONE, ONE, ALL = 0, 1, 2


@cache
def _th_words() -> tuple[tuple[Thing, ...], tuple[Thing, ...]]:
    """The words with a th, breathy (thumb) and voiced (feather)."""
    breathy: list[Thing] = []
    voiced: list[Thing] = []
    seen: set[str] = set()
    for t in lexicon.words().all:
        if t.word in seen:  # a word held both as a picture word and as a sound word is one choice
            continue
        seen.add(t.word)
        sounds = t.sounds or ((t.onset,) if t.onset else ())
        for g in sounds:
            if g.grapheme == "th":
                (breathy if g.phoneme == BREATHY else voiced).append(t)
    return tuple(sorted(breathy, key=lambda t: t.id)), tuple(sorted(voiced, key=lambda t: t.id))


def _th_like(t: Thing, breathy: bool) -> str:
    """ "the th in thin": an everyday word with that th, never the word it is being said about."""
    first, second = ("thin", "thumb") if breathy else ("this", "that")
    return f"the th in {second if t.word == first else first}"


def th_sound(rng: random.Random, choices: int, top: int | None = None) -> Body:
    breathy, voiced = _th_words()
    way = ALL if top is None else top
    want_breathy = rng.random() < 0.5
    right_pool, other_pool = (breathy, voiced) if want_breathy else (voiced, breathy)
    answer = rng.choice(right_pool)
    sound = BREATHY if want_breathy else VOICED
    wanted = min(choices, MOST) - 1
    wrong: list[tuple[Thing, str]] = []
    if way >= ONE:
        wrong += [(t, dx.OTHER_TH) for t in rng.sample(other_pool, min(wanted if way == ALL else 1, len(other_pool)))]
    taken = {t.word for t in (*breathy, *voiced)}
    # Two words can share a picture ("man" and "father"): a plain word never brings a th word's picture, or another's.
    used = {t.picture for t in (*breathy, *voiced)}
    by_picture: dict[str, Thing] = {}
    for t in sorted(lexicon.words().decodable, key=lambda t: t.id):
        if t.word not in taken and t.picture not in used:
            by_picture.setdefault(t.picture, t)
    plain = list(by_picture.values())
    wrong += [(t, dx.RANDOM) for t in rng.sample(plain, wanted - len(wrong))]
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    token = sound_token(sound)
    others = {t.word for t in other_pool}

    def contrast(t: Thing) -> str:
        if t.word not in others:  # a picture with no th at all
            return f"No, that's {t.a}."
        return f"No, {t.word} has {_th_like(t, not want_breathy)}. Listen for {_th_like(t, want_breathy)}."

    return Body(
        prompt="Listen, then tap the picture with that sound.",
        say=f"Find the sound {token} {token} {token}. Tap the picture with {token} in it.",
        hear=token,
        show="noto:speaker-high-volume",  # speaker
        options=picture_options(shown, answer, f"Yes! {answer.word} has that sound.", contrast),
        answer=answer.id,
    )


def same_th(rng: random.Random, choices: int) -> Body:
    """Transfer for Breathy or voiced th: a picture and the one whose th sounds the same, beside one whose th does not."""
    breathy, voiced = _th_words()
    pool, other = (breathy, voiced) if rng.random() < 0.5 else (voiced, breathy)
    cue, answer = rng.sample(pool, 2)
    wrong = rng.sample(other, min(choices, MOST) - 1)
    breathy_cue = cue in breathy

    def contrast(t: Thing) -> str:
        return f"No, {t.word} has {_th_like(t, not breathy_cue)}, {cue.word} {_th_like(cue, breathy_cue)}."

    shown = [(answer, ""), *((t, dx.OTHER_TH) for t in wrong)]
    rng.shuffle(shown)
    return Body(
        prompt=f"Which one has the same th as {cue.word}?",
        say=f"{cue.label}. Which one has the same th sound as {cue.word}?",
        show=cue.picture,
        options=picture_options(shown, answer, f"Yes! {answer.label} and {cue.word} have the same th.", contrast),
        answer=answer.id,
        read_aloud=True,
        say_on_hover=True,
    )

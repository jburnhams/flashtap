"""Words that end in er (0.76.0): `literacy.gpc.schwa_er` (L0.4), read as a short, weak /ə/ (ruler, scooter, hamster).

- **Read the er word** (`select_one`): the word is printed, never said, and the learner taps its picture. Every wrong
  picture is another er word, so the ending is no clue and the sounds before it have to be read. Steps: two, three, four
  pictures.
- **Er word for the picture** (held out): the picture is given and its printed word found among er words and, from
  three on, one like it that does not end in er.

The words are the pack's segmented ones whose last sound is the grapheme er (`Lexicon.segmented`), later words too, as in
Phase 4's cluster kinds (`kinds/phase4.py`, whose look-alike wrong pictures this reuses).
"""

import random
from functools import cache

from flashtap.kinds import Body
from flashtap.lexicon import Thing, words
from flashtap.templates.domains.phase4 import _look_alikes, _word_for_picture  # pyright: ignore[reportPrivateUsage]
from flashtap.templates.domains.phonics import MOST, nearest, picture_options


@cache
def er_words() -> tuple[Thing, ...]:
    return tuple(t for t in words().segmented if t.sounds and t.sounds[-1].grapheme == "er")


def read_er_word(rng: random.Random, choices: int) -> Body:
    pool = er_words()
    answer = rng.choice(pool)
    return Body(
        prompt="Read the word, then tap its picture.",  # printed and never said: reading it is the skill
        show=answer.word,
        options=picture_options(_look_alikes(rng, answer, min(choices, MOST), pool), answer, f"Yes! {answer.word}."),
        answer=answer.id,
    )


def er_word_for_picture(rng: random.Random, choices: int) -> Body:
    """From three words on, one wrong word is spelt like the answer and does not end in er (scarf for scooter), so the
    ending is read too; the rest end in er, so it is never enough."""
    pool = er_words()
    answer = rng.choice(pool)
    n = min(choices, MOST)
    others = [t for t in words().segmented if t not in pool]
    if n < 3 or not others:
        return _word_for_picture(answer, _look_alikes(rng, answer, n, pool))
    shown = [*_look_alikes(rng, answer, n - 1, pool), nearest(rng, answer, others)[0]]
    rng.shuffle(shown)
    return _word_for_picture(answer, shown)

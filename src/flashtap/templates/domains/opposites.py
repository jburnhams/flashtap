"""Opposites (0.58.0): `english.oral.word_categories_opposites` at L0.4, a spoken word and pictures, no reading. Hear
"What is the opposite of cold?" (the word's own picture is shown at first) and tap the picture of its opposite. Six pairs
have pictures in the catalogue: hot and cold, big and small, fast and slow, day and night, wet and dry, open and closed
(an umbrella, a book); the research's skill also covers sorting words into groups, which is a later form.

- **Opposite of** (`select_one`): the word spoken and its picture shown above two to four pictures. A wrong tile is a
  picture from another pair, never the other open-and-closed thing (a closed book beside an open umbrella is also an
  opposite of open, so it is never a wrong tile).
- **Which is the opposite** (`select_one`, held out): the word only, with no picture shown, so the word alone has to
  carry the opposite.

Every line is one of twelve words and the six pairs' answers, so the voice has a short, fixed list.
"""

import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Option

MOST = 4

# (group, word, picture, opposite word, opposite picture): each pair listed both ways round below.
_PAIRS = (
    ("temperature", "hot", "noto:fire", "cold", "noto:snowflake"),
    ("size", "big", "noto:elephant", "small", "noto:mouse"),
    ("speed", "fast", "noto:rabbit", "slow", "noto:snail"),
    ("time", "day", "noto:sun", "night", "noto:night-with-stars"),
    ("water", "wet", "noto:droplet", "dry", "noto:desert"),
    ("umbrella", "open", "noto:umbrella", "closed", "noto:closed-umbrella"),
    ("book", "open", "noto:open-book", "closed", "noto:closed-book"),
)
# word, picture, the opposite's word, its picture, and the group the pair belongs to (open and closed are two groups
# whose words are the same: every one of them is an opposite of the other word).
CASES = tuple(c for g, a, pa, b, pb in _PAIRS for c in ((g, a, pa, b, pb), (g, b, pb, a, pa)))


def _opposite(rng: random.Random, choices: int, shown: bool) -> Body:
    group, word, picture, other, other_picture = rng.choice(CASES)
    # the pictures to pick wrong ones from, one to a word, from the other pairs: never a picture whose word is also the
    # opposite of this one (a closed book beside an open umbrella)
    pool = {c[1]: c[2] for c in CASES if c[0] != group and c[1] not in (word, other)}
    slips = [((picture, word), dx.SAME_AS_SHOWN)] if choices >= 3 else []  # the word itself tapped for its opposite
    wrong = dx.fill(rng, min(choices, MOST) - 1, slips, [(p, w) for w, p in pool.items()], set())
    tiles = [(other_picture, other, ""), *((p, w, why) for (p, w), why in wrong)]
    rng.shuffle(tiles)
    said = f"{other.capitalize()} is the opposite of {word}."
    return Body(
        # Held out, the word is only heard: printed, it is one more word to read and the picture is not there to help.
        prompt=f"What is the opposite of {word}?" if shown else "Listen, then tap the opposite.",
        say=f"What is the opposite of {word}?",
        show=picture if shown else "",
        options=[
            Option(
                id=f"o{i}",
                picture=p,
                word=w,
                caption=w,  # the word under its picture, said on hover: a picture alone (an elephant, a rabbit) names no word
                correct=p == other_picture,
                feedback=f"Yes! {said}" if p == other_picture else f"No, that is {w}.",
                distractor=why,
                reveal=said if p == other_picture else "",
            )
            for i, (p, w, why) in enumerate(tiles)
        ],
        answer=f"o{[p for p, _, _ in tiles].index(other_picture)}",
    )


def opposite_of(rng: random.Random, choices: int) -> Body:
    return _opposite(rng, choices, True)


def opposite_heard(rng: random.Random, choices: int) -> Body:
    """Transfer for Opposite of: the word alone, no picture of it."""
    return _opposite(rng, choices, False)

"""The kinds answered by an arrangement: pieces put into places, checked when the learner says they are done.

How the answer is written (`Place.takes` and `holds`) is in `flashtap.mechanics`. `choices` is how many pieces (or
pairs) the round lays out, clamped to what each kind can use; Give and Order also take `top`, the largest number of a
step of difficulty (`rounds.Level`; None keeps the fixed range they had before steps):

- **Give** (`give_n`): "Put 4 apples in the basket", from a pile with more than 4. The basket takes every apple and
  holds 4, so any 4 are right and 5 is not: stopping at the number is the skill (`maths.cardinality.give_n`).
- **Order** (`sequence`): three to five different numerals into first, second... places, smallest first.
- **Capitals** (`match_pairs`): each small letter onto its capital. The letters are chosen so that look-alikes (b and
  d, m and w) meet in one round when they can, since telling them apart is what is being practised. One small
  letter more than there are capitals, or the last pair would answer itself.
- **Sort by sound** (`sort`): pictures into two groups by their first sound, each group a letter. The two letters
  always stand for different sounds (never c and k), so every picture has one place.
"""

import random
from dataclasses import replace

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.mechanics import InvalidRound, Piece, Place, looks_solved

GIVE_MOST = 5  # the asked-for number: up to five, the range `maths.cardinality.give_n` starts with
PILE_MOST = 10


def give(rng: random.Random, choices: int, top: int | None = None, *, least: int | None = None) -> Body:
    """`top` is the most that may be asked for (`GIVE_MOST` without a step) and `least` the fewest; the pile grows to two
    more than `top`."""
    most = GIVE_MOST if top is None else top
    thing = rng.choice(lexicon.words().countable)
    n = rng.randint(1 if least is None else least, most)
    pile = min(
        max(PILE_MOST, most + 2), max(n + 2, choices + 1)
    )  # always more than asked for, so "all of them" is never the answer
    pieces = [Piece(id=f"{thing.id}{i + 1}", picture=thing.picture, word=thing.word) for i in range(pile)]
    many = thing.word if n == 1 else thing.many
    return Body(
        prompt=f"Put {n} {many} in the basket.",
        pieces=pieces,
        places=[Place(id="basket", picture="noto:basket", word="the basket", takes=[p.id for p in pieces], holds=n)],
        done_feedback=f"Yes! There {'is' if n == 1 else 'are'} {n} {many} in the basket.",
    )


ORDINALS = ("first", "second", "third", "fourth", "fifth")
ORDER_RANGE = (0, 10)
ZERO_ONE_IN = 1 / 8  # the share of Order rounds that may include 0


def order(rng: random.Random, choices: int, top: int | None = None) -> Body:
    low, high = ORDER_RANGE if top is None else (0, top)
    if (
        rng.random() >= ZERO_ONE_IN
    ):  # zero is a special case a learner can place first without comparing: only now and then
        low += 1
    k = max(3, min(len(ORDINALS), choices))
    numbers = sorted(rng.sample(range(low, high + 1), k))
    pieces = [Piece(id=f"n{n}", picture=str(n), word=str(n)) for n in numbers]
    rng.shuffle(pieces)
    return Body(
        prompt="Put the numbers in order, smallest first.",
        pieces=pieces,
        places=[
            Place(id=w, picture="", word=w, takes=[f"n{n}"], holds=1) for w, n in zip(ORDINALS, numbers, strict=False)
        ],
        done_feedback=f"Yes! {', '.join(map(str, numbers[:-1]))} and {numbers[-1]}.",
    )


PAIRS = (2, 5)


def capitals(rng: random.Random, choices: int) -> Body:
    k = max(PAIRS[0], min(PAIRS[1], choices))
    alphabet = sorted({g.grapheme for g in lexicon.words().letters})
    first = rng.choice(alphabet)
    look = [(g, dx.CONFUSABLE_GRAPHEME) for g in dx.confusable_graphemes(first) if g in alphabet]
    drawn = [first, *(g for g, _ in dx.fill(rng, k, look, alphabet, {first}))]
    spare, chosen = drawn[-1], drawn[:-1]  # one letter too many, so the last pair is still a choice
    rng.shuffle(chosen)
    pieces = [Piece(id=f"small_{g}", picture=g, word=f"small {g}") for g in [*chosen, spare]]
    rng.shuffle(pieces)
    places = [
        Place(id=f"capital_{g}", picture=g.upper(), word=f"capital {g.upper()}", takes=[f"small_{g}"], holds=1)
        for g in chosen
    ]
    # The spare would otherwise hide that the matching letters read in the capitals' order.
    while looks_solved([p for p in pieces if p.id != f"small_{spare}"], places):
        rng.shuffle(pieces)
    return Body(
        prompt="Give each capital its small letter.",
        pieces=pieces,
        places=places,
        done_feedback="Yes! Each capital has its small letter.",
    )


SORT_PIECES = (4, 6)  # two groups of two or three


def sort_sounds(rng: random.Random, choices: int) -> Body:
    words = lexicon.words()
    total = max(SORT_PIECES[0], min(SORT_PIECES[1], choices))
    by_sound: dict[str, list[lexicon.Thing]] = {}
    for t in words.sound_words:
        if t.onset and not t.ambiguous:  # a picture with two first sounds could go in either pile
            by_sound.setdefault(t.onset.phoneme, []).append(t)
    # Group by sound, then show each group as the letter its pictures share: a sound spelt two ways (c and k) has
    # words under both, so keep only the sounds whose pictures all start with one letter.
    groups = {
        p: ts
        for p, ts in by_sound.items()
        if len(ts) >= total // 2 + total % 2 and len({t.onset.grapheme for t in ts if t.onset}) == 1
    }
    a, b = rng.sample(sorted(groups), 2)
    sizes = (total - total // 2, total // 2)
    sides = [(p, rng.sample(groups[p], n)) for p, n in zip((a, b), sizes, strict=True)]
    pieces = [Piece(id=t.id, picture=t.picture, word=t.word) for _, ts in sides for t in ts]
    rng.shuffle(pieces)
    places: list[Place] = []
    for _, ts in sides:
        onset = ts[0].onset
        if onset is None:  # sound_words all have a one-letter onset
            raise InvalidRound(f"sort_sounds: {ts[0].id} has no first sound")
        letter = onset.grapheme
        places.append(Place(id=f"sound_{letter}", picture=letter, word=letter, takes=[t.id for t in ts], holds=len(ts)))
    return Body(
        prompt="Put each picture with the letter it starts with.",
        say="Put each picture with the letter it starts with. Say the word, and listen for its first sound.",
        pieces=pieces,
        places=places,
        done_feedback="Yes! Every picture is with its first sound.",
    )


# Transfer kinds (0.13.0), held out of practice (`rounds.Template.held_out`): a skill another kind practises, asked in
# another form. Three are a box that takes every piece of one kind and holds them all, so leaving one out is as wrong
# as putting a wrong one in: the learner has to judge every piece, not find one.

BOX = "\U0001f4e6"  # a parcel box
BOX_PIECES = (3, 6)


def _boxed(
    rng: random.Random,
    choices: int,
    fits: list[lexicon.Thing],
    rest: list[lexicon.Thing],
    most: int | None = None,
) -> tuple[list[lexicon.Thing], list[lexicon.Thing]]:
    """Some of `fits` (at least one, at most `most`, never all the pieces) and enough of `rest` to make the round's number of pieces."""
    total = max(BOX_PIECES[0], min(BOX_PIECES[1], choices))
    inside = rng.sample(fits, rng.randint(1, min(len(fits), total - 1, total if most is None else max(1, most))))
    outside = rng.sample(rest, min(len(rest), total - len(inside)))
    return inside, outside


def _box_round(
    rng: random.Random,
    prompt: str,
    inside: list[lexicon.Thing],
    outside: list[lexicon.Thing],
    done: str,
    picture: str = BOX,
    miss: str = "",
) -> Body:
    pieces = [Piece(id=t.id, picture=t.picture, word=t.word) for t in (*inside, *outside)]
    rng.shuffle(pieces)
    return Body(
        prompt=prompt,
        pieces=pieces,
        places=[Place(id="box", picture=picture, word="the box", takes=[t.id for t in inside], holds=len(inside))],
        done_feedback=done,
        miss=miss,
    )


def colour_box(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Every shape of the named colour into the box: the colour word picks out several things of different shapes,
    where Colours asks for the one shape of that colour. `top` is the most there are to find: 1 for a first step, which
    asks for one thing and says "the red shape"."""
    # A white shape is drawn in greys to show on the page, and nobody is wrong to call it grey.
    shapes = [t for t in lexicon.words().shapes if t.colour != "white"]
    colour = rng.choice(sorted({t.colour for t in shapes if t.colour}))
    inside, outside = _boxed(
        rng, choices, [t for t in shapes if t.colour == colour], [t for t in shapes if t.colour != colour], top
    )
    one = top is not None and top <= 1  # there is always at least one
    which = "the" if one else "every"
    done = f"Yes! {which.capitalize()} {colour} shape is in the box."
    body = _box_round(rng, f"Put {which} {colour} shape in the box.", inside, outside, done)
    # The colour is said and not printed: the round is about knowing the colour's name, not reading it.
    return replace(
        body,
        prompt=f"Listen, then put the {'shape' if one else 'shapes'} in the box.",
        say=body.prompt,
        hear=body.prompt,
    )


def shape_box(rng: random.Random, choices: int) -> Body:
    """Every shape of the named kind into the box, whatever its colour: Shapes names a coloured shape and shows it, so
    it can be answered by matching the picture; here a circle has to be known as a circle in every colour."""
    shapes = list(lexicon.words().shapes)
    kind = rng.choice(sorted({t.shape for t in shapes if t.shape}))
    inside, outside = _boxed(
        rng, choices, [t for t in shapes if t.shape == kind], [t for t in shapes if t.shape != kind]
    )
    return _box_round(rng, f"Put every {kind} in the box.", inside, outside, f"Yes! Every {kind} is in the box.")


def letter_box(rng: random.Random, choices: int) -> Body:
    """Every picture that starts with the letter into its box. A picture whose first sound is the letter's but spelt
    another way (a kite for c) is never a piece: it would be neither right in the box nor right out of it."""
    words = lexicon.words().sound_words
    letter = rng.choice(sorted({t.onset.grapheme for t in words if t.onset}))
    fits = [t for t in words if t.onset and t.onset.grapheme == letter]
    sound = fits[0].onset.phoneme if fits[0].onset else ""
    inside, outside = _boxed(rng, choices, fits, [t for t in words if t.onset and not t.starts_with(sound)])
    return _box_round(
        rng,
        f"Put everything that starts with {letter} in the box.",
        inside,
        outside,
        f"Yes! Everything in the box starts with {letter}.",
        picture=letter,
        miss=f"Say each picture. Does it start with {letter}?",
    )


FIRST_PAIRS = (2, 4)
ONE_SOUND = 1  # First sounds' `top` for one letter and two pictures: the smallest way in


def first_sounds(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """`top` 1 is one letter and two pictures, whatever `choices` says, so the first step is one thing to do. `top` 0 keeps to sounds of one letter, for a learner who has not met sh and ch; otherwise each picture onto the letters of its first sound, with at least one sound written with two letters (ship on
    sh). Listen and Sounds only ask for one-letter sounds or a sound heard alone; here the sound is in a word, and the
    first letter of a two-letter sound (s for ship) is offered when it can be, as the tempting wrong place."""
    words = [
        t
        for t in lexicon.words().everything
        # a picture with two first sounds (a nut is a peanut, a rat may be a mouse) could go on either's letters
        if t.onset is not None and not t.ambiguous and t.category != "shapes"
    ]
    k = 1 if top == ONE_SOUND else max(FIRST_PAIRS[0], min(FIRST_PAIRS[1], choices))
    size = 1 if top in (0, ONE_SOUND) else 2
    if size == 1:
        words = [t for t in words if t.onset and len(t.onset.grapheme) == 1]
    two = rng.choice(sorted((t for t in words if t.onset and len(t.onset.grapheme) == size), key=lambda t: t.id))
    chosen = [two]

    def free(t: lexicon.Thing) -> bool:
        # a new sound and a new spelling: two places that look alike, or a picture that fits two places, would make
        # more than one arrangement right
        return t.onset is not None and all(
            c.onset is not None and c.onset.phoneme != t.onset.phoneme and c.onset.grapheme != t.onset.grapheme
            for c in chosen
        )

    lure = [t for t in words if size == 2 and t.onset and two.onset and t.onset.grapheme == two.onset.grapheme[0]]
    if lure:
        chosen.append(rng.choice(sorted(lure, key=lambda t: t.id)))
    pool = sorted(words, key=lambda t: t.id)
    rng.shuffle(pool)
    for t in pool:
        if len(chosen) == k:
            break
        if free(t):
            chosen.append(t)
    # One picture with no place for it, so the last one is not put down because it is the last.
    spare = next((t for t in pool if free(t)), None)
    pieces = [Piece(id=t.id, picture=t.picture, word=t.word) for t in (*chosen, *([spare] if spare else []))]
    rng.shuffle(pieces)
    places = [
        Place(id=f"sound_{t.id}", picture=t.onset.grapheme, word=t.onset.grapheme, takes=[t.id], holds=1)
        for t in chosen
        if t.onset
    ]
    rng.shuffle(places)
    if k == 1:
        return Body(
            prompt="Put the picture that starts with this letter on it.",
            say="Which picture starts with this letter? Put it on the letter.",
            pieces=pieces,
            places=places,
            done_feedback="Yes! The picture is on its first sound.",
            miss="Say each word and listen to its first sound.",
        )
    return Body(
        prompt="Put a picture on the letters of its first sound.",
        say="Put a picture on each set of letters. Match its first sound. One picture is left over.",
        pieces=pieces,
        places=places,
        done_feedback="Yes! Each picture is on its first sound.",
        miss="Say each word and listen to its first sound.",
    )


def number_card(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Give a number with the number shown as a numeral and never said: Give says it, so the learner hears how many.
    Reading the numeral is a confound here, which the learner model holds a miss back for until it has been shown."""
    most = GIVE_MOST if top is None else top
    thing = rng.choice(lexicon.words().countable)
    n = rng.randint(1, most)
    pile = min(max(PILE_MOST, most + 2), max(n + 2, choices + 1))
    pieces = [Piece(id=f"{thing.id}{i + 1}", picture=thing.picture, word=thing.word) for i in range(pile)]
    return Body(
        prompt="Put this many in the basket.",
        show=str(n),
        pieces=pieces,
        places=[Place(id="basket", picture="\U0001f9fa", word="the basket", takes=[p.id for p in pieces], holds=n)],
        done_feedback=f"Yes! That's {n}.",
    )

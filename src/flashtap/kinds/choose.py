"""The one-tap kinds: a question, two to eight options, exactly one right.

The number kinds (Counting, Quick look, Missing) also take `top`, the largest number a step of difficulty asks about
(`rounds.Level`); None keeps the fixed ranges they had before steps, so older rounds rebuild unchanged.

The first five are the original rounds (ported from the TypeScript library in 0.2.0), now with their wrong options
chosen by named generators (`flashtap.distractors`). The last three are new with the mechanics (plan PR 3):

- **Missing** (`fill_missing`): a run of numbers with one gap. The gap's neighbours are offered too, because saying
  the number before or after is the common slip.
- **Quick look** (`brief_exposure`): up to five pictures shown for a moment, then hidden. Long enough to see, too
  short to count one by one, so a right answer is evidence of subitising rather than counting. From version 2
  (0.21.0) each step of difficulty also sets how long they show and how many looks again the learner may ask for
  (`rounds.Level`): the easiest shows three seconds with two looks again, the hardest one second with none.
- **Listen** (`audio_respond`): a word is said (and its picture shown, never its spelling) and the learner taps the
  letter it starts with. A letter that spells the same sound (c and k for /k/) is never offered: it would also be
  right. Wrong letters are the right one's look-alikes (b d p q) and its sound's neighbours (/p/ for /b/) first.
- **Sounds** (`audio_respond`): one sound of the phonics inventory is said on its own (/ʃ/, never a word that holds
  it), and the learner taps the letters that write it (sh). Unlike Listen it asks nothing of hearing a word's first
  sound, so it is evidence of the correspondence alone. A grapheme that also writes the sound (c, k and ck for /k/) is
  never offered. The sound is `/IPA/` inside `say`, which the voice clips play from a recording (`flashtap.voice`);
  no browser voice can say /ʃ/ alone.
"""

import math
import random

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import SPEAKER, Body
from flashtap.lexicon import Thing
from flashtap.mechanics import InvalidRound, Option


def _pick(
    rng: random.Random, pool: tuple[Thing, ...], answer: Thing, choices: int, why: str
) -> list[tuple[Thing, str]]:
    """The answer and `choices - 1` others from `pool`, shuffled; the others are named `why`. Callers pass a pool that
    holds no second right answer."""
    others = [t for t in pool if t.id != answer.id]
    shown = [(answer, ""), *((t, why) for t in rng.sample(others, min(choices - 1, len(others))))]
    rng.shuffle(shown)
    return shown


def _options(shown: list[tuple[Thing, str]], answer: Thing, success: str) -> list[Option]:
    return [
        Option(
            id=t.id,
            picture=t.picture,
            word=t.word,
            correct=t is answer,
            feedback=success if t is answer else f"No, that's {t.a}.",
            distractor="" if t is answer else why,
        )
        for t, why in shown
    ]


def matching(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """`top` is the latest word level the step draws from (packs/words.toml `level`); None draws from all."""
    pool = rng.choice(lexicon.words().pools(top, choices))  # one category per round: a cow among buses is too easy
    answer = rng.choice(pool)
    shown = _pick(rng, pool, answer, choices, dx.SAME_CATEGORY)
    return Body(
        prompt=f"Find the {answer.word}.",
        show=answer.picture,
        options=_options(shown, answer, f"Yes! You found the {answer.word}."),
        answer=answer.id,
    )


def colours(rng: random.Random, choices: int) -> Body:
    shapes = lexicon.words().shapes
    answer = rng.choice(shapes)
    colour = answer.colour or ""
    pool = tuple(t for t in shapes if t.colour != colour or t is answer)  # exactly one shape of that colour
    shown = _pick(rng, pool, answer, choices, dx.SAME_CATEGORY)
    return Body(
        prompt=f"Which one is {colour}?",
        show=colour.upper(),
        options=_options(shown, answer, f"Yes! That one is {colour}."),
        answer=answer.id,
    )


def shapes(rng: random.Random, choices: int) -> Body:
    pool = lexicon.words().shapes
    answer = rng.choice(pool)
    shown = _pick(rng, pool, answer, choices, dx.SAME_CATEGORY)
    return Body(
        prompt=f"Find the {answer.word}.",
        show=answer.picture,
        options=_options(shown, answer, f"Yes! You found the {answer.word}."),
        answer=answer.id,
    )


def letters(rng: random.Random, choices: int) -> Body:
    """ "What starts with D?": the pictures whose letters look like D's small letter (b, p, q) or whose sounds are
    D's neighbours (/t/, /n/) come first among the wrong ones."""
    words = lexicon.words()
    answer = rng.choice(words.letter_words)
    letter = answer.letter or ""
    phoneme = answer.onset.phoneme if answer.onset else ""
    others = [t for t in words.letter_words if not t.starts_with(phoneme)]  # never a second right word, under any name
    rng.shuffle(others)
    look = set(dx.confusable_graphemes(letter.lower()))
    near = set(dx.phonological_neighbours(phoneme))
    preferred = [(t, dx.CONFUSABLE_GRAPHEME) for t in others if t.onset and t.onset.grapheme in look]
    preferred += [(t, dx.PHONOLOGICAL_NEIGHBOUR) for t in others if t.onset and t.onset.phoneme in near]
    # Half the wrong pictures at most come from the near ones, so the round is not all hard.
    wanted = choices - 1
    shown = dx.fill(rng, math.ceil(wanted / 2), preferred, [], {answer})
    shown += dx.fill(rng, wanted - len(shown), [], others, {answer, *(t for t, _ in shown)})
    both = [(answer, ""), *shown]
    rng.shuffle(both)
    options = _options(both, answer, f"Yes! {answer.label} starts with {letter}.")
    for option, (t, _) in zip(options, both, strict=True):
        if not option.correct and t.letter:  # the letter it does start with, so a miss teaches the contrast
            option.feedback = f"No, {t.label} starts with {t.letter}. Find the one that starts with {letter}."
    return Body(
        prompt=f"What starts with the letter {letter}?",
        show=letter,
        options=options,
        answer=answer.id,
    )


def _numerals(
    rng: random.Random, n: int, low: int, high: int, choices: int, near_share: float
) -> list[tuple[int, str]]:
    """n and `choices - 1` wrong numerals from [low, high], shuffled: n's reversal (6 for 9) when in range, then up to
    `near_share` of the wrong ones from the nearest numbers, the rest at random."""
    wanted = choices - 1
    flip = dx.reversal(n)
    preferred = [(flip, dx.REVERSAL)] if flip is not None and low <= flip <= high else []
    preferred += [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, low, high, rng)]
    wrong = dx.fill(rng, max(1, math.ceil(wanted * near_share)), preferred, [], {n})
    wrong += dx.fill(rng, wanted - len(wrong), [], list(range(low, high + 1)), {n, *(k for k, _ in wrong)})
    shown = [(n, ""), *wrong]
    rng.shuffle(shown)
    return shown


def _number_options(shown: list[tuple[int, str]], n: int, success: str) -> list[Option]:
    return [
        Option(
            id=f"n{k}",
            picture=str(k),
            word=str(k),
            correct=k == n,
            feedback=success if k == n else f"No, that's {k}.",
            distractor=why,
        )
        for k, why in shown
    ]


FIND_FRAMES = (
    "Which one is {n}?",
    "Point to {n}.",
    "Can you show me {n}?",
)  # Hear a number: the words round the number


def find_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Hear a number and find its numeral (`maths.numerals.recognise`). The group of pictures that number would make is
    shown at the first steps, an aid to count against, and the steps that follow only say it (`rounds.Level.heard`,
    `kinds.heard`): a round that shows the numeral it asks for is matching, and one that prints it in the prompt is too, so
    the prompt names no number. The numerals are not read out on hover, as hearing one is the answer."""
    high = top or NUMBERS[1]
    thing = rng.choice(lexicon.words().countable)
    n = rng.randint(1, high)
    return Body(
        prompt="Find the number.",
        say=f"Find {n}.",
        show=" ".join([thing.picture] * n) if n <= NUMBERS[1] else "",
        listen="number",
        options=_number_options(_numerals(rng, n, 1, high, choices, 0.5), n, f"Yes! That's {n}."),
        answer=f"n{n}",
    )


def hear_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Find the number with its sentence changed and no picture: the same skill, asked another way, held out of practice."""
    high = top or NUMBERS[1]
    n = rng.randint(1, high)
    return Body(
        prompt="Listen, then tap the number.",
        say=rng.choice(FIND_FRAMES).format(n=n),
        show=SPEAKER,  # the number is heard, never shown; the board makes the speaker tappable to hear it again
        options=_number_options(_numerals(rng, n, 1, high, choices, 0.5), n, f"Yes! That's {n}."),
        answer=f"n{n}",
    )


COUNT_MOST = 5  # up to five pictures in the row: enough to count, few enough to see at once
NUMBERS = (1, 10)  # the numerals Counting and Quick look offer
TWENTY = (1, 20)  # Counting's numerals once its pictures pass ten (0.73.0, research scale count_things, L0.3)
SMALL_NUMBERS = (1, 5)  # the numerals offered when the count is at most 4 (an easier step): no 9 to tap for a 3


def _counted(top: int | None) -> tuple[int, tuple[int, int]]:
    """The most pictures shown and the numerals offered: the 0.4 constants without a step (`top` None, so a round
    made before steps rebuilds exactly), else up to `top` pictures, among numerals to 5, to 10 or (past ten pictures) to 20."""
    if top is None:
        return COUNT_MOST, NUMBERS
    return top, (SMALL_NUMBERS if top < SMALL_NUMBERS[1] else TWENTY if top > NUMBERS[1] else NUMBERS)


def counting(rng: random.Random, choices: int, top: int | None = None) -> Body:
    most, numerals = _counted(top)
    thing = rng.choice(lexicon.words().countable)
    n = rng.randint(1, most)
    many = thing.word if n == 1 else thing.many
    return Body(
        prompt=f"How many {thing.many} are there?",
        show=" ".join([thing.picture] * n),
        options=_number_options(
            _numerals(rng, n, *numerals, choices, 0.5), n, f"Yes! There {'is' if n == 1 else 'are'} {n} {many}."
        ),
        answer=f"n{n}",
    )


QUICK_LOOK_MS = 1500  # long enough to see up to five, too short to point and count them one by one
QUICK_LOOK_PEEKS = 1  # a round played by hand (no step) allows one look again; a step sets both (rounds.Level)


def quick_look(rng: random.Random, choices: int, top: int | None = None) -> Body:
    most, numerals = _counted(top)
    thing = rng.choice(lexicon.words().countable)
    n = rng.randint(1, most)
    many = thing.word if n == 1 else thing.many
    return Body(
        prompt="How many did you see?",
        say=f"Look quickly! How many {thing.many}?",
        show=" ".join([thing.picture] * n),
        exposure_ms=QUICK_LOOK_MS,
        peeks=QUICK_LOOK_PEEKS,
        options=_number_options(
            _numerals(rng, n, *numerals, choices, 0.5), n, f"Yes! There {'was' if n == 1 else 'were'} {n} {many}."
        ),
        answer=f"n{n}",
    )


MISSING_RANGE = (0, 10)  # numerals 0 to 10: the first pack's slice (maths.numerals.zero is in it)
RUN = 5  # numbers shown in a run, the gap included


def missing(rng: random.Random, choices: int, top: int | None = None) -> Body:
    low, high = MISSING_RANGE if top is None else (0, top)
    start = rng.randint(low, high - RUN + 1)
    run = list(range(start, start + RUN))
    gap = rng.randrange(RUN)
    n = run[gap]
    shown = " ".join("?" if i == gap else str(k) for i, k in enumerate(run))
    return Body(
        prompt="Which number is missing?",
        show=shown,
        run=shown.split(" "),
        options=_number_options(_numerals(rng, n, low, high, choices, 0.5), n, f"Yes! {n} is missing."),
        answer=f"n{n}",
    )


def listen(rng: random.Random, choices: int, top: int | None = None) -> Body:
    words = lexicon.words()
    answer = rng.choice(words.sound_words_at(top))
    onset = answer.onset
    if onset is None:  # sound_words all have a one-letter onset
        raise InvalidRound(f"listen: {answer.id} has no first sound")
    letter = onset.grapheme
    same_sound = {g.grapheme for g in words.letters if g.phoneme == onset.phoneme}  # c and k for /k/: both right
    by_sound: dict[str, list[str]] = {}
    for g in words.letters:
        by_sound.setdefault(g.phoneme, []).append(g.grapheme)
    preferred = [
        (g, dx.CONFUSABLE_GRAPHEME) for g in dx.confusable_graphemes(letter) if g in {x.grapheme for x in words.letters}
    ]
    preferred += [
        (g, dx.PHONOLOGICAL_NEIGHBOUR) for p in dx.phonological_neighbours(onset.phoneme) for g in by_sound.get(p, [])
    ]
    wanted = choices - 1
    wrong = dx.fill(rng, math.ceil(wanted / 2), preferred, [], same_sound)
    wrong += dx.fill(
        rng, wanted - len(wrong), [], [g.grapheme for g in words.letters], same_sound | {g for g, _ in wrong}
    )
    shown = [(letter, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt="Listen, then tap the letter it starts with.",
        say=f"{answer.word}. Which letter does {answer.word} start with?",
        show=answer.picture,
        options=[
            Option(
                id=f"l_{g}",
                picture=g,
                word=g,
                correct=g == letter,
                feedback=f"Yes! {answer.label} starts with {letter}." if g == letter else f"No, that's {g}.",
                distractor=why,
            )
            for g, why in shown
        ],
        answer=f"l_{letter}",
    )


def sound_token(phoneme: str) -> str:
    """How a sound on its own is written inside `say`: /ʃ/. `flashtap.voice` splits it out and plays its recording."""
    return f"/{phoneme}/"


def sounds(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """`top` is how many of the inventory's correspondences, in the sequence's order (Phase 2 set 1 first), the round
    draws its sound and its wrong letters from: a step asks only for what a learner at it has been taught, so a
    beginner never meets `z` or `ure` (a Sounds review, 2026-12-16)."""
    gpcs = lexicon.words().gpcs[:top]
    answer = rng.choice(gpcs)
    graphemes = sorted({g.grapheme for g in gpcs})
    same_sound = {g.grapheme for g in gpcs if g.phoneme == answer.phoneme}  # c, k, ck for /k/: each would be right
    by_sound: dict[str, list[str]] = {}
    for g in gpcs:
        by_sound.setdefault(g.phoneme, []).append(g.grapheme)
    preferred = [(g, dx.CONFUSABLE_GRAPHEME) for g in dx.confusable_graphemes(answer.grapheme) if g in graphemes]
    preferred += [
        (g, dx.PHONOLOGICAL_NEIGHBOUR) for p in dx.phonological_neighbours(answer.phoneme) for g in by_sound.get(p, [])
    ]
    wanted = choices - 1
    wrong = dx.fill(rng, math.ceil(wanted / 2), preferred, [], same_sound)
    wrong += dx.fill(rng, wanted - len(wrong), [], graphemes, same_sound | {g for g, _ in wrong})
    letters = answer.grapheme
    shown = [(letters, ""), *wrong]
    rng.shuffle(shown)
    sound = sound_token(answer.phoneme)
    says = {g.grapheme: sound_token(g.phoneme) for g in reversed(gpcs)}  # a letter's first sound where it has two
    # The words the sound is heard in: never one that is spelt like a tile (a heard "ear" beside a tile ear is matched, not
    # known; a Sounds review, 2026-12-17), in an order the seed picks so the same sound is not always introduced the same way.
    tiles = {g for g, _ in shown}
    heard_words = [w for w in answer.words if w not in tiles] or list(answer.words)
    rng.shuffle(heard_words)
    *some, last = heard_words or [""]
    heard_in = f", as in {', '.join(some)} and {last}" if some else f", as in {last}" if last else ""
    return Body(
        prompt="Listen, then tap the letters that make the sound.",
        # The sound three times, then in the words it is heard in, then once more (the owner, 2026-11-28: "find the
        # sound ooo as in smooth, click the sound oooo"; "repetition, using in a word ... and allowing play on demand
        # (just the sound)"): a sound on its own is quick and hard to catch, and a word is where it makes sense. The
        # words are only heard, never shown, so their letters do not give the answer away. The big speaker says the
        # sound alone again on every tap (`hear`).
        say=f"Find the sound {sound} {sound} {sound}{heard_in}. Tap the sound {sound}.",
        hear=sound,
        show="\U0001f50a",  # speaker: the sound is heard, never printed
        options=[
            Option(
                id=f"g_{g}",
                picture=g,
                word=g,
                correct=g == letters,
                # a wrong tap says what the letters it was make: that is the correspondence being learnt
                feedback=f"Yes! {letters} makes that sound."
                if g == letters
                else f"No, {g} says {says[g]}. Find the letters that make {sound}.",
                distractor=why,
            )
            for g, why in shown
        ],
        answer=f"g_{letters}",
    )


# Transfer kinds (0.13.0): each asks for a skill another kind already practises, in another form, and is held out of
# practice (`rounds.Template.held_out`) so that a right answer here is evidence the skill carries over to something
# new, not that one game was learnt (spec §9 "holdout families for transfer evaluation", §11 "strong skill in one
# mechanic only", §13 "transfer probes pass").


def hear_find(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Matching shows the named picture above the tiles, so it can be answered by matching pictures; here the word is
    only heard, so a right tap is the word understood (`language.vocabulary.receptive`). A word with sentences
    (sentences.py) is said in one first, picked by the seed: 'The bear is very sleepy. Find the bear.'"""
    pool = rng.choice(lexicon.words().pools(top, choices))
    answer = rng.choice(pool)
    shown = _pick(rng, pool, answer, choices, dx.SAME_CATEGORY)
    return Body(
        prompt="Listen, then tap the picture.",  # printed: never the word, which a reader would match by its letters
        say=(f"{rng.choice(answer.sentences)} " if answer.sentences else "") + f"Find the {answer.word}.",
        show="\U0001f50a",  # speaker: the word is heard, never shown
        options=_options(shown, answer, f"Yes! You found the {answer.word}."),
        answer=answer.id,
    )


def which_group(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Counting the other way round: a number is said and the learner finds the group with that many. Counting gives
    a group and asks for its numeral; here every tile is a group to count, and no numeral needs reading."""
    most, (low, high) = _counted(top)
    high = max(high, low + choices - 1)  # never more tiles than different groups
    thing = rng.choice(lexicon.words().countable)
    n = rng.randint(1, most)
    many = thing.word if n == 1 else thing.many
    shown = _numerals(rng, n, low, high, choices, 0.5)
    return Body(
        prompt=f"Which group has {n}?",
        say=f"Which group has {n} {many}?",
        show=thing.picture,
        options=[
            Option(
                id=f"n{k}",
                picture=" ".join([thing.picture] * k),
                word=str(k),
                correct=k == n,
                feedback=f"Yes! That group has {n}." if k == n else f"No, that group has {k}.",
                distractor=why,
            )
            for k, why in shown
        ],
        answer=f"n{n}",
    )


DOT = "\U0001f535"  # a blue circle: a dot, no thing to name


def quick_dots(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Quick look with dots instead of pictures: the same glance, a plainer representation (spec §6 "presentation:
    objects, dots, fingers, ten-frame")."""
    most, numerals = _counted(top)
    n = rng.randint(1, most)
    return Body(
        prompt="How many dots did you see?",
        say="Look quickly! How many dots?",
        show=" ".join([DOT] * n),
        exposure_ms=QUICK_LOOK_MS,
        peeks=QUICK_LOOK_PEEKS,
        options=_number_options(
            _numerals(rng, n, *numerals, choices, 0.5), n, f"Yes! There {'was' if n == 1 else 'were'} {n}."
        ),
        answer=f"n{n}",
    )


def one_more(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """One more or one less than a number, asked straight out: Missing number asks it inside a run, where the run's
    rhythm can carry a learner to the gap. The number itself and the step the other way are among the wrong ones."""
    low, high = MISSING_RANGE if top is None else (0, top)
    more = rng.random() < 0.5
    n = rng.randint(low, high - 1) if more else rng.randint(low + 1, high)
    answer = n + 1 if more else n - 1
    word = "more" if more else "less"
    return Body(
        prompt=f"What is one {word} than {n}?",
        show=str(n),
        options=_number_options(
            _numerals(rng, answer, low, high, choices, 0.5), answer, f"Yes! One {word} is {answer}."
        ),
        answer=f"n{answer}",
    )


ORDER_ENDS = ("biggest", "smallest")


def biggest(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Order asks for a whole row smallest first; here the learner picks one end of a set, the biggest or the
    smallest. The number next to the answer, when it is there, is the near miss."""
    low, high = (0, 10) if top is None else (0, top)
    numbers = rng.sample(range(low, high + 1), choices)
    end = rng.choice(ORDER_ENDS)
    n = max(numbers) if end == "biggest" else min(numbers)
    shown = [(k, "" if k == n else dx.NEAR_NUMBER if abs(k - n) == 1 else dx.RANDOM) for k in numbers]
    return Body(
        prompt=f"Which number is the {end}?",
        options=_number_options(shown, n, f"Yes! {n} is the {end}."),
        answer=f"n{n}",
    )


def small_letters(rng: random.Random, choices: int) -> Body:
    """Capitals lays pairs out to be matched; here one capital is shown and its small letter is picked from among
    look-alikes (b for d), the confusion that matching pairs can hide by elimination."""
    alphabet = sorted({g.grapheme for g in lexicon.words().letters})
    letter = rng.choice(alphabet)
    wanted = choices - 1
    look = [(g, dx.CONFUSABLE_GRAPHEME) for g in dx.confusable_graphemes(letter) if g in alphabet]
    wrong = dx.fill(rng, math.ceil(wanted / 2), look, [], {letter})
    wrong += dx.fill(rng, wanted - len(wrong), [], alphabet, {letter, *(g for g, _ in wrong)})
    shown = [(letter, ""), *wrong]
    rng.shuffle(shown)
    capital = letter.upper()
    return Body(
        prompt=f"Find the small letter for {capital}.",
        say=f"Find the small letter for capital {capital}.",
        show=capital,
        options=[
            Option(
                id=f"l_{g}",
                picture=g,
                word=g,
                correct=g == letter,
                feedback=f"Yes! That's small {letter}." if g == letter else f"No, that's {g}.",
                distractor=why,
            )
            for g, why in shown
        ],
        answer=f"l_{letter}",
    )


def same_sound(rng: random.Random, choices: int) -> Body:
    """The first sound with no letter anywhere: a picture is named and the learner finds the one that starts the same
    way. Sort by sound and Letters show letters, so a learner could get them right from letter names alone; here only
    the sound helps. Wrong pictures whose first sound is a neighbour (/p/ for /b/) come first."""
    words = tuple(t for t in lexicon.words().everything if t.onset is not None and t.category != "shapes")
    by_sound: dict[str, list[Thing]] = {}
    for t in words:
        if t.onset:
            by_sound.setdefault(t.onset.phoneme, []).append(t)
    cue = rng.choice([t for t in words if t.onset and len(by_sound[t.onset.phoneme]) >= 2])
    sound = cue.onset.phoneme if cue.onset else ""
    answer = rng.choice([t for t in by_sound[sound] if t is not cue])
    others = sorted((t for t in words if t.onset and not t.starts_with(sound)), key=lambda t: t.id)
    near = set(dx.phonological_neighbours(sound))
    preferred = [(t, dx.PHONOLOGICAL_NEIGHBOUR) for t in others if t.onset and t.onset.phoneme in near]
    rng.shuffle(preferred)
    wanted = choices - 1
    wrong = dx.fill(rng, math.ceil(wanted / 2), preferred, [], {answer, cue})
    wrong += dx.fill(rng, wanted - len(wrong), [], others, {answer, cue, *(t for t, _ in wrong)})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    # Set out in two steps before it is asked (0.44.0): the picture named, then its first sound on its own, so the
    # question that follows has one thing in it, a sound. Asked at once ("What starts with the same sound as bus?"),
    # the pictures were up while it was said and the learner had to hold the word, find its sound and compare it with
    # each picture's at once (the owner, 2026-11-30: "too confusing").
    sound_line = f"/{sound}/"
    return Body(
        prompt=f"What starts with the same sound as {cue.word}?",
        lead=[f"This is {cue.a}.", f"Listen to how {cue.word} starts."],
        say=f"This is {cue.a}. {cue.word.capitalize()} starts with {sound_line}. What else starts with {sound_line}?",
        show=cue.picture,
        options=_options(shown, answer, f"Yes! {answer.label} and {cue.word} start the same."),
        answer=answer.id,
    )

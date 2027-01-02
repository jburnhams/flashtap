"""Counting on to 100, counting in 2s, 5s and 10s, and number words (0.37.0): the third Year 1 strand of
docs/curriculum-year1.md. The skills are in packs/maths-number.toml (version 5: counting across a decade was there with
no round of its own; counting in steps and reading number words are new), mapped to the key stage 1 statements
(the curriculum bundle's objectives). Each opens from the one before it (strong edges, read by engine/policy.py `needs`):
counting on after Missing number (the run to 20), counting in steps after counting on, number words after Missing
number and Letters (a word is read, not heard).

- **Count on** (`fill_missing`): a run of five with one missing, as Missing number, past 20. Steps: across a ten to
  30; across a ten to 100; counting back to 100; then the ten itself missing ("38, 39, ?, 41"), either way.
- **Count in steps** (`fill_missing`): a run in 10s, 2s or 5s with one missing. Steps: 10s from 0; 2s from 0 to 20;
  5s from 0 to 50; then any of the three, forwards or back.
- **Number words** (`select_one`): "Find the word for 7." Steps: to 10, three words; to 10, four; to 20; then to 20
  with the -ty word beside each -teen ("sixty" for 16), the trap for `maths.misconception.teen_ty`.

Transfer kinds (held out of practice): **What comes next** ("What comes after 39?", numerals to pick); **Count the
groups** (groups of 2, 5 or 10 drawn, how many in all); **Word to number** (the word written, the numeral to pick).

Wrong options, named for the slip each would show (`flashtap.distractors`): the wrong ten (`WRONG_TEN`: 30 or 50 after
39); the wrong way (`WRONG_WAY`: counting up in a run that counts back); counted in ones (`IN_ONES`: 21 after 20 in
2s); the number of groups (`GROUPS_COUNTED`: 3 for three pairs); a teen's -ty twin (`TEEN_TY`); a teen's digits
reversed (`REVERSAL`: 21 for 12, `maths.misconception.teen_reversal`); and near numbers.
"""

import random

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.mechanics import GroupsDisplay, Option
from flashtap.templates.domains.even import even

MOST = 4  # numerals or words to pick from at most
RUN = 5  # numbers in a run, the gap included (as Missing number)
GROUP_GAP = " | "  # between two groups in Count the groups' picture (web PlayScreen `GroupsView`)

# `top` for Count on: 0 across a ten, to 30; 1 across a ten, to 100; 2 counting back, to 100; 3 the ten missing, either
# way (None, a round by hand, as 3).
ON_TO_30, ON_TO_100, BACK_TO_100, THE_TEN = 0, 1, 2, 3
# `top` for Count in steps: 0 10s from 0; 1 2s from 0; 2 5s from 0; 3 any, not always from 0, forwards or back.
TENS, TWOS, FIVES, ANY_STEP = 0, 1, 2, 3
# `top` for Number words: 0 to 10; 1 to 20; 2 to 20 with each -teen's -ty word.
WORDS_TO_10, WORDS_TO_20, TEEN_OR_TY = 0, 1, 2

ONES = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")  # fmt: skip
TENS_WORDS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
STEP_WORDS = {2: "2s", 5: "5s", 10: "10s"}
SAID_STEPS = {2: "twos", 5: "fives", 10: "tens"}


def word(n: int) -> str:
    """A number from 0 to 100 in words, as Year 1 reads them ("twenty-one", "one hundred")."""
    if n < 20:
        return ONES[n]
    if n == 100:
        return "one hundred"
    tens, ones = divmod(n, 10)
    return TENS_WORDS[tens] + (f"-{ONES[ones]}" if ones else "")


def teen_twin(n: int) -> int | None:
    """The -ty number a -teen is mistaken for, and back: 60 for 16, 16 for 60. Thirteen to nineteen only: "twelve" and
    "twenty", "eleven" and "ten" do not share a stem."""
    if 13 <= n <= 19:
        return (n - 10) * 10
    if n in (30, 40, 50, 60, 70, 80, 90):
        return n // 10 + 10
    return None


def _teen_reversal(n: int) -> int | None:
    """21 for 12: a teen's digits reversed (or a number whose reversal is a teen), the slip
    `maths.misconception.teen_reversal` names. None for other numbers, whose reversal is a plain slip."""
    flip = dx.reversal(n)
    if flip is None or n in (6, 9) or not (10 < n < 20 or 10 < flip < 20):
        return None
    return flip


def _numerals(
    rng: random.Random,
    n: int,
    choices: int,
    preferred: list[tuple[int, str]],
    low: int,
    high: int,
    exclude: frozenset[int] = frozenset(),
) -> list[tuple[int, str]]:
    """`n` and `choices - 1` wrong numbers in [low, high], none of `exclude` (a number the round shows): the named
    slips first, then the nearest."""
    flip = _teen_reversal(n)
    first = [(flip, dx.REVERSAL)] if flip is not None else []
    near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, low, high, rng)]
    slips = [(k, why) for k, why in [*first, *preferred, *near] if low <= k <= high]
    wrong = dx.fill(rng, min(choices, MOST) - 1, slips, range(low, high + 1), {n, *exclude})
    shown = [(n, ""), *wrong]
    rng.shuffle(shown)
    return shown


def _options(shown: list[tuple[int, str]], n: int, success: str) -> list[Option]:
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


def _run(run: list[int], gap: int, prompt: str, say: str, n: int, shown: list[tuple[int, str]]) -> Body:
    text = " ".join("?" if i == gap else str(k) for i, k in enumerate(run))
    return Body(
        prompt=prompt,
        say=say,
        show=text,
        run=text.split(" "),
        options=_options(shown, n, f"Yes! {n} is missing."),
        answer=f"n{n}",
    )


# Count on


@even
def count_on(
    rng: random.Random,
    choices: int,
    top: int | None = None,
    *,
    fair: bool = False,
    most: int | None = None,
    at_end: bool = False,
) -> Body:
    """`most` (whole tens) brings the run under the step's own limit, so it can go to 20, then 30, then 50. `at_end`: the
    number missing is always the last, which asks only for the next one: of any run up to `most`, as the runs across a ten
    to 20 left four answers, and 20 was half of them. `fair`: the answer is no more often one tile's
    place than another's, which with the gap at the end it would be, as the numbers before it are on the board."""
    top = THE_TEN if top is None else top
    high = min(most or 100, 30 if top == ON_TO_30 else 100)
    back = top == BACK_TO_100 or (top == THE_TEN and rng.random() < 0.5)
    # The ten the run crosses (every run here crosses one): counting back or with the ten missing, never the top ten,
    # which no run can go past.
    ten = rng.randrange(10, high + (10 if top in (ON_TO_30, ON_TO_100) else 0), 10)
    if top == THE_TEN:
        gap = rng.randrange(1, RUN - 1)  # the ten inside the run, never at its ends, so both sides show
        first = ten + gap if back else ten - gap
    else:
        first = rng.randint(ten + 1, min(ten + RUN - 2, high)) if back else rng.randint(ten - RUN + 2, ten - 1)
        gap = RUN - 1 if at_end else rng.randrange(RUN)
        if at_end and most is not None:
            first = rng.randint(RUN, high) if back else rng.randint(1, high - RUN + 1)
    run = [first - i if back else first + i for i in range(RUN)]
    if min(run) < 0 or max(run) > high:  # near 0 or the top: start from the end instead, still across the ten
        run = [x - (min(run) if min(run) < 0 else max(run) - high) for x in run]
    n = run[gap]
    step = -1 if back else 1
    # the ten before still said (31 for 41), and at a ten the one after as well (50 for 40)
    preferred = [(n - 10 * step, dx.WRONG_TEN), *([(n + 10 * step, dx.WRONG_TEN)] if n % 10 == 0 else [])]
    if back:
        preferred.insert(0, (run[gap - 1] + 1 if gap else n + 2, dx.WRONG_WAY))
    if fair:  # past the top too, or the last number there is would always be the biggest tile
        wrong = dx.either_side(rng, n, min(choices, MOST) - 1, preferred, 0, high + MOST, run)
        shown = [(n, ""), *wrong]
        rng.shuffle(shown)
    else:
        shown = _numerals(
            rng, n, choices, preferred, 0, high, frozenset(run)
        )  # a number on the board is no free answer
    way = "Count back. " if back else ""
    return _run(run, gap, f"{way}Which number is missing?", f"{way}Which number is missing?", n, shown)


def next_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Count on: the number just after or just before another, to 100, most often across a ten."""
    after = rng.random() < 0.6
    if top is None:
        k = rng.randrange(19, 100, 10) if rng.random() < 0.6 else rng.randint(11, 98)
        if not after:
            k += 1  # before a ten: "What comes before 40?"
    else:  # `top`: the largest number said or offered
        k = rng.randint(1, top - 1) if after else rng.randint(2, top)
    n = k + 1 if after else k - 1
    preferred = [(k - 1 if after else k + 1, dx.WRONG_WAY)]
    if n % 10 == 0:
        preferred.insert(0, (n + 10 if after else n - 10, dx.WRONG_TEN))
    high = 100 if top is None else top
    preferred = [(m, why) for m, why in preferred if m <= high]
    shown = _numerals(rng, n, choices, preferred, 0, high, frozenset({k}))
    way = "after" if after else "before"
    return Body(
        prompt=f"What comes {way} {k}?",
        say=f"What number comes {way} {k}?",
        show=str(k),
        options=_options(shown, n, f"Yes! {n}."),  # one line per number, so the voice sweep reaches every line
        answer=f"n{n}",
    )


# Count in steps


@even
def count_steps(
    rng: random.Random,
    choices: int,
    top: int | None = None,
    *,
    fair: bool = False,
    most: int | None = None,
    back: bool | None = None,
) -> Body:
    """`fair`: every tile is a multiple of the step, so in tens the right one is not alone in ending in 0. `most`: the
    largest number in the run, so a new step can start small (5 to 25, not to 50). `back`: always or never counted
    back; left out, only the mixed step is, half the time."""
    top = ANY_STEP if top is None else top
    step = {TENS: 10, TWOS: 2, FIVES: 5}.get(top) or rng.choice((2, 5, 10))
    high = {2: 20, 5: 50, 10: 100}[step] if top != ANY_STEP else {2: 30, 5: 60, 10: 100}[step]
    if most is not None:
        high = max(step * (RUN - 1), min(high, most - most % step))  # room for one whole run
    start = rng.randrange(0, high - step * (RUN - 1) + 1, step)  # multiples only, as Year 1 counts them
    back = (top == ANY_STEP and rng.random() < 0.5) if back is None else back
    run = [start + step * i for i in range(RUN)]
    if back:
        run.reverse()
    gap = rng.randrange(1, RUN)  # never the first: the step is seen before the gap
    n = run[gap]
    before = run[gap - 1]
    others = [s for s in (2, 5, 10) if s != step]
    sign = -1 if back else 1
    preferred = [(before + sign, dx.IN_ONES), *((before + sign * s, dx.NEAR_NUMBER) for s in others)]
    if fair:
        past = MOST if most is not None else 0  # a short range has too few numbers outside the run to fill the tiles
        wrong = dx.steps_either_side(rng, n, min(choices, MOST) - 1, step, high + step * past, run)
        shown = [(n, ""), *wrong]
        rng.shuffle(shown)
    else:
        shown = _numerals(
            rng, n, choices, preferred, 0, high, frozenset(run)
        )  # a number on the board is no free answer
    way = " back" if back else ""
    return _run(
        run,
        gap,
        f"Count{way} in {STEP_WORDS[step]}. Which number is missing?",
        f"Count{way} in {SAID_STEPS[step]}. Which number is missing?",
        n,
        shown,
    )


GROUPS_MOST = {2: 10, 5: 6, 10: 5}  # groups at most: 20 in pairs, 30 in fives, 50 in tens fit a phone's screen


def count_groups(rng: random.Random, choices: int) -> Body:
    """Transfer for Count in steps: groups of 2, 5 or 10 drawn apart, and how many in all (counted in steps)."""
    step = rng.choice((2, 5, 10))
    k = rng.randint(2, GROUPS_MOST[step])
    n = step * k
    thing = rng.choice(lexicon.words().countable)
    show = GROUP_GAP.join(" ".join([thing.picture] * step) for _ in range(k))
    preferred = [(k, dx.GROUPS_COUNTED), (n + step, dx.NEAR_NUMBER), (n - step, dx.NEAR_NUMBER)]
    shown = _numerals(rng, n, choices, preferred, 1, step * GROUPS_MOST[step] + step)
    return Body(
        prompt=f"How many {thing.many}? Count in {STEP_WORDS[step]}.",
        say=f"How many {thing.many}? Count in {SAID_STEPS[step]}.",
        show=show,
        display=GroupsDisplay(groups=[[thing.picture] * step for _ in range(k)]),
        options=_options(shown, n, f"Yes! {n}."),
        answer=f"n{n}",
    )


# Number words


def _word_options(shown: list[tuple[int, str]], n: int) -> list[Option]:
    return [
        Option(
            id=f"w{k}",
            picture=word(k),
            word=word(k),
            correct=k == n,
            feedback=f"Yes! That says {word(n)}." if k == n else f"No, that says {word(k)}.",
            distractor=why,
            reveal=f"The right one was {word(n)}." if k == n else "",
        )
        for k, why in shown
    ]


def _same_start(n: int, high: int) -> list[int]:
    """Words that start like n's ("six", "seven", "sixteen" for 6): the look-alikes a learner reading only the first
    letters would tap."""
    w = word(n)
    return [k for k in range(high + 1) if k != n and word(k)[:2] == w[:2]]


def number_words(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = TEEN_OR_TY if top is None else top
    high = 10 if top == WORDS_TO_10 else 20
    n = rng.randint(13, 19) if top == TEEN_OR_TY and rng.random() < 0.7 else rng.randint(1 if high == 10 else 0, high)
    preferred: list[tuple[int, str]] = []
    twin = teen_twin(n)
    if top == TEEN_OR_TY and twin is not None:
        preferred.append((twin, dx.TEEN_TY))
    preferred += [(k, dx.LOOK_ALIKE) for k in _same_start(n, high)]
    near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, 0, high, rng)]
    wrong = dx.fill(rng, min(choices, MOST) - 1, [*preferred, *near], range(high + 1), {n})
    shown = [(n, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt=f"Find the word for {n}.",
        say=f"Find the word for {n}.",
        show=str(n),
        options=_word_options(shown, n),
        answer=f"w{n}",
    )


def word_to_number(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Number words: the word written (and not said), the numeral to pick."""
    most = 20 if top is None else max(top, choices)
    n = rng.randint(13, min(19, most)) if most >= 13 and rng.random() < 0.5 else rng.randint(1, min(20, most))
    preferred: list[tuple[int, str]] = []
    twin = teen_twin(n)
    if twin is not None:
        preferred.append((twin, dx.TEEN_TY))
    shown = _numerals(rng, n, choices, preferred, 0, 90 if top is None else most)
    return Body(
        prompt="Which number is this word?",
        say="Which number is this word?",
        show=word(n),
        options=_options(shown, n, f"Yes! That says {word(n)}."),
        answer=f"n{n}",
    )


SKILLS = frozenset({"maths.verbal_count.decades", "maths.verbal_count.steps", "maths.numerals.words"})

"""Signs, equals and the missing number in a sum, and ten more or less (0.58.0): the research's skills for reading and
writing a number sentence (`maths.number.comparison.inequality_signs`, `equality.equals_balance`, `equality.unknown_in_equation`)
and for finding ten more or ten less (`place_value.ten_more_less`), none of which had a round. All four are
tap-the-answer kinds drawn in text and numerals only, so they need no new strata-react picture and say nothing the
voice has not already learnt to say (a number sentence is read aloud as words, a sign by its name).

- **Which sign?** (`select_one`): "7 ? 4": the sign that goes between, `<`, `>` or `=` (the research splits the signs
  from "more, fewer and the same", which More or fewer plays). Steps: more or less to 10 (two signs), then with the
  same added (three), then to 20. The wrong signs are named: the sign the wrong way round (`REVERSED_SIGN`, the commonest
  slip: the open end taken for the bigger number's side) and equals for two different numbers (`SAME_TAKEN`).
- **Which is true?** (`select_one`): equals as "the same on both sides": two or three sentences, one balanced. Steps: a
  sum and its total ("3 + 2 = 5", also the other way round, "5 = 3 + 2"), a sum on each side to 10, then to 20. The false
  sentences are off by one (`NEAR_NUMBER`), or the operation turned over (`WRONG_OPERATION`: 3 + 2 = 1), or the
  total read as the end of the sentence (`TOTAL_OF_LEFT`: 3 + 2 = 4 + 1 written 3 + 2 = 4 + 2).
- **Missing in a sum** (`select_one`): "3 + ? = 8", "? + 4 = 9", "9 - ? = 5", "? - 3 = 4" (the minus sign printed as a true minus) (`unknown_in_equation`).
  Steps: the gap last in an addition to 10; the gap anywhere in an addition to 20; a take away to 20; both. The
  held-out Missing number: add and take away stay the transfer forms of Add and Take away; this is the skill of finding
  the unknown wherever it stands.
- **Ten more, ten less** (`select_one`): "10 more than 34?" Steps: ten more to 50; to 100; ten more or ten less to 100.
  Wrong tiles are named for the slip: one more or one less instead of ten (`ONE_NOT_TEN`), the other direction
  (`WRONG_WAY`), and the tens digit moved the wrong way (34 to 24 for ten more, `NEAR_NUMBER`).
"""

import random
from collections.abc import Sequence

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Option

MOST = 4  # numerals to pick from at most (`rounds.Template.most`)
MINUS = "\u2212"  # the minus sign, as a sum is printed
LESS, MORE, SAME = "<", ">", "="
SIGN_NAMES = {LESS: "is less than", MORE: "is more than", SAME: "is the same as"}

# `top` for Which sign: 0 numbers to 10 and two signs (never the same); 1 to 10 with the same; 2 to 20.
SIGN_TO_10, SIGN_WITH_SAME, SIGN_TO_20 = 0, 1, 2
# `top` for Which is true: 0 a sum and its total to 10; 1 a sum on each side to 10; 2 to 20.
TRUE_TOTAL, TRUE_BOTH_TO_10, TRUE_BOTH_TO_20 = 0, 1, 2
# `top` for Missing in a sum: 0 the gap last in an addition to 10; 1 the gap anywhere in an addition to 20; 2 a take
# away to 20 (the gap last, then first); 3 both.
GAP_LAST, GAP_ANYWHERE, TAKE_AWAY_GAP, EITHER_GAP = 0, 1, 2, 3
# `top` for Ten more, ten less: 0 ten more to 50; 1 ten more to 100; 2 ten more or ten less to 100.
TEN_MORE_TO_50, TEN_MORE_TO_100, TEN_MORE_OR_LESS = 0, 1, 2


def _numeral_tiles(
    rng: random.Random, n: int, choices: int, preferred: Sequence[tuple[int, str]], low: int, high: int, done: str
) -> tuple[list[Option], str]:
    """The right numeral and `choices - 1` wrong ones in [low, high]: the named slips first, then the nearest."""
    near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(n, low, high, rng)]
    shown = [(n, ""), *dx.fill(rng, min(choices, MOST) - 1, [*preferred, *near], range(low, high + 1), {n})]
    rng.shuffle(shown)
    return [
        Option(
            id=f"n{k}",
            picture=str(k),
            word=str(k),
            correct=k == n,
            feedback=f"Yes! {done}" if k == n else f"No, not {k}.",
            distractor=why,
            reveal=f"The right one was {n}: {done[0].lower()}{done[1:]}" if k == n else "",
        )
        for k, why in shown
    ], f"n{n}"


# Which sign


def _sign(a: int, b: int) -> str:
    return LESS if a < b else MORE if a > b else SAME


def sign(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = SIGN_TO_20 if top is None else top
    most = 20 if top == SIGN_TO_20 else 10
    with_same = top >= SIGN_WITH_SAME and choices >= 3
    a = rng.randint(0, most)
    b = a if with_same and rng.random() < 0.3 else rng.choice([k for k in range(0, most + 1) if k != a])
    right = _sign(a, b)
    wrong = [(MORE if right == LESS else LESS, dx.REVERSED_SIGN)] if right != SAME else [(LESS, dx.REVERSED_SIGN)]
    if with_same and right != SAME:
        wrong.append((SAME, dx.SAME_TAKEN))
    elif with_same:
        wrong.append((MORE, dx.REVERSED_SIGN))
    signs = [(right, ""), *wrong[: max(1, min(choices, 3) - 1)]]
    rng.shuffle(signs)
    sentence = f"{a} {SIGN_NAMES[right]} {b}."
    return Body(
        prompt=f"{a} ? {b}",
        say=f"Which sign goes between {a} and {b}?",
        options=[
            Option(
                id=f"s{'lt' if s == LESS else 'gt' if s == MORE else 'eq'}",
                picture=s,
                word={LESS: "less than", MORE: "more than", SAME: "equals"}[s],
                correct=s == right,
                feedback=f"Yes! {sentence}"
                if s == right
                else "No, which number is bigger?"
                if right != SAME
                else "No, compare them. Is one bigger, or are they the same?",
                distractor=why,
                reveal=f"The right one was {right}: {sentence[0].lower()}{sentence[1:]}" if s == right else "",
            )
            for s, why in signs
        ],
        answer=f"s{'lt' if right == LESS else 'gt' if right == MORE else 'eq'}",
    )


# Which is true


def _total(rng: random.Random, top: int) -> int:
    return rng.randint(2, 10 if top < TRUE_BOTH_TO_20 else 20)


def _parts(rng: random.Random, total: int) -> tuple[int, int]:
    a = rng.randint(0, total)
    return a, total - a


def true_sentence(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = TRUE_BOTH_TO_20 if top is None else top
    total = _total(rng, top)
    a, b = _parts(rng, total)
    if top == TRUE_TOTAL:
        flip = rng.random() < 0.5  # "5 = 3 + 2": the total first, so = is not read as "makes"

        def say(t: int) -> str:
            return f"{t} = {a} + {b}" if flip else f"{a} + {b} = {t}"

        right = say(total)
        # a total that is not the sum: one more, one less, or the parts taken away (never the true one)
        wrong = [
            (say(t), dx.WRONG_OPERATION if t == abs(a - b) else dx.NEAR_NUMBER)
            for t in dict.fromkeys([total + 1, total - 1, abs(a - b)])
            if t != total
        ]
        text = f"{a} + {b} makes {total}."
    else:
        c, d = _parts(rng, total)
        right = f"{a} + {b} = {c} + {d}"
        # off by one on one side, or the second pair's total taken for the first's end (3 + 2 = 4 + 2 for 3 + 2 = 4 + 1)
        wrong = [
            (f"{a} + {b} = {c} + {d + 1}", dx.NEAR_NUMBER),
            (f"{a} + {b} = {c + 1} + {d}", dx.NEAR_NUMBER),
            (f"{a} + {b} = {c} + {max(d - 1, 0) if d > 0 else d + 2}", dx.NEAR_NUMBER),
        ]
        text = f"Both sides make {total}."  # not the four numbers: every sentence said is a clip, so a line stays few
    no = "No, add them up and check." if top == TRUE_TOTAL else "No, work out both sides. They must make the same."
    seen = {right}
    tiles = [(right, "")]
    for s, why in wrong:
        if s not in seen and len(tiles) < max(2, min(choices, 3)):
            seen.add(s)
            tiles.append((s, why))
    rng.shuffle(tiles)
    return Body(
        prompt="Which is true?",
        say="Which one is true?",
        options=[
            Option(
                id=f"t{i}",
                picture=s,
                word=s,
                correct=s == right,
                feedback=f"Yes! {text}" if s == right else no,
                distractor=why,
                reveal=f"It was the one where {text[0].lower()}{text[1:]}"
                if s == right and top != TRUE_TOTAL
                else (f"The right one was {s}: {text[0].lower()}{text[1:]}" if s == right else ""),
            )
            for i, (s, why) in enumerate(tiles)
        ],
        answer=f"t{[s for s, _ in tiles].index(right)}",
    )


# Missing in a sum


def sum_gap(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = EITHER_GAP if top is None else top
    take = top >= TAKE_AWAY_GAP and (top == TAKE_AWAY_GAP or rng.random() < 0.5)
    most = 10 if top == GAP_LAST else 20
    first_gap = top >= GAP_ANYWHERE and rng.random() < 0.5
    if take:
        whole = rng.randint(2, most)
        b = rng.randint(1, whole - 1)
        left = whole - b
        # whole - ? = left (answer b) or ? - b = left (answer whole)
        if first_gap:
            n, text, spoken = whole, f"? {MINUS} {b} = {left}", f"What take away {b} leaves {left}?"
            # The whole is the largest number here, so at two tiles these would give it away.
            preferred = [(left, dx.GIVEN), (b, dx.GIVEN), (abs(left - b), dx.WRONG_OPERATION)] if choices > 2 else []
            done = f"{whole} take away {b} leaves {left}."
        else:
            n, text, spoken = b, f"{whole} {MINUS} ? = {left}", f"{whole} take away what leaves {left}?"
            # At two tiles the whole would always be the larger (as `calculation.take_missing`).
            preferred = [(left, dx.GIVEN), (whole, dx.WHOLE_AMOUNT)] if choices > 2 else []
            done = f"{whole} take away {b} leaves {left}."
        high = whole if not first_gap else whole + left
    else:
        whole = rng.randint(2, most)
        a = rng.randint(1, whole - 1)
        n = whole - a
        if first_gap:
            text, spoken = f"? + {a} = {whole}", f"What add {a} makes {whole}?"
        else:
            text, spoken = f"{a} + ? = {whole}", f"{a} add what makes {whole}?"
        # At two tiles the total would always be the larger, so "the smaller one" would win (as `calculation.add_missing`).
        preferred = [(whole, dx.WHOLE_AMOUNT), (whole + a, dx.WRONG_OPERATION), (a, dx.GIVEN)] if choices > 2 else []
        done = f"{a} add {n} makes {whole}."
        high = whole + a
    tiles, answer = _numeral_tiles(rng, n, choices, preferred, 0, max(high, 5), done)
    return Body(prompt=text, say=spoken, options=tiles, answer=answer)


# Ten more, ten less


def ten_more(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = TEN_MORE_OR_LESS if top is None else top
    most = 50 if top == TEN_MORE_TO_50 else 100
    less = top == TEN_MORE_OR_LESS and rng.random() < 0.5
    start = rng.randint(10, most) if less else rng.randint(0, most - 10)
    n = start - 10 if less else start + 10
    word = "less" if less else "more"
    other = start + 10 if less else start - 10
    preferred = [(start + (-1 if less else 1), dx.ONE_NOT_TEN), (other, dx.WRONG_WAY)]
    preferred = [(k, why) for k, why in preferred if 0 <= k <= most]
    done = f"10 {word} than {start} is {n}."
    tiles, answer = _numeral_tiles(rng, n, choices, preferred, 0, most, done)
    return Body(
        prompt=f"10 {word} than {start}?",
        say=f"What is ten {word} than {start}?",
        options=tiles,
        answer=answer,
    )


# Held out of practice: the same four skills in another form, to check each carries over


def _text_tiles(
    rng: random.Random, right: str, wrong: Sequence[tuple[str, str]], choices: int, text: str, no: str
) -> tuple[list[Option], str]:
    """A tile for each sentence, the right one and `choices - 1` of the wrong ones."""
    tiles = [(right, "")]
    for t, why in wrong:
        if t != right and t not in {x for x, _ in tiles} and len(tiles) < choices:
            tiles.append((t, why))
    rng.shuffle(tiles)
    options = [
        Option(
            id=f"t{i}",
            picture=t,
            word=t,
            correct=t == right,
            feedback=f"Yes! {text}" if t == right else no,
            distractor=why,
            reveal=f"The right one was {t}: {text[0].lower()}{text[1:]}" if t == right else "",
        )
        for i, (t, why) in enumerate(tiles)
    ]
    return options, f"t{[t for t, _ in tiles].index(right)}"


def sign_words(rng: random.Random, choices: int) -> Body:
    """Transfer for Which sign: the sentence is said in words and the number sentence is the answer."""
    a = rng.randint(0, 20)
    b = rng.choice([k for k in range(0, 21) if k != a])
    right_sign = _sign(a, b)
    words = {LESS: "less than", MORE: "more than"}[right_sign]
    right = f"{a} {right_sign} {b}"
    wrong = [
        (f"{a} {MORE if right_sign == LESS else LESS} {b}", dx.REVERSED_SIGN),
        (f"{b} {right_sign} {a}", dx.REVERSED_SIGN),
        (f"{a} {SAME} {b}", dx.SAME_TAKEN),
    ]
    options, answer = _text_tiles(
        rng, right, wrong, max(2, min(choices, 3)), f"{a} is {words} {b}.", "No, check which way the sign goes."
    )
    return Body(prompt=f"{a} is {words} {b}.", say=f"Which says {a} is {words} {b}?", options=options, answer=answer)


def make_balance(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Transfer for Which is true: a sum on each side with one number missing ("3 + 2 = 4 + ?")."""
    while True:  # the number to find must not be one already printed in the heading
        total = rng.randint(4, 20 if top is None else top)  # `top`: the largest total
        a = rng.randint(1, total - 1)
        c = rng.randint(1, total - 1)
        n = total - c
        if n not in (a, total - a, c):
            break
    preferred = [(total, dx.WHOLE_AMOUNT), (a, dx.GIVEN), (total - a if total - a != n else total + 1, dx.NEAR_NUMBER)]
    tiles, answer = _numeral_tiles(rng, n, choices, preferred, 0, max(total + 1, 5), f"Both sides make {total}.")
    return Body(
        prompt=f"{a} + {total - a} = {c} + ?",
        say="What number makes both sides the same?",
        options=tiles,
        answer=answer,
    )


def gap_filled(rng: random.Random, choices: int) -> Body:
    """Transfer for Missing in a sum: the number is given and the sentence is the answer ("put 4 in the gap")."""
    n = rng.randint(1, 9)
    a = rng.randint(1, 10)
    right = f"{a} + □ = {a + n}"  # a box, so that "?" is not both the gap and the question
    wrong = [
        (f"{a} + □ = {a + n + 1}", dx.NEAR_NUMBER),
        (f"{a} + □ = {a + n - 1}", dx.NEAR_NUMBER),
        (f"{a} + □ = {n}", dx.GIVEN),
    ]
    options, answer = _text_tiles(
        rng,
        right,
        wrong,
        max(2, min(choices, 3)),
        f"{a} add {n} makes {a + n}.",
        "No, put the number in the gap and add.",
    )
    return Body(
        prompt=f"Put {n} in the gap.",
        say=f"Put {n} in the gap. Which sentence is true?",
        options=options,
        answer=answer,
    )


def ten_apart(rng: random.Random, choices: int) -> Body:
    """Transfer for Ten more, ten less: which pair of numbers is ten apart."""
    a = rng.randint(0, 90)
    right = f"{a} and {a + 10}"
    wrong = [
        (f"{a} and {a + 1}", dx.ONE_NOT_TEN),
        (f"{a} and {a + 9}", dx.NEAR_NUMBER),
        (f"{a} and {a + 11}", dx.NEAR_NUMBER),
        (f"{a} and {a + 20}", dx.NEAR_NUMBER),
    ]
    options, answer = _text_tiles(
        rng,
        right,
        wrong,
        max(2, min(choices, 3)),
        f"{a + 10} is 10 more than {a}.",
        "No, count on from one to the other.",
    )

    def why(o: Option) -> Option:
        low, high = (int(x) for x in o.word.split(" and "))
        line = f"No, those differ by {high - low}. Which two numbers are ten apart? Add ten to the first one to check."
        return o if o.correct else o.model_copy(update={"feedback": line})

    options = [why(o) for o in options]
    return Body(
        prompt="Which two numbers are ten apart?",
        say="Which two numbers are ten apart?",
        options=options,
        answer=answer,
    )


# The skills these kinds assess (packs/maths-equations.toml).
SKILLS = frozenset(
    {
        "maths.comparison.signs",
        "maths.equality.balance",
        "maths.equality.unknown",
        "maths.place_value.ten_more_less",
    }
)

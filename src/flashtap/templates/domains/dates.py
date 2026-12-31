"""The days of the week and the months of the year (packs/time.toml, 0.32.0): their order, the one before and after,
and yesterday, today and tomorrow.

The names are fixed lists here rather than words in a pack, as the numerals are: they are not content to choose
between, and nothing about them changes by edition. The week starts on Monday, as it does in UK schools and ISO 8601,
so "first in the week" has one answer. A round never reads the real date: "today" is always a day the round names, so
the same seed gives the same round on any day, and a learner who plays on a Sunday is not told it is Tuesday.

A day or month is a word on its tile (there is no picture of Tuesday), said when it is tapped, so a learner who cannot
read the word yet can still hear it. Steps of difficulty change how many tiles there are and where a run may start
(`top`, below), never the words.

- **Days in order**, **Months in order** (`sequence`): a run of days (months) into first, second... places. The
  first steps start on Monday (January), the way the names are first learnt by heart; the later ones start anywhere,
  going round past Sunday (December), and the prompt names the first, so there is one right order.
- **Missing day**, **Missing month** (`fill_missing`): a run of four with one gap. The names next to the gap are
  among the wrong ones, as the numbers next to the gap are in Missing number.
- **Tomorrow** (`select_one`): "Pretend today is Tuesday. What day is tomorrow?" (0.44.0: "Pretend", as the owner asked, so
  the day named is not taken for the real one) The first steps ask only for tomorrow;
  later ones ask for yesterday too. The day on the other side (Monday, for tomorrow) is always offered when there is
  room: tapping it is `maths.misconception.yesterday_tomorrow` (`flashtap.mistakes`), and today itself is the next.

Cues (the owner, 2026-11-29): at the first steps each tile has its number under its name (Monday 1), and a month
is drawn as its season or the day it is known for with "12 December" under it; the later steps take the picture away,
then the number (`cue`, below). Play reads the tiles aloud once in turn and says one when a mouse comes over it
(`Round.read_aloud`), so a learner who cannot read the names can still play.

Transfer kinds (held out of practice, `rounds.Template.held_out`):

- **First day**, **First month** (`select_one`): the earliest (or latest) of a few days in the week (months in the
  year), as Biggest number checks Order: one end of a set picked, not a run arranged from its start.
- **Day after**, **Month after** (`select_one`): the one after (or before) a named day, asked straight out rather
  than inside a run whose rhythm can carry a learner to the gap, as One more checks Missing number.
- **Today** (`select_one`): "Yesterday was Monday. What day is it today?" The day is given from the other end, so a
  learner who has only learnt "tomorrow is the next one" has to turn it round. Two days on (the other side's error)
  is offered first.

`top` for these kinds is the latest place in the week (year) a run may start, counted from 0 (Monday, January): 0
starts on Monday, 6 (11) anywhere. For Tomorrow it is 0 for tomorrow only and 1 for either. None (a round played by
hand) is the widest.
"""

import random
from collections.abc import Sequence
from dataclasses import replace

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import Option, Piece

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
# A picture for each month at the first steps (the owner, 2026-11-29: "their number and a representative pic (ie
# season or holiday) as well as the name to make easier"), the UK's: its season or the day it is known for. Each is
# different, so a round's tiles stay told apart by their pictures.
MONTH_PICTURES = (
    "noto:snowflake",  # January: snow
    "noto:heart-with-ribbon",  # February: Valentine's heart
    "noto:tulip",  # March: tulip, spring
    "noto:hatching-chick",  # April: chick, Easter
    "noto:cherry-blossom",  # May: blossom
    "noto:sun",  # June: sun
    "noto:beach-with-umbrella",  # July: the beach, the summer holidays
    "noto:soft-ice-cream",  # August: ice cream
    "noto:backpack",  # September: school bag, back to school
    "noto:jack-o-lantern",  # October: pumpkin, Halloween
    "noto:fireworks",  # November: fireworks, Bonfire Night
    "noto:christmas-tree",  # December: Christmas tree
)
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth")
RUN = 4  # names shown in a Missing run, the gap included
ORDER_MOST_DAYS, ORDER_MOST_MONTHS = 7, 6  # the most pieces an Order round lays out: the whole week, half the year


def _key(names: Sequence[str]) -> str:
    return "d" if names is DAYS else "m"


def _id(names: Sequence[str], i: int) -> str:
    return f"{_key(names)}_{names[i % len(names)].lower()}"


def _word(names: Sequence[str]) -> str:
    return "day" if names is DAYS else "month"


def _span(names: Sequence[str]) -> str:
    return "week" if names is DAYS else "year"


def wrong_line(names: Sequence[str], tapped: int, answer: int, question: str) -> str:
    """Where the tapped name sits, to teach the order, then the question again. A neighbour that is the answer is left
    out, so the line never names it."""
    n = len(names)
    before, after = (tapped - 1) % n, (tapped + 1) % n
    if answer == before:
        place = f"comes just before {names[after]}"
    elif answer == after:
        place = f"comes just after {names[before]}"
    else:
        place = f"comes between {names[before]} and {names[after]}"
    return f"No, that's {names[tapped]}. {names[tapped]} {place}. {question}"


def _options(
    names: Sequence[str],
    shown: Sequence[tuple[int, str]],
    answer: int,
    success: str,
    question: str,
    reveal: str = "",
) -> list[Option]:
    return [
        Option(
            id=_id(names, i),
            picture=names[i],
            word=names[i],
            correct=i == answer,
            feedback=success if i == answer else wrong_line(names, i, answer, question),
            distractor=why,
            # said on a miss: "The right one was the Monday" is what the general sentence would make of a name
            reveal=(reveal or f"The right one was {names[i]}.") if i == answer else "",
        )
        for i, why in shown
    ]


def _with(
    rng: random.Random,
    names: Sequence[str],
    answer: int,
    choices: int,
    preferred: Sequence[tuple[int, str]],
    asked: int,
) -> list[tuple[int, str]]:
    """The answer and `choices - 1` wrong names: `preferred` first, in order, then the nearest to the answer in the
    cycle, then any; shuffled. The name the question gives (`asked`) is never offered: it is on screen already."""
    n = len(names)
    near = sorted(range(n), key=lambda i: (min((i - answer) % n, (answer - i) % n), rng.random()))
    wrong = dx.fill(rng, choices - 1, [*preferred, *((i, dx.NEAR_IN_ORDER) for i in near)], [], {answer, asked})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return shown


TOMORROW_ONLY = 0  # Tomorrow's `top`: ask only for tomorrow; 1 asks for either


# Transfer kinds


ENDS = ("first", "last")


def _first(rng: random.Random, names: Sequence[str], choices: int) -> Body:
    picked = rng.sample(range(len(names)), max(2, min(choices, len(names))))
    end = rng.choice(ENDS)
    answer = min(picked) if end == "first" else max(picked)
    others = sorted(i for i in picked if i != answer)
    shown = [(answer, ""), *((i, dx.NEAR_IN_ORDER if abs(i - answer) == 1 else dx.RANDOM) for i in others)]
    rng.shuffle(shown)
    what, span = _word(names), _span(names)
    # "Of these": the key is the end among the names shown, so asked of the whole week it would mark Friday as last
    # with Sunday off the board.
    prompt = f"Which of these {what}s comes {end} in the {span}?"
    return Body(
        prompt=prompt,
        options=_options(names, shown, answer, f"Yes! Of these, {names[answer]} comes {end}.", prompt),
        answer=_id(names, answer),
    )


def first_day(rng: random.Random, choices: int) -> Body:
    return _first(rng, DAYS, choices)


def first_month(rng: random.Random, choices: int) -> Body:
    return _first(rng, MONTHS, choices)


def _after(rng: random.Random, names: Sequence[str], choices: int) -> Body:
    n = len(names)
    given = rng.randrange(n)
    after = rng.random() < 0.5
    answer = (given + (1 if after else -1)) % n
    other = (given + (-1 if after else 1)) % n
    word = "after" if after else "before"
    shown = _with(rng, names, answer, choices, [(other, dx.OTHER_SIDE)], given)
    prompt = f"What {_word(names)} comes {word} {names[given]}?"
    return Body(
        prompt=prompt,
        show=names[given],
        options=_options(names, shown, answer, f"Yes! {names[answer]} comes {word} {names[given]}.", prompt),
        answer=_id(names, answer),
    )


def day_after(rng: random.Random, choices: int) -> Body:
    return _after(rng, DAYS, choices)


def month_after(rng: random.Random, choices: int) -> Body:
    return _after(rng, MONTHS, choices)


def today(rng: random.Random, choices: int) -> Body:
    n = len(DAYS)
    answer = rng.randrange(n)
    from_yesterday = rng.random() < 0.5
    given = (answer + (-1 if from_yesterday else 1)) % n
    # counting the wrong way from the given day lands two away from today: the yesterday-tomorrow swap
    wrong_way = (given + (-1 if from_yesterday else 1)) % n
    shown = _with(rng, DAYS, answer, choices, [(wrong_way, dx.OTHER_SIDE)], given)
    clue = f"Pretend yesterday was {DAYS[given]}." if from_yesterday else f"Pretend tomorrow is {DAYS[given]}."
    prompt = f"{clue} What day is it today?"
    return Body(
        prompt=prompt,
        show=DAYS[given],
        options=_options(DAYS, shown, answer, f"Yes! Today would be {DAYS[answer]}.", prompt),
        answer=_id(DAYS, answer),
    )


# Cues (0.32.0): what a tile shows besides its name, for a learner who cannot read the names yet. The steps of the
# practice kinds take them away one at a time (rounds.Level `cue`); the transfer kinds have none, since a skill that
# carries over is read from the names alone. Every tile of a round gets the same cue, so none points at the answer.
CUE_NONE, CUE_NUMBER, CUE_PICTURE = 0, 1, 2  # the name alone; its number under it; a month's picture with both under


def cue(body: Body, level: int | None) -> Body:
    """The round's tiles with their cues at `level` (None, a round played by hand: every cue there is). A day has its
    number (Monday is 1, as the week starts on Monday); a month its picture, then its number."""
    shown = CUE_PICTURE if level is None else level

    def drawn(tile_id: str) -> tuple[str, str]:
        names = DAYS if tile_id.startswith("d_") else MONTHS
        i = next(j for j, n in enumerate(names) if n.lower() == tile_id[2:])
        if names is MONTHS and shown >= CUE_PICTURE:
            return MONTH_PICTURES[i], f"{i + 1} {names[i]}"
        return names[i], str(i + 1) if shown >= CUE_NUMBER else ""

    def options() -> list[Option]:
        out: list[Option] = []
        for o in body.options:
            picture, caption = drawn(o.id)
            out.append(o.model_copy(update={"picture": picture, "caption": caption}))
        return out

    def pieces() -> list[Piece]:
        out: list[Piece] = []
        for p in body.pieces:
            picture, caption = drawn(p.id)
            out.append(p.model_copy(update={"picture": picture, "caption": caption}))
        return out

    return replace(body, options=options(), pieces=pieces())

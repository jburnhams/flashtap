"""Repeating patterns and paying with coins (0.58.0): two more early skills the research places in its first bands
(`maths.geometry.position.object_patterns` at L0.3, `maths.measurement.money.pay_to_10p` at L0.4), new to the packs
(`packs/maths-early.toml`). Pictures and plain text only; nothing here is a spoken sound.

- **What comes next** (`select_one`): a row of pictures with the next one hidden ("?"), the pictures to pick from. The
  row repeats a unit (AB, then AAB and ABB, then ABC) and is shown at least twice over, so the next one is only one
  thing. Wrong tiles are named: the picture just shown (`REPEATED_LAST`, the slip of a learner who sees a run and not
  a unit), then the others. Nothing says which pictures they are: the lines are the same for every pattern, so the
  voice has a handful of sentences however many pictures there are.
- **Missing in a pattern** (`select_one`, held out): the hidden picture is inside the row, with the pattern going on
  after it, so the unit has to be seen and not just continued.
- **Pay exactly** (`select_one`): "Pay 7p": the coins to pick from are written ("5p and 2p"); coins are 1p, 2p, 5p
  and 10p. Steps: to 5p; to 10p; to 10p with three or four coins. Wrong sets make one or two pence more or less
  (`NEAR_NUMBER`).
- **How much are the coins** (`select_one`, held out): the coins are shown as a sum ("5p 2p 1p") and the total is
  picked. The wrong totals are the number of coins ("3p": `COINS_COUNTED`) and one or two more or less.
"""

import random
from typing import cast

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.mechanics import CoinsDrawing, MoneyValue, Option

MOST = 4  # tiles to pick from at most
COIN_VALUES = (1, 2, 5, 10)
UNITS = {  # pattern name -> the unit as indexes into the pictures chosen
    "AB": (0, 1),
    "AAB": (0, 0, 1),
    "ABB": (0, 1, 1),
    "ABC": (0, 1, 2),
}

# `top` for What comes next: 0 AB; 1 AB, AAB, ABB; 2 and ABC.
PATTERN_AB, PATTERN_THREE, PATTERN_ABC = 0, 1, 2
# `top` for Pay exactly: the most to pay, and from the third step more coins.
PAY_TO_5, PAY_TO_10, PAY_FOUR_COINS = 0, 1, 2


def _units(top: int) -> list[str]:
    return ["AB"] if top == PATTERN_AB else ["AB", "AAB", "ABB"] if top == PATTERN_THREE else list(UNITS)


def _pictures(rng: random.Random, k: int) -> list[str]:
    """`k` different pictures from the catalogue, drawn by name (no word is said, though a screen reader reads it)."""
    return [t.picture for t in rng.sample(lexicon.picture_pool(), k)]


def _name(picture: str) -> str:
    return next(t.word for t in lexicon.picture_pool() if t.picture == picture)


def _tiles(
    rng: random.Random, right: str, preferred: list[tuple[str, str]], pool: list[str], choices: int
) -> list[Option]:
    """The right picture and `choices - 1` wrong ones: the named slips first, then others from `pool`."""
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, pool, {right})
    shown = [(right, ""), *wrong]
    rng.shuffle(shown)
    return [
        Option(
            id=f"x{i}",
            picture=p,
            word=_name(p),
            correct=p == right,
            feedback="Yes! That is what comes next." if p == right else "No, look at the pattern again.",
            distractor=why,
            reveal="That one carries the pattern on." if p == right else "",
        )
        for i, (p, why) in enumerate(shown)
    ]


def _answer_id(options: list[Option], right: str) -> str:
    return next(o.id for o in options if o.picture == right)


def what_next(rng: random.Random, choices: int, top: int | None = None) -> Body:
    unit = UNITS[rng.choice(_units(PATTERN_ABC if top is None else top))]
    kinds = max(unit) + 1
    pics = _pictures(rng, max(kinds + MOST, 5))
    pool_in = pics[:kinds]
    length = len(unit) * 2 + rng.randrange(len(unit))  # two whole runs and some, so only one thing can come next
    row = [pool_in[unit[i % len(unit)]] for i in range(length)]
    right = pool_in[unit[length % len(unit)]]
    slips = [(row[-1], dx.REPEATED_LAST)] if row[-1] != right else []
    slips += [(p, dx.RANDOM) for p in pool_in if p != right and p != row[-1]]
    options = _tiles(rng, right, slips, pics, choices)
    return Body(
        prompt="What comes next?",
        say="What comes next in the pattern?",
        show=" ".join([*row, "?"]),
        options=options,
        answer=_answer_id(options, right),
    )


def missing_in_pattern(rng: random.Random, choices: int) -> Body:
    """Transfer for What comes next: the gap is inside the row and the pattern goes on after it."""
    unit = UNITS[rng.choice(list(UNITS))]
    kinds = max(unit) + 1
    pics = _pictures(rng, max(kinds + MOST, 5))
    length = len(unit) * 2 + len(unit)  # three runs: a gap in the middle has the pattern on both sides
    row = [pics[unit[i % len(unit)]] for i in range(length)]
    gap = rng.randrange(len(unit), length - 1)
    right = row[gap]
    shown = [("?" if i == gap else p) for i, p in enumerate(row)]
    slips = [(row[gap - 1], dx.REPEATED_LAST)] if row[gap - 1] != right else []
    options = _tiles(rng, right, slips, pics, choices)
    return Body(
        prompt="What is missing?",
        say="What is missing from the pattern?",
        show=" ".join(shown),
        options=options,
        answer=_answer_id(options, right),
    )


# Pay exactly


def _coin_values(coins: list[int]) -> list[MoneyValue]:
    """The coins, biggest first, as the values a drawing can show (every coin the kinds use is one)."""
    return cast("list[MoneyValue]", sorted(coins, reverse=True))


def _coins_text(coins: list[int]) -> str:
    parts = [f"{c}p" for c in sorted(coins, reverse=True)]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + f" and {parts[-1]}"


def _split(rng: random.Random, total: int, top: int) -> list[int]:
    """Coins from 1p, 2p, 5p, 10p that make `total` (at most four from the third step, three before): a random way."""
    most = 4 if top >= PAY_FOUR_COINS else 3
    while True:
        left = total
        coins: list[int] = []
        while left and len(coins) < most:
            fits = [c for c in COIN_VALUES if c <= left]
            coins.append(rng.choice(fits))
            left -= coins[-1]
        if not left:
            return coins


def pay_exactly(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = PAY_FOUR_COINS if top is None else top
    total = rng.randint(2, 5 if top == PAY_TO_5 else 10)
    near = [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(total, 2, 10 if top else 5, rng)]
    shown = [(total, ""), *dx.fill(rng, min(choices, 3) - 1, near, range(2, 11), {total})]
    rng.shuffle(shown)
    sets = {k: _split(rng, k, top) for k, _ in shown}
    return Body(
        prompt=f"Pay {total}p.",
        say=f"Which coins pay {total} pence?",
        options=[
            Option(
                id=f"c{k}",
                picture=_coins_text(sets[k]),  # keeps the tiles told apart; the coins are drawn (`drawing`)
                word=_coins_text(sets[k]),
                drawing=CoinsDrawing(pence=_coin_values(sets[k])),
                correct=k == total,
                feedback=f"Yes! That makes {total}p." if k == total else f"No, that makes {k}p.",
                distractor=why,
                reveal=f"That makes {total}p." if k == total else "",
            )
            for k, why in shown
        ],
        answer=f"c{total}",
    )


def coins_total(rng: random.Random, choices: int) -> Body:
    """Transfer for Pay exactly: the coins are shown and the total is picked."""
    total = rng.randint(3, 10)
    coins = _split(rng, total, PAY_FOUR_COINS)
    while len(coins) < 2:  # a lone coin is read, not added
        coins = _split(rng, total, PAY_FOUR_COINS)
    preferred = [(len(coins), dx.COINS_COUNTED)] if len(coins) != total else []
    preferred += [(k, dx.NEAR_NUMBER) for k in dx.near_numbers(total, 2, 12, rng)]
    shown = [(total, ""), *dx.fill(rng, min(choices, 3) - 1, preferred, range(2, 13), {total})]
    rng.shuffle(shown)
    return Body(
        prompt="How much is that altogether?",
        say="How much are the coins altogether?",
        show=" ".join(f"{c}p" for c in sorted(coins, reverse=True)),
        drawing=CoinsDrawing(pence=_coin_values(coins)),
        options=[
            Option(
                id=f"t{k}",
                picture=f"{k}p",
                word=f"{k}p",
                correct=k == total,
                feedback=f"Yes! That is {total}p." if k == total else f"No, that is not {k}p.",
                distractor=why,
                reveal=f"It was {total}p." if k == total else "",
            )
            for k, why in shown
        ],
        answer=f"t{total}",
    )

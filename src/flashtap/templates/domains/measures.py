"""Measures, money, 3-D shapes and turns (0.44.0): the fifth Year 1 strand of docs/curriculum-year1.md, over the skills
in packs/measures.toml. Every picture is one of strata-react's drawings (`mechanics.Drawing`: `LengthBar`, `Balance`,
`FillLevel`, `Money`, `Solid`, `TurnArrow`), on a tile in place of its picture or as the big picture, never a photo.

Practice kinds, each with steps of difficulty (`top`, the module's constants), easiest first:

- **Longer and taller** (`select_one`): "Which is the longest?" Ribbons or pencils far apart in length, then the
  shortest too, then stood up (tallest), then rows and towers of cubes one cube apart.
- **Heavier** (`select_one`): a balance shown, "Which is heavier?" The things first differ as much in size as in
  weight (an elephant and a mouse); then lighter is asked too; then a big light thing against a small heavy one (a
  balloon and a stone), the probe for `maths.misconception.bigger_is_heavier`; then a level balance, whose answer is
  "the same".
- **Fuller** (`select_one`): glasses of water. Full or empty, then among three, then half full among a quarter and three
  quarters, then the most or least water among levels close together.
- **Find the coin** (`select_one`): "Find the 20p." Coins drawn to scale, of different metals first, then any, then
  coins that look alike (1p and 2p, 20p and 50p), then 2p beside £2 and notes beside coins.
- **Worth more** (`select_one`): two coins, the bigger worth more first; then any two; then the bigger worth less (a 2p
  and a 5p), the probe for `maths.misconception.bigger_coin_more`; then the most of three or four, notes among them.
- **3-D shapes** (`select_one`): "Find the cube." Cube, sphere, cylinder and cone, then every shape with its look-alike
  (a cube and a cuboid, a cone and a pyramid), then beside the flat shape of its face (a square for a cube).
- **Turns** (`select_one`): an arrow and a turn drawn round it; "Where does it point now?" Half turns, then whole turns
  too, then quarter turns clockwise, then either way (the probe for `maths.misconception.turn_wrong_way`), then
  three-quarter turns.

Transfer kinds (held out of practice): **How many cubes** (a row or tower of cubes, its length among numerals), **Which
balance** (a sentence says which is heavier; the balance that shows it), **How full** (a glass; its fill in words read
aloud), **Name the coin** (a coin or note; its value in words read aloud), **More pence** (two values heard and written,
no coins drawn), **Name the shape** (a 3-D shape; its name read aloud, beside its face's) and **Name the turn** (a turn
drawn; its name read aloud).
"""

import random
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import (
    BalanceDown,
    BalanceDrawing,
    Drawing,
    Facing,
    FillDrawing,
    Fraction,
    FractionOutline,
    LengthDrawing,
    LengthLook,
    MoneyDrawing,
    Option,
    SolidDrawing,
    SolidShape,
    TurnDrawing,
)

MOST = 4  # tiles at most in every kind here (`rounds.Template.most`): four facings, and beyond four the pictures shrink
BALANCE_MOST = 3  # Which balance: one side down, the other, or level


def _option(
    id_: str, word: str, correct: bool, feedback: str, why: str = "", reveal: str = "", drawing: Drawing | None = None
) -> Option:
    return Option(
        id=id_,
        picture=id_ if drawing else word,  # a drawn tile's picture is never shown: it keeps the tiles told apart
        word=word,
        correct=correct,
        feedback=feedback,
        distractor="" if correct else why,
        reveal=reveal if correct else "",
        drawing=drawing,
    )


def _deal(rng: random.Random, right: Option, wrong: Sequence[Option], choices: int) -> list[Option]:
    """The right option and the first `choices - 1` wrong ones (each list in its order of preference), shuffled."""
    out = [right, *wrong[: choices - 1]]
    rng.shuffle(out)
    return out


# ------------------------------------------------------------------------------------------------ longer and taller
# `top` for Longer: 0 along, the longest, far apart; 1 along, longest or shortest; 2 stood up, tallest or shortest;
# 3 (or None) cubes one apart, any of them.
LONG_FAR, LONG_SHORT, TALL, CUBES_CLOSE = 0, 1, 2, 3
FRAME = 10  # every length is drawn on a frame of ten cubes, the same on every tile


def _lengths(rng: random.Random, n: int, gap: int) -> list[int]:
    """`n` different lengths from 1 to FRAME, at least `gap` apart."""
    while True:
        picked = sorted(rng.sample(range(1, FRAME + 1), n))
        if all(b - a >= gap for a, b in pairwise(picked)):
            return picked


def longer(rng: random.Random, choices: int, top: int | None = None) -> Body:
    choices = min(choices, MOST)
    step = CUBES_CLOSE if top is None else top
    upright = step == TALL or (step == CUBES_CLOSE and rng.random() < 0.5)
    looks: list[LengthLook] = (
        ["cubes"] if step == CUBES_CLOSE else ["pencil", "cubes"] if upright else ["ribbon", "pencil"]
    )
    look = rng.choice(looks)
    most = step == LONG_FAR or rng.random() < 0.5
    sizes = _lengths(rng, choices, 1 if step == CUBES_CLOSE else 3 if step == LONG_FAR else 2)
    big, small = (
        ("taller", "tallest") if upright and most else ("longer", "longest") if most else ("shorter", "shortest")
    )
    asked = big if choices == 2 else small
    answer = max(sizes) if most else min(sizes)
    other_end = min(sizes) if most else max(sizes)
    noun = "tower" if upright and look == "cubes" else "row" if look == "cubes" else look

    def tile(n: int) -> Option:
        cubes = f"{n} cube{'s' if n > 1 else ''}"
        word = f"a {noun} of {cubes}" if look == "cubes" else f"a {look} {cubes} {'tall' if upright else 'long'}"
        if n == answer:
            feedback, why = f"Yes! That one is the {small if choices > 2 else asked}.", ""
        elif n == other_end:
            opposite = ("shortest" if most else "tallest" if upright else "longest") if choices > 2 else ""
            feedback = f"No, that one is the {opposite}." if opposite else "No, look at the other one."
            why = dx.OTHER_END
        else:
            feedback, why = (
                f"No, there is a {asked if choices == 2 else small.replace('est', 'er')} one.",
                dx.NOT_THE_MOST,
            )
        return _option(
            f"length{n}",
            word,
            n == answer,
            feedback,
            why,
            f"The {asked} one was {cubes}.",
            LengthDrawing(length=n, max=FRAME, look=look, upright=upright),
        )

    tiles = [tile(n) for n in sizes]
    rng.shuffle(tiles)
    return Body(
        prompt=f"Which is {asked}?" if choices == 2 else f"Which is the {asked}?",
        options=tiles,
        answer=f"length{answer}",
    )


def how_many_cubes(rng: random.Random, choices: int) -> Body:
    """How many cubes (transfer): a row or tower of cubes shown, its length among numerals."""
    choices = min(choices, MOST)
    n = rng.randint(2, FRAME)
    upright = rng.random() < 0.5
    near = dx.near_numbers(n, 1, FRAME, rng)[: choices - 1]
    what = "tall is the tower" if upright else "long is the row"
    tiles = [
        _option(
            str(k),
            str(k),
            k == n,
            f"Yes! It is {n} cubes {'tall' if upright else 'long'}." if k == n else "No, count the cubes again.",
            dx.NEAR_NUMBER,
            f"It was {n} cubes.",
        )
        for k in [n, *near]
    ]
    rng.shuffle(tiles)
    return Body(
        prompt=f"How many cubes {what}?",
        drawing=LengthDrawing(length=n, max=FRAME, look="cubes", upright=upright),
        options=tiles,
        answer=str(n),
    )


# ------------------------------------------------------------------------------------------------------- heavier
# `top` for Heavier: 0 heavier, the heavy thing also the big one; 1 heavier or lighter; 2 a big light thing against a
# small heavy one; 3 (or None) a level balance may come, and "the same" is a tile.
HEAVY_PLAIN, HEAVY_LIGHTER, HEAVY_SURPRISE, HEAVY_LEVEL = 0, 1, 2, 3


@dataclass(frozen=True)
class _Thing:
    id: str
    picture: str
    word: str  # "the elephant"


def _thing(picture: str, word: str) -> _Thing:
    return _Thing(word.removeprefix("the ").replace(" ", "_"), picture, word)


# (heavier, lighter): plain pairs, where the heavy thing is the bigger too; surprising ones, where it is the smaller.
PLAIN_PAIRS = (
    (_thing("noto:elephant", "the elephant"), _thing("noto:mouse-face", "the mouse")),
    (_thing("noto:automobile", "the car"), _thing("noto:bicycle", "the bike")),
    (_thing("noto:watermelon", "the melon"), _thing("noto:cherries", "the cherries")),
    (_thing("noto:books", "the books"), _thing("noto:pencil", "the pencil")),
    (_thing("noto:cow", "the cow"), _thing("noto:chicken", "the hen")),
)
SURPRISE_PAIRS = (
    (_thing("noto:rock", "the stone"), _thing("noto:balloon", "the balloon")),
    (_thing("noto:brick", "the brick"), _thing("noto:teddy-bear", "the teddy")),
    (_thing("noto:hammer", "the hammer"), _thing("noto:feather", "the feather")),
)
# Two things of about the same weight, for a level balance.
EVEN_PAIRS = (
    (_thing("noto:red-apple", "the apple"), _thing("noto:pear", "the pear")),
    (_thing("noto:soccer-ball", "the ball"), _thing("noto:cupcake", "the cake")),
)
SAME = _Thing("same", "noto:balance-scale", "the same")


def _thing_tile(t: _Thing, ok: bool, feedback: str, why: str, reveal: str) -> Option:
    return Option(
        id=t.id,
        picture=t.picture,
        word=t.word,
        correct=ok,
        feedback=feedback,
        distractor="" if ok else why,
        reveal=reveal if ok else "",
    )


def heavier(rng: random.Random, choices: int, top: int | None = None) -> Body:
    choices = min(choices, BALANCE_MOST)
    step = HEAVY_LEVEL if top is None else top
    with_same = step == HEAVY_LEVEL and choices > 2
    level = with_same and rng.random() < 0.3
    surprising = step >= HEAVY_SURPRISE and not level
    heavy, light = rng.choice(EVEN_PAIRS if level else SURPRISE_PAIRS if surprising else PLAIN_PAIRS)
    ask_light = step >= HEAVY_LIGHTER and not level and rng.random() < 0.5
    heavy_left = rng.random() < 0.5
    left, right = (heavy, light) if heavy_left else (light, heavy)
    asked = "lighter" if ask_light else "heavier"
    if level:
        reveal = "The balance was level: they weigh the same."
        tiles = [
            _thing_tile(SAME, True, "Yes! The balance is level, so they weigh the same.", "", reveal),
            _thing_tile(heavy, False, "No, the balance is level.", dx.LEVEL, ""),
            _thing_tile(light, False, "No, the balance is level.", dx.LEVEL, ""),
        ]
    else:
        want, other = (light, heavy) if ask_light else (heavy, light)
        reveal = f"It was {want.word}."
        side = "The lighter side goes up." if ask_light else "The heavier side goes down."
        # The big light thing taken for the heavier one is the slip the surprising pairs probe.
        why = dx.BIGGER_LOOKS if surprising and not ask_light else dx.OTHER_END
        tiles = [
            _thing_tile(want, True, f"Yes! {want.word.capitalize()} is {asked}.", "", reveal),
            _thing_tile(other, False, f"No. {side}", why, ""),
        ]
        if with_same:
            tiles.append(_thing_tile(SAME, False, "No, one side is down.", dx.LEVEL, ""))
    rng.shuffle(tiles)
    return Body(
        prompt="Do they weigh the same, or which is heavier?" if with_same and not ask_light else f"Which is {asked}?",
        drawing=BalanceDrawing(
            left=left.picture, right=right.picture, down="level" if level else "left" if heavy_left else "right"
        ),
        options=tiles,
        answer=next(o.id for o in tiles if o.correct),
    )


def which_balance(rng: random.Random, choices: int) -> Body:
    """Which balance (transfer): a sentence says which is heavier; the balance that shows it."""
    choices = min(choices, BALANCE_MOST)
    heavy, light = rng.choice(PLAIN_PAIRS + SURPRISE_PAIRS)
    wrong_sides: list[tuple[BalanceDown, str, str]] = [
        ("right", "the right side down", dx.OTHER_END),
        ("level", "level", dx.LEVEL),
    ]

    def tile(down: BalanceDown, said: str, why: str) -> Option:
        ok = down == "left"
        if ok:
            feedback = "Yes! The heavier side goes down."
        elif down == "level":
            feedback = "No, that balance is level."
        else:
            feedback = "No, the heavier side goes down."
        return _option(
            f"balance_{down}",
            f"a balance, {heavy.word} on the left, {said}",
            ok,
            feedback,
            why,
            "The left side was down.",
            BalanceDrawing(left=heavy.picture, right=light.picture, down=down),
        )

    right = tile("left", "the left side down", "")
    wrong = [tile(d, said, w) for d, said, w in wrong_sides]
    return Body(
        prompt=f"{heavy.word.capitalize()} is heavier than {light.word}. Which balance shows it?",
        options=_deal(rng, right, wrong, choices),
        answer="balance_left",
    )


# --------------------------------------------------------------------------------------------------------- fuller
# `top` for Fuller: 0 full or empty, 2 glasses; 1 full or empty among three; 2 half full among quarters; 3 (or None)
# the most or the least water, levels close together.
FULL_EMPTY, FULL_AMONG, HALF_FULL, MOST_WATER = 0, 1, 2, 3


def fill_words(level: float) -> str:
    """How full a glass is, as strata-react's `fillWords` says it ("half full")."""
    if level <= 0:
        return "empty"
    if level >= 1:
        return "full"
    for at, words in ((0.25, "a quarter full"), (0.5, "half full"), (0.75, "three quarters full")):
        if abs(level - at) < 0.04:
            return words
    if level > 0.85:
        return "nearly full"
    if level < 0.15:
        return "nearly empty"
    return "more than half full" if level > 0.5 else "less than half full"


def _glass(level: float, correct: bool, feedback: str, why: str, reveal: str) -> Option:
    return _option(
        f"glass{round(level * 100)}",
        f"a glass, {fill_words(level)}",
        correct,
        feedback,
        why,
        reveal,
        FillDrawing(level=level),
    )


def fuller(rng: random.Random, choices: int, top: int | None = None) -> Body:
    choices = min(choices, MOST)
    step = MOST_WATER if top is None else top
    if step in (FULL_EMPTY, FULL_AMONG):
        want = rng.choice([0.0, 1.0])
        others = [1.0 - want, 0.5, 0.25 if want else 0.75]
        asked = fill_words(want)
        wrong_why = dx.OTHER_LEVEL
    elif step == HALF_FULL:
        want, asked = 0.5, "half full"
        others = [0.25, 0.75, 1.0]
        rng.shuffle(others)
        wrong_why = dx.OTHER_LEVEL
    else:
        levels = rng.sample([0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9], choices)
        most = rng.random() < 0.5
        want = max(levels) if most else min(levels)
        others = sorted((x for x in levels if x != want), key=lambda x: -abs(x - want))
        asked = "the most water" if most else "the least water"
        wrong_why = dx.NOT_THE_MOST
    prompt = f"Which glass has {asked}?" if step == MOST_WATER else f"Which glass is {asked}?"
    reveal = f"The right one was {fill_words(want)}." if step != MOST_WATER else f"The right one had {asked}."
    right = _glass(
        want,
        True,
        f"Yes! That glass has {asked}." if step == MOST_WATER else f"Yes! That glass is {asked}.",
        "",
        reveal,
    )
    wrong = [
        _glass(
            x,
            False,
            f"No, that glass is {fill_words(x)}."
            if step != MOST_WATER
            else f"No, one has {'more' if 'most' in asked else 'less'}.",
            wrong_why,
            "",
        )
        for x in others
    ]
    return Body(prompt=prompt, options=_deal(rng, right, wrong, choices if step != FULL_EMPTY else 2), answer=right.id)


LEVELS = (0.0, 0.25, 0.5, 0.75, 1.0)


def how_full(rng: random.Random, choices: int) -> Body:
    """How full (transfer): a glass shown; its fill in words, read aloud."""
    choices = min(choices, MOST)
    level = rng.choice(LEVELS)
    near = sorted((x for x in LEVELS if x != level), key=lambda x: (abs(x - level), rng.random()))

    def tile(x: float) -> Option:
        words = fill_words(x)
        ok = x == level
        return _option(
            words.replace(" ", "_"),
            words,
            ok,
            f"Yes! It is {words}." if ok else f"No, it is not {words}.",
            dx.OTHER_LEVEL,
            f"It was {words}.",
        )

    return Body(
        prompt="How full is the glass?",
        drawing=FillDrawing(level=level),
        options=_deal(rng, tile(level), [tile(x) for x in near], choices),
        answer=fill_words(level).replace(" ", "_"),
        read_aloud=True,
        say_on_hover=True,
    )


# ------------------------------------------------------------------------------------------------------------ money
COINS: tuple[int, ...] = (1, 2, 5, 10, 20, 50, 100, 200)
NOTES: tuple[int, ...] = (500, 1000, 2000)
# Diameters in millimetres (the Royal Mint's), as strata-react draws them to scale.
SIZE_MM: dict[int, float] = {1: 20.3, 2: 25.9, 5: 18, 10: 24.5, 20: 21.4, 50: 27.3, 100: 23.43, 200: 28.4}
METAL: dict[int, str] = {
    1: "copper",
    2: "copper",
    5: "silver",
    10: "silver",
    20: "silver",
    50: "silver",
    100: "gold",
    200: "gold",
}
LOOK_ALIKE: dict[int, tuple[int, ...]] = {
    1: (2,),
    2: (1,),
    5: (10,),
    10: (5,),
    20: (50,),
    50: (20,),
    100: (200,),
    200: (100,),
}
# Pence beside pounds with the same digits (2p and £2): read by the digit alone they are the same.
SAME_DIGITS: dict[int, int] = {
    1: 100,
    2: 200,
    5: 500,
    10: 1000,
    20: 2000,
    100: 1,
    200: 2,
    500: 5,
    1000: 10,
    2000: 20,
}

# `top` for Find the coin: 0 two coins of different metals; 1 any coins; 2 coins that look alike; 3 (or None) pence
# beside pounds, notes among them.
COIN_METALS, COIN_ANY, COIN_ALIKE, COIN_POUNDS = 0, 1, 2, 3


def money_words(pence: int) -> str:
    """A value as it is written on the coin: "20p", "£2"."""
    return f"{pence}p" if pence < 100 else f"£{pence // 100}"


def _named(pence: int) -> str:
    """ "the 20p", "the £2 coin", "the £5 note": a coin under £1 is named by its value alone, as it is said."""
    return (
        f"the {money_words(pence)}" if pence < 100 else f"the {money_words(pence)} {'coin' if pence <= 200 else 'note'}"
    )


def _money(pence: int, correct: bool, feedback: str, why: str, reveal: str) -> Option:
    return _option(
        f"p{pence}",
        _named(pence).removeprefix("the "),
        correct,
        feedback,
        why,
        reveal,
        MoneyDrawing.model_validate({"pence": pence, "to_scale": pence <= 200}),
    )


def find_coin(rng: random.Random, choices: int, top: int | None = None) -> Body:
    choices = min(choices, MOST)
    step = COIN_POUNDS if top is None else top
    pool = (*COINS, *NOTES) if step == COIN_POUNDS else COINS
    want = rng.choice([p for p in pool if p in SAME_DIGITS] if step == COIN_POUNDS else pool)
    preferred: list[tuple[int, str]] = []
    if step == COIN_POUNDS and want in SAME_DIGITS:
        preferred.append((SAME_DIGITS[want], dx.PENCE_POUNDS))
    if step >= COIN_ALIKE and want in LOOK_ALIKE:
        preferred += [(p, dx.LOOKS_ALIKE) for p in LOOK_ALIKE[want]]
    rest = [p for p in pool if p != want and (step != COIN_METALS or METAL.get(p) != METAL.get(want))]
    rng.shuffle(rest)
    seen = {want}
    wrong: list[Option] = []
    for p, why in [*preferred, *((p, dx.SAME_CATEGORY) for p in rest)]:
        if p not in seen:
            seen.add(p)
            wrong.append(_money(p, False, f"No, that is {_named(p)}.", why, ""))
    name = _named(want)
    right = _money(want, True, f"Yes! That is {name}.", "", f"The right one was {name}.")
    return Body(prompt=f"Find {name}.", options=_deal(rng, right, wrong, choices), answer=right.id)


# `top` for Worth more: 0 two coins, the bigger worth more; 1 any two coins; 2 the bigger worth less; 3 (or None) the
# most of up to four, notes among them.
WORTH_BIG, WORTH_ANY, WORTH_SMALLER, WORTH_MOST = 0, 1, 2, 3


def worth_more(rng: random.Random, choices: int, top: int | None = None) -> Body:
    step = WORTH_MOST if top is None else top
    if step < WORTH_MOST:
        pairs = [(a, b) for a in COINS for b in COINS if a > b]  # (worth more, worth less)
        if step == WORTH_BIG:
            pairs = [(a, b) for a, b in pairs if SIZE_MM[a] > SIZE_MM[b]]
        elif step == WORTH_SMALLER:
            pairs = [(a, b) for a, b in pairs if SIZE_MM[a] < SIZE_MM[b]]
        best, other = rng.choice(pairs)
        values = [best, other]
        asked = "Which is worth more?"
    else:
        n = min(choices, MOST)
        values = sorted(rng.sample((*COINS, *NOTES), n), reverse=True)
        best = values[0]
        asked = "Which is worth the most?" if n > 2 else "Which is worth more?"
    right = _money(
        best, True, f"Yes! {money_words(best)} is worth more.", "", f"{money_words(best)} was worth the most."
    )

    def why(p: int) -> str:
        # Named only from the step that sets the trap on purpose, so the probe reads it where it is meant to be met.
        bigger = p <= 200 and best <= 200 and SIZE_MM[p] > SIZE_MM[best]
        return dx.BIGGER_COIN if bigger and step >= WORTH_SMALLER else dx.NOT_THE_MOST

    wrong = [
        _money(p, False, f"No, {money_words(p)} is worth less than {money_words(best)}.", why(p), "")
        for p in values[1:]
    ]
    return Body(prompt=asked, options=_deal(rng, right, wrong, len(values)), answer=right.id)


def name_coin(rng: random.Random, choices: int) -> Body:
    """Name the coin (transfer): a coin or note shown big; its value in words, read aloud."""
    choices = min(choices, MOST)
    want = rng.choice((*COINS, *NOTES))
    preferred = [SAME_DIGITS[want]] if want in SAME_DIGITS else []
    rest = [p for p in (*COINS, *NOTES) if p != want and p not in preferred]
    rng.shuffle(rest)

    def tile(p: int, why: str) -> Option:
        w = money_words(p)
        ok = p == want
        return _option(f"p{p}", w, ok, f"Yes! It is {w}." if ok else f"No, it is not {w}.", why, f"It was {w}.")

    return Body(
        prompt="What is this?",
        drawing=MoneyDrawing.model_validate({"pence": want}),
        options=_deal(
            rng,
            tile(want, ""),
            [tile(p, dx.PENCE_POUNDS) for p in preferred] + [tile(p, dx.SAME_CATEGORY) for p in rest],
            choices,
        ),
        answer=f"p{want}",
        read_aloud=True,
        say_on_hover=True,
    )


def more_pence(rng: random.Random, choices: int) -> Body:
    """More pence (transfer): values heard and written, no coins drawn: which is worth more, or the most."""
    n = min(choices, MOST)
    values = sorted(rng.sample(COINS, n), reverse=True)
    best = values[0]
    listed = ", ".join(money_words(v) for v in sorted(values)[:-1]) + f" or {money_words(sorted(values)[-1])}"
    asked = "worth more" if n == 2 else "worth the most"

    def tile(p: int) -> Option:
        w = money_words(p)
        ok = p == best
        return _option(
            f"p{p}",
            w,
            ok,
            f"Yes! {w} is {asked}." if ok else f"No, {money_words(best)} is worth more than {w}.",
            dx.NOT_THE_MOST,
            f"{money_words(best)} was {asked}.",
        )

    return Body(
        prompt=f"Which is {asked}: {listed}?",
        options=_deal(rng, tile(best), [tile(p) for p in values[1:]], n),
        answer=f"p{best}",
        read_aloud=True,
        say_on_hover=True,
    )


# ------------------------------------------------------------------------------------------------------- 3-D shapes
FIRST_SOLIDS: tuple[SolidShape, ...] = ("cube", "sphere", "cylinder", "cone")
SOLIDS: tuple[SolidShape, ...] = ("cube", "cuboid", "sphere", "cylinder", "cone", "pyramid", "prism")
SOLID_WORDS: dict[str, str] = {
    "cube": "cube",
    "cuboid": "cuboid",
    "sphere": "sphere",
    "cylinder": "cylinder",
    "cone": "cone",
    "pyramid": "pyramid",
    "prism": "triangular prism",
}
SOLID_ALIKE: dict[str, tuple[SolidShape, ...]] = {
    "cube": ("cuboid",),
    "cuboid": ("cube",),
    "cone": ("pyramid",),
    "pyramid": ("cone", "prism"),
    "cylinder": ("prism",),
    "prism": ("pyramid",),
    "sphere": ("cylinder",),
}
# The flat shape a learner sees in each solid, drawn by `FractionShape` uncut and unshaded: calling a cube a square is
# naming its face.
FACE: dict[SolidShape, FractionOutline] = {
    "cube": "square",
    "cuboid": "rectangle",
    "sphere": "circle",
    "cylinder": "circle",
    "cone": "triangle",
    "pyramid": "triangle",
    "prism": "triangle",
}
# `top` for 3-D shapes: 0 the first four shapes; 1 every shape, its look-alike beside it; 2 (or None) its face's flat
# shape beside it too.
SOLID_FIRST, SOLID_ALL, SOLID_FLAT = 0, 1, 2


def _solid(shape: SolidShape, correct: bool, feedback: str, why: str, reveal: str) -> Option:
    word = SOLID_WORDS[shape]
    return _option(shape, f"a {word}", correct, feedback, why, reveal, SolidDrawing(shape=shape))


def _flat(face: FractionOutline, feedback: str) -> Option:
    return Option(
        id=f"flat_{face}",
        picture=f"flat_{face}",
        word=f"a flat {face}",
        correct=False,
        feedback=feedback,
        distractor=dx.FLAT_FACE,
        fraction=Fraction(shape=face, parts=1, shaded=[]),
    )


def shapes_3d(rng: random.Random, choices: int, top: int | None = None) -> Body:
    choices = min(choices, MOST)
    step = SOLID_FLAT if top is None else top
    pool = FIRST_SOLIDS if step == SOLID_FIRST else SOLIDS
    want = rng.choice(pool)
    word = SOLID_WORDS[want]
    wrong: list[Option] = []
    if step == SOLID_FLAT:
        wrong.append(_flat(FACE[want], f"No, that is a flat {FACE[want]}. A {word} is solid."))
    if step >= SOLID_ALL:
        wrong += [_solid(s, False, f"No, that is a {SOLID_WORDS[s]}.", dx.LOOKS_ALIKE, "") for s in SOLID_ALIKE[want]]
    rest: list[SolidShape] = [s for s in pool if s != want and s not in SOLID_ALIKE[want]]
    rng.shuffle(rest)
    wrong += [_solid(s, False, f"No, that is a {SOLID_WORDS[s]}.", dx.SAME_CATEGORY, "") for s in rest]
    right = _solid(want, True, f"Yes! That is a {word}.", "", f"The {word} was this one.")
    return Body(prompt=f"Find the {word}.", options=_deal(rng, right, wrong, choices), answer=want)


def name_shape_3d(rng: random.Random, choices: int) -> Body:
    """Name the shape (transfer): a 3-D shape shown; its name read aloud, beside its face's."""
    choices = min(choices, MOST)
    want = rng.choice(SOLIDS)

    def tile(name: str, why: str) -> Option:
        ok = name == SOLID_WORDS[want]
        return _option(
            name.replace(" ", "_"),
            name,
            ok,
            f"Yes! It is a {name}." if ok else f"No, it is not a {name}.",
            why,
            f"It was a {SOLID_WORDS[want]}.",
        )

    face = FACE[want]
    wrong = [tile(face, dx.FLAT_FACE), *(tile(SOLID_WORDS[s], dx.LOOKS_ALIKE) for s in SOLID_ALIKE[want])]
    rest = [SOLID_WORDS[s] for s in SOLIDS if s != want and s not in SOLID_ALIKE[want]]
    rng.shuffle(rest)
    wrong += [tile(s, dx.SAME_CATEGORY) for s in rest]
    return Body(
        prompt="What shape is this?",
        drawing=SolidDrawing(shape=want),
        options=_deal(rng, tile(SOLID_WORDS[want], ""), wrong, choices),
        answer=SOLID_WORDS[want].replace(" ", "_"),
        read_aloud=True,
        say_on_hover=True,
    )


# ------------------------------------------------------------------------------------------------------------ turns
FACINGS: tuple[Facing, ...] = ("up", "right", "down", "left")
# `top` for Turns: 0 half turns, 2 arrows; 1 half and whole turns; 2 quarter turns clockwise; 3 quarter turns either way;
# 4 (or None) three-quarter turns too.
TURN_HALF, TURN_WHOLE, TURN_QUARTER, TURN_EITHER, TURN_THREE = 0, 1, 2, 3, 4


def turned(facing: Facing, quarters: int, clockwise: bool) -> Facing:
    """Where an arrow points after a turn, as strata-react's `turned` works it out."""
    step = quarters if clockwise else -quarters
    return FACINGS[(FACINGS.index(facing) + step) % 4]


def turn_words(quarters: int, clockwise: bool) -> str:
    """A turn as it is said ("a quarter turn clockwise"); a half or whole turn has no direction, ending the same way."""
    size = ("", "a quarter turn", "a half turn", "a three-quarter turn", "a whole turn")[quarters]
    return size if quarters in (2, 4) else f"{size} {'clockwise' if clockwise else 'anticlockwise'}"


def _arrow(facing: Facing, correct: bool, feedback: str, why: str, reveal: str) -> Option:
    return _option(facing, f"an arrow pointing {facing}", correct, feedback, why, reveal, TurnDrawing(facing=facing))


def turns(rng: random.Random, choices: int, top: int | None = None) -> Body:
    step = TURN_THREE if top is None else top
    choices = min(choices, MOST)
    sizes = {TURN_HALF: [2], TURN_WHOLE: [2, 4], TURN_QUARTER: [1], TURN_EITHER: [1], TURN_THREE: [1, 3]}[step]
    quarters = rng.choice(sizes)
    clockwise = step < TURN_EITHER or rng.random() < 0.5
    start = rng.choice(FACINGS)
    end = turned(start, quarters, clockwise)
    said = turn_words(quarters, clockwise)
    wrong_way = turned(start, quarters, not clockwise)
    reveal = f"It points {end} now."
    right = _arrow(end, True, f"Yes! After {said} it points {end}.", "", reveal)
    preferred: list[tuple[Facing, str, str]] = []
    if wrong_way != end:
        preferred.append((wrong_way, dx.OTHER_WAY_ROUND, "No, that is turning the other way."))
    if start != end:
        preferred.append((start, dx.NO_TURN, "No, that is where it started."))
    rest: list[Facing] = [f for f in FACINGS if f not in {end, wrong_way, start}]
    rng.shuffle(rest)
    for f in rest:
        preferred.append((f, dx.OTHER_TURN, "No, that is a different turn."))
    wrong = [_arrow(f, False, fb, why, "") for f, why, fb in preferred]
    if quarters == 4:  # a whole turn ends where it started: the starting arrow is the answer, so offer the others
        wrong = [
            _arrow(turned(start, q, True), False, "No, a whole turn comes back to the start.", dx.OTHER_TURN, "")
            for q in (2, 1, 3)
        ]
    return Body(
        prompt=f"The arrow makes {said}. Where does it point now?",
        drawing=TurnDrawing(facing=start, quarters=quarters, clockwise=clockwise),
        options=_deal(rng, right, wrong, choices),
        answer=end,
    )


TURNS: tuple[tuple[int, bool], ...] = ((1, True), (1, False), (2, True), (3, True), (3, False), (4, True))


def name_turn(rng: random.Random, choices: int) -> Body:
    """Name the turn (transfer): a turn drawn round an arrow; its name read aloud."""
    choices = min(choices, MOST)
    quarters, clockwise = rng.choice(TURNS)
    said = turn_words(quarters, clockwise)
    others = [turn_words(q, c) for q, c in TURNS if turn_words(q, c) != said]
    opposite = turn_words(quarters, not clockwise)
    others.sort(key=lambda w: (w != opposite, rng.random()))

    def tile(words: str) -> Option:
        ok = words == said
        why = dx.OTHER_WAY_ROUND if words == opposite else dx.OTHER_TURN
        return _option(
            words.replace(" ", "_"),
            words,
            ok,
            f"Yes! That is {words}." if ok else f"No, it is not {words}.",
            why,
            f"It was {said}.",
        )

    return Body(
        prompt="What turn does the arrow make?",
        drawing=TurnDrawing(facing=rng.choice(FACINGS), quarters=quarters, clockwise=clockwise),
        options=_deal(rng, tile(said), [tile(w) for w in others], choices),
        answer=said.replace(" ", "_"),
        read_aloud=True,
        say_on_hover=True,
    )

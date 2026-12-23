"""Print concepts (0.68.0, `literacy.letters.print_concepts`, the research graph's L0.2 "know how print works"): the front,
back and spine of a book, a word, a letter and a full stop, and which way the words go. Drawn by strata-react's
`BookScene` (2.4.2) and answered by naming the highlighted part, so the picture is the question and the words are the answer.

The text on the page is invented words (`WORDS`), never real text, so nothing here depends on a reading the learner has
not met; a line is two words and a full stop, within the scene's ten characters.

Steps of Parts of a book (`top`): **BOOK_COVER** the front, back and spine of a closed book; **BOOK_TEXT** a word, a
letter, a full stop on an open page; **BOOK_WAY** which way the words go, with the title and picture beside the text.
The transfer kind, **Robot book**, highlights a part and a robot names it, right or wrong (held out, two answers).
"""

import random

from flashtap import distractors as dx
from flashtap.kinds import Body
from flashtap.mechanics import BookDrawing, Option

WORDS = ("mip", "tob", "dan", "fep", "lun", "sid", "gom", "ret", "vab", "kip")  # invented, so there is nothing to read
# The angles of a closed book that show each cover part, and the open book's (strata-react `ANGLES_SHOWING`, `OPEN_ANGLES`).
ANGLES_SHOWING = {
    "front": ("front", "front-spine"),
    "back": ("back", "back-spine"),
    "spine": ("front-spine", "back-spine"),
}
OPEN_ANGLES = ("left", "centre", "right")
BOOK_COVER, BOOK_TEXT, BOOK_WAY = 0, 1, 2  # `top` for Parts of a book
MOST = 4

_COVER = {"front": "front cover", "back": "back cover", "spine": "spine"}
_THE_COVER = {k: f"the {v}" for k, v in _COVER.items()}  # as said in a sentence
_TEXT = {"word": "a word", "letter": "a letter", "stop": "a full stop"}
_WAYS = {"left-to-right": ("➡️", "left to right"), "right-to-left": ("⬅️", "right to left")}


def _lines(rng: random.Random, n: int = 2) -> list[str]:
    return [f"{rng.choice(WORDS)} {rng.choice(WORDS)}." for _ in range(n)]


def _tile(key: str, picture: str, word: str, right: bool, said: str, why: str = "") -> Option:
    return Option(
        id=key,
        picture=picture,
        word=word,
        correct=right,
        feedback=f"Yes! That is {said}." if right else f"No, that is not {said}.",
        distractor="" if right else why,
        reveal=f"It was {said}." if right else "",
    )


def _highlighted(rng: random.Random, kind: str) -> BookDrawing:
    """An open page with one part of `kind` (word, letter or stop) highlighted."""
    lines = _lines(rng)
    n = rng.randint(1, len(lines))
    if kind == "word":
        return BookDrawing(view="open", text=lines, highlight=f"word-{n}-{rng.randint(1, 2)}")
    if kind == "letter":
        return BookDrawing(
            view="open", text=lines, grain="letter", highlight=f"letter-{n}-{rng.randint(1, 2)}-{rng.randint(1, 3)}"
        )
    return BookDrawing(view="open", text=lines, highlight=f"stop-{n}")


def _seen_from(rng: random.Random, drawing: BookDrawing) -> BookDrawing:
    """The book from one of the angles that show its highlighted part (any, for a page with none). Drawn last, so the
    draws before it, and so the round's words and tiles, are those a seed gave before the angle was added."""
    if drawing.view == "open":
        return drawing.model_copy(update={"angle": rng.choice(OPEN_ANGLES)})
    return drawing.model_copy(update={"angle": rng.choice(ANGLES_SHOWING[drawing.highlight])})


def book_parts(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """A book with one part highlighted and the learner names it (`literacy.letters.print_concepts`)."""
    step = BOOK_COVER if top is None else top
    choices = min(choices, MOST, 3)
    if step == BOOK_COVER:
        part = rng.choice(tuple(_COVER))
        drawing = BookDrawing(view="closed", highlight=part)
        names, prompt = _COVER, "What part of the book is highlighted?"
        key = part
    elif step == BOOK_TEXT:
        key = rng.choice(tuple(_TEXT))
        drawing = _highlighted(rng, key)
        names, prompt = _TEXT, "What is highlighted?"
    else:
        drawing = BookDrawing(view="open", text=_lines(rng))
        names, prompt = {k: v[1] for k, v in _WAYS.items()}, "Which way do we read the words?"
        key = "left-to-right"  # always: the wrong answer is the other way round
    wrong = [k for k in names if k != key]
    rng.shuffle(wrong)
    tiles = [
        _tile(
            k,
            _WAYS[k][0] if step == BOOK_WAY else names[k],
            names[k],
            k == key,
            _THE_COVER[key] if step == BOOK_COVER else names[key],
            dx.OTHER_WAY_ROUND if step == BOOK_WAY else dx.SAME_CATEGORY,
        )
        for k in [key, *wrong[: choices - 1]]
    ]
    rng.shuffle(tiles)
    drawing = _seen_from(rng, drawing)
    return Body(prompt=prompt, drawing=drawing, options=tiles, answer=key, read_aloud=True, say_on_hover=True)


def robot_book(rng: random.Random, choices: int) -> Body:
    """The same the other way round: a part is highlighted and a robot names it; right, or the name of another part."""
    del choices  # always two: yes and no
    kind = rng.choice(("front", "back", "spine", "word", "letter", "stop"))
    covers = kind in _COVER
    drawing = BookDrawing(view="closed", highlight=kind) if covers else _highlighted(rng, kind)
    names = _COVER if covers else _TEXT
    spoken = _THE_COVER if covers else _TEXT
    right = rng.random() < 0.5
    said = kind if right else rng.choice([k for k in names if k != kind])
    drawing = _seen_from(rng, drawing)
    return Body(
        prompt="Is the robot right about the highlighted part?",
        say=f"The robot says the highlighted part is {spoken[said]}. Is the robot right?",
        drawing=drawing,
        options=[
            Option(
                id="yes", picture="\U0001f44d", word="yes", correct=right,
                feedback="Yes! The robot got it right." if right else f"No, it is {spoken[kind]}.",
                distractor="" if right else dx.SAME_CATEGORY,
            ),
            Option(
                id="no", picture="\U0001f44e", word="no", correct=not right,
                feedback=f"Yes! The robot got it wrong. It is {spoken[kind]}." if not right
                else f"No, the robot got it right, it is {spoken[kind]}.",
                distractor=dx.RANDOM if right else "",
            ),
        ],
        answer="yes" if right else "no",
    )  # fmt: skip

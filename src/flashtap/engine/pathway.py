"""The pathway (utility@23): every practice kind placed in one of a few ordered bands, so new topics come in the order
they build on one another across every area, and a band opens only once most of the band before it is shown.

The owner (2026-11-30): "all of this new key stage 1 stuff is being exposed to the learner irrespective of difficulty -
need to have a sense of where everything fits on an overall pathway and only introduce new topics after their
prerequisites not all at once". Each kind already waits on the skills it builds on (`policy.needs`), but those are one
or two steps deep: Find the coin waited only on matching a numeral, so a learner quick at the first steps met coins
before letters, and 3-D shapes before Sounds (a simulated strong learner on 2026-11-30 met coins at its 40th round and
no letters in 120). A pathway says where a topic sits among all of them.

The bands follow the order the programmes set things out in: the first steps; first words and counting; letters,
sounds and number to 10; early reading and number patterns (the Early Learning Goals); then the first and the later
topics of the next programme, and what comes beyond it. They are titled by what is in them, never by an age or a
school year, and a learner moves along them only by succeeding (`_shown`), never by time. Like `policy.FIRST_WORDS`,
this is the scheduler's order, not an edge of the skill graph, so it moves no estimate. For a teacher to check with
the packs (docs/content.md).
"""

from collections.abc import Callable

from flashtap.engine.model import SHAPE
from flashtap.mechanics import Mode

# Each band's title and its practice kinds, easiest band first.
BANDS: tuple[tuple[str, tuple[Mode, ...]], ...] = (
    ("First steps", (Mode.SAME_PICTURE, Mode.SAME_COLOUR, Mode.SAME_SHAPE, Mode.SAME_NUMBER)),
    (
        "First words and counting",
        (
            Mode.MATCHING,
            Mode.COLOURS,
            Mode.SHAPES,
            Mode.COUNTING,
            Mode.QUICK_LOOK,
            Mode.SAME_LETTER,
            Mode.MISSING,
            Mode.GIVE,
            Mode.ORDER,
        ),
    ),
    (
        "Letters, sounds and number to 10",
        (
            Mode.CAPITALS,
            Mode.SORT_SOUNDS,
            Mode.LETTERS,
            Mode.SOUNDS,
            Mode.LISTEN,
            Mode.RHYME,
            Mode.MORE_FEWER,
            Mode.DOUBLES,
            Mode.BONDS_5,
            Mode.DAY_PARTS,
            Mode.DAYS,
        ),
    ),
    (
        "Early reading and number patterns",
        (
            Mode.SOUND_TALK,
            Mode.COUNT_SOUNDS,
            Mode.READ_WORD,
            Mode.TRICKY_WORDS,
            Mode.ODD_EVEN,
            Mode.FAIR_SHARE,
            Mode.BONDS_10,
            Mode.COUNT_ON,
            Mode.DAY_ORDER,
            Mode.MISSING_DAY,
        ),
    ),
    (
        "Number to 20, measures, shapes and time",
        (
            Mode.ADD,
            Mode.TAKE_AWAY,
            Mode.COUNT_STEPS,
            Mode.NUMBER_WORDS,
            Mode.HALVES,
            Mode.LONGER,
            Mode.HEAVIER,
            Mode.FULLER,
            Mode.FIND_COIN,
            Mode.SHAPES_3D,
            Mode.TOMORROW,
            Mode.MONTHS,
            Mode.CLOCK_HOURS,
            Mode.SET_HOURS,
        ),
    ),
    (
        "Quarters, money, turns and the clock",
        (
            Mode.QUARTERS,
            Mode.HALF_OF,
            Mode.QUARTER_OF,
            Mode.WORTH_MORE,
            Mode.TURNS,
            Mode.MISSING_MONTH,
            Mode.CLOCK_QUARTERS,
            Mode.SET_QUARTERS,
            Mode.CLOCK_DIGITS,
            Mode.TIME_FACTS,
        ),
    ),
    (
        "Telling the time in full",
        (
            Mode.CLOCK_FIVES,
            Mode.SET_FIVES,
            Mode.CLOCK_MINUTES,
            Mode.LATER,
            Mode.HOW_LONG,
            Mode.TWENTY_FOUR,
            Mode.ROMAN_CLOCK,
        ),
    ),
)

# The share of a band's skills a learner must have shown before the next band opens: most, not all, so one skill that
# will not come yet holds nothing back, and a learner stronger in one area than another still moves on.
SHARE = 2 / 3

BAND_OF: dict[Mode, int] = {m: i for i, (_, modes) in enumerate(BANDS) for m in modes}
SKILLS: tuple[frozenset[str], ...] = tuple(frozenset(SHAPE[m].primary for m in modes) for _, modes in BANDS)


def reached(shown: Callable[[str], bool]) -> int:
    """The furthest band open to a learner: the last band whose band before has `SHARE` of its skills `shown`, or the
    first. Each band is judged from the one before it only, so a skill forgotten far back closes no later band."""
    for band in range(len(BANDS) - 1, 0, -1):
        if sum(shown(s) for s in SKILLS[band - 1]) >= SHARE * len(SKILLS[band - 1]):
            return band
    return 0

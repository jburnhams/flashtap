"""Which misconception a wrong option would show (spec §3 `misconception_of`, §9 "misconception-targeted"
distractors, §16 "misconception discrimination").

Every wrong option already names the generator that chose it (`flashtap.distractors`). Some of those, in some kinds of
round, are exactly the tap a named misconception in the packs predicts: a 9 for six is `maths.misconception.reversal_6_9`
("taps 9 for six or 6 for nine"), a d for b is `literacy.misconception.mirror_letters`, a count one or two out is
`maths.misconception.one_to_one_slip`, Monday for tomorrow when today is Tuesday is
`maths.time.misconception.yesterday_tomorrow` (0.32.0), a clock with its hands swapped is `maths.time.misconception.clock_hands` (0.33.0), an hour of 100 minutes is
`maths.time.misconception.decimal_time`, 3:45 pm written 03:45 is `maths.time.misconception.am_pm` and VI read as four
is `maths.time.misconception.roman_order` (0.34.0), a half that is not cut equally is `maths.misconception.unequal_parts` (0.35.0), the group spread out wide taken for more is `maths.misconception.longer_is_more` (0.36.0), sixty for sixteen is
`maths.misconception.teen_ty` (0.37.0), and car for a rhyme with cat, four sounds in fish and cap read for cat are
`literacy.misconception.rhyme_start`, `letters_for_sounds` and `first_letter_guess` (0.42.0), and the balloon taken for heavier, the 2p for more than the 5p and a quarter turn made the other way are `maths.misconception.bigger_is_heavier`, `bigger_coin_more` and `turn_wrong_way` (0.44.0). `traps` lists, for one round, the options that would show each one, so that an
attempt can store, at the moment it is judged, what its round offered and what the tap showed (Attempt.traps): one
wrong answer is a slip, a pattern of them where chance would give few is a hypothesis worth checking
(`learners/misconceptions.py`).

The rules below are a draft, like the distractor tables they read (marked `src.flashtap_judgement` in the packs where
they are a judgement): a near number is read as a counting slip only in Counting, where it is the count that is off,
not in Quick look (a near miss there is a glance, not a skipped object) or Missing number (the number before or after
is the slip that kind was written to catch, not a misconception). A look-alike letter shows mirror letters only among
b, d, p and q; m for w and n for u are kept as the distractor's name and nothing more. Generators that no misconception
predicts (`phonological_neighbour`, `same_category`, `random`) show none. A placing round shows none yet: its first
answer is a whole arrangement, and reading one mistake out of it is a rule still to write.

`PROBES` names the kinds of round, and the lowest step of each, that can offer each trap: the engine asks for one of
those to check a suspicion (engine/policy.py), and a test walks seeds to prove each can.
"""

from collections.abc import Mapping

from flashtap import distractors as dx
from flashtap.mechanics import PLACE, Mode, Option, Round

REVERSAL_6_9 = "maths.misconception.reversal_6_9"
TEEN_REVERSAL = "maths.misconception.teen_reversal"
MIRROR_LETTERS = "literacy.misconception.mirror_letters"
ONE_TO_ONE = "maths.misconception.one_to_one_slip"
YESTERDAY_TOMORROW = "maths.time.misconception.yesterday_tomorrow"  # 0.32.0, packs/time.toml
CLOCK_HANDS = "maths.time.misconception.clock_hands"  # 0.33.0, packs/time.toml
DECIMAL_TIME = "maths.time.misconception.decimal_time"  # 0.34.0, packs/time.toml
AM_PM = "maths.time.misconception.am_pm"
ROMAN_ORDER = "maths.time.misconception.roman_order"
UNEQUAL_PARTS = "maths.misconception.unequal_parts"  # 0.35.0, packs/fractions.toml
LONGER_IS_MORE = "maths.misconception.longer_is_more"  # 0.36.0: More or fewer is the first kind to probe it
TEEN_TY = "maths.misconception.teen_ty"  # 0.37.0: Number words
RHYME_START = "literacy.misconception.rhyme_start"  # 0.42.0: Rhyme
LETTERS_FOR_SOUNDS = "literacy.misconception.letters_for_sounds"  # 0.42.0: Count the sounds
FIRST_LETTER_GUESS = "literacy.misconception.first_letter_guess"  # 0.42.0: Read the word
BIGGER_IS_HEAVIER = "maths.misconception.bigger_is_heavier"  # 0.44.0: Heavier
BIGGER_COIN_MORE = "maths.misconception.bigger_coin_more"  # 0.44.0: Worth more
TURN_WRONG_WAY = "maths.misconception.turn_wrong_way"  # 0.44.0: Turns
NAMED = (
    REVERSAL_6_9,
    TEEN_REVERSAL,
    MIRROR_LETTERS,
    ONE_TO_ONE,
    YESTERDAY_TOMORROW,
    CLOCK_HANDS,
    DECIMAL_TIME,
    AM_PM,
    ROMAN_ORDER,
    UNEQUAL_PARTS,
    LONGER_IS_MORE,
    TEEN_TY,
    RHYME_START,
    LETTERS_FOR_SOUNDS,
    FIRST_LETTER_GUESS,
    BIGGER_IS_HEAVIER,
    BIGGER_COIN_MORE,
    TURN_WRONG_WAY,
)  # every id here is in the packs (test_mistakes.py)

MIRROR = frozenset("bdpq")
COUNT_SLIP = 2  # a count this far out or nearer reads as an object skipped or counted twice

# The kinds that can offer each trap, with the easiest step that can: 6 and 9 need numbers to 8 at least (step 2 of
# Counting, step 1 of Missing number); Quick look never goes past 5. Teen reversal is offered by Count on (0.37.0) at
# its steps across a ten, whose runs cross 10 and 20, but not at its last, where the ten is missing: a probe needs every
# step from its own, so none probes it yet. A b, d, p or q is in every step of Listen and Sounds,
# and in Letters from its third, the first whose wrong pictures may look like the answer (0.144.0). Tomorrow offers the
# day on the other side of today at every step (kinds/dates.py).
PROBES: Mapping[str, Mapping[Mode, int]] = {
    REVERSAL_6_9: {Mode.COUNTING: 2, Mode.MISSING: 1, Mode.FIND_NUMBER: 3},
    TEEN_REVERSAL: {},
    MIRROR_LETTERS: {Mode.LETTERS: 2, Mode.LISTEN: 0, Mode.SOUNDS: 0},
    ONE_TO_ONE: {Mode.COUNTING: 0},
    YESTERDAY_TOMORROW: {Mode.TOMORROW: 0},
    # every clock kind offers the clock with its hands swapped first, at every step (kinds/clocks.py)
    # 0.34.0: a clock to set has every time as an option, the hands swapped among them (kinds/timekeeping.py)
    CLOCK_HANDS: {
        Mode.CLOCK_HOURS: 0,
        Mode.CLOCK_QUARTERS: 0,
        Mode.CLOCK_FIVES: 0,
        Mode.SET_HOURS: 0,
        Mode.SET_QUARTERS: 0,
        Mode.SET_FIVES: 0,
    },
    # Time facts offers 100 first for the minutes in an hour, asked from its first step; 24-hour clock the time twelve
    # hours out first; Roman numerals VI for IV's neighbour and XI for IX whenever the hour is one of them.
    DECIMAL_TIME: {Mode.TIME_FACTS: 0},
    AM_PM: {Mode.TWENTY_FOUR: 0},
    ROMAN_ORDER: {Mode.ROMAN_CLOCK: 0},
    # Find the half and Find the quarter offer the shape cut into parts of different sizes first, at every step.
    UNEQUAL_PARTS: {Mode.HALVES: 0, Mode.QUARTERS: 0},
    # More or fewer spreads out the group with fewer (or bunches up the one with more) from its last step.
    LONGER_IS_MORE: {Mode.MORE_FEWER: 3},
    # Number words offers each -teen's -ty word (sixty for sixteen) from its last step.
    TEEN_TY: {Mode.NUMBER_WORDS: 3},
    # Rhyme offers a word that starts like the given one from its third step; Count the sounds the letter count from
    # its third, where every word has two letters for a sound; Read the word a picture starting with the same letter
    # from its second (kinds/phonics.py).
    RHYME_START: {Mode.RHYME: 2},
    LETTERS_FOR_SOUNDS: {Mode.COUNT_SOUNDS: 2},
    FIRST_LETTER_GUESS: {Mode.READ_WORD: 1},
    # Heavier sets a big light thing against a small heavy one from its third step; Worth more two coins where the bigger
    # is worth less from its third; Turns offers the other quarter turn's end from its third (kinds/measures.py).
    BIGGER_IS_HEAVIER: {Mode.HEAVIER: 2},
    BIGGER_COIN_MORE: {Mode.WORTH_MORE: 2},
    TURN_WRONG_WAY: {Mode.TURNS: 2},
}
# The kinds where the other side of a given day is yesterday for tomorrow (or the wrong way from yesterday or
# tomorrow to today): in Day after and Month after the other side is the before-after slip, which is the skill itself.
_YESTERDAY_TOMORROW = frozenset({Mode.TOMORROW, Mode.TODAY})


def _number(o: Option) -> int | None:
    return int(o.word) if o.word.isdigit() else None


def _letter(r: Round, o: Option) -> str:
    """The letter an option stands for: its word's first letter in Letters (the tile is a picture), else the word."""
    return o.word[:1].lower() if r.mode is Mode.LETTERS else o.word


def shows(r: Round, o: Option) -> str | None:
    """The misconception tapping `o` in round `r` would show, or None (the right option, or a plain slip)."""
    if o.correct:
        return None
    right = next(x for x in r.options if x.correct)
    if o.distractor == dx.REVERSAL:
        a, b = _number(right), _number(o)
        return REVERSAL_6_9 if {a, b} == {6, 9} else TEEN_REVERSAL
    if o.distractor == dx.CONFUSABLE_GRAPHEME and {_letter(r, right), _letter(r, o)} <= MIRROR:
        return MIRROR_LETTERS
    if o.distractor == dx.OTHER_SIDE and r.mode in _YESTERDAY_TOMORROW:
        return YESTERDAY_TOMORROW
    if o.distractor == dx.SWAPPED_HANDS:
        return CLOCK_HANDS
    if o.distractor == dx.DECIMAL:
        return DECIMAL_TIME
    if o.distractor == dx.KEPT_TWELVE:
        return AM_PM
    if o.distractor == dx.ROMAN_MIRROR:
        return ROMAN_ORDER
    if o.distractor == dx.UNEQUAL_PARTS and r.mode in (Mode.HALVES, Mode.QUARTERS):
        return UNEQUAL_PARTS
    if o.distractor == dx.SPREAD_OUT:
        return LONGER_IS_MORE
    if o.distractor == dx.TEEN_TY:
        return TEEN_TY
    # A word that starts the same is the rhyme slip in the rhyme kinds and the first-letter guess in the reading ones;
    # in Sound talk, where nothing is read, it is the skill itself (the rest of the word not heard), so it names none.
    if o.distractor == dx.SAME_START and r.mode in (Mode.RHYME, Mode.ODD_RHYME):
        return RHYME_START
    if o.distractor == dx.SAME_START and r.mode in (Mode.READ_WORD, Mode.WORD_FOR_PICTURE):
        return FIRST_LETTER_GUESS
    if o.distractor == dx.LETTERS_COUNTED:
        return LETTERS_FOR_SOUNDS
    if o.distractor == dx.BIGGER_LOOKS:
        return BIGGER_IS_HEAVIER
    if o.distractor == dx.BIGGER_COIN:
        return BIGGER_COIN_MORE
    # The other way round names the slip only for a quarter or three-quarter turn, whose two directions end apart.
    if o.distractor == dx.OTHER_WAY_ROUND:
        return TURN_WRONG_WAY
    if o.distractor == dx.NEAR_NUMBER and r.mode is Mode.COUNTING:
        a, b = _number(right), _number(o)
        if a is not None and b is not None and abs(a - b) <= COUNT_SLIP:
            return ONE_TO_ONE
    return None


def traps(r: Round) -> dict[str, list[str]]:
    """Each misconception the round's wrong options could show, with those options' ids in the round's order; empty
    for a placing round or one with no such option."""
    if r.mechanic in PLACE:
        return {}
    out: dict[str, list[str]] = {}
    for o in r.options:
        m = shows(r, o)
        if m is not None:
            out.setdefault(m, []).append(o.id)
    return out

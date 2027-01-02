"""Named distractor generators (spec §9): each wrong option a template offers comes from one of these, and says which.

A random wrong option tells little when it is tapped; a near number, a reversed numeral, a letter that is the right
one turned over or a sound one feature away tells which mistake was made, so evidence can be read as a misconception
(the packs' `maths.misconception.reversal_6_9`, `teen_reversal`; letter reversals b/d/p/q) rather than a slip. Each
generator returns candidates in order of preference; the template takes what it needs and fills the rest at random
(named `random`), so a round always fills.

The confusable and neighbour tables are drafts written here (the pack edges marked `src.flashtap_judgement` are the
same kind of judgement), to be checked with the phonics pack by someone who teaches it.
"""

import random
from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import TypeVar

T = TypeVar("T")

NEAR_NUMBER = "near_number"
ENDS_COUNTED = "ends_counted"  # how many are between, with one or both of the named ends counted in
REVERSAL = "reversal"
CONFUSABLE_GRAPHEME = "confusable_grapheme"
PHONOLOGICAL_NEIGHBOUR = "phonological_neighbour"
SAME_CATEGORY = "same_category"
RANDOM = "random"
# Days and months (0.32.0, kinds/dates.py): the name next to the right one in the week or year; the one on the other
# side of a given day (yesterday's for tomorrow, the month before for "after"); the given day itself.
NEAR_IN_ORDER = "near_in_order"
OTHER_SIDE = "other_side"
GIVEN = "given"
# Clocks (0.33.0, kinds/clocks.py): the hands read the other way round (3 o'clock read as quarter past twelve); the
# right minutes with the hour next to it (the hour hand read from the number it is nearer, not the one it has
# passed); past read as to ("quarter past three" for quarter to three); other minutes on the same hour.
SWAPPED_HANDS = "swapped_hands"
NEAR_HOUR = "near_hour"
PAST_TO = "past_to"
NEAR_MINUTES = "near_minutes"
# Telling the time in full (0.34.0, kinds/timekeeping.py): the end clock's own minutes read as how long it was; time
# counted in tens (an hour of 100 minutes); a 12-hour hour kept in a 24-hour time (3:45 pm as 03:45); a Roman numeral
# read the wrong way round (VI for IV, XI for IX).
END_TIME = "end_time"
DECIMAL = "decimal"
KEPT_TWELVE = "kept_twelve"
ROMAN_MIRROR = "roman_mirror"
# Halves and quarters (0.35.0, kinds/fractions.py): parts that are not the same size (a shape cut in two that is not cut
# in halves); another fraction (a quarter for a half); the whole amount kept; a share that is not the same on each plate,
# or that leaves some over.
UNEQUAL_PARTS = "unequal_parts"
OTHER_FRACTION = "other_fraction"
WHOLE_AMOUNT = "whole_amount"
UNEQUAL_SHARE = "unequal_share"
LEFT_OVER = "left_over"
CANT_SHARE = "cant_share"  # "can't be shared equally" tapped when the amount does share fairly (Share fairly)
# Comparing, bonds, doubles, odd and even, adding and taking away (0.36.0, kinds/calculation.py): a set that looks
# bigger because it is spread out (or looks smaller because it is bunched up); the other operation (added for take
# away, taken away for add); a number not doubled; odd for even and even for odd.
SPREAD_OUT = "spread_out"
REPEATED_LAST = "repeated_last"  # the picture just shown, taken as what comes next
COINS_COUNTED = "coins_counted"  # the number of coins said as the total
WHOLE_FOR_PART = "whole_for_part"  # the whole counted on the frame given as the number past five
SAME_AS_SHOWN = "same_as_shown"  # the thing the word names tapped for its opposite
LOOKS_THE_SAME = "looks_the_same"  # a different number, laid out as the shown group is, so it looks equal
WRONG_OPERATION = "wrong_operation"
NOT_DOUBLED = "not_doubled"
OTHER_PARITY = "other_parity"
# Counting on, in steps and number words (0.37.0, kinds/counting.py)
WRONG_TEN = "wrong_ten"  # the ten before still said, or the next one (31 for 41, 50 for 40)
WRONG_WAY = "wrong_way"  # counted up in a run that counts back, or the number on the other side
IN_ONES = "in_ones"  # one on from the last number in a run of 2s, 5s or 10s
GROUPS_COUNTED = "groups_counted"  # the number of groups, not of things (3 for three pairs)
TEEN_TY = "teen_ty"  # a -teen's -ty twin, or back (sixty for sixteen)
LOOK_ALIKE = "look_alike"  # a number word that starts the same ("seven" for "six")
# Hearing and reading words (0.42.0, kinds/phonics.py)
SAME_START = "same_start"  # a word with the same first sound, different after it (cap for cat)
SAME_RIME = "same_rime"  # a word that rhymes with the right one, so only its first sound differs (hat for cat)
OTHER_TH = "other_th"  # a word with the other sound of th (feather for tooth, thumb for weather)
SAME_VOWEL = "same_vowel"  # a word with the same vowel sound that does not rhyme (map for cat)
LETTERS_COUNTED = "letters_counted"  # the letters counted, not the sounds (4 for fish, f-i-sh)
WRONG_SOUND = "wrong_sound"  # the robot's word with a sound changed, taken for the word (yes when it said d-o-t)
DROPPED_SOUND = "dropped_sound"  # the written word with one letter of its cluster missing (ten for tent)
SWAPPED_SOUNDS = "swapped_sounds"  # a spelling with two sounds the wrong way round (forg for frog)
LETTER_MISSING = "letter_missing"  # a spelling with one letter left out (tnt for tent)
LETTER_DOUBLED = "letter_doubled"  # a spelling with a letter written twice (catt for cat)
SOUNDS_RIGHT = (
    "sounds_right"  # a spelling that says the word with other letters for a sound (kat for cat, duk for duck)
)
WRONG_VOWEL = "wrong_vowel"  # a spelling with another vowel in the place of the right one (tont for tent)
CLUSTER_AS_ONE = "cluster_as_one"  # a cluster counted as one sound (3 for frog: fr, o, g)
SPELT_ALIKE = "spelt_alike"  # a tricky word that starts or ends with the same two letters (she for the)
# Tallies, pictograms, tens and ones, number lines and equal groups (0.57.0, kinds/charts.py, kinds/structured.py)
GATES_COUNTED = "gates_counted"  # each bundle of five counted as one stroke (3 for fifteen)
PICTURES_COUNTED = "pictures_counted"  # the pictures counted, not what each stands for (4 for eight, each one two)
OTHER_ROW = "other_row"  # a row that is neither the most nor the fewest asked about
ONES_DROPPED = "ones_dropped"  # the tens alone (30 for 34), or the ones alone
NEAREST_LABEL = "nearest_label"  # the numbered tick beside the mark, read as the mark's number
GROUP_SIZE = "group_size"  # the number in one group, not in all of them
# Charts the learner builds (0.100.0, kinds/builds.py)
ONE_ROW_OFF = "one_row_off"  # one row one too many or one too few
ROWS_SWAPPED = "rows_swapped"  # the right counts in the wrong rows
# Try it and see (0.101.0, kinds/robot.py, mirror.py, paints.py, floating.py)
STOPS_SHORT = "stops_short"  # the commands one move short of the goal
GOES_PAST = "goes_past"  # the commands one move past the goal
LEFT_FOR_RIGHT = "left_for_right"  # a move made the other way (left for right, up for down)
NEXT_SQUARE = "next_square"  # the square beside the one where the robot ends
# A plan of cards the learner lays out, mends or follows (templates/robot_plan.py)
TURN_MOVES = "turn_moves"  # a turn card taken to move the robot a square as well
OFF_COURSE = "off_course"  # a plan that ends away from the goal, and not by going on or turning the other way
FLAG_TAKEN = "flag_taken"  # the flag tapped as where the robot stops, when the plan does not reach it
MIRROR_COPIED = "mirror_copied"  # the half copied across, not reflected
ONE_CELL_OFF = "one_cell_off"  # the right picture with one square wrong
ONE_PAINT_RIGHT = "one_paint_right"  # a pair with one of the two right paints
OTHER_MIX = "other_mix"  # a pair that makes another colour
FLOAT_SINK_SWAPPED = "float_sink_swapped"  # sinks for floats, or floats for sinks
# Music (0.102.0, kinds/beats.py, tones.py, rhythm.py)
TAPPED_EARLY = "tapped_early"  # the beat taps ran ahead of the pulse
TAPPED_LATE = "tapped_late"  # the beat taps dragged behind the pulse
LOWER_SOUND = "lower_sound"  # the lower sound taken for the higher
QUIETER_SOUND = "quieter_sound"  # the quieter sound taken for the louder
BEAT_MOVED = "beat_moved"  # the right number of beats, one in the wrong place
# Signs, equals, the missing number and ten more or less (0.58.0, kinds/equations.py)
REVERSED_SIGN = "reversed_sign"  # the sign the wrong way round (< for >)
SAME_TAKEN = "same_taken"  # equals for two numbers that are not the same
ONE_NOT_TEN = "one_not_ten"  # one more or one less for ten more or ten less
# Measures, money, 3-D shapes and turns (0.44.0, kinds/measures.py)
OTHER_END = "other_end"  # the other end of the comparison: the shortest for the longest, the lighter for the heavier
NOT_THE_MOST = "not_the_most"  # one between: longer than some, not the longest
SHORTER = "shorter"  # a shorter one taken for the next longer (the row the wrong way)
SKIPPED_ONE = "skipped_one"  # longer by more than one cube: one in the row skipped
LEVEL = "level"  # "the same" when one side is down, or one thing when the balance is level
BIGGER_LOOKS = "bigger_looks"  # the bigger, lighter thing taken for the heavier (the balloon for the stone)
OTHER_LEVEL = "other_level"  # a glass filled to another level (a quarter full for half full)
LOOKS_ALIKE = (
    "looks_alike"  # a coin or 3-D shape that looks like the right one (the 1p for the 2p, a cuboid for a cube)
)
PENCE_POUNDS = "pence_pounds"  # the same digits in pence or pounds (2p for £2)
BIGGER_COIN = "bigger_coin"  # the bigger coin, worth less (the 2p for the 5p)
FLAT_FACE = "flat_face"  # the flat shape of a solid's face (a square for a cube)
OTHER_WAY_ROUND = "other_way_round"  # the turn made the other way (anticlockwise for clockwise)
NO_TURN = "no_turn"  # where the arrow started
OTHER_TURN = "other_turn"  # another amount of turn


def near_numbers(n: int, low: int, high: int, rng: random.Random) -> list[int]:
    """Every other number in [low, high], nearest first; ties (n-1 and n+1) in a seeded order, so neither side is
    always first."""
    others = [k for k in range(low, high + 1) if k != n]
    rng.shuffle(others)
    return sorted(others, key=lambda k: abs(k - n))  # sorted is stable: the shuffle breaks the ties


def either_side(
    rng: random.Random,
    n: int,
    wanted: int,
    slips: Sequence[tuple[int, str]],
    low: int,
    high: int,
    skip: Collection[int],
) -> list[tuple[int, str]]:
    """`wanted` wrong numbers in [low, high] with `n` as likely the smallest or the largest tile as one between, where
    there is room on both sides. The nearest on both sides (`near_numbers`) put the answer in the middle of three tiles
    in 7 rounds of 10, so the middle tile won with no sum done. `slips` lead on their own side, and may be past `high`:
    the answer of adding for taking away is often far over the near numbers, and is the mistake worth catching."""
    out = {n, *skip}
    near = [(k, NEAR_NUMBER) for k in near_numbers(n, low, high, rng)]
    ranked = [(k, why) for k, why in [*slips, *near] if k >= low and k not in out]
    below, above = [x for x in ranked if x[0] < n], [x for x in ranked if x[0] > n]
    return _split(rng, wanted, below, above)


def steps_either_side(
    rng: random.Random, n: int, wanted: int, step: int, high: int, skip: Collection[int]
) -> list[tuple[int, str]]:
    """`wanted` wrong multiples of `step` from 0 to `high`, the nearest on each side first, shared out as `either_side`
    shares them."""
    near = [(m, NEAR_NUMBER) for m in range(0, high + 1, step) if m != n and m not in skip]
    near.sort(key=lambda x: abs(x[0] - n))
    return _split(rng, wanted, [x for x in near if x[0] < n], [x for x in near if x[0] > n])


def _split(
    rng: random.Random, wanted: int, below: Sequence[tuple[int, str]], above: Sequence[tuple[int, str]]
) -> list[tuple[int, str]]:
    under = max(wanted - len({k for k, _ in above}), min(rng.randint(0, wanted), len({k for k, _ in below})))
    return [*fill(rng, under, below, (), set()), *fill(rng, wanted - under, above, (), set())]


def reversal(n: int) -> int | None:
    """The numeral a learner who reverses digits would tap: 6 for 9 and 9 for 6 (turned over), 21 for 12 (the order
    of two digits: "twelve" is heard ones-first in the teens). None when the reversal is the same number or has a
    leading zero."""
    if n in (6, 9):
        return 15 - n
    s = str(n)
    if len(s) == 2 and s[0] != s[1] and s[1] != "0":
        return int(s[::-1])
    return None


# Letters that are one shape turned or flipped (b d p q), or near it (m w, n u). Lower case, as phonics teaches.
CONFUSABLE: tuple[frozenset[str], ...] = (frozenset("bdpq"), frozenset("mw"), frozenset("nu"))


def confusable_graphemes(grapheme: str) -> list[str]:
    """Letters a learner could take for `grapheme` by its shape, in alphabetical order."""
    for group in CONFUSABLE:
        if grapheme in group:
            return sorted(group - {grapheme})
    return []


# Consonants as (voicing, place, manner), UK English, for the single-letter sounds of Phases 2 and 3. Two sounds are
# neighbours when they differ in one feature: /p/ and /b/ only in voicing, /m/ and /n/ only in place.
_CONSONANTS: dict[str, tuple[str, str, str]] = {
    "p": ("voiceless", "lips", "stop"),
    "b": ("voiced", "lips", "stop"),
    "t": ("voiceless", "ridge", "stop"),
    "d": ("voiced", "ridge", "stop"),
    "k": ("voiceless", "back", "stop"),
    "ɡ": ("voiced", "back", "stop"),  # noqa: RUF001 (IPA)
    "f": ("voiceless", "lip_teeth", "fricative"),
    "v": ("voiced", "lip_teeth", "fricative"),
    "s": ("voiceless", "ridge", "fricative"),
    "z": ("voiced", "ridge", "fricative"),
    "h": ("voiceless", "throat", "fricative"),
    "m": ("voiced", "lips", "nasal"),
    "n": ("voiced", "ridge", "nasal"),
    "l": ("voiced", "ridge", "lateral"),
    "r": ("voiced", "ridge", "approximant"),
    "w": ("voiced", "lips", "approximant"),
    "j": ("voiced", "palate", "approximant"),
}
# Short vowels next to each other in the mouth: the ones a learner hears as each other.
_VOWELS: dict[str, tuple[str, ...]] = {
    "æ": ("e", "ʌ"),
    "e": ("æ", "ɪ"),
    "ɪ": ("e",),
    "ɒ": ("ʌ",),
    "ʌ": ("ɒ", "æ"),
}


def phonological_neighbours(phoneme: str) -> list[str]:
    """Sounds one feature away from `phoneme` (IPA), in a fixed order."""
    if phoneme in _VOWELS:
        return list(_VOWELS[phoneme])
    me = _CONSONANTS.get(phoneme)
    if me is None:
        return []
    return [p for p, f in _CONSONANTS.items() if p != phoneme and sum(a != b for a, b in zip(f, me, strict=True)) == 1]


# Sounds of two and three letters (and the letters with two sounds) that are heard as each other, for a round that lays
# close sounds side by side. Kept apart from `phonological_neighbours`, which built-in kinds and stored clips draw from.
_CLOSE_PAIRS = (
    "tʃ ʃ", "tʃ dʒ", "tʃ t", "dʒ j", "ʃ s", "ʃ θ", "θ f", "θ s", "ð v", "ð z", "ð d", "ŋ n", "ŋ m", "kw k", "kw w", "ks k", "ks s", "ks kw",
    "eɪ aɪ", "eɪ e", "eɪ eə", "iː ɪ", "iː ɪə", "aɪ ɔɪ", "əʊ aʊ", "əʊ ɔː", "uː ʊ", "uː ʊə", "ʊ ʌ", "ʊ əʊ", "ʊ ə", "ɑː ɔː", "ɑː ʌ", "ɑː ɜː", "ɑː aʊ",
    "ɔː ɔɪ", "ɔː ɜː", "ɜː eə", "ɪə eə", "ʊə ɪə", "ə ʌ", "ə ɑː", "ə eə",
)  # fmt: skip


def close_sounds(phoneme: str) -> list[str]:
    """`phonological_neighbours`, and for the sounds of more than one letter (sh, ai, ear) those heard as each other."""
    pairs = [pair.split() for pair in _CLOSE_PAIRS]
    close = [b if a == phoneme else a for a, b in pairs if phoneme in (a, b)]
    return list(dict.fromkeys([*phonological_neighbours(phoneme), *close]))


# Sounds these letters also make, or nearly make, in words a learner will meet (snow, fly, bear, chef): never the wrong
# answer for them, though the packs teach only the first.
ALSO_SAYS: Mapping[str, frozenset[str]] = {
    "a": frozenset({"ɑː", "eɪ"}),
    "c": frozenset({"s"}),
    "ch": frozenset({"ʃ", "k"}),
    "e": frozenset({"iː", "ɪ"}),
    "ear": frozenset({"eə", "ɜː"}),
    "er": frozenset({"ɜː", "ʊə"}),
    "g": frozenset({"dʒ"}),
    "i": frozenset({"aɪ"}),
    "o": frozenset({"ʌ", "uː", "əʊ"}),
    "or": frozenset({"ɜː", "ʊə"}),
    "ow": frozenset({"əʊ"}),
    "s": frozenset({"z"}),
    "u": frozenset({"uː", "ʊ"}),
    "ur": frozenset({"ə", "ʊə"}),
    "ure": frozenset({"ɔː", "ə", "ɜː"}),
    "y": frozenset({"aɪ", "iː", "ɪ"}),
}


def fill[T](
    rng: random.Random, wanted: int, preferred: Iterable[tuple[T, str]], pool: Sequence[T], exclude: set[T]
) -> list[tuple[T, str]]:
    """`wanted` distinct distractors: the `preferred` (value, generator) pairs first, in order, then random picks from
    `pool`, each named `random`. Values in `exclude` (the answer, and anything else that would also be right) are never
    taken."""
    out: list[tuple[T, str]] = []
    seen = set(exclude)
    for v, why in preferred:
        if len(out) == wanted:
            break
        if v not in seen:
            out.append((v, why))
            seen.add(v)
    rest = [v for v in pool if v not in seen]
    out += [(v, RANDOM) for v in rng.sample(rest, min(wanted - len(out), len(rest)))]
    return out

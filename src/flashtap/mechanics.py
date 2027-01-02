"""What a round is, whatever kind it is: the shape the server sends and the rules every round must pass.

A round is built by a template (`rounds.TEMPLATES`) from (kind, version, choices, seed) and drawn by one of eight
mechanics. Two families, because the browser answers them in two ways:

- **Choose** (one tap answers): `select_one` (find the named picture), `fill_missing` (the number missing from a
  run), `brief_exposure` (a group shown for a moment, then hidden: how many?), `audio_respond` (a word is heard, not
  shown: which letter does it start with?). The round has `options`, exactly one `correct`.
- **Place** (an arrangement answers, checked when the learner says it is done): `give_n` (put N in the basket),
  `sequence` (put in order), `match_pairs` (each capital to its small letter), `sort` (pictures into groups). The round
  has `pieces` and `places`; each place says which pieces it `takes` and how many it `holds`. The arrangement is right
  when every place holds exactly that many, all of them pieces it takes. That one rule covers all four: a basket that
  takes every apple and holds 4; a slot per position that takes one numeral and holds 1; a group that takes its
  pictures and holds them all.

Every round names the skills it gives evidence on and in what role (the spec's Q-matrix, §8): `primary`, the skill
the template is written to assess; `secondary`, a skill also exercised, weaker evidence; `confound`, a skill needed to
answer that could explain an error on its own (reading the numeral in a counting round). The learner model (plan PR
4) credits a right answer to primary and secondary skills, and does not count a wrong one against the primary alone
while a confound is unobserved.

Every wrong option names the generator that chose it (`distractor`: `near_number`, `reversal`, `confusable_grapheme`,
`phonological_neighbour`, `same_category`, `random`), so a pattern of taps can be read as a misconception (a 9 for
six is a reversal, not a miscount).
"""

import itertools
from collections.abc import Sequence
from enum import StrEnum
from itertools import combinations, pairwise, product
from random import Random
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator
from strata_python.contracts import ApiModel

from flashtap import lessonmodes

SEED_LIMIT = 2**31  # seeds fit a JavaScript number and a 32-bit column


class Mode(StrEnum):
    """A kind of round: one template each, plus Mixed. The first five are the original rounds (their ids are kept, so
    saved settings still name them)."""

    MATCHING = "matching"
    COLOURS = "colours"
    SHAPES = "shapes"
    LETTERS = "letters"
    COUNTING = "counting"
    MISSING = "missing"
    QUICK_LOOK = "quick_look"
    LISTEN = "listen"
    GIVE = "give"
    ORDER = "order"
    CAPITALS = "capitals"
    SORT_SOUNDS = "sort_sounds"
    SOUNDS = "sounds"
    # Transfer kinds (0.13.0): held out of practice, each a second form of a skill another kind practises
    HEAR_FIND = "hear_find"
    COLOUR_BOX = "colour_box"
    SHAPE_BOX = "shape_box"
    WHICH_GROUP = "which_group"
    QUICK_DOTS = "quick_dots"
    ONE_MORE = "one_more"
    BIGGEST = "biggest"
    NUMBER_CARD = "number_card"
    SMALL_LETTERS = "small_letters"
    LETTER_BOX = "letter_box"
    SAME_SOUND = "same_sound"
    FIRST_SOUNDS = "first_sounds"
    # First steps (0.14.0): matching by look, where a new learner begins; then their transfer kinds, held out
    SAME_PICTURE = "same_picture"
    SAME_COLOUR = "same_colour"
    SAME_LETTER = "same_letter"
    SAME_NUMBER = "same_number"
    PICTURE_TWINS = "picture_twins"
    COLOUR_TWINS = "colour_twins"
    LETTER_TWINS = "letter_twins"
    NUMBER_TWINS = "number_twins"
    # First steps added in 0.15.0: matching a shape by look, and its transfer kind
    SAME_SHAPE = "same_shape"
    SHAPE_TWINS = "shape_twins"
    # Days and months (0.32.0, packs/time.toml); then their transfer kinds, held out
    DAYS = "days"
    MISSING_DAY = "missing_day"
    TOMORROW = "tomorrow"
    MONTHS = "months"
    MISSING_MONTH = "missing_month"
    FIRST_DAY = "first_day"
    DAY_AFTER = "day_after"
    TODAY = "today"
    FIRST_MONTH = "first_month"
    MONTH_AFTER = "month_after"
    # Clocks (0.33.0, packs/time.toml): hear a time and find its clock; then their transfer kinds, held out: see a
    # clock and find its time in words
    CLOCK_HOURS = "clock_hours"
    CLOCK_QUARTERS = "clock_quarters"
    CLOCK_FIVES = "clock_fives"
    READ_HOURS = "read_hours"
    READ_QUARTERS = "read_quarters"
    READ_FIVES = "read_fives"
    # Telling the time in full (0.34.0, kinds/timekeeping.py): setting the hands, digital clocks, to the minute, later
    # and earlier, how long, the facts of time, the parts of the day, 24-hour times and Roman numerals.
    SET_HOURS = "set_hours"
    SET_QUARTERS = "set_quarters"
    SET_FIVES = "set_fives"
    CLOCK_DIGITS = "clock_digits"
    CLOCK_MINUTES = "clock_minutes"
    LATER = "later"
    HOW_LONG = "how_long"
    TIME_FACTS = "time_facts"
    DAY_PARTS = "day_parts"
    DAY_ORDER = "day_order"
    TWENTY_FOUR = "twenty_four"
    ROMAN_CLOCK = "roman_clock"
    STATION_HOURS = "station_hours"
    STATION_QUARTERS = "station_quarters"
    STATION_FIVES = "station_fives"
    DIGITS_FOR_CLOCK = "digits_for_clock"
    READ_MINUTES = "read_minutes"
    EARLIER = "earlier"
    HOW_LONG_DIGITS = "how_long_digits"
    FACTS_BACK = "facts_back"
    DAY_DOING = "day_doing"
    DAY_FIRST = "day_first"
    TWENTY_FOUR_WORDS = "twenty_four_words"
    ROMAN_NUMBER = "roman_number"
    # Halves and quarters (0.35.0, packs/fractions.toml, kinds/fractions.py): of shapes, of amounts, and sharing fairly;
    # then their transfer kinds, held out: name the part shaded, count half or a quarter, count a fair share
    HALVES = "halves"
    QUARTERS = "quarters"
    HALF_OF = "half_of"
    QUARTER_OF = "quarter_of"
    FAIR_SHARE = "fair_share"
    NAME_HALF = "name_half"
    NAME_QUARTER = "name_quarter"
    HALF_COUNT = "half_count"
    QUARTER_COUNT = "quarter_count"
    SHARE_COUNT = "share_count"
    # More and fewer, bonds, doubles, odd and even, adding and taking away (0.36.0, kinds/calculation.py); then their
    # transfer kinds, held out: more, fewer or the same; which pair makes a number; double what; find the even number;
    # the missing number in a sum
    MORE_FEWER = "more_fewer"
    BONDS_5 = "bonds_5"
    BONDS_10 = "bonds_10"
    DOUBLES = "doubles"
    ODD_EVEN = "odd_even"
    ADD = "add"
    TAKE_AWAY = "take_away"
    MORE_OR_SAME = "more_or_same"
    PAIRS_5 = "pairs_5"
    PAIRS_10 = "pairs_10"
    DOUBLE_WHAT = "double_what"
    FIND_EVEN = "find_even"
    ADD_MISSING = "add_missing"
    TAKE_MISSING = "take_missing"
    # Counting on to 100, in 2s, 5s and 10s, and number words (0.37.0, kinds/counting.py); then their transfer kinds,
    # held out: what comes next, count the groups, word to number
    COUNT_ON = "count_on"
    COUNT_STEPS = "count_steps"
    NUMBER_WORDS = "number_words"
    NEXT_NUMBER = "next_number"
    COUNT_GROUPS = "count_groups"
    WORD_TO_NUMBER = "word_to_number"
    # Hearing and reading words (0.42.0, kinds/phonics.py): sound talk, rhyme, counting sounds, reading a word, tricky
    # words; then their transfer kinds, held out: robot talk, odd one out, sounds to picture, word for the picture,
    # missing word
    SOUND_TALK = "sound_talk"
    BLEND_CONTINUOUS = "blend_continuous"
    ONSET_RIME = "onset_rime"
    WHICH_WORD = "which_word"
    SOUND_POSITION = "sound_position"
    BEATS = "beats"
    CHANGE_SOUND = "change_sound"
    ROBOT_END = "robot_end"
    BEATS_PICTURE = "beats_picture"
    FIND_NUMBER = "find_number"
    HEAR_NUMBER = "hear_number"
    ROBOT_CHANGE = "robot_change"
    CAPITAL_SOUND = "capital_sound"
    DOUBLE_LETTERS = "double_letters"
    ROBOT_CAPITAL = "robot_capital"
    DOUBLE_COUNT = "double_count"
    BOOK_PARTS = "book_parts"
    ROBOT_BOOK = "robot_book"
    READ_CLUSTER = "read_cluster"
    CLUSTER_WORD_FOR_PICTURE = "cluster_word_for_picture"
    COUNT_CLUSTER_SOUNDS = "count_cluster_sounds"
    CLUSTER_SOUNDS_PICTURE = "cluster_sounds_picture"
    READ_LONG_WORD = "read_long_word"
    LONG_WORD_FOR_PICTURE = "long_word_for_picture"
    SPELL_WORD = "spell_word"
    SPELLED_RIGHT = "spelled_right"
    LETTER_NAME = "letter_name"
    NEXT_LETTER = "next_letter"
    ROBOT_LETTER_NAME = "robot_letter_name"
    ROBOT_ALPHABET = "robot_alphabet"
    DIGRAPH_SOUNDS = "digraph_sounds"
    LONG_VOWEL_SOUNDS = "long_vowel_sounds"
    R_VOWEL_SOUNDS = "r_vowel_sounds"
    DIPHTHONG_SOUNDS = "diphthong_sounds"
    CENTRING_SOUNDS = "centring_sounds"
    WORD_WITH_LETTERS = "word_with_letters"
    TWO_SOUNDS_LETTERS = "two_sounds_letters"
    ROBOT_DIGRAPH = "robot_digraph"
    ROBOT_VOWEL_LETTERS = "robot_vowel_letters"
    ROBOT_R_LETTERS = "robot_r_letters"
    ROBOT_DIPHTHONG = "robot_diphthong"
    ROBOT_CENTRING = "robot_centring"
    ROBOT_WORD_WITH = "robot_word_with"
    ROBOT_TWO_SOUNDS = "robot_two_sounds"
    RHYME = "rhyme"
    COUNT_SOUNDS = "count_sounds"
    READ_WORD = "read_word"
    TRICKY_WORDS = "tricky_words"
    ROBOT_TALK = "robot_talk"
    ROBOT_BITS = "robot_bits"
    ROBOT_BLEND = "robot_blend"
    SAME_DIFFERENT = "same_different"
    ODD_RHYME = "odd_rhyme"
    SOUNDS_PICTURE = "sounds_picture"
    WORD_FOR_PICTURE = "word_for_picture"
    MISSING_WORD = "missing_word"
    # Measures, money, 3-D shapes and turns (0.44.0, kinds/measures.py): longer and taller, heavier, fuller, find the
    # coin, worth more, 3-D shapes, turns; then their transfer kinds, held out: how many cubes, which balance, how full,
    # name the coin, more pence, name the shape, name the turn
    LONGER = "longer"
    HEAVIER = "heavier"
    FULLER = "fuller"
    FIND_COIN = "find_coin"
    WORTH_MORE = "worth_more"
    SHAPES_3D = "shapes_3d"
    TURNS = "turns"
    HOW_MANY_CUBES = "how_many_cubes"
    WHICH_BALANCE = "which_balance"
    HOW_FULL = "how_full"
    NAME_COIN = "name_coin"
    MORE_PENCE = "more_pence"
    NAME_SHAPE_3D = "name_shape_3d"
    NAME_TURN = "name_turn"
    # Pictures from strata-react's counting set (0.53.0, kinds/structured.py): a ten frame, a rekenrek, a number bond.
    TEN_FRAME = "ten_frame"
    REKENREK = "rekenrek"
    NUMBER_BOND = "number_bond"
    # Position and direction on a row of pictures (0.55.0, kinds/position.py).
    LEFT_RIGHT = "left_right"
    NEXT_TO = "next_to"
    HOP = "hop"
    NAME_PLACE = "name_place"
    TRUE_SENTENCE = "true_sentence"
    HOP_BACK = "hop_back"
    # Pictures of how a number or a count is made, from strata-react's counting set (0.57.0, kinds/charts.py and
    # kinds/structured.py): a tally, a pictogram, tens and ones, a number line and equal groups.
    TALLY_COUNT = "tally_count"
    PICTOGRAM_MOST = "pictogram_most"
    PICTOGRAM_READ = "pictogram_read"
    TENS_ONES = "tens_ones"
    NUMBER_LINE = "number_line"
    GROUPS_OF = "groups_of"
    # The same skills the other way round, held out of practice (0.57.0).
    BLOCKS_FOR_NUMBER = "blocks_for_number"
    LINE_FOR_NUMBER = "line_for_number"
    GROUPS_SUM = "groups_sum"
    PICTOGRAM_COUNT = "pictogram_count"
    TALLY_FOR_NUMBER = "tally_for_number"
    # Number sentences and ten more or less, in text and numerals (0.58.0, kinds/equations.py).
    SIGN = "sign"
    WHICH_TRUE = "which_true"
    SUM_GAP = "sum_gap"
    TEN_MORE = "ten_more"
    # The same skills in another form, held out of practice (0.58.0).
    SIGN_WORDS = "sign_words"
    MAKE_BALANCE = "make_balance"
    GAP_FILLED = "gap_filled"
    TEN_APART = "ten_apart"
    # Zero, two parts, five and some more, and the same number however it is laid out (0.58.0, kinds/early.py), and each
    # one's held-out form.
    COUNT_NONE = "count_none"
    TWO_PARTS = "two_parts"
    FIVE_AND = "five_and"
    SAME_NUMBER_GROUP = "same_number_group"
    EMPTY_FRAME = "empty_frame"
    WHICH_BOND = "which_bond"
    FIVE_FRAME = "five_frame"
    SAME_OR_MORE = "same_or_more"
    # Repeating patterns and paying with coins (0.58.0, kinds/everyday.py), and each one's held-out form.
    WHAT_NEXT = "what_next"
    PAY_EXACTLY = "pay_exactly"
    MISSING_IN_PATTERN = "missing_in_pattern"
    COINS_TOTAL = "coins_total"
    # Opposites (0.58.0, kinds/opposites.py) and its held-out form.
    OPPOSITE_OF = "opposite_of"
    OPPOSITE_HEARD = "opposite_heard"
    # Put in order by length and sort in two (0.64.0, kinds/sizes.py), and each one's held-out form.
    ORDER_SIZES = "order_sizes"
    SORT_IN_TWO = "sort_in_two"
    NEXT_LONGER = "next_longer"
    LONG_OR_SHORT = "long_or_short"
    # Numerals and quantities, and the ten frame that makes five or ten (0.74.0, kinds/quantity.py), and held-out forms.
    MATCH_NUMBER = "match_number"
    FRAMES_AND_NUMBERS = "frames_and_numbers"
    HOW_MANY_MORE = "how_many_more"
    FRAME_FOR_NUMBER = "frame_for_number"
    FRAME_NEEDS = "frame_needs"
    # Words that start the same and the two sounds of oo (0.75.0, kinds/start_sounds.py), and held-out forms.
    ODD_START = "odd_start"
    OO_SOUND = "oo_sound"
    SAME_START = "same_start"
    SAME_OO = "same_oo"
    READ_ER = "read_er"
    ER_WORD_FOR_PICTURE = "er_word_for_picture"
    TH_SOUND = "th_sound"
    SAME_TH = "same_th"
    STORY_ANSWER = "story_answer"
    STORY_HEARD = "story_heard"
    STORY_ORDER = "story_order"
    STORY_FIRST = "story_first"
    STORY_ROUTE = "story_route"
    STORY_SCENE = "story_scene"
    STORY_COUNT = "story_count"
    STORY_COMPARE = "story_compare"
    STORY_WHO = "story_who"
    STORY_CAUSE = "story_cause"
    STORY_TRUEFALSE = "story_truefalse"
    STORY_GAP = "story_gap"
    STORY_FIX = "story_fix"
    STORY_CLUE = "story_clue"
    STORY_ORDINAL = "story_ordinal"
    STORY_SUM = "story_sum"
    STORY_DIFFERENCE = "story_difference"
    STORY_FEELINGS = "story_feelings"
    STORY_NOTIN = "story_notin"
    STORY_NEXT = "story_next"
    STORY_PROBLEM_FIX = "story_problem_fix"
    STORY_CHANGE = "story_change"
    FIND_COUNTRY = "find_country"
    FIND_CONTINENT = "find_continent"
    WHICH_COUNTRY = "which_country"
    WHICH_CONTINENT = "which_continent"
    SEASONS_RING = "seasons_ring"
    LIFE_RING = "life_ring"
    SEASON_AFTER = "season_after"
    STAGE_AFTER = "stage_after"
    MAKE_TALLY = "make_tally"
    MAKE_PICTOGRAM = "make_pictogram"
    STEER_ROBOT = "steer_robot"
    ROBOT_COMMANDS = "robot_commands"
    ROBOT_ENDS = "robot_ends"
    ROBOT_WHERE = "robot_where"
    MAKE_MIRROR = "make_mirror"
    MIRROR_SIDE = "mirror_side"
    MIX_COLOURS = "mix_colours"
    MIX_MAKES = "mix_makes"
    PREDICT_FLOAT = "predict_float"
    WHICH_FLOATS = "which_floats"
    TAP_BEAT = "tap_beat"
    WHICH_STEADY = "which_steady"
    HEAR_HIGHER = "hear_higher"
    WHICH_HIGHER = "which_higher"
    HEAR_LOUDER = "hear_louder"
    WHICH_LOUDER = "which_louder"
    COPY_RHYTHM = "copy_rhythm"
    WHICH_RHYTHM = "which_rhythm"
    MIXED = "mixed"

    # The lesson kinds (0.106.0): four per skill the pack's lessons teach, generated from `packs/lessons-heard.toml` (a lesson
    # credits its own skill and a round's kind fixes its skill). Added to the namespace so the enum has them like the rest;
    # code that wants them as a set asks `lesson_rounds.MODES`.
    lessonmodes.add_members(locals())


class Mechanic(StrEnum):
    SELECT_ONE = "select_one"
    FILL_MISSING = "fill_missing"
    BRIEF_EXPOSURE = "brief_exposure"
    AUDIO_RESPOND = "audio_respond"
    GIVE_N = "give_n"
    SEQUENCE = "sequence"
    MATCH_PAIRS = "match_pairs"
    SORT = "sort"
    # A clock whose hands the learner sets (0.34.0): answered, and judged, as a choose round whose options are every
    # time the hands can show at the clock's `step`, so the time set is an option's id and a slip is its distractor.
    SET_CLOCK = "set_clock"
    # A chart the learner builds, a count at a time (0.100.0): answered, and judged, as a choose round whose options are
    # every set of counts the chart can hold (the option's id is the counts, "3,2"), as a set clock's are every time.
    BUILD_CHART = "build_chart"
    # A picture the learner stamps (0.101.0, a mirror) and paints they mix: both answered, and judged, as a choose round
    # whose options are every state the board can reach (the option's id is the grid, "#..#/.##.", or the pair of paints,
    # "red+yellow"), as a set clock's are every time.
    STAMP_GRID = "stamp_grid"
    MIX_PAINTS = "mix_paints"
    # A row of beats the learner switches on (0.102.0, a step sequencer): judged the same way, the options every pattern
    # the board can make, an option's id the rows ("#.#.", a beat `#`, a rest `.`, rows joined by "/").
    STEP_PATTERN = "step_pattern"


CHOOSE = frozenset(
    {
        Mechanic.SELECT_ONE,
        Mechanic.FILL_MISSING,
        Mechanic.BRIEF_EXPOSURE,
        Mechanic.AUDIO_RESPOND,
        Mechanic.SET_CLOCK,
        Mechanic.BUILD_CHART,
        Mechanic.STAMP_GRID,
        Mechanic.MIX_PAINTS,
        Mechanic.STEP_PATTERN,
    }
)
PLACE = frozenset({Mechanic.GIVE_N, Mechanic.SEQUENCE, Mechanic.MATCH_PAIRS, Mechanic.SORT})


class QRole(StrEnum):
    PRIMARY = "primary"
    SECONDARY = "secondary"
    CONFOUND = "confound"


class SkillRole(BaseModel):
    skill: str  # a skill id from the content packs
    role: QRole


ClockNumbers = Literal["all", "quarters", "none"]
# strata-react's clock faces (`Clock`, 2.1.14): the analogue ones, then the digital ones.
ClockFace = Literal[
    "teaching", "railway", "classic", "bauhaus", "aviator", "modern", "minimal", "segments", "flip", "plain"
]
DIGITAL_FACES: frozenset[str] = frozenset({"segments", "flip", "plain"})


class Clock(BaseModel):
    """A clock to draw (0.33.0): strata-react's `Clock`, on a tile or as the big picture. `numbers` is a step's cue
    (kinds/clocks.py `cue`): all twelve, only 12, 3, 6 and 9, or none. 0.34.0 adds the face (an analogue face, or a
    digital one, which reads `hours` 0 to 23 with `hour12` and `period`), the minutes written round the rim, the time in
    digits under an analogue clock as a cue, and `step`: a clock with one is set by the learner (`Mechanic.SET_CLOCK`),
    its minute hand snapping to that many minutes, starting from the time it shows."""

    hours: int = Field(ge=0, le=23)
    minutes: int = Field(ge=0, le=59)
    numbers: ClockNumbers = "all"
    face: ClockFace = "teaching"
    hour12: bool = True
    period: bool = False
    minute_numbers: bool = False
    digits: bool = False
    step: int | None = Field(default=None, ge=1, le=30)


FractionOutline = Literal["circle", "square", "rectangle", "triangle"]
FractionCut = Literal["strips", "rows", "grid", "diagonal", "unequal"]


class Fraction(BaseModel):
    """A shape cut into parts with some shaded (0.35.0, kinds/fractions.py): strata-react's `FractionShape`, on a tile
    or as the big picture. `shaded` lists the parts shaded, from 0; `cut` how it is cut (`unequal`: parts of different
    sizes, a shape cut in two that is not cut in halves)."""

    shape: FractionOutline
    parts: int = Field(ge=1, le=8)
    shaded: list[int]
    cut: FractionCut = "strips"


# The pictures of measures, money, 3-D shapes and turns (0.44.0, kinds/measures.py), each one of strata-react's drawings
# (2.1.17), on a tile in place of its picture or as the big picture. One field, `drawing`, carries any of them, told apart
# by `kind`, so a new drawing is a new member and not a new field on every round.
MoneyValue = Literal[1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000]
SolidShape = Literal["cube", "cuboid", "sphere", "cylinder", "cone", "pyramid", "prism"]
Facing = Literal["up", "right", "down", "left"]
BalanceDown = Literal["left", "right", "level"]
LengthLook = Literal["ribbon", "pencil", "cubes"]


class MoneyDrawing(BaseModel):
    """A coin or a note (`Money`): its value in pence, drawn to scale beside the £2 coin or filling its box."""

    kind: Literal["money"] = "money"
    pence: MoneyValue
    to_scale: bool = False


class CoinsDrawing(BaseModel):
    """Several coins side by side (`Money` each, to scale beside one another): the coins that pay an amount, or that are
    to be added up. Their values in pence, the largest first."""

    kind: Literal["coins"] = "coins"
    pence: list[MoneyValue]


class SolidDrawing(BaseModel):
    """A 3-D shape (`Solid`)."""

    kind: Literal["solid"] = "solid"
    shape: SolidShape


class FillDrawing(BaseModel):
    """A glass of water filled to a level (`FillLevel`), from 0 (empty) to 1 (full)."""

    kind: Literal["fill"] = "fill"
    level: float = Field(ge=0, le=1)


class BalanceDrawing(BaseModel):
    """A balance with a picture in each pan (`Balance`), tipped to the side that is `down`."""

    kind: Literal["balance"] = "balance"
    left: str
    right: str
    down: BalanceDown


class LengthDrawing(BaseModel):
    """Something drawn to a length on a frame `max` units long (`LengthBar`), along or `upright`."""

    kind: Literal["length"] = "length"
    length: int = Field(ge=1)
    max: int = Field(default=10, ge=1)
    look: LengthLook = "ribbon"
    upright: bool = False

    @model_validator(mode="after")
    def _in_its_frame(self) -> Self:
        if self.length > self.max:
            raise ValueError(f"A thing {self.length} long does not fit a frame {self.max} long.")
        return self


class TenFrameDrawing(BaseModel):
    """Counters on one or two ten frames (`TenFrame`): `count` up to 20, a second frame from 11."""

    kind: Literal["ten_frame"] = "ten_frame"
    count: int = Field(ge=0, le=20)


class RekenrekDrawing(BaseModel):
    """Beads slid along a rekenrek (`Rekenrek`): `count` of the 20 beads, in the order the rods take them."""

    kind: Literal["rekenrek"] = "rekenrek"
    count: int = Field(ge=0, le=20)


class BondDrawing(BaseModel):
    """A number bond (`NumberBond`): the whole, and two parts. A `None` part or whole is left empty for the learner to
    find (a hidden whole needs both parts)."""

    kind: Literal["bond"] = "bond"
    whole: int | None = Field(ge=0, le=100)
    parts: list[int | None] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def _adds_up(self) -> Self:
        known = [p for p in self.parts if p is not None]
        if self.whole is None and len(known) < 2:
            raise ValueError("A bond with its whole hidden needs both parts.")
        room = 100 if self.whole is None else self.whole
        if any(p < 0 for p in known) or sum(known) > room or (len(known) == 2 and self.whole not in (None, sum(known))):
            raise ValueError(f"The parts of a bond add up to its whole ({room} at most), not {sum(known)}.")
        return self


class TallyDrawing(BaseModel):
    """Tally marks (`TallyMarks`): `count` strokes, four upright and the fifth across them, up to 50."""

    kind: Literal["tally"] = "tally"
    count: int = Field(ge=0, le=50)


class PictogramRow(BaseModel):
    """One row of a pictogram: what it counts and how many things it has (a whole number of pictures times `each`)."""

    label: str
    value: int = Field(ge=0)


class PictogramDrawing(BaseModel):
    """A pictogram (`Pictogram`): up to eight rows, one picture for each `each` of a row's things."""

    kind: Literal["pictogram"] = "pictogram"
    rows: list[PictogramRow] = Field(min_length=1, max_length=8)
    each: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def _whole_pictures(self) -> Self:
        for row in self.rows:
            if row.value % self.each or row.value // self.each > 12:
                raise ValueError(f"{row.label} must be up to 12 whole pictures of {self.each}, not {row.value}.")
        return self


class BaseTenDrawing(BaseModel):
    """Base-ten blocks (`BaseTenBlocks`): a rod for each of `tens` and a square for each of `ones`, up to nine of each."""

    kind: Literal["base_ten"] = "base_ten"
    tens: int = Field(ge=0, le=9)
    ones: int = Field(ge=0, le=9)


def _numerals_fit(low: int, high: int, every: int) -> bool:
    """Whether a numeral under every `every`th tick from `low` clears the next: the line is 352 units long, a digit 8."""
    shown = [len(str(n)) for n in range(low, high + 1, every)]  # only these: a line from 1 by fives never shows its 100
    widest = max((a + b for a, b in pairwise(shown)), default=0)
    return every * 352 >= (high - low) * (4 * widest + 1)


def _every(line: dict[str, Any]) -> int:
    """The closest numerals that can still be read, for a line whose template names none."""
    low, high = line.get("low", 0), line.get("high", 1)
    return next((n for n in (1, 2, 5, 10, 20, 50) if _numerals_fit(low, high, n)), 100)


class NumberLineDrawing(BaseModel):
    """A number line (`NumberLine`) from `low` to `high`, a dot at `mark`, a numeral under every `label_every`th tick."""

    kind: Literal["number_line"] = "number_line"
    low: int = Field(ge=0)
    high: int = Field(ge=1, le=1000)
    mark: int = Field(ge=0)
    label_every: int = Field(default_factory=_every, ge=1)

    @model_validator(mode="after")
    def _on_the_line(self) -> Self:
        if not self.low <= self.mark <= self.high or not 0 < self.high - self.low <= 100:
            raise ValueError(
                f"A number line is up to 100 long with its mark on it, not {self.low} to {self.high} at {self.mark}."
            )
        if not _numerals_fit(self.low, self.high, self.label_every):
            raise ValueError(f"A numeral every {self.label_every} from {self.low} to {self.high} runs into the next.")
        return self


class GroupsDrawing(BaseModel):
    """Equal groups (`EqualGroups`): `groups` outlines with `per_group` dots in each, up to ten of each."""

    kind: Literal["groups"] = "groups"
    groups: int = Field(ge=1, le=10)
    per_group: int = Field(ge=1, le=10)


class ParticleDrawing(BaseModel):
    """Sixteen particles in a box, moving (`ParticleBox`): the states of matter as a thing to see."""

    kind: Literal["particles"] = "particles"
    spacing: Literal["close", "apart"]
    arrangement: Literal["pattern", "jumbled"]
    motion: Literal["vibrate", "slide", "fly"]


class DaylightDrawing(BaseModel):
    """The tilted Earth on its way round a lamp (`DaylightModel`, only to look at)."""

    kind: Literal["daylight"] = "daylight"
    position: int = Field(ge=0, lt=360)


class GlobeDrawing(BaseModel):
    """A dot on the globe (`Globe`, facing it and only to look at)."""

    kind: Literal["globe"] = "globe"
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class CircuitDrawing(BaseModel):
    """A cell, a switch and a lamp (`CircuitBench`, only to look at): the wires there are, and the switch."""

    kind: Literal["circuit"] = "circuit"
    wires: list[tuple[str, str]]
    on: bool


class KeyDrawingName(BaseModel):
    """An end of a key: a name."""

    name: str


class KeyDrawingAsk(BaseModel):
    """A question of a key, with where yes and no lead."""

    ask: str
    yes: "KeyDrawingAsk | KeyDrawingName"
    no: "KeyDrawingAsk | KeyDrawingName"


class KeyDrawing(BaseModel):
    """A yes/no key (`BranchingKey`, only to read)."""

    kind: Literal["key"] = "key"
    key: KeyDrawingAsk


class FoodWebDrawing(BaseModel):
    """Who eats what (`FoodWeb`, read only): each arrow is `[food, eater]` among `organisms`."""

    kind: Literal["food_web"] = "food_web"
    organisms: list[str]
    arrows: list[tuple[str, str]]


class ArrayDrawing(BaseModel):
    """Dots in equal rows and columns (`ArrayGrid`): multiplication as a thing to see."""

    kind: Literal["array"] = "array"
    rows: int = Field(ge=1, le=10)
    columns: int = Field(ge=1, le=10)


class TurnDrawing(BaseModel):
    """An arrow pointing one way (`TurnArrow`), with a turn of `quarters` drawn round it (0: none)."""

    kind: Literal["turn"] = "turn"
    facing: Facing
    quarters: int = Field(default=0, ge=0, le=4)
    clockwise: bool = True


class BookDrawing(BaseModel):
    """A book to look at (`BookScene`): closed (cover, back, spine) or open with invented lines of text, with the one
    part the question is about marked with a yellow pen (`highlight`, a part id)."""

    kind: Literal["book"] = "book"
    view: Literal["closed", "open"]
    text: list[str] = Field(default_factory=list)
    grain: Literal["word", "letter"] = "word"  # what the text is cut into, so a letter can be marked
    highlight: str = ""  # empty: nothing marked, for the question of which way the words go
    # Where the book is seen from (strata-react `BookAngle`): closed `front`, `front-spine`, `back`, `back-spine`; open
    # `left`, `centre`, `right`. Empty: the component's own. A closed book's tappable parts, and so the one marked, are
    # those its angle shows (`print_concepts.ANGLES_SHOWING`).
    angle: Literal["", "front", "front-spine", "back", "back-spine", "left", "centre", "right"] = ""


class LineJump(BaseModel):
    """A jump along a number line, back when `end` is the smaller; `label` is words over it ("+2")."""

    start: int = Field(ge=0)
    end: int = Field(ge=0)
    label: str = ""


class JumpsDrawing(BaseModel):
    """A number line with jumps over it (`NumberLine jumps`): counting on, back or in steps as a thing to see."""

    kind: Literal["jumps"] = "jumps"
    low: int = Field(default=0, ge=0)
    high: int = Field(ge=1, le=100)
    jumps: list[LineJump] = Field(min_length=1, max_length=12)
    label_every: int = Field(default_factory=_every, ge=1)

    @model_validator(mode="after")
    def _on_the_line(self) -> Self:
        for j in self.jumps:
            if j.start == j.end or not all(self.low <= n <= self.high for n in (j.start, j.end)):
                raise ValueError(f"A jump is between two numbers on the line, not {j.start} to {j.end}.")
        if len({frozenset((j.start, j.end)) for j in self.jumps}) != len(self.jumps):
            raise ValueError("Two jumps between the same two numbers would be drawn over each other.")
        if not _numerals_fit(self.low, self.high, self.label_every):
            raise ValueError(f"A numeral every {self.label_every} from {self.low} to {self.high} runs into the next.")
        # strata-react's `NumberLine` refuses labels written over each other, which in play is a broken board, so the same
        # sum is done here first: the line is 352 units long, a letter 8, and an arc half its length high, 16 to 42.
        # The hundredth over is for labels that just touch, where the two languages' sums round differently.
        unit = 352 / (self.high - self.low)
        tops = [
            ((j.start + j.end) * unit / 2, min(42, max(16, abs(j.end - j.start) * unit / 2)), len(j.label) * 4, j)
            for j in self.jumps
            if j.label
        ]
        for (x, high, half, j), (x2, high2, half2, k) in itertools.combinations(tops, 2):
            if abs(x - x2) < half + half2 + 0.01 and abs(high - high2) < 16.01:
                raise ValueError(
                    f"The labels of the jumps {j.start} to {j.end} and {k.start} to {k.end} would be over each other."
                )
        return self


class RulerDrawing(BaseModel):
    """A ribbon or a pencil laid along a centimetre ruler (`Ruler thing`), from `start`. Only whole centimetres: between
    two is a later skill, and millimetre marks are too fine to read on a small screen."""

    kind: Literal["ruler"] = "ruler"
    length: int = Field(ge=1, le=20, description="How long the thing is, in centimetres.")
    start: int = Field(default=0, ge=0)
    ruler: int = Field(default=10, ge=1, le=20, description="How long the ruler is.")
    look: Literal["ribbon", "pencil"] = "ribbon"

    @model_validator(mode="after")
    def _on_the_ruler(self) -> Self:
        if self.start + self.length > self.ruler:
            raise ValueError(f"The thing ends at {self.start + self.length}, past the end of a {self.ruler} cm ruler.")
        return self


class ThermometerDrawing(BaseModel):
    """A thermometer (`Thermometer`) to read: a mark every `step` degrees, a number on every `label_every`th."""

    kind: Literal["thermometer"] = "thermometer"
    value: int
    low: int = 0
    high: int = 30
    step: int = Field(default=1, ge=1)
    label_every: int = Field(default=5, ge=1)

    @model_validator(mode="after")
    def _on_the_scale(self) -> Self:
        if not self.low <= self.value <= self.high or not self.step <= self.high - self.low <= 500 * self.step:
            raise ValueError(f"{self.value} is not on a scale from {self.low} to {self.high} in steps of {self.step}.")
        return self


class CountedRow(PictogramRow):
    """A column of a block diagram or a row of a table, with its picture for a learner who cannot read its name yet."""

    picture: str | None = None

    @field_validator("picture")
    @classmethod
    def _one_name(cls, v: str | None) -> str | None:
        if v is not None and (":" not in v or any(c.isspace() for c in v)):
            raise ValueError("`picture` is one name with its set, such as `noto:cat` or `picture:kite`.")
        return v


class BlocksDrawing(BaseModel):
    """A block diagram (`BlockDiagram`): a column of blocks for each thing counted, numbers up the side with `axis`."""

    kind: Literal["blocks"] = "blocks"
    rows: list[CountedRow] = Field(min_length=1, max_length=6)
    axis: bool = True

    @model_validator(mode="after")
    def _fits(self) -> Self:
        _counted_once(self.rows)
        if any(r.value > 12 for r in self.rows):
            raise ValueError("A column holds at most 12 blocks.")
        return self


class TableDrawing(BaseModel):
    """A simple table (`CountTable`): what was counted beside how many."""

    kind: Literal["table"] = "table"
    rows: list[CountedRow] = Field(min_length=1, max_length=8)
    headings: tuple[str, str]

    @model_validator(mode="after")
    def _names_differ(self) -> Self:
        if self.headings[0].casefold() == self.headings[1].casefold():
            raise ValueError("The two columns of a table have different headings.")
        _counted_once(self.rows)
        return self


FlatShapeName = Literal[
    "circle",
    "ellipse",
    "semicircle",
    "square",
    "rectangle",
    "triangle",
    "right_triangle",
    "rhombus",
    "parallelogram",
    "trapezium",
    "kite",
    "regular",
    "star",
]
# The shapes that can be longer or thinner and still have their name.
STRETCHED = frozenset({"ellipse", "rectangle", "right_triangle", "rhombus", "parallelogram", "trapezium", "kite"})


class PartsDrawing(Fraction):
    """`Fraction` as one of the drawings, so that a question a template writes can show a shape cut into parts."""

    kind: Literal["parts"] = "parts"

    @model_validator(mode="after")
    def _shaded_are_parts(self) -> Self:
        if len(set(self.shaded)) != len(self.shaded) or not all(0 <= n < self.parts for n in self.shaded):
            raise ValueError(f"`shaded` lists parts from 0 to {self.parts - 1}, each once.")
        return self


class ShapeDrawing(BaseModel):
    """A flat shape (`FlatShape`) at a `size`, turned or stretched: the same shape in another size, or one seldom seen
    resting on its corner."""

    kind: Literal["shape"] = "shape"
    shape: FlatShapeName
    sides: int = Field(default=5, ge=3, le=12, description="Of a `regular` shape, or the points of a `star`.")
    ratio: float | None = Field(
        default=None,
        ge=0.25,
        le=4,
        description="Width to height, for an `ellipse`, `rectangle`, `right_triangle`, `rhombus`, `parallelogram`, "
        "`trapezium` or `kite`.",
    )
    rotate: int = Field(default=0, ge=-360, le=360, description="Degrees clockwise.")
    size: int = Field(default=100, ge=30, le=100, description="Its share of the tile, as a percentage.")

    @model_validator(mode="after")
    def _has_what_it_is_given(self) -> Self:
        if self.ratio is not None and self.shape not in STRETCHED:
            raise ValueError(f"`ratio` is only for {', '.join(sorted(STRETCHED))}: a {self.shape} has one shape.")
        if self.ratio == 1 and self.shape in ("ellipse", "rectangle", "rhombus"):
            raise ValueError(
                f"A {self.shape} of `ratio` 1 is drawn as a circle or a square: ask for that, or stretch it."
            )
        if self.sides != 5 and self.shape not in ("regular", "star"):
            raise ValueError("`sides` is only for a `regular` shape or a `star`.")
        return self


def _counted_once(rows: Sequence[PictogramRow]) -> None:
    if len({r.label for r in rows}) != len(rows):
        raise ValueError("Each thing in a chart is counted once: two rows have the same name.")


Drawing = Annotated[
    MoneyDrawing
    | CoinsDrawing
    | SolidDrawing
    | FillDrawing
    | BalanceDrawing
    | LengthDrawing
    | TurnDrawing
    | TenFrameDrawing
    | RekenrekDrawing
    | BondDrawing
    | TallyDrawing
    | PictogramDrawing
    | BaseTenDrawing
    | NumberLineDrawing
    | GroupsDrawing
    | ArrayDrawing
    | FoodWebDrawing
    | ParticleDrawing
    | DaylightDrawing
    | CircuitDrawing
    | GlobeDrawing
    | KeyDrawing
    | BookDrawing
    | JumpsDrawing
    | RulerDrawing
    | ThermometerDrawing
    | BlocksDrawing
    | TableDrawing
    | PartsDrawing
    | ShapeDrawing,
    Field(discriminator="kind"),
]


class TileGroup(ApiModel):
    """A group of repeated pictures drawn on a tile (`More or fewer`, `Same number`, `Which group`, `Match the number`)."""

    items: list[str]
    spread: bool = False


class TakeAwayItem(ApiModel):
    """One pictured object in a take-away round; `gone` marks items crossed out."""

    picture: str
    gone: bool = False


PLATE_HOLDS = 5  # things that fit on a plate at a size to count


class TakeAwayDisplay(ApiModel):
    kind: Literal["take_away"] = "take_away"
    items: list[TakeAwayItem]


class RowsDisplay(ApiModel):
    kind: Literal["rows"] = "rows"
    rows: list[list[str]]


class PictureRowDisplay(ApiModel):
    kind: Literal["picture_row"] = "picture_row"
    items: list[str]


class PlateDisplay(ApiModel):
    """Things on one round plate, or an empty plate, which is how none at all is drawn."""

    kind: Literal["plate"] = "plate"
    items: list[str] = Field(max_length=PLATE_HOLDS)


class GroupsDisplay(ApiModel):
    kind: Literal["groups"] = "groups"
    groups: list[list[str]]


class SentenceDisplay(ApiModel):
    kind: Literal["sentence"] = "sentence"
    text: str


class ArrangedDisplay(ApiModel):
    """Things to count, each placed: a line, an array, a circle or scattered (`flashtap.laidout`), which is how hard
    they are to count. `points` are the middle of each item as shares of the picture, x across and y down. A round made
    before 0.163.0 says neither `aspect` nor `size`: a square, its things an eighth of it."""

    kind: Literal["arranged"] = "arranged"
    items: list[str]
    points: list[tuple[float, float]]
    dots: bool = False  # plain dots, no thing to name: the board draws them itself
    aspect: float = 1  # how many times wider the picture is than it is tall
    size: float = 0.125  # how wide each thing is drawn, as a share of the picture's width


RoundDisplay = Annotated[
    ArrangedDisplay
    | TakeAwayDisplay
    | RowsDisplay
    | PictureRowDisplay
    | PlateDisplay
    | GroupsDisplay
    | SentenceDisplay,
    Field(discriminator="kind"),
]


class Option(BaseModel):
    id: str
    picture: str  # what the tile shows: an emoji, a numeral or a letter
    word: str  # what it is, for a screen reader; never printed on the tile, which would give the answer away
    correct: bool
    feedback: str  # said when this option is tapped: the success message on the right one
    distractor: str = ""  # the generator that chose a wrong option; empty on the right one
    # Where the answer was, said on the right one when the round is missed (web/play/turns.ts `feedback`); empty: "The
    # right one was the cow." Same letter says the letter's name and sound here, which its word alone cannot (0.22.0).
    reveal: str = ""
    # A line under the picture for a learner who cannot read its word yet (0.32.0): a month's number and name under its
    # season ("12 December" under 🎄), a day's number under its name. Empty for none. Never the answer: every tile has one.
    caption: str = ""
    # A clock drawn on the tile in place of `picture` (0.33.0: Find the clock), whose `picture` is then the time in
    # digits, which only keeps the tiles told apart. None: the tile is its picture.
    clock: Clock | None = None
    # A shape cut into parts drawn on the tile in place of `picture` (0.35.0: Find the half), as `clock` is.
    fraction: Fraction | None = None
    # A coin, a 3-D shape, a glass, a balance, a length or an arrow drawn on the tile in place of `picture` (0.44.0), as
    # `clock` is.
    drawing: Drawing | None = None
    # Typed tile payloads (Phase 4A-2), replacing magic separators and `round.mode` switches on the client.
    group: TileGroup | None = None
    plates: list[list[str]] | None = None


class Piece(BaseModel):
    id: str
    picture: str
    word: str
    caption: str = ""  # as an Option's
    # A length (or any drawing) the piece is, in place of its `picture` (0.64.0: Put in order by length, Sort in two),
    # as an Option's: `picture` then only keeps the pieces told apart, and the board draws pieces to fill the tile.
    drawing: Drawing | None = None


class Place(BaseModel):
    id: str
    picture: str  # what the place shows as its target: "noto:basket", "A", "s"; empty for a position, drawn as its word
    word: str  # "the basket", "first", "A"
    takes: list[str]  # the piece ids that belong here
    holds: int = Field(ge=1)  # how many it must hold when the arrangement is right


class MapRegion(ApiModel):
    """One region of a map round, as strata-react's `Hotspots` takes it: an outline in fractions of the picture."""

    id: str  # the id of the round's option that tapping the region chooses
    label: str
    points: list[tuple[float, float]]  # a polygon's corners, each 0 to 1 across and down


class MapPlace(ApiModel):
    """A place drawn on a map and not tapped: its picture, at a point in fractions of the map."""

    label: str
    picture: str
    x: float
    y: float


class MapSquares(ApiModel):
    """A plan ruled into squares: a letter under each column from A, a number beside each row, 1 at the bottom. The
    board draws them in a margin half a square wide on the left and below, with a tenth of one on the other sides."""

    columns: int = Field(ge=2, le=6)
    rows: int = Field(ge=2, le=6)


class MapPicture(ApiModel):
    """A map drawn from its regions (0.98.0: Find the country, Find the continent), so a tap is the answer: the region
    tapped is the option chosen. `aspect` is its width over its height. `image` names strata-etch's picture of it
    ("map:uk"), which the board shows under the regions; where it is "", the board draws the regions themselves."""

    title: str  # what it is, for a screen reader: "Map of the United Kingdom", never what it shows
    aspect: float
    regions: list[MapRegion]
    image: str = ""
    places: list[MapPlace] = Field(default_factory=list[MapPlace])
    compass: bool = False  # north is up, and a compass says so
    squares: MapSquares | None = None  # ruled into squares with a letter and a number each


class SentenceTiles(ApiModel):
    """Words to build into a sentence (strata-react's `SentenceBuilder`): the round's `pieces` are the words, and the
    capital letter and full stop, where on, are pieces the board draws itself. Its `places` are `slot-0` onwards."""

    capital: bool = False
    stop: bool = False


class RingPicture(ApiModel):
    """A ring of cards, as strata-react's `CycleWheel` draws it (0.99.0: the seasons, a life cycle): `anchor` is the card
    fixed in the first slot, at the top, and the round's `places` are the other slots in the order round the ring, so the
    arrangement is judged as any sequence is. `slots` counts the anchor's slot too."""

    title: str  # "The seasons", for a screen reader
    anchor: str  # the card fixed at the top, by its name
    slots: int = Field(ge=3, le=12)


ChartLook = Literal["tally", "pictogram", "blocks", "table"]


class ChartCategory(ApiModel):
    """A row of a chart the learner builds: `id` is kept in the counts, `label` its name, `picture` the picture drawn
    once for each in a pictogram (a picture-catalogue id; empty for none)."""

    id: str
    label: str
    picture: str = ""


class ChartPicture(ApiModel):
    """A chart to build (0.100.0: Make a tally, Make a pictogram), as strata-react's `ChartBuilder` draws it: a row for
    each category with add and take-away buttons, every count starting at 0. The learner's counts are an option's id
    (each category's count in order, "3,2"), so the chart is judged as any choose round is. `max` is the most in a row."""

    title: str  # names the chart: "Our pets"
    look: ChartLook
    categories: list[ChartCategory] = Field(min_length=1)
    max: int = Field(ge=1, le=50)


Heading = Literal["north", "east", "south", "west"]
Cell = tuple[int, int]  # [column, row] from the top left, each from 0, as strata-react's `GridWorld` takes it


class GridPicture(ApiModel):
    """A grid with a robot, a goal, walls and pits (0.101.0: Steer the robot, Where does the robot end up), drawn above
    the tiles by strata-react's `GridWorld`. The tiles are what the learner picks from; the grid is only the picture."""

    width: int = Field(ge=1, le=12)
    height: int = Field(ge=1, le=12)
    position: Cell
    facing: Heading
    goal: Cell
    walls: list[Cell] = Field(default_factory=list[Cell])
    pits: list[Cell] = Field(default_factory=list[Cell])


class StampPicture(ApiModel):
    """A picture the learner stamps (0.101.0: Make it match), as strata-react's `StampGrid` draws it. A cell is `#` (the
    stamp) or `.` (empty), a row a string of them. `start` is what the board begins with; with a `mirror` each stamp is
    reflected as it is made, so every state is the same each side of the line; `target` is a picture to copy, shown
    beside the board. The grid the learner ends on is an option's id (the rows joined by "/")."""

    title: str
    rows: int = Field(ge=1, le=12)
    columns: int = Field(ge=1, le=12)
    stamp: str  # the picture stamped, a picture-catalogue id
    label: str  # its name, for a screen reader ("star")
    mirror: Literal["vertical", "horizontal"] | None = None
    start: list[str]
    target: list[str] = Field(default_factory=list[str])


class PaintSwatch(ApiModel):
    id: str
    label: str
    css: str  # the colour it is drawn in: a paint's own colour is its subject, not a theme role


class PaintMixPicture(ApiModel):
    """What two paints make (0.101.0, Mix two paints), shown by strata-react's `ColourMixer` once the pair is checked."""

    a: str
    b: str
    result: PaintSwatch


class MixerPicture(ApiModel):
    """The paints to choose from and what each pair makes. The learner picks two; their ids sorted and joined by "+" are
    the option chosen ("red+yellow"), so the pair is judged as any choose round is. What a pair makes is shown only
    after Check: shown before, the round would be trying pairs until one makes the colour asked for."""

    title: str
    paints: list[PaintSwatch] = Field(min_length=2)
    mixes: list[PaintMixPicture]


class ExperimentPicture(ApiModel):
    """A thing to drop in a tank of water (0.101.0: Will it float), in strata-react's `Experiment` frame: predict, run it,
    see. The options are the two things it can do; which is right is the round's own answer, so the learner's pick is
    what is judged and Run it is Check."""

    title: str
    thing: str  # a picture-catalogue id
    label: str  # "coin"


class LadderTone(ApiModel):
    key: str  # the option's id
    frequency: float = Field(gt=20, lt=5000)  # Hz
    volume: float = Field(ge=0.05, le=1)
    ms: int = Field(ge=100, le=3000)


class LadderPicture(ApiModel):
    """Sounds to compare (0.102.0: Which sound is higher, Which sound is louder), strata-react's `PitchLadder`: each is
    heard and drawn, and the one picked is an option whose id is the tone's key."""

    title: str
    tones: list[LadderTone]


class SequencerRow(ApiModel):
    label: str  # "Drum"
    frequency: float = Field(gt=20, lt=5000)


class SequencerPicture(ApiModel):
    """A row of beats to switch on (0.102.0: Copy the rhythm), strata-react's `StepSequencer`. `target` is the rhythm to
    make, a row of `#` (a beat) and `.` (a rest) to each line of the board; the pattern the learner leaves is an option's id
    (the rows joined by "/")."""

    title: str
    rows: list[SequencerRow]
    steps: int = Field(ge=2, le=16)
    target: list[str]


class Round(ApiModel):  # every field is always sent, so the schema (and the web app's generated type) needs no `?`
    mode: Mode  # the kind actually played (never MIXED)
    version: int = Field(ge=1)  # the template's version: with mode, choices and seed it rebuilds the round exactly
    content: dict[str, int]  # the content packs it drew from and their versions (rounds.content_of): the other half
    choices: int
    seed: int = Field(ge=0, lt=SEED_LIMIT)
    # The template's step of difficulty the engine chose (rounds.Template.levels), None for a round played by hand:
    # with the four above it rebuilds the round.
    level: int | None = None
    mechanic: Mechanic
    skills: list[SkillRole]
    prompt: str  # shown as the heading: "Find the cow", "Listen, then tap the letter"
    say: str  # said aloud; differs from prompt where printing it would give the answer to a reader
    # A question set out in steps before it is asked (0.44.0; the owner, 2026-11-30: "explain the premise in a couple of
    # steps, then reveal choices"): shown in turn as the heading while `say` (which says them first) is said, and the
    # choices come only once it has been; empty asks at once.
    lead: list[str] = Field(default_factory=list[str])
    # Said when the big picture of a heard round is tapped (0.23.0): a Sounds round's sound on its own, to hear again as
    # often as wanted; empty says `say` again.
    hear: str = ""
    show: str = ""  # the big picture or word above the answer: "noto:cow", "RED", "1 2 _ 4", "noto:red-apple noto:red-apple noto:red-apple"; empty for none
    clock: Clock | None = None  # a clock drawn as the big picture (0.33.0: What time); None for none
    # The clock a stretch of time ends at (0.34.0, How long), drawn after `clock`, which is where it starts.
    until: Clock | None = None
    fraction: Fraction | None = None  # a shape cut into parts as the big picture (0.35.0: What part is shaded)
    drawing: Drawing | None = None  # a coin, shape, glass, balance, length or arrow as the big picture (0.44.0)
    # A map whose regions are tapped in place of the tiles (0.98.0); each region is one of `options`, by id. None: tiles.
    map: MapPicture | None = None
    # A ring the places are drawn round, in place of the board's piles and positions (0.99.0); only on a sequence.
    ring: RingPicture | None = None
    # Word tiles in numbered slots (flashtap.sentence_build); only on a sequence.
    builder: SentenceTiles | None = None
    # A chart the learner builds, in place of the tiles (0.100.0); only on a build-chart round, whose options are every
    # set of counts it can hold.
    chart: ChartPicture | None = None
    # A grid with a robot above the tiles (0.101.0), a stamp grid, a paint mixer and a float-or-sink tank in place of the
    # tiles; the last three each on their own mechanic or kind (mechanics.check).
    grid: GridPicture | None = None
    stamps: StampPicture | None = None
    mixer: MixerPicture | None = None
    experiment: ExperimentPicture | None = None
    # A beat to tap, sounds to compare and a pattern of beats to switch on (0.102.0); the first two are choose rounds with
    # ordinary options, the last its own mechanic (mechanics.check).
    ladder: LadderPicture | None = None
    sequencer: SequencerPicture | None = None
    # `show` as parts said one at a time, each lit as it is said, with "?" (said "missing") the gap, left lit after
    # (0.32.0, the owner: Missing number, day and month "read out as part of question, highlighted in turn"). Empty:
    # `show` is one picture, not a run.
    run: list[str] = Field(default_factory=list[str])
    # Typed display payload (Phase 4A-2), replacing magic string separators and `round.mode` switches in `Board.tsx`.
    display: RoundDisplay | None = None
    exposure_ms: int | None = None  # brief exposure: `show` is hidden after this long
    # Brief exposure (0.21.0): looks again the learner may ask for once `show` has gone, each counted down and timed
    # like the first. A step of difficulty sets it with `exposure_ms` (rounds.Level); it changes no answer.
    peeks: int = Field(default=0, ge=0)
    options: list[Option] = Field(default_factory=list[Option])  # a factory: ruff cannot tell ApiModel is pydantic
    answer: str = ""  # a choose round's right option id
    pieces: list[Piece] = Field(default_factory=list[Piece])
    places: list[Place] = Field(default_factory=list[Place])
    done_feedback: str = ""  # a place round: said when the arrangement is right
    miss: str = ""  # a place round: said after "Not yet." when the arrangement is wrong, such as the rule to check
    tries: int | None = None  # taps (or checks) allowed before the round counts as missed; None: no limit
    # The tiles are words a learner may not be able to read yet, or pictures whose names matter (0.32.0: the day and
    # month kinds, the first-sound pictures at their first steps): Play reads them aloud once in turn after the prompt,
    # each lit as it is said. Off wherever hearing the tile would give the answer away (Listen, Sounds: the letters are
    # the skill).
    read_aloud: bool = False
    # A tile says its word when a mouse comes over it (0.32.0): every round, unless the word would answer the question
    # (0.147.0, `templates/quiet.py` `names_said`).
    say_on_hover: bool = False


class InvalidRound(ValueError):
    """A generated round that breaks a rule `check` enforces: a bug in a generator, never a learner's mistake."""


MIN_OPTIONS = 2


def check(r: Round) -> Round:
    """Refuse a round whose answer is not one and unmistakable (the 1,000-seed validator suite runs this on every
    template; `rounds.generate` runs it on every round served)."""
    where = f"{r.mode} v{r.version} seed {r.seed}"
    if not any(s.role is QRole.PRIMARY for s in r.skills):
        raise InvalidRound(f"{where}: no primary skill")
    if r.mechanic in CHOOSE:
        _check_choose(r, where)
        if r.map is not None and [g.id for g in r.map.regions] != [o.id for o in r.options]:
            raise InvalidRound(f"{where}: a map's regions must be the options, in order")
    else:
        _check_place(r, where)
        if r.ring is not None and (r.mechanic is not Mechanic.SEQUENCE or r.ring.slots != len(r.places) + 1):
            raise InvalidRound(f"{where}: a ring is a sequence with a slot for each place and one for its anchor")
    if (r.mechanic is Mechanic.BUILD_CHART) != (r.chart is not None):
        raise InvalidRound(f"{where}: a chart to build, and only a chart to build, has a chart")
    if r.chart is not None:
        _check_chart(r.chart, r, where)
    if (r.mechanic is Mechanic.STAMP_GRID) != (r.stamps is not None):
        raise InvalidRound(f"{where}: a stamp grid to fill, and only a stamp grid, has stamps")
    if (r.mechanic is Mechanic.MIX_PAINTS) != (r.mixer is not None):
        raise InvalidRound(f"{where}: paints to mix, and only paints to mix, have a mixer")
    if r.stamps is not None:
        _check_stamps(r.stamps, r, where)
    if r.mixer is not None:
        _check_mixer(r.mixer, r, where)
    if r.experiment is not None and (r.mechanic is not Mechanic.SELECT_ONE or len(r.options) != 2):
        raise InvalidRound(f"{where}: an experiment is a choose round of the two things it can do")
    if r.ladder is not None:
        keys = [t.key for t in r.ladder.tones]
        if (
            r.mechanic is not Mechanic.SELECT_ONE
            or len(set(keys)) != len(keys)
            or set(keys) != {o.id for o in r.options}
        ):
            raise InvalidRound(f"{where}: sounds to compare are a choose round with an option for each sound")
    if (r.mechanic is Mechanic.STEP_PATTERN) != (r.sequencer is not None):
        raise InvalidRound(f"{where}: a pattern of beats to switch on, and only that, has a sequencer")
    if r.sequencer is not None:
        _check_sequencer(r.sequencer, r, where)
    if r.mechanic is Mechanic.BRIEF_EXPOSURE and not (r.exposure_ms and r.show):
        raise InvalidRound(f"{where}: a brief exposure needs something to show and how long")
    if r.mechanic is not Mechanic.BRIEF_EXPOSURE and r.exposure_ms is not None:
        raise InvalidRound(f"{where}: only a brief exposure hides what it shows")
    if (r.mechanic is Mechanic.SET_CLOCK) != (r.clock is not None and r.clock.step is not None):
        raise InvalidRound(f"{where}: a clock to set, and only a clock to set, has a step")
    if r.mechanic is not Mechanic.BRIEF_EXPOSURE and r.peeks:
        raise InvalidRound(f"{where}: only a brief exposure has looks again")
    return r


def _check_chart(c: ChartPicture, r: Round, where: str) -> None:
    """A chart's options are every set of counts it can hold, each told apart by its id, so a learner can end on any."""
    if len({k.id for k in c.categories}) != len(c.categories):
        raise InvalidRound(f"{where}: a chart's categories must be told apart")
    every = {",".join(map(str, counts)) for counts in product(range(c.max + 1), repeat=len(c.categories))}
    if len(r.options) != len(every) or {o.id for o in r.options} != every:  # the web board looks the counts up by id
        raise InvalidRound(f"{where}: a chart needs an option for every set of counts, its id the counts in row order")


def _check_stamps(s: StampPicture, r: Round, where: str) -> None:
    """The options are every grid the board can reach, told apart by id: with a mirror, every grid the same each side of
    its line; without, every grid that keeps the rows given in `start` (the half the learner is not to change)."""
    shape = [s.rows, s.columns]
    for rows in (s.start, s.target):
        if rows and (
            [len(rows), *{len(x) for x in rows}] != [s.rows, s.columns] or any(set(x) - {"#", "."} for x in rows)
        ):
            raise InvalidRound(f"{where}: a stamp grid's rows must be {shape} of # and .")
    ids = {o.id for o in r.options}
    if len(ids) != len(r.options) or any(i.count("/") != s.rows - 1 for i in ids):
        raise InvalidRound(f"{where}: a stamp grid's options must each be a whole grid, told apart")
    if s.target and "/".join(s.target) != r.answer:
        raise InvalidRound(f"{where}: the grid to copy is the answer")
    if s.mirror is not None and any(not _mirrored(i.split("/"), s.mirror) for i in ids):
        raise InvalidRound(f"{where}: a mirrored board reaches only mirrored grids")


def _mirrored(rows: list[str], line: Literal["vertical", "horizontal"]) -> bool:
    return all(x == x[::-1] for x in rows) if line == "vertical" else rows == rows[::-1]


def _check_mixer(m: MixerPicture, r: Round, where: str) -> None:
    """The options are every pair of different paints, their ids sorted and joined by "+" (the web board looks the pair up)."""
    ids = [p.id for p in m.paints]
    every = {"+".join(sorted(pair)) for pair in combinations(ids, 2)}
    if len(set(ids)) != len(ids) or {o.id for o in r.options} != every or len(r.options) != len(every):
        raise InvalidRound(
            f"{where}: a mixer needs an option for every pair of paints, their ids sorted and joined by +"
        )


def _check_sequencer(q: SequencerPicture, r: Round, where: str) -> None:
    """The options are every pattern the board can make (a beat or a rest in each step of each row), told apart by id."""
    shape = [len(q.rows), q.steps]
    if [len(q.target), *{len(x) for x in q.target}] != [shape[0], shape[1]] or any(
        set(x) - {"#", "."} for x in q.target
    ):
        raise InvalidRound(f"{where}: a sequencer's target must be {shape} of # and .")
    every = {"/".join(rows) for rows in product(map("".join, product("#.", repeat=q.steps)), repeat=len(q.rows))}
    if len(r.options) != len(every) or {o.id for o in r.options} != every or r.answer != "/".join(q.target):
        raise InvalidRound(f"{where}: a sequencer needs an option for every pattern, the target its answer")


def _check_choose(r: Round, where: str) -> None:
    ids = [o.id for o in r.options]
    right = [o for o in r.options if o.correct]
    if r.pieces or r.places:
        raise InvalidRound(f"{where}: a choose round has no pieces or places")
    if len(right) != 1:
        raise InvalidRound(f"{where}: {len(right)} right answers")
    if right[0].id != r.answer:
        raise InvalidRound(f"{where}: answer {r.answer} is not the right option {right[0].id}")
    if len(set(ids)) != len(ids) or len({o.picture for o in r.options}) != len(ids):
        raise InvalidRound(f"{where}: repeated options")
    if len(ids) < MIN_OPTIONS:
        raise InvalidRound(f"{where}: only {len(ids)} options")
    if any(not o.correct and not o.distractor for o in r.options):
        raise InvalidRound(f"{where}: a wrong option with no distractor named")


def _check_place(r: Round, where: str) -> None:
    pieces = {p.id: p for p in r.pieces}
    if r.options or r.answer:
        raise InvalidRound(f"{where}: a place round has no options")
    if len(pieces) != len(r.pieces) or len({s.id for s in r.places}) != len(r.places):
        raise InvalidRound(f"{where}: repeated ids")
    if not r.places or len(r.pieces) < MIN_OPTIONS:
        raise InvalidRound(f"{where}: too few pieces or places")
    if len({(s.picture, s.word) for s in r.places}) != len(r.places):
        raise InvalidRound(f"{where}: two places look the same")
    home: dict[str, str] = {}
    for s in r.places:
        for k in s.takes:
            if k not in pieces:
                raise InvalidRound(f"{where}: {s.id} takes {k}, which is not a piece")
            if k in home:
                # A piece two places take would make more than one arrangement right.
                raise InvalidRound(f"{where}: {k} belongs in {home[k]} and {s.id}")
            home[k] = s.id
        if s.holds > len(s.takes):
            raise InvalidRound(f"{where}: {s.id} must hold {s.holds} but takes {len(s.takes)}")
    # Pieces that look the same cannot be told apart, so they must belong in the same place (or none).
    by_look: dict[tuple[str, str], set[str | None]] = {}
    for p in r.pieces:
        by_look.setdefault((p.picture, p.word), set()).add(home.get(p.id))
    if any(len(homes) > 1 for homes in by_look.values()):
        raise InvalidRound(f"{where}: pieces that look the same belong in different places")
    if not r.done_feedback:
        raise InvalidRound(f"{where}: no words for a right arrangement")
    if looks_solved(r.pieces, r.places):
        raise InvalidRound(f"{where}: the pile is already in the places' order")


def looks_solved(pieces: list[Piece], places: list[Place]) -> bool:
    """Whether the pile, as laid out, already reads in the order of the places it goes to: 1 2 3 above first second
    third, a b c above A B C, or every b picture before every d one above b then d. The owner (2026-11-28): with N
    pieces to N places "make sure the answers aren't in the same order as the input"; a pile that is the answer read
    across asks the learner only to copy it down. Each piece is read as the index of its place (a piece no place takes,
    after them all) and the pile looks solved when those never go down. One place (a basket, a box) has no order to
    give away, nor do pieces that all go to one place, so neither ever looks solved."""
    at = {k: i for i, s in enumerate(places) for k in s.takes}
    homes = [at.get(p.id, len(places)) for p in pieces]
    if len(places) < MIN_OPTIONS or len(set(homes)) < MIN_OPTIONS:
        return False
    return all(a <= b for a, b in pairwise(homes))


def unsolved(rng: Random, pieces: list[Piece], places: list[Place]) -> list[Piece]:
    """`pieces` as they are when they do not look solved (`looks_solved`), else shuffled with `rng` until they do not.
    A pile that already looked unsolved is returned untouched and `rng` is not drawn from, so a seed whose round was
    fine gives the same round; only the seeds that gave the answer away change. It ends: with two places in play some
    order of the pile goes down, and each shuffle finds one with a chance of at least one in N!."""
    pile = list(pieces)
    while looks_solved(pile, places):
        rng.shuffle(pile)
    return pile


def arranged_right(r: Round, placement: dict[str, str]) -> bool:
    """Whether `placement` (piece id -> place id; a piece not in it is unplaced) answers a place round."""
    for s in r.places:
        inside = [k for k, at in placement.items() if at == s.id]
        if len(inside) != s.holds or any(k not in s.takes for k in inside):
            return False
    return True

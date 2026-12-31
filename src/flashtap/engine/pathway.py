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
from functools import cache

from flashtap import lessonmodes, rounds
from flashtap.content import bundle
from flashtap.engine.model import SHAPE
from flashtap.mechanics import Mode

# Each band's title in Flashtap's words, by the curriculum bundle's band id (the bundle's own titles for the later bands
# are generic across subjects). The bands, their order and which skill sits in which are the bundle's; Flashtap names
# them and says which kind practises which skill.
TITLES: dict[str, str] = {
    "L0.1": "First steps",
    "L0.2": "First words and counting",
    "L0.3": "Letters, sounds and number to 10",
    "L0.4": "Early reading and number patterns",
    "L1.1": "Number to 20, measures, shapes and time",
    "L1.2": "Quarters, money, turns and the clock",
    "L1.3": "Telling the time to five minutes, groups and charts",
    "L2.1": "Telling the time in full",
}

# Every practice kind in the order a band lists them: the order within a band is Flashtap's (easiest first), as it was
# when the kinds were placed by hand; which band a kind is in is its skill's band in the bundle.
ORDER: tuple[Mode, ...] = (
    Mode.SAME_PICTURE,
    Mode.SAME_COLOUR,
    Mode.SAME_SHAPE,
    Mode.SAME_NUMBER,
    Mode.MATCHING,
    Mode.COLOURS,
    Mode.SHAPES,
    Mode.COUNTING,
    Mode.FIND_NUMBER,
    Mode.MATCH_NUMBER,
    Mode.BOOK_PARTS,
    Mode.QUICK_LOOK,
    Mode.SAME_LETTER,
    Mode.MISSING,
    Mode.GIVE,
    Mode.ORDER,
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
    Mode.WHICH_WORD,
    Mode.BLEND_CONTINUOUS,
    Mode.ONSET_RIME,
    Mode.SOUND_TALK,
    Mode.SOUND_POSITION,
    Mode.BEATS,
    Mode.CHANGE_SOUND,
    Mode.CAPITAL_SOUND,
    Mode.DOUBLE_LETTERS,
    Mode.LETTER_NAME,
    Mode.NEXT_LETTER,
    Mode.DIGRAPH_SOUNDS,
    Mode.LONG_VOWEL_SOUNDS,
    Mode.R_VOWEL_SOUNDS,
    Mode.DIPHTHONG_SOUNDS,
    Mode.CENTRING_SOUNDS,
    Mode.TWO_SOUNDS_LETTERS,
    Mode.WORD_WITH_LETTERS,
    Mode.COUNT_SOUNDS,
    Mode.READ_WORD,
    Mode.TRICKY_WORDS,
    Mode.READ_CLUSTER,
    Mode.COUNT_CLUSTER_SOUNDS,
    Mode.READ_LONG_WORD,
    Mode.SPELL_WORD,
    Mode.ODD_EVEN,
    Mode.FAIR_SHARE,
    Mode.BONDS_10,
    Mode.COUNT_ON,
    Mode.DAY_ORDER,
    Mode.MISSING_DAY,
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
    Mode.CLOCK_FIVES,
    Mode.SET_FIVES,
    Mode.CLOCK_MINUTES,
    Mode.LATER,
    Mode.HOW_LONG,
    Mode.TWENTY_FOUR,
    Mode.ROMAN_CLOCK,
    Mode.TEN_FRAME,
    Mode.REKENREK,
    Mode.NUMBER_BOND,
    Mode.NEXT_TO,
    Mode.LEFT_RIGHT,
    Mode.HOP,
    Mode.TALLY_COUNT,
    Mode.PICTOGRAM_MOST,
    Mode.PICTOGRAM_READ,
    Mode.TENS_ONES,
    Mode.NUMBER_LINE,
    Mode.GROUPS_OF,
    Mode.SIGN,
    Mode.WHICH_TRUE,
    Mode.SUM_GAP,
    Mode.TEN_MORE,
    Mode.COUNT_NONE,
    Mode.TWO_PARTS,
    Mode.FIVE_AND,
    Mode.SAME_NUMBER_GROUP,
    Mode.WHAT_NEXT,
    Mode.PAY_EXACTLY,
    Mode.OPPOSITE_OF,
    Mode.ORDER_SIZES,
    Mode.SORT_IN_TWO,
    Mode.FRAMES_AND_NUMBERS,
    Mode.HOW_MANY_MORE,
    Mode.ODD_START,
    Mode.OO_SOUND,
    Mode.READ_ER,
    Mode.TH_SOUND,
    Mode.STORY_ANSWER,
    Mode.STORY_ORDER,
    Mode.STORY_FIRST,
    Mode.STORY_ROUTE,
    Mode.STORY_SCENE,
    Mode.STORY_COUNT,
    Mode.STORY_COMPARE,
    Mode.STORY_WHO,
    Mode.STORY_CAUSE,
    Mode.STORY_TRUEFALSE,
    Mode.STORY_GAP,
    Mode.STORY_FIX,
    Mode.STORY_CLUE,
    Mode.STORY_ORDINAL,
    Mode.STORY_SUM,
    Mode.STORY_DIFFERENCE,
    Mode.STORY_FEELINGS,
    Mode.STORY_NOTIN,
    Mode.STORY_NEXT,
    Mode.STORY_PROBLEM_FIX,
    Mode.STORY_CHANGE,
    Mode.FIND_COUNTRY,
    Mode.FIND_CONTINENT,
    Mode.SEASONS_RING,
    Mode.LIFE_RING,
    Mode.MAKE_TALLY,
    Mode.MAKE_PICTOGRAM,
    Mode.STEER_ROBOT,
    Mode.ROBOT_ENDS,
    Mode.MAKE_MIRROR,
    Mode.MIX_COLOURS,
    Mode.PREDICT_FLOAT,
    Mode.TAP_BEAT,
    Mode.HEAR_HIGHER,
    Mode.HEAR_LOUDER,
    Mode.COPY_RHYTHM,
    *sorted(
        Mode(lessonmodes.value(k, s)) for s in lessonmodes.skills() for k in lessonmodes.KINDS if k != "new"
    ),  # the lesson kinds (0.106.0), last: the bundle puts each in its skill's band
)


LISTENING = "language.listening.story"  # the skill of hearing a story, whose band is the earliest a lesson is heard in


_LESSON_ALL = frozenset(Mode(val) for _, val in lessonmodes.members())


def _bands() -> tuple[tuple[str, tuple[Mode, ...]], ...]:
    """The bands from the bundle: a kind is in the band its primary skill is in."""
    b = bundle.load()
    band_of = {s.aliases["flashtap"]: s.band for s in b.skills if "flashtap" in s.aliases}
    every = sorted(b.bands, key=lambda x: x.order)
    # The graph's bands go past the ones Flashtap has titles for; a skill in a later one is played in the last.
    bands = [x for x in every if x.id in TITLES]
    place = {x.id: min(i, len(bands) - 1) for i, x in enumerate(every)}
    floor = place[
        band_of[LISTENING]
    ]  # a lesson is heard, so no lesson kind opens before the band that listening to a story is in

    def at(m: Mode) -> int:
        i = place[band_of[SHAPE[m].primary]]
        return max(i, floor) if m in _LESSON_ALL else i

    return tuple((TITLES[x.id], tuple(m for m in ORDER if at(m) == i)) for i, x in enumerate(bands))


BANDS: tuple[tuple[str, tuple[Mode, ...]], ...] = _bands()
LESSON_FROM = 58  # the first policy version whose bands hold the lesson kinds (`LESSON_MODES`, 0.106.0)
LESSON_MODES = frozenset(
    Mode(lessonmodes.value(k, s)) for s in lessonmodes.skills() for k in lessonmodes.KINDS if k != "new"
)  # practice kinds only; the held-out forms are out of the bands
# The bands without the lesson kinds, which every version before `LESSON_FROM` decided by (the older `BANDS_BEFORE_*` build on this).
BANDS_BEFORE_LESSON: tuple[tuple[str, tuple[Mode, ...]], ...] = tuple(
    (t, tuple(m for m in modes if m not in LESSON_MODES)) for t, modes in BANDS
)

# The bands as they were placed by hand, which utility@23 and @24 decided by (and still replay by).
LEGACY_BANDS: tuple[tuple[str, tuple[Mode, ...]], ...] = (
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
            Mode.WHICH_WORD,
            Mode.BLEND_CONTINUOUS,
            Mode.ONSET_RIME,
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

Bands = tuple[tuple[str, tuple[Mode, ...]], ...]
BUNDLE_FROM = 25  # the first policy version whose bands are the bundle's (`BANDS`); 23 and 24 used `LEGACY_BANDS`


SIZES_FROM = 32  # the first policy version whose bands hold Put in order by length and Sort in two (0.65.0)
SIZES_MODES = frozenset(
    {Mode.ORDER_SIZES, Mode.SORT_IN_TWO, Mode.NEXT_LONGER, Mode.LONG_OR_SHORT}
)  # and their transfer kinds
PHASE2_FROM = 33  # the first policy version whose bands hold the rest of Phase 2 and Phase 3 (`PHASE2_MODES`, 0.66.0)
PHASE2_MODES = frozenset(  # the rest of Phase 2 and Phase 3's groups, with their transfer kinds
    {
        Mode.CAPITAL_SOUND,
        Mode.DOUBLE_LETTERS,
        Mode.ROBOT_CAPITAL,
        Mode.DOUBLE_COUNT,
        Mode.LETTER_NAME,
        Mode.NEXT_LETTER,
        Mode.ROBOT_LETTER_NAME,
        Mode.ROBOT_ALPHABET,
        Mode.DIGRAPH_SOUNDS,
        Mode.LONG_VOWEL_SOUNDS,
        Mode.R_VOWEL_SOUNDS,
        Mode.DIPHTHONG_SOUNDS,
        Mode.CENTRING_SOUNDS,
        Mode.TWO_SOUNDS_LETTERS,
        Mode.WORD_WITH_LETTERS,
        Mode.ROBOT_DIGRAPH,
        Mode.ROBOT_VOWEL_LETTERS,
        Mode.ROBOT_R_LETTERS,
        Mode.ROBOT_DIPHTHONG,
        Mode.ROBOT_CENTRING,
        Mode.ROBOT_WORD_WITH,
        Mode.ROBOT_TWO_SOUNDS,
    }
)
QUANTITY_FROM = (
    40  # the first policy version whose bands hold Match the number, Frames and numbers and How many more (0.74.0)
)
QUANTITY_MODES = frozenset({Mode.MATCH_NUMBER, Mode.FRAMES_AND_NUMBERS, Mode.HOW_MANY_MORE})  # practice kinds only
STARTS_FROM = 41  # the first policy version whose bands hold Odd one out by start and Long or short oo (0.75.0)
STARTS_MODES = frozenset({Mode.ODD_START, Mode.OO_SOUND})  # practice kinds only
ER_FROM = 42  # the first policy version whose bands hold Read the er word (0.76.0)
ER_MODES = frozenset({Mode.READ_ER})  # practice kind only
TH_FROM = 43  # the first policy version whose bands hold Breathy or voiced th (0.77.0)
TH_MODES = frozenset({Mode.TH_SOUND})  # practice kind only
STORY_FROM = 44  # the first policy version whose bands hold Hear a story and answer (0.88.0)
STORY_MODES = frozenset({Mode.STORY_ANSWER})  # practice kind only
STORY2_FROM = 45  # the first policy version whose bands hold the nine story-structure kinds (0.90.0)
STORY_MORE_MODES = frozenset(
    {
        Mode.STORY_ORDER,
        Mode.STORY_FIRST,
        Mode.STORY_ROUTE,
        Mode.STORY_SCENE,
        Mode.STORY_COUNT,
        Mode.STORY_COMPARE,
        Mode.STORY_WHO,
        Mode.STORY_CAUSE,
        Mode.STORY_TRUEFALSE,
    }
)  # practice kinds only, built from a story's structured reading
STORY3_FROM = 46  # the first policy version whose bands hold the four text kinds from a story's reading (0.95.0)
STORY3_MODES = frozenset({Mode.STORY_GAP, Mode.STORY_FIX, Mode.STORY_CLUE, Mode.STORY_ORDINAL})  # practice kinds only
STORY4_FROM = 47  # the first policy version whose bands hold the sum a story's counts make (0.96.0)
STORY4_MODES = frozenset({Mode.STORY_SUM})  # practice kind only
STORY5_FROM = 48  # the first policy version whose bands hold the difference between a story's counts (0.97.0)
STORY5_MODES = frozenset({Mode.STORY_DIFFERENCE})  # practice kind only
EXPLORE_FROM = 52  # the first policy version whose bands hold the robot, mirror, paint and float kinds (0.101.0)
EXPLORE_MODES = frozenset(
    {Mode.STEER_ROBOT, Mode.ROBOT_ENDS, Mode.MAKE_MIRROR, Mode.MIX_COLOURS, Mode.PREDICT_FLOAT}
)  # practice kinds only; their held-out forms are out of the bands
MUSIC_FROM = 54  # the first policy version whose bands hold the beat, pitch, loudness and rhythm kinds (0.102.0)
MUSIC_MODES = frozenset(
    {Mode.TAP_BEAT, Mode.HEAR_HIGHER, Mode.HEAR_LOUDER, Mode.COPY_RHYTHM}
)  # practice kinds only; their held-out forms are out of the bands
STORY6_FROM = (
    55  # the first policy version whose bands hold how they feel, not in the story and what happens next (0.103.0)
)
STORY6_MODES = frozenset({Mode.STORY_FEELINGS, Mode.STORY_NOTIN, Mode.STORY_NEXT})  # practice kinds only
STORY7_FROM = 57  # the first policy version whose bands hold what they did about it and then and now (0.105.0)
STORY7_MODES = frozenset({Mode.STORY_PROBLEM_FIX, Mode.STORY_CHANGE})  # practice kinds only
BUILD_FROM = (
    51  # the first policy version whose bands hold the two chart-building kinds, a tally and a pictogram (0.100.0)
)
BUILD_MODES = frozenset(
    {Mode.MAKE_TALLY, Mode.MAKE_PICTOGRAM}
)  # practice kinds only; their held-out forms are older reading kinds
RING_FROM = 50  # the first policy version whose bands hold the two ring kinds, seasons and life cycles (0.99.0)
RING_MODES = frozenset({Mode.SEASONS_RING, Mode.LIFE_RING})  # practice kinds only
MAP_FROM = 49  # the first policy version whose bands hold Find the country and Find the continent (0.98.0)
MAP_MODES = frozenset({Mode.FIND_COUNTRY, Mode.FIND_CONTINENT})  # practice kinds only
SPELL_FROM = 37  # the first policy version whose bands hold Spell the word (`SPELL_MODES`, 0.70.0)
SPELL_MODES = frozenset({Mode.SPELL_WORD})  # practice only; its transfer kind is held out of the bands
PHASE4_FROM = (
    36  # the first policy version whose bands hold Phase 4's cluster and long-word kinds (`PHASE4_MODES`, 0.69.0)
)
PHASE4_MODES = frozenset({Mode.READ_CLUSTER, Mode.COUNT_CLUSTER_SOUNDS, Mode.READ_LONG_WORD})  # practice kinds only
PRINT_FROM = 35  # the first policy version whose bands hold Parts of a book (`PRINT_MODES`, 0.68.0)
PRINT_MODES = frozenset({Mode.BOOK_PARTS})  # and its transfer kind, held out of the bands
FIND_FROM = 34  # the first policy version whose bands hold Find the number (`FIND_MODES`, 0.67.0)
FIND_MODES = frozenset({Mode.FIND_NUMBER})  # and its transfer kind, held out of the bands
PHASE1_FROM = 31  # the first policy version whose bands hold the rest of Phase 1 (`PHASE1_MODES`, 0.63.0)
PHASE1_MODES = frozenset(
    {
        Mode.SOUND_POSITION,
        Mode.BEATS,
        Mode.CHANGE_SOUND,
        Mode.ROBOT_END,
        Mode.BEATS_PICTURE,
        Mode.ROBOT_CHANGE,
    }  # and their transfer kinds
)
PHONICS_FROM = 30  # the first policy version whose bands hold the Phase 1 phonics kinds (`PHONICS_MODES`)
PHONICS_MODES = frozenset(
    {
        Mode.WHICH_WORD, Mode.BLEND_CONTINUOUS, Mode.ONSET_RIME,
        Mode.SAME_DIFFERENT, Mode.ROBOT_BLEND, Mode.ROBOT_BITS,  # their transfer kinds, same version
    }
)  # fmt: skip
EQUATIONS_FROM = 29  # the first policy version whose bands hold the number sentence kinds (`EQUATION_MODES`)
EQUATION_MODES = frozenset(
    {
        Mode.SIGN, Mode.WHICH_TRUE, Mode.SUM_GAP, Mode.TEN_MORE,
        Mode.COUNT_NONE, Mode.TWO_PARTS, Mode.FIVE_AND, Mode.SAME_NUMBER_GROUP, Mode.WHAT_NEXT, Mode.PAY_EXACTLY, Mode.OPPOSITE_OF,  # the early number kinds, same version
    }
)  # fmt: skip
CHARTS_FROM = 28  # the first policy version whose bands hold the chart and place-value kinds (`CHART_MODES`)
CHART_MODES = frozenset(
    {Mode.TALLY_COUNT, Mode.PICTOGRAM_MOST, Mode.PICTOGRAM_READ, Mode.TENS_ONES, Mode.NUMBER_LINE, Mode.GROUPS_OF}
)
# The bundle's bands as utility@25 to @27 decided by: without the chart kinds, so a band's threshold (three of its four
# skills shown) is the one those policies logged, and a replay reports the same candidates (a band holds only kinds).
BANDS_BEFORE_CHARTS: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in CHART_MODES
            | EQUATION_MODES
            | PHONICS_MODES
            | PHASE1_MODES
            | SIZES_MODES
            | PHASE2_MODES
            | FIND_MODES
            | PRINT_MODES
            | PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)


# The bands as utility@28 decided by: without the number sentence kinds, for the reason `BANDS_BEFORE_CHARTS` gives.
BANDS_BEFORE_EQUATIONS: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in EQUATION_MODES
            | PHONICS_MODES
            | PHASE1_MODES
            | SIZES_MODES
            | PHASE2_MODES
            | FIND_MODES
            | PRINT_MODES
            | PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@29 decided by: without the Phase 1 phonics kinds.
BANDS_BEFORE_PHONICS: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in PHONICS_MODES
            | PHASE1_MODES
            | SIZES_MODES
            | PHASE2_MODES
            | FIND_MODES
            | PRINT_MODES
            | PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@30 decided by: without the rest of Phase 1.
BANDS_BEFORE_PHASE1: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in PHASE1_MODES
            | SIZES_MODES
            | PHASE2_MODES
            | FIND_MODES
            | PRINT_MODES
            | PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@31 decided by: without the length and sorting kinds or the rest of Phase 2 and 3.
BANDS_BEFORE_SIZES: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in SIZES_MODES
            | PHASE2_MODES
            | FIND_MODES
            | PRINT_MODES
            | PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@32 decided by: without the rest of Phase 2 and 3.
BANDS_BEFORE_PHASE2: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in PHASE2_MODES
            | FIND_MODES
            | PRINT_MODES
            | PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)


# The bands as utility@55 and 56 decided by: without what they did about it and then and now.
BANDS_BEFORE_STORY7: Bands = tuple(
    (t, tuple(m for m in modes if m not in STORY7_MODES)) for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@54 decided by: without how they feel, not in the story and what happens next.
BANDS_BEFORE_STORY6: Bands = tuple(
    (t, tuple(m for m in modes if m not in STORY6_MODES | STORY7_MODES)) for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@52 decided by: without the beat, pitch, loudness and rhythm kinds.
BANDS_BEFORE_MUSIC: Bands = tuple(
    (t, tuple(m for m in modes if m not in MUSIC_MODES | STORY6_MODES | STORY7_MODES))
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@51 decided by: without the robot, mirror, paint and float kinds.
BANDS_BEFORE_EXPLORE: Bands = tuple(
    (t, tuple(m for m in modes if m not in EXPLORE_MODES | MUSIC_MODES | STORY6_MODES | STORY7_MODES))
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@50 decided by: without the two chart-building kinds.
BANDS_BEFORE_BUILD: Bands = tuple(
    (t, tuple(m for m in modes if m not in BUILD_MODES | EXPLORE_MODES | MUSIC_MODES | STORY6_MODES | STORY7_MODES))
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@49 decided by: without the two ring kinds.
BANDS_BEFORE_RING: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m not in RING_MODES | BUILD_MODES | EXPLORE_MODES | MUSIC_MODES | STORY6_MODES | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@48 decided by: without the two map kinds.
BANDS_BEFORE_MAP: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m not in MAP_MODES | RING_MODES | BUILD_MODES | EXPLORE_MODES | MUSIC_MODES | STORY6_MODES | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@47 decided by: without the difference between a story's counts.
BANDS_BEFORE_STORY5: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@46 decided by: without the sum a story's counts make.
BANDS_BEFORE_STORY4: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@45 decided by: without the four text kinds from a story's reading.
BANDS_BEFORE_STORY3: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@44 decided by: without the story-structure kinds.
BANDS_BEFORE_STORY2: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@43 decided by: without Hear a story and answer.
BANDS_BEFORE_STORY: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@42 decided by: without Breathy or voiced th and Hear a story and answer.
BANDS_BEFORE_TH: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@41 decided by: without Read the er word and Breathy or voiced th.
BANDS_BEFORE_ER: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@40 decided by: without Odd one out by start, Long or short oo and Read the er word.
BANDS_BEFORE_STARTS: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@39 decided by: without the numeral, quantity and ten frame kinds.
BANDS_BEFORE_QUANTITY: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@36 decided by: without Spell the word.
BANDS_BEFORE_SPELL: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@35 decided by: without Phase 4's cluster and long-word kinds.
BANDS_BEFORE_PHASE4: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@34 decided by: without Parts of a book.
BANDS_BEFORE_PRINT: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in PRINT_MODES
            | PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)

# The bands as utility@33 decided by: without Find the number.
BANDS_BEFORE_FIND: Bands = tuple(
    (
        t,
        tuple(
            m
            for m in modes
            if m
            not in FIND_MODES
            | PRINT_MODES
            | PHASE4_MODES
            | SPELL_MODES
            | QUANTITY_MODES
            | STARTS_MODES
            | ER_MODES
            | TH_MODES
            | STORY_MODES
            | STORY_MORE_MODES
            | STORY3_MODES
            | STORY4_MODES
            | STORY5_MODES
            | MAP_MODES
            | RING_MODES
            | BUILD_MODES
            | EXPLORE_MODES
            | MUSIC_MODES
            | STORY6_MODES
            | STORY7_MODES
        ),
    )
    for t, modes in BANDS_BEFORE_LESSON
)


def bands_for(version: int) -> Bands:
    """The bands a policy version decides by."""
    if version >= LESSON_FROM:
        return BANDS
    if version >= STORY7_FROM:
        return BANDS_BEFORE_LESSON
    if version >= STORY6_FROM:
        return BANDS_BEFORE_STORY7
    if version >= MUSIC_FROM:
        return BANDS_BEFORE_STORY6
    if version >= EXPLORE_FROM:
        return BANDS_BEFORE_MUSIC
    if version >= BUILD_FROM:
        return BANDS_BEFORE_EXPLORE
    if version >= RING_FROM:
        return BANDS_BEFORE_BUILD
    if version >= MAP_FROM:
        return BANDS_BEFORE_RING
    if version >= STORY5_FROM:
        return BANDS_BEFORE_MAP
    if version >= STORY4_FROM:
        return BANDS_BEFORE_STORY5
    if version >= STORY3_FROM:
        return BANDS_BEFORE_STORY4
    if version >= STORY2_FROM:
        return BANDS_BEFORE_STORY3
    if version >= STORY_FROM:
        return BANDS_BEFORE_STORY2
    if version >= TH_FROM:
        return BANDS_BEFORE_STORY
    if version >= ER_FROM:
        return BANDS_BEFORE_TH
    if version >= STARTS_FROM:
        return BANDS_BEFORE_ER
    if version >= QUANTITY_FROM:
        return BANDS_BEFORE_STARTS
    if version >= SPELL_FROM:
        return BANDS_BEFORE_QUANTITY
    if version >= PHASE4_FROM:
        return BANDS_BEFORE_SPELL
    if version >= PRINT_FROM:
        return BANDS_BEFORE_PHASE4
    if version >= FIND_FROM:
        return BANDS_BEFORE_PRINT
    if version >= PHASE2_FROM:
        return BANDS_BEFORE_FIND
    if version >= SIZES_FROM:
        return BANDS_BEFORE_PHASE2
    if version >= PHASE1_FROM:
        return BANDS_BEFORE_SIZES
    if version >= PHONICS_FROM:
        return BANDS_BEFORE_PHASE1
    if version >= EQUATIONS_FROM:
        return BANDS_BEFORE_PHONICS
    if version >= CHARTS_FROM:
        return BANDS_BEFORE_EQUATIONS
    return BANDS_BEFORE_CHARTS if version >= BUNDLE_FROM else LEGACY_BANDS


@cache
def band_of(version: int = LESSON_FROM) -> dict[Mode, int]:
    return {m: i for i, (_, modes) in enumerate(bands_for(version)) for m in modes}


@cache
def skills_of(version: int = LESSON_FROM) -> tuple[frozenset[str], ...]:
    # A skill only a retired kind practised cannot be shown, so it must not count against its band.
    return tuple(
        frozenset(SHAPE[m].primary for m in modes if m not in rounds.DISABLED) for _, modes in bands_for(version)
    )


@cache
def band_of_skill(version: int = LESSON_FROM) -> dict[str, int]:
    """The first band a taught skill is practised in."""
    out: dict[str, int] = {}
    for i, skills in enumerate(skills_of(version)):
        for sk in skills:
            out.setdefault(sk, i)
    return out


BAND_OF: dict[Mode, int] = band_of()
SKILLS: tuple[frozenset[str], ...] = skills_of()


def reached(shown: Callable[[str], bool], version: int = LESSON_FROM) -> int:
    """The furthest band open to a learner: the last band whose band before has `SHARE` of its skills `shown`, or the
    first. Each band is judged from the one before it only, so a skill forgotten far back closes no later band."""
    skills = skills_of(version)
    for band in range(len(skills) - 1, 0, -1):
        if sum(shown(s) for s in skills[band - 1]) >= SHARE * len(skills[band - 1]):
            return band
    return 0

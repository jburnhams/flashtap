"""Rounds: the kinds of round, what each one is (its template), and how a round is built and checked.

A template is a kind of round at a version: its mechanic, the skills it gives evidence on and in what role (the spec's
Q-matrix, §8), the function that builds its body (`flashtap.kinds`) and its steps of difficulty (`levels`, below). A
round is a pure function of (kind, version, choices, seed, level): the same five give the same round, so a round a
learner saw can be rebuilt exactly and a test can walk thousands of seeds. Raise a template's `version` whenever its function would give a different round for a seed it
gave before; only the current version of each is kept, and asking for another is refused rather than answered
differently. The server picks a seed when the client sends none and returns it in the round.

The template's code is half of a round; the content packs it draws from are the other half (the words and pictures, the
phonics inventory, the skills it names). A round carries the versions of those packs (`content`, from `content_of`),
an attempt stores them, and a rebuild names them: a round made from packs since changed is refused, as a template
version no longer kept is, rather than rebuilt from today's words and judged against the wrong round (spec §14,
"record generator seed, source versions"; docs/content.md).

**Steps of difficulty** (spec §6, "shared difficulty dimensions": content and distractors). Each template has a short
ladder of `Level`s, easiest first: how many options or pieces a round lays out and, for the number kinds, the largest
number in play (`top`, inside the skill's `number_range` in the packs); for a quick look (version 2, 0.21.0) also how
long its pictures show and how many looks again it allows. The adaptive engine chooses the step from the
learner's answers (engine/model.py `Stair`); a round played by hand has no step (`level` None) and is built from the
grown-up's number of choices and the kind's fixed range, exactly as before steps existed, so every round made before
0.11.0 rebuilds unchanged and no template version was raised. A round with a step carries it, and its attempt records
it, so it rebuilds from (kind, version, choices, seed, level); its `choices` must be its step's.

`mechanics.check` refuses a round whose answer is not one and unmistakable, and `generate` runs it on every round
served. The 0.1 generators broke this in several ways (two red shapes for "Which one is red?", Counting looping above
ten choices, tiles printing their own names); tests/unit/test_rounds.py walks 1,000 seeds of every template.
"""

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import cache

from flashtap import content, kinds, lessonmodes, storypictures
from flashtap.kinds import Body
from flashtap.mechanics import (
    PLACE,
    SEED_LIMIT,
    InvalidRound,
    Mechanic,
    Mode,
    Option,
    Piece,
    Place,
    QRole,
    Round,
    SkillRole,
    check,
    unsolved,
)
from flashtap.templates import helpers
from flashtap.templates.domains import (
    calculation,
    charts,
    clocks,
    counting,
    dates,
    early,
    equations,
    everyday,
    fractions,
    measures,
    opposites,
    phase4,
    phonics,
    position,
    print_concepts,
    quantity,
    sizes,
    spelling,
    start_sounds,
    structured,
    th_sounds,
    timekeeping,
)


def _story_body(kind: str, rng: random.Random, choices: int, top: int | None = None) -> Body:
    from typing import Any, cast

    from flashtap.templates.families import overlays as story_lesson_overlays

    return story_lesson_overlays.build_story_body(cast("Any", kind), rng, choices, top=top)


def _lesson_body(mode: Mode, rng: random.Random, choices: int) -> Body:
    from flashtap.templates.families import overlays as story_lesson_overlays

    return story_lesson_overlays.build_lesson_body(mode, rng, choices)


__all__ = [
    "DISABLED",
    "HELD_OUT",
    "MAX_CHOICES",
    "MIN_CHOICES",
    "MODE_NAMES",
    "MODE_SKILLS",
    "PICTURES",
    "PLAYABLE",
    "PRACTICE",
    "SEED_LIMIT",
    "TEMPLATES",
    "TRANSFER",
    "TRANSFERS",
    "InvalidRound",
    "Level",
    "Mechanic",
    "Mode",
    "Option",
    "Piece",
    "Place",
    "Round",
    "Template",
    "at_level",
    "check",
    "content_of",
    "generate",
    "tries_allowed",
]

MIN_CHOICES = 2
MAX_CHOICES = 8  # the smallest pool a choose kind draws from (Colours: the shapes not of one colour) still fills 8,
# but the week: a day kind lays out every day at most (`Template.most`)

P, S, C = QRole.PRIMARY, QRole.SECONDARY, QRole.CONFOUND


@dataclass(frozen=True)
class Level:
    """One step of a template's difficulty: `choices` options or pieces and, for a number kind, numbers up to `top`;
    for a days or months kind (0.32.0) `top` is the latest place in the week or year a run may start (0: Monday or
    January; for Tomorrow, 0 asks only for tomorrow). `says` is the step in a grown-up's words, for the engine's
    reasons ("numbers to 10, 4 to pick from")."""

    choices: int
    says: str
    top: int | None = None
    # A brief exposure's (0.21.0): how long the pictures show and how many looks again the learner may ask for. None
    # keeps the body's own (a kind that hides nothing).
    exposure_ms: int | None = None
    peeks: int = 0
    # What each tile shows besides its picture (0.32.0), for the kinds with a `Template.cue`: a day's number or a
    # month's picture (kinds/dates.py `CUE_*`), a first-sound picture's word, shown and said (kinds `WORDS_*`). None:
    # every cue there is.
    cue: int | None = None
    # The aids a step takes away (0.64.0, the owner 2026-12-09: "each round's aids must match the skill level it is
    # credited to"). `heard`: the target is only said, never shown (a speaker where the picture was), so a right tap
    # is the word understood and not a picture copied. `unaided`: no tile is read out, so a tile read
    # is a tile the learner can read; one still says its name on hover where that is not the answer (`quiet.py`, 0.147.0). Both off keeps the first steps as they were; a round played by hand has the aids.
    heard: bool = False
    unaided: bool = False


Build = Callable[[random.Random, int, int | None], Body]


def _native_build(_rng: random.Random, _choices: int, _top: int | None = None) -> Body:
    """Sentinel builder marking the 262 migrated modes routed through `flashtap.templates.native_body`."""
    raise AssertionError("Migrated mode must be generated through flashtap.templates.native_body.build_native_round")


def _plain(f: Callable[[random.Random, int], Body]) -> Build:
    """A kind with no number range: its steps change only how many options it lays out."""
    return lambda rng, choices, _top: f(rng, choices)


def _picks(*ns: int) -> tuple[Level, ...]:
    return tuple(Level(n, f"{n} to pick from") for n in ns)


def _words_at(*steps: tuple[int, int]) -> tuple[Level, ...]:
    """A word kind's steps: (choices, word level), the level the latest words a step draws from (words.toml `level`).
    The step is still said as "n to pick from": the words that open with it are in docs/words.md, not in a reason."""
    return tuple(Level(n, f"{n} to pick from", top) for n, top in steps)


# A story kind climbs in how much is told before it climbs in tiles: the rounds before it say a sentence or two, so
# its first steps tell only the sentences the question rests on, then a whole short story with its picture, then any
# story with none. `top` is the step's place on that ladder (`overlays.PLACES`). A kind that asks how many never shows
# the picture, and a kind whose question needs the whole story starts at the short story (`overlays.WHOLE_ONLY`).
_STORY_TOLD = (
    "one or two sentences",
    "up to four sentences",
    "a short story",
    "a longer story",
    "any story",
)


def _told(*steps: tuple[int, int]) -> tuple[Level, ...]:
    return tuple(Level(n, f"{_STORY_TOLD[top]}, {n} to pick from", top) for n, top in steps)


def _story(kind: str) -> Build:
    return lambda rng, choices, top: _story_body(kind, rng, choices, top)


_STORY_STEPS = _told((2, 0), (2, 1), (2, 2), (2, 4))
_STORY_STEPS_WHOLE = _told((2, 2), (2, 4))

_HEAR_FIND_STEPS = _words_at((2, 0), (3, 1), (4, 2), (6, 3))


def _numbers(*steps: tuple[int, int]) -> tuple[Level, ...]:
    return tuple(Level(n, f"numbers to {top}, {n} to pick from", top) for n, top in steps)


N, PIC, X = dates.CUE_NUMBER, dates.CUE_PICTURE, dates.CUE_NONE
_CUES = {X: "", N: ", with numbers", PIC: ", with pictures and numbers"}


def _dates(*steps: tuple[int, str, int, int], numbered: bool = True) -> tuple[Level, ...]:
    """A day or month kind's steps: (choices, what it asks, latest start, cue); the cue is named after the rest. A kind
    that is not `numbered` shows a month's picture and no number (`_date_cue_for`)."""
    named = _CUES if numbered else {X: "", PIC: ", with pictures"}
    return tuple(Level(n, says + named[c], top, cue=c) for n, says, top, c in steps)


ALL, QTR, BARE = clocks.CUE_ALL_NUMBERS, clocks.CUE_QUARTERS, clocks.CUE_NO_NUMBERS
_FACES = {ALL: "", QTR: ", only 12, 3, 6 and 9 on the clock", BARE: ", no numbers on the clock"}


def _clocks(*steps: tuple[int, str, int, int]) -> tuple[Level, ...]:
    """A clock kind's steps: (clocks to pick from, which times, 0 for the first set or 1 for all, the numbers drawn)."""
    return tuple(Level(n, f"{says}, {n} to pick from{_FACES[c]}", top, cue=c) for n, says, top, c in steps)


def _timed(*steps: tuple[int, str, int | None, int]) -> tuple[Level, ...]:
    """A find-a-clock kind's steps (0.34.0): (clocks to pick from, which times, `top` for the times or None, the numbers
    drawn)."""
    return tuple(Level(n, f"{says}, {n} to pick from{_FACES[c]}", top, cue=c) for n, says, top, c in steps)


DIG = timekeeping.SET_DIGITS
_SETTING = {DIG: ", the digits under the clock", ALL: "", QTR: _FACES[QTR], BARE: _FACES[BARE]}


def _setting(*steps: tuple[str, int, int]) -> tuple[Level, ...]:
    """A Set the clock kind's steps (0.34.0): (which times, `top`, the cue). Nothing is picked, so every step lays out
    the fewest choices; the times and the cues are the levers."""
    return tuple(Level(MIN_CHOICES, says + _SETTING[c], top, cue=c) for says, top, c in steps)


def _steps(*steps: tuple[int, str, int | None]) -> tuple[Level, ...]:
    """Steps of (choices, what it asks, `top`)."""
    return tuple(Level(n, f"{says}, {n} to pick from", top) for n, says, top in steps)


def _built(*steps: tuple[str, int]) -> tuple[Level, ...]:
    """A chart kind's steps: (what it asks, `top`). Nothing is picked from tiles, so the step is not said to pick from any
    (the chart holds every set of counts, `builds.answer_set`), and its `choices` is the least a round may be given."""
    return tuple(Level(MIN_CHOICES, says, top) for says, top in steps)


W0, W, WS = kinds.WORDS_ON_HOVER, kinds.WORDS_SAID, kinds.WORDS_SHOWN
_WORDS = {W0: ", words said on hover", W: ", words said", WS: ", words shown and said"}


def _worded(*steps: tuple[int, str, int]) -> tuple[Level, ...]:
    """A first-sound picture kind's steps: (choices, what it asks, word cue); the cue is named after the rest."""
    return tuple(Level(n, says + _WORDS[c], cue=c) for n, says, c in steps)


def _aided(levels: tuple[Level, ...], *, until: int, heard_from: int | None = None) -> tuple[Level, ...]:
    """`levels` with their aids taken away by step (0.64.0): the first `until` steps keep the voice-over, the rest do not
    (`Level.unaided`); from step `heard_from` on the target is only heard (`Level.heard`)."""

    def step(i: int, lv: Level) -> Level:
        heard = heard_from is not None and i >= heard_from
        says = lv.says + (", the word only heard" if heard else "") + (", no voice-over" if i >= until else "")
        return replace(lv, says=says, unaided=i >= until, heard=heard)

    return tuple(step(i, lv) for i, lv in enumerate(levels))


def _looks(*steps: tuple[int, int, int, int]) -> tuple[Level, ...]:
    """A quick look's steps: (choices, top, milliseconds shown, looks again). The owner (2026-11-28) asked for the
    time shown and the free looks again to be levers the engine sets from success, beside the numbers and tiles."""

    def says(n: int, top: int, ms: int, peeks: int) -> str:
        again = "no looks again" if not peeks else "1 look again" if peeks == 1 else f"{peeks} looks again"
        return f"numbers to {top}, {n} to pick from, {ms / 1000:g} second{'' if ms == 1000 else 's'} to look, {again}"

    return tuple(Level(n, says(n, top, ms, peeks), top, ms, peeks) for n, top, ms, peeks in steps)


# Easiest first: more time and looks again before more numbers, then less time. Each step changes one or two levers.
QUICK_LOOK_STEPS = _looks(
    (3, 3, 3000, 2), (3, 3, 2000, 1), (4, 5, 2500, 1), (4, 5, 1500, 1), (4, 5, 1500, 0), (6, 5, 1000, 0)
)


@dataclass(frozen=True)
class Template:
    mode: Mode
    version: int
    mechanic: Mechanic
    name: str
    description: str  # what the learner does, for the list a grown-up picks from
    skills: tuple[tuple[str, QRole], ...]
    build: Build
    levels: tuple[Level, ...]  # easiest first; the engine's steps (the grown-up's rounds have none)
    # A transfer kind (0.13.0): a second form of its primary skill, held out of practice. The engine plays it only to
    # check that a skill known in its own kind carries over (engine/policy.py), Mixed never picks it, and Play's list
    # leaves it out; its answers are the skill's transfer evidence (learners/transfer.py).
    held_out: bool = False
    # The most options a choose kind can lay out, when its pool is smaller than `MAX_CHOICES`: the week has seven days,
    # so a grown-up's eight choices give a day round seven (0.32.0).
    most: int = MAX_CHOICES
    # Adds the cues a step asks for to a round's tiles (0.32.0: `dates.cue`, called with the step's `cue`, None for a
    # round played by hand). None: the tiles are as the kind made them.
    cue: Callable[[Body, int | None], Body] | None = None
    # The tiles are words to read (the day and month kinds): Play reads them aloud and says one on hover
    # (`Round.read_aloud`).
    read_aloud: bool = False
    # The tiles say their word when a mouse comes over them at the steps that are not `Level.unaided`, even where
    # `quiet.names_said` would call that the answer (0.64.0). Every other kind's tiles say theirs anyway (0.147.0).
    hover: bool = False


LESSON_LABELS = {
    "detail": ("Which did the lesson say", "Hear a short lesson and tap what it said"),
    "truefalse": ("True or not true", "Hear a short lesson and a sentence, and tap true or false"),
    "gap": ("The missing word", "Hear a short lesson and a sentence with a word missing, and tap the word"),
    "new": (
        "Shown by a new example",
        "Hear a short lesson and a new example, and tap what the lesson said that it shows",
    ),
}


def _lesson_templates() -> list[Template]:
    """One legacy template per `(kind, skill)` lesson mode for `utility@1..61` replay, backed by native lesson overlays."""
    out: list[Template] = []
    for s in lessonmodes.skills():
        for kind in lessonmodes.KINDS:
            mode = Mode(lessonmodes.value(kind, s))
            label, does = LESSON_LABELS[kind]
            what = s.rsplit(".", 1)[-1].replace("_", " ")
            out.append(
                Template(
                    mode,
                    1,
                    Mechanic.AUDIO_RESPOND,
                    f"{label}: {what}",
                    does,
                    ((s, P),),
                    lambda rng, choices, _top, m=mode: _lesson_body(m, rng, choices),
                    _picks(2, 3) if kind in ("detail", "new") else _picks(2),
                    held_out=kind == "new",
                    most=3
                    if kind in ("detail", "new")
                    else 2,  # true or not has two answers; a gap offers the lesson's other phrases
                )
            )
    return out


TEMPLATES: dict[Mode, Template] = {
    t.mode: t
    # A list, not a tuple: pyright infers no tuple of more than 256 entries, and the templates passed that (0.99.0).
    for t in [
        # First steps (0.14.0, packs/starter.toml): the easiest rounds, first in every list, where a new learner
        # begins. Two tiles at the first step, never more than four: the engine opens the other kinds only once these
        # are shown (engine/policy.py, "Opening rounds by success").
        # 0.15.0: the very first rounds are numbers to five, colours, shapes and animals (the owner's words), so Same
        # picture shows animals only (version 2) and Same shape joins; Same letter stays in this list but waits on the
        # first words (engine/policy.py, `FIRST_WORDS`).
        Template(
            Mode.SAME_PICTURE, 2, Mechanic.SELECT_ONE, "Same animal", "See an animal and tap the same one",
            (("language.matching.picture", P),), _native_build, _picks(2, 3, 4),
        ),
        Template(
            Mode.SAME_COLOUR, 1, Mechanic.SELECT_ONE, "Same colour", "See a colour and tap the one of the same colour",
            (("language.matching.colour", P),), _native_build, _picks(2, 3, 4),
        ),
        Template(
            Mode.SAME_SHAPE, 1, Mechanic.SELECT_ONE, "Same shape", "See a shape and tap the same shape",
            (("maths.geometry.same_shape", P),), _native_build, _picks(2, 3, 4),
        ),
        Template(
            Mode.SAME_LETTER, 3, Mechanic.SELECT_ONE, "Same letter", "See a letter and tap the same letter",
            (("literacy.letters.same", P),), _native_build, _picks(2, 3, 4),
        ),
        Template(
            Mode.SAME_NUMBER, 1, Mechanic.SELECT_ONE, "Same number", "See a number and tap the same number",
            (("maths.numerals.same", P),), _native_build, _numbers((2, 3), (3, 3), (3, 5), (4, 5)),
        ),
        Template(
            Mode.MATCHING, 4, Mechanic.SELECT_ONE, "Matching", "Find the animal, food or vehicle that was named",
            (("language.vocabulary.receptive", P),), _native_build,
            _aided(_words_at((2, 0), (3, 0), (4, 1), (6, 2), (8, 3)), until=99, heard_from=2),
        ),
        Template(
            Mode.COLOURS, 1, Mechanic.SELECT_ONE, "Colours", "Find the shape of the named colour",
            (("language.vocabulary.colours", P),), _native_build, _picks(2, 3, 4, 6, 8),
        ),
        Template(
            Mode.SHAPES, 2, Mechanic.SELECT_ONE, "Shapes", "Find the named coloured shape",
            (("maths.geometry.name_2d", P), ("language.vocabulary.colours", C)), _native_build,
            _aided(_picks(2, 3, 4, 6, 8), until=99, heard_from=2),
        ),
        Template(
            Mode.LETTERS, 4, Mechanic.SELECT_ONE, "Letters", "Find the picture whose word starts with the letter",
            (("literacy.gpc.initial_letter", P), ("literacy.phonemic.initial_sound", S), ("language.vocabulary.receptive", C)),
            _native_build, _aided(_picks(2, 3, 4, 6), until=3), hover=True,
        ),
        Template(
            Mode.COUNTING, 1, Mechanic.SELECT_ONE, "Counting", "Count the pictures and tap the number",
            (("maths.counting.objects", P), ("maths.cardinality.last_number", S), ("maths.numerals.recognise", C)),
            _native_build, _numbers((3, 3), (4, 5), (4, 8), (6, 10), (6, 20)),
        ),
        # Find the number (0.67.0, the owner's audit of aids, 2026-12-09): the one kind that asks for a numeral from its spoken
        # number, so the one that practises `maths.numerals.recognise`. Same number is matching; this is not. The first
        # steps show the pictures the number makes to count against and the rest only say it; it stops at ten, the range the skill is defined over (`packs/maths-number.toml`).
        Template(
            Mode.FIND_NUMBER, 1, Mechanic.SELECT_ONE, "Find the number", "Hear a number and find its numeral, with pictures to count at first",
            (("maths.numerals.recognise", P),), _native_build,
            (Level(2, "numbers to 3, 2 to pick from, the pictures shown", 3), Level(3, "numbers to 5, 3 to pick from, the pictures shown", 5),
             Level(3, "numbers to 5, 3 to pick from, the number only heard", 5, heard=True),
             Level(4, "numbers to 10, 4 to pick from, the number only heard", 10, heard=True),
             Level(5, "numbers to 10, 5 to pick from, the number only heard", 10, heard=True)),
        ),
        Template(
            Mode.MISSING, 1, Mechanic.FILL_MISSING, "Missing number", "Find the number missing from a run",
            (("maths.verbal_count.one_more", P), ("maths.verbal_count.forwards", S), ("maths.numerals.recognise", C)),
            _native_build, _numbers((3, 5), (4, 10), (4, 20), (6, 20)),
        ),
        Template(
            Mode.QUICK_LOOK, 2, Mechanic.BRIEF_EXPOSURE, "Quick look", "See a few pictures for a moment and say how many",
            (("maths.subitising.perceptual", P), ("maths.numerals.recognise", C)), _native_build,
            QUICK_LOOK_STEPS,
        ),
        Template(
            Mode.LISTEN, 2, Mechanic.AUDIO_RESPOND, "Listen", "Hear a word and tap the letter it starts with",
            (("literacy.gpc.grapheme_from_sound", P), ("literacy.phonemic.initial_sound", S)), _native_build,
            _words_at((2, 0), (3, 0), (4, 1), (6, 3)),
        ),
        Template(
            Mode.GIVE, 1, Mechanic.GIVE_N, "Give a number", "Put the asked-for number of pictures in the basket",
            (("maths.cardinality.give_n", P), ("maths.counting.one_to_one", C)), _native_build,
            (Level(3, "up to 3", 3), Level(5, "up to 5", 5), Level(6, "up to 8", 8), Level(8, "up to 10", 10), Level(8, "up to 20", 20)),
        ),
        Template(
            Mode.ORDER, 3, Mechanic.SEQUENCE, "Order", "Put numbers in order, smallest first",
            (("maths.comparison.order", P), ("maths.numerals.recognise", C)), _native_build,
            (Level(3, "3 numbers to 5", 5), Level(4, "4 numbers to 10", 10), Level(5, "5 numbers to 10", 10), Level(5, "5 numbers to 20", 20)),
        ),
        Template(
            Mode.CAPITALS, 3, Mechanic.MATCH_PAIRS, "Capitals", "Give each capital its small letter",
            (("literacy.letters.case_match", P), ("literacy.letters.identify", S)), _native_build,
            tuple(Level(n, f"{n} pairs") for n in (2, 3, 4, 5)),
        ),
        Template(
            Mode.SORT_SOUNDS, 4, Mechanic.SORT, "Sort by sound", "Put pictures with the letter of their first sound",
            (("literacy.phonemic.initial_sound", P), ("literacy.gpc.sound_from_grapheme", S), ("language.vocabulary.receptive", C)),
            _native_build, _worded((4, "4 pictures", WS), (4, "4 pictures", W), (5, "5 pictures", W),
                                               (6, "6 pictures", W0)),
            cue=kinds.words,
        ),
        Template(
            Mode.SOUNDS, 4, Mechanic.AUDIO_RESPOND, "Sounds", "Hear a sound on its own and tap the letters that make it",
            (("literacy.gpc.grapheme_from_sound", P),), _native_build,
            # The sounds a step draws from are the first `top` of the sequence (packs/phonics-letters-and-sounds.toml:
            # 8 are Phase 2 sets 1 and 2, 23 all of Phase 2, 34 the Phase 3 letters too, then all of them with the digraphs and trigraphs).
            (
                Level(2, "the first 8 sounds, 2 to pick from", 8),
                Level(3, "the first 12 sounds, 3 to pick from", 12),
                Level(4, "all of Phase 2, 4 to pick from", 23),
                Level(5, "Phase 2 and the Phase 3 letters, 5 to pick from", 34),
                Level(6, "every sound, with the digraphs, 6 to pick from"),
            ),
        ),
        # Days and months (0.32.0, packs/time.toml, kinds/dates.py). A step's `top` is where a run may start: 0 on
        # Monday (January), the way the names are first learnt by heart; 6 (11) anywhere, round past the end. Its `cue`
        # is what a tile shows besides the name (the owner, 2026-11-29): a month's picture and number, then the number,
        # then the name alone; one lever at a time, the cues going before the run may start anywhere.
        Template(
            Mode.DAYS, 3, Mechanic.SEQUENCE, "Days in order", "Put the days of the week in order",
            (("maths.time.days_order", P),), _native_build,
            _aided(_dates((3, "3 days from Monday", 0, N), (5, "Monday to Friday", 0, N), (5, "Monday to Friday", 0, X),
                   (7, "the whole week from Monday", 0, X), (4, "4 days from any day", 6, X),
                   (7, "the whole week from any day", 6, X)), until=5),
            cue=dates.cue, read_aloud=True,
        ),
        Template(
            Mode.MISSING_DAY, 5, Mechanic.FILL_MISSING, "Missing day", "Find the day missing from a run",
            (("maths.time.day_before_after", P), ("maths.time.days_order", S)), _native_build,
            _aided(_dates((2, "from Monday, 2 to pick from", 0, X), (3, "from Monday, 3 to pick from", 0, X),
                   (3, "inside the week, 3 to pick from", 3, X), (3, "from any day, 3 to pick from", 6, X),
                   (4, "from any day, 4 to pick from", 6, X), numbered=False), until=4),
            most=7, cue=dates.cue, read_aloud=True,
        ),
        Template(
            Mode.TOMORROW, 5, Mechanic.SELECT_ONE, "Tomorrow", "Today is one day: find tomorrow or yesterday",
            (("maths.time.yesterday_tomorrow", P), ("maths.time.day_before_after", S)), _native_build,
            _aided(_dates((2, "tomorrow, 2 to pick from", 0, N), (3, "tomorrow, 3 to pick from", 0, N),
                   (3, "tomorrow, 3 to pick from", 0, X), (3, "yesterday or tomorrow, 3 to pick from", 1, X),
                   (4, "yesterday or tomorrow, 4 to pick from", 1, X)), until=4),
            most=6, cue=dates.cue, read_aloud=True,
        ),
        Template(
            Mode.MONTHS, 2, Mechanic.SEQUENCE, "Months in order", "Put the months of the year in order",
            (("maths.time.months_order", P),), _native_build,
            _aided(_dates((3, "3 months from January", 0, PIC), (4, "4 months from January", 0, PIC),
                   (4, "4 months from January", 0, N), (6, "6 months from January", 0, N),
                   (6, "6 months from January", 0, X), (4, "4 months from any month", 11, X),
                   (6, "6 months from any month", 11, X)), until=6),
            cue=dates.cue, read_aloud=True,
        ),
        Template(
            Mode.MISSING_MONTH, 4, Mechanic.FILL_MISSING, "Missing month", "Find the month missing from a run",
            (("maths.time.month_before_after", P), ("maths.time.months_order", S)), _native_build,
            _aided(_dates((2, "from January, 2 to pick from", 0, PIC), (3, "from January, 3 to pick from", 0, PIC),
                   (3, "from January, 3 to pick from", 0, X), (3, "inside the year, 3 to pick from", 8, X),
                   (3, "from any month, 3 to pick from", 11, X), (4, "from any month, 4 to pick from", 11, X),
                   numbered=False), until=5),
            cue=dates.cue, read_aloud=True,
        ),
        # Clocks (0.33.0, packs/time.toml, kinds/clocks.py): hear a time and tap its clock. A step's `top` widens the
        # times (o'clock before half past, quarter past and to before the four quarters, five minutes past before every
        # five minutes), then its `cue` takes the numbers off the face: the quarters stay, then none.
        Template(
            Mode.CLOCK_HOURS, 1, Mechanic.SELECT_ONE, "O’clock and half past", "Hear a time and tap the clock that shows it",
            (("maths.time.hour_half", P),), _native_build,
            _clocks((2, "o’clock", 0, ALL), (3, "o’clock", 0, ALL), (2, "o’clock and half past", 1, ALL),
                    (3, "o’clock and half past", 1, ALL), (4, "o’clock and half past", 1, ALL),
                    (4, "o’clock and half past", 1, QTR)),
            cue=clocks.cue,
        ),
        Template(
            Mode.CLOCK_QUARTERS, 1, Mechanic.SELECT_ONE, "Quarter past and to", "Hear a time and tap the clock that shows it",
            (("maths.time.quarter", P), ("maths.time.hour_half", S)), _native_build,
            _clocks((2, "quarter past and to", 0, ALL), (3, "quarter past and to", 0, ALL),
                    (3, "every quarter", 1, ALL), (4, "every quarter", 1, ALL), (4, "every quarter", 1, QTR),
                    (4, "every quarter", 1, BARE)),
            cue=clocks.cue,
        ),
        Template(
            Mode.CLOCK_FIVES, 1, Mechanic.SELECT_ONE, "Five minutes", "Hear a time to five minutes and tap its clock",
            (("maths.time.five_minutes", P), ("maths.time.quarter", S)), _native_build,
            _clocks((2, "five minutes past", 0, ALL), (3, "five minutes past", 0, ALL),
                    (3, "every five minutes", 1, ALL), (4, "every five minutes", 1, ALL),
                    (4, "every five minutes", 1, QTR), (4, "every five minutes", 1, BARE)),
            cue=clocks.cue,
        ),
        # Telling the time in full (0.34.0, packs/time.toml version 3, kinds/timekeeping.py): setting the hands, digital
        # clocks, to the minute, later, how long, the facts of time, the parts of the day and its events in order, 24-hour
        # times and Roman numerals. Each in the order key stage 1 and lower key stage 2 teach them.
        Template(
            Mode.SET_HOURS, 1, Mechanic.SET_CLOCK, "Set the clock: hours", "Hear a time and move the clock’s hands to it, o’clock or half past",
            (("maths.time.set_hour_half", P), ("maths.time.hour_half", S)), _native_build,
            _setting(("o’clock", 0, DIG), ("o’clock and half past", 1, DIG), ("o’clock and half past", 1, ALL),
                     ("o’clock and half past", 1, QTR)),
            cue=timekeeping.set_cue,
        ),
        Template(
            Mode.SET_QUARTERS, 1, Mechanic.SET_CLOCK, "Set the clock: quarters", "Hear a time and move the clock’s hands to it, to the quarter",
            (("maths.time.set_quarter", P), ("maths.time.quarter", S)), _native_build,
            _setting(("quarter past and to", 0, DIG), ("every quarter", 1, DIG), ("every quarter", 1, ALL),
                     ("every quarter", 1, QTR), ("every quarter", 1, BARE)),
            cue=timekeeping.set_cue,
        ),
        Template(
            Mode.SET_FIVES, 1, Mechanic.SET_CLOCK, "Set the clock: five minutes", "Hear a time and move the clock’s hands to it, to five minutes",
            (("maths.time.set_five_minutes", P), ("maths.time.five_minutes", S)), _native_build,
            _setting(("five minutes past", 0, DIG), ("every five minutes", 1, DIG), ("every five minutes", 1, ALL),
                     ("every five minutes", 1, QTR), ("every five minutes", 1, BARE)),
            cue=timekeeping.set_cue,
        ),
        Template(
            Mode.CLOCK_DIGITS, 2, Mechanic.SELECT_ONE, "Digital clock", "See a digital clock and tap the clock with the same time",
            (("maths.time.digital", P), ("maths.time.hour_half", S)), _native_build,
            _timed((2, "o’clock and half past", 0, ALL), (3, "o’clock and half past", 0, ALL), (3, "every quarter", 1, ALL),
                   (4, "every quarter", 1, ALL), (4, "every five minutes", 2, ALL), (4, "every five minutes", 2, QTR)),
            cue=clocks.cue,
        ),
        Template(
            Mode.CLOCK_MINUTES, 1, Mechanic.SELECT_ONE, "To the minute", "Hear a time to the minute and tap its clock",
            (("maths.time.minutes", P), ("maths.time.five_minutes", S)), _native_build,
            _timed((2, "any minute", None, ALL), (3, "any minute", None, ALL), (4, "any minute", None, ALL),
                   (4, "any minute", None, QTR)),
            cue=clocks.cue,
        ),
        Template(
            Mode.LATER, 2, Mechanic.SELECT_ONE, "Later", "See a clock and find the time it will be a while later",
            (("maths.time.later_earlier", P), ("maths.time.quarter", S)), _native_build,
            _steps((2, "an hour or two later", 0), (3, "an hour or two later", 0), (3, "half an hour or an hour later", 1),
                   (3, "quarters of an hour later", 2), (4, "quarters of an hour later", 2), (4, "five to twenty-five minutes later", 3)),
        ),
        Template(
            Mode.HOW_LONG, 2, Mechanic.SELECT_ONE, "How long", "See two clocks and find how long it is from one to the other",
            (("maths.time.durations", P), ("maths.time.later_earlier", S)), _native_build,
            _steps((2, "whole hours", 0), (3, "whole hours", 0), (3, "half hours", 1), (3, "quarters of an hour", 2),
                   (4, "quarters of an hour", 2), (4, "five minutes to an hour", 3)),
            read_aloud=True,
        ),
        Template(
            Mode.TIME_FACTS, 2, Mechanic.SELECT_ONE, "Time facts", "How many minutes in an hour, days in a week, and more",
            (("maths.time.facts", P),), _native_build,
            _steps((2, "the week, the year and the hour", 0), (3, "the week, the year and the hour", 0),
                   (3, "and the day and the minute", 1), (4, "and the day and the minute", 1),
                   (4, "and half and quarter hours", 2), (4, "and weeks and days in a year", 3)),
        ),
        Template(
            Mode.DAY_PARTS, 3, Mechanic.SELECT_ONE, "Parts of the day", "See something we do and find the part of the day it happens in",
            (("maths.time.day_parts", P),), _native_build,
            _steps((2, "morning or night", None), (3, "morning, evening or night", None), (4, "any part of the day", None)),
            most=4, read_aloud=True,
        ),
        Template(
            Mode.DAY_ORDER, 3, Mechanic.SEQUENCE, "The day in order", "Put a day’s events in the order they happen",
            (("maths.time.sequence_events", P), ("maths.time.day_parts", S)), _native_build,
            _picks(3, 4, 5), read_aloud=True,
        ),
        Template(
            Mode.TWENTY_FOUR, 1, Mechanic.SELECT_ONE, "24-hour clock", "See a time with am or pm and find the 24-hour clock that shows it",
            (("maths.time.twenty_four", P), ("maths.time.digital", S)), _native_build,
            _steps((2, "afternoon hours", 0), (3, "afternoon hours", 0), (3, "afternoon times", 1), (4, "afternoon times", 1),
                   (4, "any time of day", 2)),
        ),
        Template(
            Mode.ROMAN_CLOCK, 3, Mechanic.SELECT_ONE, "Roman numerals", "Hear a time and tap the clock with Roman numerals that shows it",
            (("maths.time.roman", P), ("maths.time.five_minutes", S)), _native_build,
            _timed((2, "o’clock and half past", 0, ALL), (3, "o’clock and half past", 0, ALL), (3, "every quarter", 1, ALL),
                   (4, "every quarter", 1, ALL), (4, "every five minutes", 2, ALL)),
            cue=clocks.cue,
        ),
        # Transfer kinds (0.13.0), one per skill a practice kind assesses: the same skill in another mechanic or
        # another representation, held out of practice (spec §9, §13; docs/content.md "Transfer kinds").
        Template(
            Mode.HEAR_NUMBER, 1, Mechanic.SELECT_ONE, "Hear a number", "Hear a number in a short sentence, with no picture, and tap its numeral",
            (("maths.numerals.recognise", P),), _native_build, _numbers((2, 3), (3, 5), (4, 10), (5, 10)), held_out=True,
        ),
        Template(
            Mode.HEAR_FIND, 4, Mechanic.AUDIO_RESPOND, "Hear and find", "Hear a word, with no picture to match, and tap its picture",
            (("language.vocabulary.receptive", P),), _native_build, _aided(_HEAR_FIND_STEPS, until=len(_HEAR_FIND_STEPS), heard_from=0), held_out=True,
        ),
        Template(
            Mode.COLOUR_BOX, 2, Mechanic.SORT, "Colour box", "Put every shape of the named colour in the box",
            (("language.vocabulary.colours", P),), _native_build,
            tuple(Level(n, f"{n} shapes") for n in (3, 4, 6)), held_out=True,
        ),
        Template(
            Mode.SHAPE_BOX, 1, Mechanic.SORT, "Shape box", "Put every shape of the named kind in the box, whatever its colour",
            (("maths.geometry.name_2d", P),), _native_build,
            tuple(Level(n, f"{n} shapes") for n in (3, 4, 6)), held_out=True,
        ),
        Template(
            Mode.WHICH_GROUP, 1, Mechanic.SELECT_ONE, "Which group", "Hear a number and tap the group with that many",
            (("maths.counting.objects", P), ("maths.cardinality.last_number", S)), _native_build,
            _numbers((2, 3), (3, 4), (4, 5)), held_out=True,
        ),
        Template(
            Mode.QUICK_DOTS, 2, Mechanic.BRIEF_EXPOSURE, "Quick dots", "See some dots for a moment and say how many",
            (("maths.subitising.perceptual", P), ("maths.numerals.recognise", C)), _native_build,
            QUICK_LOOK_STEPS, held_out=True,
        ),
        Template(
            Mode.ONE_MORE, 1, Mechanic.SELECT_ONE, "One more, one less", "Find the number one more or one less than another",
            (("maths.verbal_count.one_more", P), ("maths.numerals.recognise", C)), _native_build,
            _numbers((3, 5), (4, 10), (4, 20), (6, 20)), held_out=True,
        ),
        Template(
            Mode.BIGGEST, 1, Mechanic.SELECT_ONE, "Biggest number", "Tap the biggest or the smallest number",
            (("maths.comparison.order", P), ("maths.numerals.recognise", C)), _native_build,
            _numbers((3, 5), (4, 10), (4, 20), (6, 20)), held_out=True,
        ),
        Template(
            Mode.NUMBER_CARD, 1, Mechanic.GIVE_N, "Number card", "Put as many pictures in the basket as the card shows",
            (("maths.cardinality.give_n", P), ("maths.numerals.recognise", C), ("maths.counting.one_to_one", C)),
            _native_build,
            (Level(3, "up to 3", 3), Level(5, "up to 5", 5), Level(6, "up to 8", 8), Level(8, "up to 10", 10)),
            held_out=True,
        ),
        Template(
            Mode.SMALL_LETTERS, 1, Mechanic.SELECT_ONE, "Small letters", "See a capital and tap its small letter",
            (("literacy.letters.case_match", P), ("literacy.letters.identify", S)), _native_build,
            _picks(2, 3, 4, 6), held_out=True,
        ),
        Template(
            Mode.LETTER_BOX, 2, Mechanic.SORT, "Letter box", "Put every picture that starts with the letter in its box",
            (("literacy.gpc.initial_letter", P), ("literacy.phonemic.initial_sound", S), ("language.vocabulary.receptive", C)),
            _native_build, tuple(Level(n, f"{n} pictures") for n in (4, 5, 6)), held_out=True,
        ),
        Template(
            Mode.SAME_SOUND, 5, Mechanic.SELECT_ONE, "Same first sound", "Tap the picture that starts with the same sound",
            (("literacy.phonemic.initial_sound", P), ("language.vocabulary.receptive", C)), _native_build,
            _worded((2, "2 to pick from", WS), (3, "3 to pick from", WS), (3, "3 to pick from", W),
                    (4, "4 to pick from", W0)),
            held_out=True, cue=kinds.words,
        ),
        Template(
            Mode.FIRST_SOUNDS, 4, Mechanic.MATCH_PAIRS, "First sounds", "Put each picture on the letters of its first sound",
            (("literacy.gpc.grapheme_from_sound", P), ("literacy.phonemic.initial_sound", S), ("language.vocabulary.receptive", C)),
            _native_build, tuple(Level(n, f"{n} pairs") for n in (2, 3, 4)), held_out=True,
        ),
        # The first steps' transfer kinds (0.14.0): the same matching by look, as pairs to put together.
        Template(
            Mode.PICTURE_TWINS, 3, Mechanic.MATCH_PAIRS, "Animal twins", "Put each animal on the same animal",
            (("language.matching.picture", P),), _native_build,
            tuple(Level(n, f"{n} pairs") for n in (2, 3)), held_out=True,
        ),
        Template(
            Mode.COLOUR_TWINS, 2, Mechanic.MATCH_PAIRS, "Colour twins", "Put each shape on the square of its colour",
            (("language.matching.colour", P),), _native_build,
            tuple(Level(n, f"{n} pairs") for n in (2, 3)), held_out=True,
        ),
        Template(
            Mode.SHAPE_TWINS, 3, Mechanic.MATCH_PAIRS, "Shape twins", "Put each shape on the same shape in another colour",
            (("maths.geometry.same_shape", P),), _native_build,
            tuple(Level(n, f"{n} pairs") for n in (2, 3)), held_out=True,
        ),
        Template(
            Mode.LETTER_TWINS, 2, Mechanic.MATCH_PAIRS, "Letter twins", "Put each letter on the same letter",
            (("literacy.letters.same", P),), _native_build,
            tuple(Level(n, f"{n} pairs") for n in (2, 3)), held_out=True,
        ),
        Template(
            Mode.NUMBER_TWINS, 2, Mechanic.MATCH_PAIRS, "Number twins", "Put each number on the same number",
            (("maths.numerals.same", P),), _native_build,
            (Level(2, "2 pairs, numbers to 3", 3), Level(3, "3 pairs, numbers to 5", 5)), held_out=True,
        ),
        # Days and months' transfer kinds (0.32.0): one end of a set picked, a neighbour asked straight out, and today
        # found from yesterday or tomorrow.
        Template(
            Mode.FIRST_DAY, 2, Mechanic.SELECT_ONE, "First day", "Tap which of the days shown comes first or last in the week",
            (("maths.time.days_order", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True, most=7,
        ),
        Template(
            Mode.DAY_AFTER, 3, Mechanic.SELECT_ONE, "Day after", "Find the day after or before another",
            (("maths.time.day_before_after", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True, most=6,
        ),
        Template(
            Mode.TODAY, 4, Mechanic.SELECT_ONE, "Today", "Hear yesterday or tomorrow and find today",
            (("maths.time.yesterday_tomorrow", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True, most=6,
        ),
        Template(
            Mode.FIRST_MONTH, 2, Mechanic.SELECT_ONE, "First month", "Tap which of the months shown comes first or last in the year",
            (("maths.time.months_order", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True,
        ),
        Template(
            Mode.MONTH_AFTER, 3, Mechanic.SELECT_ONE, "Month after", "Find the month after or before another",
            (("maths.time.month_before_after", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True,
        ),
        # Clocks the other way (0.33.0): a clock shown, its time found among times in words, read aloud.
        Template(
            Mode.READ_HOURS, 1, Mechanic.SELECT_ONE, "What time: hours", "See a clock and find its time, o’clock or half past",
            (("maths.time.hour_half", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True,
        ),
        Template(
            Mode.READ_QUARTERS, 1, Mechanic.SELECT_ONE, "What time: quarters", "See a clock and find its time to the quarter",
            (("maths.time.quarter", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True,
        ),
        Template(
            Mode.READ_FIVES, 1, Mechanic.SELECT_ONE, "What time: five minutes", "See a clock and find its time to five minutes",
            (("maths.time.five_minutes", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True,
        ),
        # Telling the time in full the other way (0.34.0).
        Template(
            Mode.STATION_HOURS, 1, Mechanic.SET_CLOCK, "Station clock: hours", "Set a station clock, with no numbers, to o’clock or half past",
            (("maths.time.set_hour_half", P),), _native_build, (Level(MIN_CHOICES, "a station clock"),),
            held_out=True,
        ),
        Template(
            Mode.STATION_QUARTERS, 1, Mechanic.SET_CLOCK, "Station clock: quarters", "Set a station clock, with no numbers, to the quarter",
            (("maths.time.set_quarter", P),), _native_build, (Level(MIN_CHOICES, "a station clock"),),
            held_out=True,
        ),
        Template(
            Mode.STATION_FIVES, 1, Mechanic.SET_CLOCK, "Station clock: five minutes", "Set a station clock, with no numbers, to five minutes",
            (("maths.time.set_five_minutes", P),), _native_build, (Level(MIN_CHOICES, "a station clock"),),
            held_out=True,
        ),
        Template(
            Mode.DIGITS_FOR_CLOCK, 2, Mechanic.SELECT_ONE, "Clock to digits", "See a clock and tap the digital clock with the same time",
            (("maths.time.digital", P),), _native_build, _picks(2, 3, 4), held_out=True,
        ),
        Template(
            Mode.READ_MINUTES, 1, Mechanic.SELECT_ONE, "What time: to the minute", "See a clock and find its time to the minute",
            (("maths.time.minutes", P),), _native_build, _picks(2, 3, 4), held_out=True, read_aloud=True,
        ),
        Template(
            Mode.EARLIER, 2, Mechanic.SELECT_ONE, "Earlier", "See a clock and find the time it was a while before",
            (("maths.time.later_earlier", P),), _native_build, _picks(2, 3, 4), held_out=True,
        ),
        Template(
            Mode.HOW_LONG_DIGITS, 2, Mechanic.SELECT_ONE, "How long: digital", "See two digital clocks and find how long it is between them",
            (("maths.time.durations", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True,
        ),
        Template(
            Mode.FACTS_BACK, 2, Mechanic.SELECT_ONE, "Time facts the other way", "There are 60 of these in an hour: what are they?",
            (("maths.time.facts", P),), _native_build, _picks(2, 3, 4), held_out=True, most=6,
            read_aloud=True,
        ),
        Template(
            Mode.DAY_DOING, 3, Mechanic.SELECT_ONE, "What might you be doing", "Told the part of the day, find something we do then",
            (("maths.time.day_parts", P),), _native_build, _picks(2, 3, 4), held_out=True, most=5,
            read_aloud=True,
        ),
        Template(
            Mode.DAY_FIRST, 3, Mechanic.SELECT_ONE, "First in the day", "Find which of a day’s events happens first",
            (("maths.time.sequence_events", P),), _native_build, _picks(2, 3, 4), held_out=True, most=4,
            read_aloud=True,
        ),
        Template(
            Mode.TWENTY_FOUR_WORDS, 1, Mechanic.SELECT_ONE, "24-hour clock in words", "See a 24-hour clock and find its time in words",
            (("maths.time.twenty_four", P),), _native_build, _picks(2, 3, 4), held_out=True,
            read_aloud=True,
        ),
        Template(
            Mode.ROMAN_NUMBER, 3, Mechanic.SELECT_ONE, "Roman numbers", "See a Roman numeral from a clock and find its number",
            (("maths.time.roman", P),), _native_build, _picks(2, 3, 4), held_out=True,
        ),
        # Halves and quarters (0.35.0, packs/fractions.toml, kinds/fractions.py): of a shape, of an amount, and sharing
        # fairly, before the clock's quarter past and to (the owner, 2026-11-29). A shape kind's `top` widens what is
        # drawn (circles and rectangles in strips, every shape cut every way, then different shapes on one round's
        # tiles); an amount kind's is the largest whole.
        Template(
            Mode.HALVES, 1, Mechanic.SELECT_ONE, "Find the half", "Find the shape with half of it shaded",
            (("maths.fractions.half_shape", P),), _native_build,
            (Level(2, "circles and rectangles, 2 to pick from", 0), Level(3, "circles and rectangles, 3 to pick from", 0),
             Level(3, "every shape cut every way, 3 to pick from", 1), Level(4, "every shape cut every way, 4 to pick from", 1),
             Level(4, "different shapes, 4 to pick from", 2)),
            most=fractions.MOST,
        ),
        Template(
            Mode.QUARTERS, 1, Mechanic.SELECT_ONE, "Find the quarter", "Find the shape with a quarter of it shaded",
            (("maths.fractions.quarter_shape", P), ("maths.fractions.half_shape", S)), _native_build,
            (Level(2, "circles and rectangles, 2 to pick from", 0), Level(3, "circles and rectangles, 3 to pick from", 0),
             Level(3, "every shape cut every way, 3 to pick from", 1), Level(4, "every shape cut every way, 4 to pick from", 1),
             Level(4, "different shapes, 4 to pick from", 2)),
            most=fractions.MOST,
        ),
        Template(
            Mode.HALF_OF, 1, Mechanic.GIVE_N, "Half of", "Put half of the pictures on the plate",
            (("maths.fractions.half_amount", P), ("maths.counting.one_to_one", C)), _native_build,
            (Level(4, "halves of 2 to 6", 6), Level(6, "halves of numbers to 10", 10), Level(8, "halves of numbers to 12", 12)),
        ),
        Template(
            Mode.QUARTER_OF, 1, Mechanic.GIVE_N, "A quarter of", "Put a quarter of the pictures on the plate",
            (("maths.fractions.quarter_amount", P), ("maths.fractions.half_amount", S), ("maths.counting.one_to_one", C)),
            _native_build,
            (Level(4, "quarters of 4 and 8", 8), Level(6, "quarters of numbers to 12", 12), Level(8, "quarters of numbers to 16", 16)),
        ),
        Template(
            Mode.FAIR_SHARE, 3, Mechanic.SELECT_ONE, "Share fairly", "Find the plates that share the pictures fairly",
            (("maths.patterns.equal_sharing", P),), _native_build,
            (Level(2, "2 plates, up to 6, 2 to pick from", 6), Level(3, "2 plates, up to 10, 3 to pick from", 10),
             Level(3, "3 plates, up to 12, 3 to pick from", 12), Level(4, "3 plates, up to 15, 4 to pick from", 15)),
            most=fractions.MOST,
        ),
        # Halves and quarters the other way (0.35.0): a shape shown and the part shaded found among words read aloud;
        # an amount shown and half, a quarter or a fair share found among numerals.
        Template(
            Mode.NAME_HALF, 2, Mechanic.SELECT_ONE, "What part: halves", "See a shape and say whether half of it is shaded",
            (("maths.fractions.half_shape", P),), _native_build, _picks(2, 3, 4), held_out=True, most=fractions.MOST,
            read_aloud=True,
        ),
        Template(
            Mode.NAME_QUARTER, 2, Mechanic.SELECT_ONE, "What part: quarters", "See a shape and say whether a quarter of it is shaded",
            (("maths.fractions.quarter_shape", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=fractions.MOST, read_aloud=True,
        ),
        Template(
            Mode.HALF_COUNT, 1, Mechanic.SELECT_ONE, "Half of: how many", "See some pictures and find how many half of them is",
            (("maths.fractions.half_amount", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=fractions.MOST,
        ),
        Template(
            Mode.QUARTER_COUNT, 1, Mechanic.SELECT_ONE, "A quarter of: how many", "See some pictures and find how many a quarter of them is",
            (("maths.fractions.quarter_amount", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=fractions.MOST,
        ),
        Template(
            Mode.SHARE_COUNT, 1, Mechanic.SELECT_ONE, "Fair share: how many", "Share some pictures between plates and find how many on each",
            (("maths.patterns.equal_sharing", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=fractions.MOST,
        ),
        # The kinds drawing from the picture pool are at version 3: two pictures left it and pictures took titles.
        # More and fewer, bonds, doubles, odd and even, adding and taking away (0.36.0, packs/maths-number.toml version 4,
        # kinds/calculation.py): each starts with pictures and moves to numerals by step (`top`, the module's constants).
        Template(
            Mode.MORE_FEWER, 1, Mechanic.SELECT_ONE, "More or fewer", "Find the group with more, or with fewer",
            (("maths.comparison.more_fewer", P),), _native_build,
            _steps((2, "more, to 5", calculation.MORE_TO_5), (3, "more, to 5", calculation.MORE_TO_5),
                   (3, "more or fewer, to 10", calculation.BOTH_TO_10), (3, "one group spread out", calculation.SPREAD)),
            most=calculation.GROUPS,
        ),
        Template(
            Mode.BONDS_5, 4, Mechanic.SELECT_ONE, "Bonds to 5", "See part of a number to 5 and find the other part",
            (("maths.composition.bonds_to_5", P),), _native_build,
            _aided(_steps((3, "a spot for each one missing", calculation.WITH_SLOTS), (4, "a spot for each one missing", calculation.WITH_SLOTS),
                   (4, "the part alone", calculation.NO_SLOTS)), until=2),
            most=calculation.MOST, hover=True,
        ),
        Template(
            Mode.BONDS_10, 4, Mechanic.SELECT_ONE, "Bonds to 10", "See part of a number to 10 and find the other part",
            (("maths.composition.bonds_to_10", P),), _native_build,
            _aided(_steps((3, "a spot for each one missing", calculation.WITH_SLOTS), (4, "a spot for each one missing", calculation.WITH_SLOTS),
                   (4, "the part alone", calculation.NO_SLOTS)), until=2),
            most=calculation.MOST, hover=True,
        ),
        Template(
            Mode.DOUBLES, 4, Mechanic.SELECT_ONE, "Doubles", "Find double a number",
            (("maths.composition.doubles", P),), _native_build,
            _aided(_steps((3, "two groups, to 5 + 5", calculation.DOUBLE_PICTURES), (4, "two groups, to 5 + 5", calculation.DOUBLE_PICTURES),
                   (4, "numerals, to 5 + 5", calculation.DOUBLE_NUMERALS), (4, "numerals, to 10 + 10", calculation.DOUBLE_TO_20)), until=2),
            most=calculation.MOST, hover=True,
        ),
        Template(
            Mode.ODD_EVEN, 3, Mechanic.SELECT_ONE, "Odd or even", "See a number and say whether it is odd or even",
            (("maths.patterns.odd_even", P),), _native_build,
            _steps((2, "in pairs, to 6", calculation.PAIRS_TO_6), (2, "in pairs, to 10", calculation.PAIRS_TO_10),
                   (2, "the numeral alone, to 20", calculation.NUMERAL_TO_20)),
            most=2, read_aloud=True,
        ),
        Template(
            Mode.ADD, 4, Mechanic.SELECT_ONE, "Add", "Add two numbers, with pictures and then without",
            (("maths.calculation.add", P),), _native_build,
            _aided(_steps((3, "pictures, to 5", calculation.PICTURES_TO_5), (4, "pictures, to 10", calculation.PICTURES_TO_10),
                   (4, "numerals, to 10", calculation.NUMERALS_TO_10), (4, "numerals, to 20", calculation.NUMERALS_TO_20)), until=2),
            most=calculation.MOST, hover=True,
        ),
        Template(
            Mode.TAKE_AWAY, 4, Mechanic.SELECT_ONE, "Take away", "Take one number from another, with pictures and then without",
            (("maths.calculation.subtract", P),), _native_build,
            _aided(_steps((3, "pictures, to 5", calculation.PICTURES_TO_5), (4, "pictures, to 10", calculation.PICTURES_TO_10),
                   (4, "numerals, to 10", calculation.NUMERALS_TO_10), (4, "numerals, to 20", calculation.NUMERALS_TO_20)), until=2),
            most=calculation.MOST, hover=True,
        ),
        # The same skills the other way (0.36.0): two kinds of thing compared; the pair that makes a number; the number
        # a double was made from; the even (or odd) number among the others; the missing number in a sum.
        Template(
            Mode.MORE_OR_SAME, 1, Mechanic.SELECT_ONE, "More, fewer or the same", "See two kinds of thing and say which has more, or the same",
            (("maths.comparison.more_fewer", P),), _native_build, (Level(3, "3 to pick from"),),
            held_out=True, most=3, read_aloud=True,
        ),
        Template(
            Mode.PAIRS_5, 1, Mechanic.SELECT_ONE, "Pairs to 5", "Find the two numbers that make 5",
            (("maths.composition.bonds_to_5", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=calculation.MOST,
        ),
        Template(
            Mode.PAIRS_10, 1, Mechanic.SELECT_ONE, "Pairs to 10", "Find the two numbers that make 10",
            (("maths.composition.bonds_to_10", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=calculation.MOST,
        ),
        Template(
            Mode.DOUBLE_WHAT, 3, Mechanic.SELECT_ONE, "Double what?", "See a double and find the number it was made from",
            (("maths.composition.doubles", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=calculation.MOST,
        ),
        Template(
            Mode.FIND_EVEN, 1, Mechanic.SELECT_ONE, "Find the even number", "Find the even number, or the odd one, among others",
            (("maths.patterns.odd_even", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=calculation.MOST,
        ),
        Template(
            Mode.ADD_MISSING, 1, Mechanic.SELECT_ONE, "Missing number: add", "Find the number missing from a sum",
            (("maths.calculation.add", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=calculation.MOST,
        ),
        Template(
            Mode.TAKE_MISSING, 1, Mechanic.SELECT_ONE, "Missing number: take away", "Find the number missing from a take away",
            (("maths.calculation.subtract", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=calculation.MOST,
        ),
        # Counting on to 100, in 2s, 5s and 10s, and number words (0.37.0, the third Year 1 strand of
        # docs/curriculum-year1.md, kinds/counting.py): a run with a gap, as Missing number, past 20 and then in steps;
        # a number's word read among others.
        Template(
            Mode.COUNT_ON, 1, Mechanic.FILL_MISSING, "Count on", "Find the number missing from a run, to 100 and back",
            (("maths.verbal_count.decades", P), ("maths.verbal_count.forwards", S), ("maths.numerals.recognise", C)),
            _native_build,
            _steps((3, "across a ten, to 30", counting.ON_TO_30), (4, "across a ten, to 100", counting.ON_TO_100),
                   (4, "counting back, to 100", counting.BACK_TO_100), (4, "the ten missing, either way", counting.THE_TEN)),
            most=counting.MOST,
        ),
        Template(
            Mode.COUNT_STEPS, 1, Mechanic.FILL_MISSING, "Count in steps", "Find the number missing from a count in 2s, 5s or 10s",
            (("maths.verbal_count.steps", P), ("maths.numerals.recognise", C)), _native_build,
            _steps((3, "in 10s", counting.TENS), (4, "in 2s, to 20", counting.TWOS), (4, "in 5s, to 50", counting.FIVES),
                   (4, "in 2s, 5s or 10s, forwards or back", counting.ANY_STEP)),
            most=counting.MOST,
        ),
        Template(
            Mode.NUMBER_WORDS, 1, Mechanic.SELECT_ONE, "Number words", "See a number and find its word",
            (("maths.numerals.words", P), ("maths.numerals.recognise", C)), _native_build,
            _steps((3, "to 10", counting.WORDS_TO_10), (4, "to 10", counting.WORDS_TO_10), (4, "to 20", counting.WORDS_TO_20),
                   (4, "to 20, beside the -ty words", counting.TEEN_OR_TY)),
            most=counting.MOST,
        ),
        # The same skills the other way (0.37.0): the number just after or before; groups counted in steps; a word read
        # and its numeral found.
        Template(
            Mode.NEXT_NUMBER, 1, Mechanic.SELECT_ONE, "What comes next", "Find the number just after or just before another, to 100",
            (("maths.verbal_count.decades", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=counting.MOST,
        ),
        Template(
            Mode.COUNT_GROUPS, 1, Mechanic.SELECT_ONE, "Count the groups", "See groups of 2, 5 or 10 and find how many in all",
            (("maths.verbal_count.steps", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=counting.MOST,
        ),
        Template(
            Mode.WORD_TO_NUMBER, 1, Mechanic.SELECT_ONE, "Word to number", "Read a number word and find its numeral",
            (("maths.numerals.words", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=counting.MOST,
        ),
        # Hearing and reading words (0.42.0, the fourth Year 1 strand of docs/curriculum-year1.md, kinds/phonics.py):
        # sounds blended by ear, rhymes, the sounds in a word counted, a written word read, tricky words found.
        Template(
            Mode.BLEND_CONTINUOUS, 2, Mechanic.AUDIO_RESPOND, "Blend the sounds", "Hear a word's sounds run together and tap its picture",
            (("literacy.phonemic.blend_continuous", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "sounds run together, 60% overlap", phonics.BLEND_RUN), (3, "70% overlap", phonics.BLEND_EASY),
                   (3, "85% overlap, one starting the same", phonics.BLEND_LOOSE), (4, "sounds touching, two letters for a sound", phonics.BLEND_JOINED),
                   (4, "a gap between sounds, any word", phonics.BLEND_APART)),
            most=phonics.MOST,
        ),
        Template(
            Mode.ONSET_RIME, 2, Mechanic.AUDIO_RESPOND, "Two bits", "Hear a word in two bits, its first sound and the rest, and tap its picture",
            (("literacy.phonemic.blend_onset_rime", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "none starting or ending the same", phonics.BITS_APART),
                   (3, "one that rhymes", phonics.BITS_RHYME),
                   (3, "one that rhymes, one starting the same", phonics.BITS_BOTH), (4, "one that rhymes, one starting the same", phonics.BITS_BOTH)),
            most=phonics.MOST,
        ),
        Template(
            Mode.SOUND_TALK, 2, Mechanic.AUDIO_RESPOND, "Sound talk", "Hear a word's sounds one by one and tap its picture",
            (("literacy.phonemic.blend_oral", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "three sounds, each starting differently", phonics.APART),
                   (3, "three sounds, one starting the same", phonics.SAME_START),
                   (3, "words with a two-letter sound, such as ring or rain", phonics.DIGRAPHS),
                   (4, "any picture word: mostly three sounds, a few of four or five", phonics.ANY_WORD)),
            most=phonics.MOST,
        ),
        Template(
            Mode.WHICH_WORD, 2, Mechanic.AUDIO_RESPOND, "Which word", "Hear a word and tap its picture beside one a sound apart",
            (("literacy.phonemic.minimal_pairs", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "pairs that differ in the first sound", phonics.FIRST_SOUND),
                   (3, "pairs that differ in any sound", phonics.ANY_SOUND), (4, "pairs that differ in any sound", phonics.ANY_SOUND)),
            most=phonics.MOST,
        ),
        Template(
            Mode.SOUND_POSITION, 2, Mechanic.AUDIO_RESPOND, "Last and middle sound", "Hear a sound and tap the word that ends or has it in the middle",
            (("literacy.phonemic.sound_positions", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "the last sound", phonics.LAST), (3, "the last sound, one starting with it", phonics.LAST_TRAP),
                   (3, "the middle sound", phonics.MIDDLE), (4, "the last or the middle sound", phonics.EITHER)),
            most=phonics.MOST,
        ),
        Template(
            Mode.BEATS, 2, Mechanic.SELECT_ONE, "Beats", "Hear a word and tap how many beats it has",
            (("literacy.phonological.syllables", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "one or two beats", phonics.ONE_OR_TWO), (3, "up to three beats", phonics.UP_TO_THREE),
                   (3, "up to three beats", phonics.UP_TO_THREE), (4, "up to four beats", phonics.UP_TO_FOUR)),
            most=phonics.MOST,
        ),
        Template(
            Mode.CHANGE_SOUND, 3, Mechanic.AUDIO_RESPOND, "Change a sound", "Hear a word with one sound changed and tap its picture",
            (("literacy.phonemic.phoneme_manipulation", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "the first sound changes", phonics.CHANGE_FIRST), (3, "the first sound changes", phonics.CHANGE_FIRST),
                   (3, "any one sound changes", phonics.CHANGE_ANY), (4, "any one sound changes", phonics.CHANGE_ANY)),
            most=phonics.MOST,
        ),
        Template(
            Mode.CAPITAL_SOUND, 1, Mechanic.AUDIO_RESPOND, "Capital sound", "Hear a sound and tap the capital letter that makes it",
            (("literacy.gpc.sound_from_capital", P),), _native_build,
            _steps((2, "any capital beside it", phonics.CAPITAL_ANY), (3, "any capitals beside it", phonics.CAPITAL_ANY),
                   (3, "capitals that look like it", phonics.CAPITAL_LOOKS), (4, "capitals that look like it", phonics.CAPITAL_LOOKS)),
            most=phonics.MOST,
        ),
        Template(
            Mode.DOUBLE_LETTERS, 1, Mechanic.AUDIO_RESPOND, "Double letters", "Hear a sound and tap the two letters that make it",
            (("literacy.gpc.double_letters", P),), _native_build,
            _steps((2, "other double letters beside it", phonics.DOUBLES_ONLY), (3, "other double letters beside it", phonics.DOUBLES_ONLY),
                   (4, "other double letters beside it", phonics.DOUBLES_ONLY), (3, "sh, ch and th beside it too", phonics.DOUBLES_AND_DIGRAPHS), (4, "sh, ch and th beside it too", phonics.DOUBLES_AND_DIGRAPHS)),
            most=phonics.MOST,
        ),
        Template(
            Mode.ROBOT_CAPITAL, 1, Mechanic.AUDIO_RESPOND, "Robot capital", "See a capital letter, hear a robot say its sound and say if it is right",
            (("literacy.gpc.sound_from_capital", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.DOUBLE_COUNT, 2, Mechanic.SELECT_ONE, "Double letters to sounds", "See two letters and say how many sounds they make",
            (("literacy.gpc.double_letters", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.LETTER_NAME, 1, Mechanic.AUDIO_RESPOND, "Letter name", "Hear a letter's name and tap the letter",
            (("literacy.letters.names", P),), _native_build,
            _steps((2, "small letters", phonics.NAME_SMALL), (3, "small letters", phonics.NAME_SMALL),
                   (3, "capital letters", phonics.NAME_CAPITAL), (4, "capital letters", phonics.NAME_CAPITAL),
                   (4, "letters that look alike", phonics.NAME_LOOKS)),
            most=phonics.MOST,
        ),
        Template(
            Mode.NEXT_LETTER, 1, Mechanic.SELECT_ONE, "Next letter", "Find the letter missing from a run of the alphabet",
            (("literacy.letters.alphabet_order", P),), _native_build,
            _steps((2, "the letter after", phonics.ALPHA_AFTER), (3, "the letter after", phonics.ALPHA_AFTER),
                   (3, "the letter before too", phonics.ALPHA_BEFORE), (4, "the letter before too", phonics.ALPHA_BEFORE),
                   (4, "the letter in the middle too", phonics.ALPHA_BETWEEN)),
            most=phonics.MOST,
        ),
        Template(
            Mode.ROBOT_LETTER_NAME, 1, Mechanic.AUDIO_RESPOND, "Robot letter name", "See a letter, hear a robot say its name and say if it is right",
            (("literacy.letters.names", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_ALPHABET, 1, Mechanic.SELECT_ONE, "Robot alphabet", "Hear a robot say which letter comes next and say if it is right",
            (("literacy.letters.alphabet_order", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.READ_CLUSTER, 3, Mechanic.SELECT_ONE, "Read a cluster word", "Read a word with two consonants together and tap its picture",
            (("literacy.decoding.clusters", P), ("literacy.gpc.sound_from_grapheme", S)), _native_build,
            _steps((2, "a cluster at the start", phase4.AT_START), (3, "a cluster at the start", phase4.AT_START),
                   (3, "a cluster at the end too", phase4.AT_START_OR_END), (4, "a cluster at the end too", phase4.AT_START_OR_END)),
            most=phonics.MOST,
        ),
        Template(
            Mode.CLUSTER_WORD_FOR_PICTURE, 2, Mechanic.SELECT_ONE, "Cluster word for the picture", "See a picture and tap its written word, one with two consonants together",
            (("literacy.decoding.clusters", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=phonics.MOST,
        ),
        Template(
            Mode.COUNT_CLUSTER_SOUNDS, 2, Mechanic.SELECT_ONE, "Count the cluster sounds", "Hear a word with two consonants together and tap how many sounds it has",
            (("literacy.phonemic.segment_clusters_oral", P), ("literacy.phonemic.segment_oral", S)), _native_build,
            _steps((2, "a cluster at the start", phase4.AT_START), (3, "a cluster at the start", phase4.AT_START),
                   (3, "a cluster at the end too", phase4.AT_START_OR_END), (4, "a cluster at the end too", phase4.AT_START_OR_END)),
            most=phonics.MOST,
        ),
        Template(
            Mode.CLUSTER_SOUNDS_PICTURE, 3, Mechanic.SELECT_ONE, "Cluster sounds to picture", "Find the picture whose word has so many sounds",
            (("literacy.phonemic.segment_clusters_oral", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=phonics.MOST,
        ),
        Template(
            Mode.READ_LONG_WORD, 3, Mechanic.SELECT_ONE, "Read a long word", "Read a word of two syllables and tap its picture",
            (("literacy.decoding.polysyllabic", P), ("literacy.decoding.blend_words", S)), _native_build,
            _steps((2, "the syllables shown apart", phase4.APART), (3, "the syllables shown apart", phase4.APART),
                   (3, "the whole word", phase4.PLAIN), (4, "the whole word", phase4.PLAIN)),
            most=phonics.MOST,
        ),
        Template(
            Mode.LONG_WORD_FOR_PICTURE, 2, Mechanic.SELECT_ONE, "Long word for the picture", "See a picture and tap its written word, one of two syllables",
            (("literacy.decoding.polysyllabic", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=phonics.MOST,
        ),
        Template(
            Mode.SPELL_WORD, 1, Mechanic.SEQUENCE, "Spell the word", "Hear a word and put its letters in order, one for each sound",
            (("literacy.spelling.build_words", P),), _native_build,
            (Level(3, "a word of three sounds", spelling.SOUNDS_3), Level(4, "a word of four sounds", spelling.SOUNDS_4),
             Level(4, "four sounds, the word only said", spelling.SOUNDS_4, heard=True),
             Level(5, "five or more sounds, the word only said", spelling.SOUNDS_5, heard=True)),
        ),
        Template(
            Mode.SPELLED_RIGHT, 2, Mechanic.SELECT_ONE, "Spelled right", "See a picture and tap the right spelling of its word",
            (("literacy.spelling.build_words", P),), _native_build, _picks(2, 3, 4), held_out=True, most=phonics.MOST,
        ),
        Template(
            Mode.BOOK_PARTS, 2, Mechanic.SELECT_ONE, "Parts of a book", "Name the part of a book that is highlighted, and which way the words go",
            (("literacy.letters.print_concepts", P),), _native_build,
            _steps((2, "the front, back and spine", print_concepts.BOOK_COVER), (3, "the front, back and spine", print_concepts.BOOK_COVER),
                   (3, "a word, a letter or a full stop", print_concepts.BOOK_TEXT), (2, "which way the words go", print_concepts.BOOK_WAY)),
            most=3,
        ),
        Template(
            Mode.ROBOT_BOOK, 2, Mechanic.SELECT_ONE, "Robot book", "See a highlighted part of a book, hear a robot name it and say if it is right",
            (("literacy.letters.print_concepts", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.DIGRAPH_SOUNDS, 1, Mechanic.AUDIO_RESPOND, "Digraph sounds", "Hear a sound and tap the letters ch, sh, th or ng that make it",
            (("literacy.gpc.consonant_digraphs", P),), _native_build,
            _steps((2, "other groups' letters beside it", phonics.GROUP_APART), (3, "other groups' letters beside it", phonics.GROUP_APART),
                   (3, "its own group's letters beside it", phonics.GROUP_OWN), (4, "its own group's letters beside it", phonics.GROUP_OWN)),
            most=phonics.MOST,
        ),
        Template(
            Mode.LONG_VOWEL_SOUNDS, 1, Mechanic.AUDIO_RESPOND, "Long vowel sounds", "Hear a sound and tap the letters ai, ee, igh, oa or oo that make it",
            (("literacy.gpc.long_vowel_digraphs", P),), _native_build,
            _steps((2, "other groups' letters beside it", phonics.GROUP_APART), (3, "other groups' letters beside it", phonics.GROUP_APART),
                   (3, "its own group's letters beside it", phonics.GROUP_OWN), (4, "its own group's letters beside it", phonics.GROUP_OWN)),
            most=phonics.MOST,
        ),
        Template(
            Mode.R_VOWEL_SOUNDS, 2, Mechanic.AUDIO_RESPOND, "ar or ur sounds", "Hear a sound and tap the letters ar, or or ur that make it",
            (("literacy.gpc.r_controlled", P),), _native_build,
            _steps((2, "other groups' letters beside it", phonics.GROUP_APART), (3, "other groups' letters beside it", phonics.GROUP_APART),
                   (3, "its own group's letters beside it", phonics.GROUP_OWN), (4, "its own group's letters beside it", phonics.GROUP_OWN)),
            most=phonics.MOST,
        ),
        Template(
            Mode.DIPHTHONG_SOUNDS, 1, Mechanic.AUDIO_RESPOND, "ow and oi sounds", "Hear a sound and tap the letters ow or oi that make it",
            (("literacy.gpc.diphthongs", P),), _native_build,
            _steps((2, "other groups' letters beside it", phonics.GROUP_APART), (3, "other groups' letters beside it", phonics.GROUP_APART),
                   (3, "its own group's letters beside it", phonics.GROUP_OWN), (4, "its own group's letters beside it", phonics.GROUP_OWN)),
            most=phonics.MOST,
        ),
        Template(
            Mode.CENTRING_SOUNDS, 2, Mechanic.AUDIO_RESPOND, "ear air ure sounds", "Hear a sound and tap the letters ear, air or ure that make it",
            (("literacy.gpc.centring_vowels", P),), _native_build,
            _steps((2, "other groups' letters beside it", phonics.GROUP_APART), (3, "other groups' letters beside it", phonics.GROUP_APART),
                   (3, "its own group's letters beside it", phonics.GROUP_OWN), (4, "its own group's letters beside it", phonics.GROUP_OWN)),
            most=phonics.MOST,
        ),
        Template(
            Mode.WORD_WITH_LETTERS, 2, Mechanic.SELECT_ONE, "Letters in a word", "See letters and tap the picture whose word has them in it",
            (("literacy.gpc.word_with_grapheme", P), ("language.vocabulary.receptive", C)), _native_build,
            _picks(2, 3, 4), most=phonics.MOST,
        ),
        Template(
            Mode.TWO_SOUNDS_LETTERS, 2, Mechanic.AUDIO_RESPOND, "Two sounds, one letter", "Hear two sounds and tap the letters that make both",
            (("literacy.gpc.x_qu_two_sounds", P),), _native_build, _picks(2, 3, 4), most=phonics.MOST,
        ),
        Template(
            Mode.ROBOT_DIGRAPH, 1, Mechanic.AUDIO_RESPOND, "Robot digraph", "See ch, sh, th or ng, hear a robot say its sound and say if it is right",
            (("literacy.gpc.consonant_digraphs", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_VOWEL_LETTERS, 1, Mechanic.AUDIO_RESPOND, "Robot vowel letters", "See ai, ee, igh, oa or oo, hear a robot say its sound and say if it is right",
            (("literacy.gpc.long_vowel_digraphs", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_R_LETTERS, 1, Mechanic.AUDIO_RESPOND, "Robot ar or ur", "See ar, or or ur, hear a robot say its sound and say if it is right",
            (("literacy.gpc.r_controlled", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_DIPHTHONG, 1, Mechanic.AUDIO_RESPOND, "Robot ow and oi", "See ow or oi, hear a robot say its sound and say if it is right",
            (("literacy.gpc.diphthongs", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_CENTRING, 1, Mechanic.AUDIO_RESPOND, "Robot ear air ure", "See ear, air or ure, hear a robot say its sound and say if it is right",
            (("literacy.gpc.centring_vowels", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_WORD_WITH, 1, Mechanic.AUDIO_RESPOND, "Robot letters in a word", "See letters and a picture, hear a robot say the word has them in it and say if it is right",
            (("literacy.gpc.word_with_grapheme", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_TWO_SOUNDS, 1, Mechanic.AUDIO_RESPOND, "Robot two sounds", "See x or qu, hear a robot say its two sounds and say if it is right",
            (("literacy.gpc.x_qu_two_sounds", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.RHYME, 2, Mechanic.SELECT_ONE, "Rhyme", "Hear a word and tap the picture that rhymes with it",
            (("literacy.phonological.rhyme", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "none starting the same", phonics.RHYME_APART), (3, "none starting the same", phonics.RHYME_APART),
                   (3, "one starting the same", phonics.RHYME_START), (4, "one with the same vowel too", phonics.RHYME_VOWEL)),
            most=phonics.MOST,
        ),
        Template(
            Mode.COUNT_SOUNDS, 2, Mechanic.SELECT_ONE, "Count the sounds", "Hear a word and tap how many sounds it has",
            (("literacy.phonemic.segment_oral", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "two or three sounds", phonics.ONE_LETTER_EACH), (3, "two or three sounds", phonics.ONE_LETTER_EACH),
                   (3, "two letters for a sound", phonics.TWO_LETTER_SOUNDS), (4, "up to five sounds", phonics.LONGER)),
            most=phonics.MOST,
        ),
        Template(
            Mode.READ_WORD, 2, Mechanic.SELECT_ONE, "Read the word", "Read a written word and tap its picture",
            (("literacy.decoding.blend_words", P), ("literacy.gpc.sound_from_grapheme", S)), _native_build,
            _steps((2, "three letters, each starting differently", phonics.APART),
                   (3, "three letters, one starting the same", phonics.SAME_START),
                   (3, "two letters for a sound", phonics.DIGRAPHS), (4, "any word, longer ones too", phonics.ANY_WORD)),
            most=phonics.MOST,
        ),
        Template(
            Mode.TRICKY_WORDS, 1, Mechanic.AUDIO_RESPOND, "Tricky words", "Hear a word you cannot sound out and tap it",
            (("literacy.word_recognition.exception_words", P),), _native_build,
            _steps((2, "the first six", phonics.PHASE_2), (3, "and twelve more", phonics.PHASE_3),
                   (3, "and fourteen more", phonics.PHASE_4), (4, "the Year 1 list, beside words spelt alike", phonics.YEAR_1)),
            most=phonics.MOST,
        ),
        # The same skills the other way (0.42.0): a robot's sounds checked; the one that does not rhyme; the picture
        # with so many sounds; a picture's word read among others; a tricky word missing from a sentence.
        Template(
            Mode.ROBOT_TALK, 2, Mechanic.AUDIO_RESPOND, "Robot talk", "See a picture, hear a robot say its sounds and say if it is right",
            (("literacy.phonemic.blend_oral", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_BITS, 4, Mechanic.AUDIO_RESPOND, "Robot bits", "See a picture, hear a robot say its first sound and the rest and say if it is right",
            (("literacy.phonemic.blend_onset_rime", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.SAME_DIFFERENT, 1, Mechanic.AUDIO_RESPOND, "Same or different", "Hear two words and say if they are the same or a sound apart",
            (("literacy.phonemic.minimal_pairs", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_BLEND, 3, Mechanic.AUDIO_RESPOND, "Robot blend", "See a picture, hear a robot run its sounds together and say if it is right",
            (("literacy.phonemic.blend_continuous", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ROBOT_END, 1, Mechanic.AUDIO_RESPOND, "Robot ending", "See a picture, hear a robot say what its word ends with and say if it is right",
            (("literacy.phonemic.sound_positions", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.BEATS_PICTURE, 2, Mechanic.SELECT_ONE, "Beats to picture", "Find the picture whose word has so many beats",
            (("literacy.phonological.syllables", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=phonics.MOST,
        ),
        Template(
            Mode.ROBOT_CHANGE, 1, Mechanic.AUDIO_RESPOND, "Robot change", "Hear a robot change a sound in a word and say if it made the right word",
            (("literacy.phonemic.phoneme_manipulation", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        Template(
            Mode.ODD_RHYME, 1, Mechanic.SELECT_ONE, "Odd one out", "Tap the picture that does not rhyme with the others",
            (("literacy.phonological.rhyme", P),), _native_build, _picks(2, 3), held_out=True,
            most=phonics.ODD_MOST,
        ),
        Template(
            Mode.SOUNDS_PICTURE, 2, Mechanic.SELECT_ONE, "Sounds to picture", "Find the picture whose word has so many sounds",
            (("literacy.phonemic.segment_oral", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=phonics.MOST,
        ),
        Template(
            Mode.WORD_FOR_PICTURE, 2, Mechanic.SELECT_ONE, "Word for the picture", "See a picture and tap its written word",
            (("literacy.decoding.blend_words", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=phonics.MOST,
        ),
        Template(
            Mode.MISSING_WORD, 1, Mechanic.SELECT_ONE, "Missing word", "Hear a sentence and tap the tricky word missing from it",
            (("literacy.word_recognition.exception_words", P),), _native_build, _picks(2, 3, 4),
            held_out=True, most=phonics.MOST,
        ),
        # Measures, money, 3-D shapes and turns (0.44.0, the fifth Year 1 strand of docs/curriculum-year1.md,
        # kinds/measures.py, packs/measures.toml): every picture drawn by strata-react, never a photo.
        Template(
            Mode.LONGER, 1, Mechanic.SELECT_ONE, "Longer and taller", "Find the longest, shortest or tallest",
            (("maths.measures.compare_length", P),), _native_build,
            _steps((2, "far apart, the longer", measures.LONG_FAR), (3, "the longest or shortest", measures.LONG_SHORT),
                   (3, "stood up, the tallest or shortest", measures.TALL), (4, "cubes one apart", measures.CUBES_CLOSE)),
            most=measures.MOST,
        ),
        Template(
            Mode.HEAVIER, 1, Mechanic.SELECT_ONE, "Heavier", "See a balance and find which is heavier or lighter",
            (("maths.measures.compare_mass", P), ("language.vocabulary.receptive", C)), _native_build,
            _steps((2, "the heavy thing the big one", measures.HEAVY_PLAIN), (2, "heavier or lighter", measures.HEAVY_LIGHTER),
                   (2, "a big light thing against a small heavy one", measures.HEAVY_SURPRISE),
                   (3, "or the same", measures.HEAVY_LEVEL)),
            most=measures.BALANCE_MOST,
        ),
        Template(
            Mode.FULLER, 1, Mechanic.SELECT_ONE, "Full and empty", "Find the full, empty or half-full glass",
            (("maths.measures.compare_capacity", P),), _native_build,
            _steps((2, "full or empty", measures.FULL_EMPTY), (3, "full or empty", measures.FULL_AMONG),
                   (3, "half full", measures.HALF_FULL), (4, "the most or least water", measures.MOST_WATER)),
            most=measures.MOST,
        ),
        Template(
            Mode.FIND_COIN, 1, Mechanic.SELECT_ONE, "Find the coin", "Find the named coin or note",
            (("maths.money.coins", P), ("maths.numerals.recognise", C)), _native_build,
            _steps((2, "coins of different metals", measures.COIN_METALS), (3, "any coins", measures.COIN_ANY),
                   (4, "coins that look alike", measures.COIN_ALIKE), (4, "pence beside pounds, and notes", measures.COIN_POUNDS)),
            most=measures.MOST,
        ),
        Template(
            Mode.WORTH_MORE, 1, Mechanic.SELECT_ONE, "Worth more", "Find the coin or note worth more",
            (("maths.money.coin_value", P), ("maths.money.coins", S)), _native_build,
            _steps((2, "the bigger coin worth more", measures.WORTH_BIG), (2, "any two coins", measures.WORTH_ANY),
                   (2, "the bigger coin worth less", measures.WORTH_SMALLER), (4, "the most, notes too", measures.WORTH_MOST)),
            most=measures.MOST,
        ),
        Template(
            Mode.SHAPES_3D, 1, Mechanic.SELECT_ONE, "3-D shapes", "Find the named 3-D shape",
            (("maths.geometry.name_3d", P),), _native_build,
            _steps((2, "cube, sphere, cylinder and cone", measures.SOLID_FIRST), (3, "cube, sphere, cylinder and cone", measures.SOLID_FIRST),
                   (3, "every shape beside its look-alike", measures.SOLID_ALL), (4, "beside the flat shape of a face", measures.SOLID_FLAT)),
            most=measures.MOST,
        ),
        Template(
            Mode.TURNS, 2, Mechanic.SELECT_ONE, "Turns", "See an arrow turn and find where it points",
            (("maths.geometry.turns", P), ("maths.geometry.position.quarter_half_turns", S)), _native_build,
            _aided(_steps((2, "half turns", measures.TURN_HALF), (3, "half and whole turns", measures.TURN_WHOLE),
                   (3, "quarter turns clockwise", measures.TURN_QUARTER), (4, "quarter turns either way", measures.TURN_EITHER),
                   (4, "three-quarter turns too", measures.TURN_THREE)), until=3),
            most=measures.MOST, hover=True,
        ),
        # The same skills the other way (0.44.0): cubes counted, a sentence's balance found, a glass or a coin or a
        # shape or a turn named in words read aloud, and values compared with no coins drawn.
        Template(
            Mode.HOW_MANY_CUBES, 1, Mechanic.SELECT_ONE, "How many cubes", "See a row or tower of cubes and find how long it is",
            (("maths.measures.compare_length", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=measures.MOST,
        ),
        Template(
            Mode.WHICH_BALANCE, 1, Mechanic.SELECT_ONE, "Which balance", "Hear which is heavier and find the balance that shows it",
            (("maths.measures.compare_mass", P),), _native_build, _picks(2, 3), held_out=True,
            most=measures.BALANCE_MOST,
        ),
        Template(
            Mode.HOW_FULL, 1, Mechanic.SELECT_ONE, "How full", "See a glass and say how full it is",
            (("maths.measures.compare_capacity", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=measures.MOST, read_aloud=True,
        ),
        Template(
            Mode.NAME_COIN, 1, Mechanic.SELECT_ONE, "Name the coin", "See a coin or note and find its value",
            (("maths.money.coins", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=measures.MOST, read_aloud=True,
        ),
        Template(
            Mode.MORE_PENCE, 1, Mechanic.SELECT_ONE, "More pence", "Hear some amounts and find the one worth the most",
            (("maths.money.coin_value", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=measures.MOST, read_aloud=True,
        ),
        Template(
            Mode.NAME_SHAPE_3D, 1, Mechanic.SELECT_ONE, "Name the shape", "See a 3-D shape and find its name",
            (("maths.geometry.name_3d", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=measures.MOST, read_aloud=True,
        ),
        Template(
            Mode.NAME_TURN, 1, Mechanic.SELECT_ONE, "Name the turn", "See an arrow turn and find the name of the turn",
            (("maths.geometry.turns", P), ("maths.geometry.position.quarter_half_turns", S)), _native_build, _picks(2, 3, 4), held_out=True,
            most=measures.MOST, read_aloud=True,
        ),
        # Counting pictures with structure (0.53.0, kinds/structured.py): a ten frame and a rekenrek show a number as
        # fives and ones, a number bond shows the part left to find. Numerals to pick from, as the other number kinds.
        Template(
            Mode.TEN_FRAME, 1, Mechanic.SELECT_ONE, "Ten frame: how many", "See counters on a ten frame and find how many",
            (("maths.counting.objects", P),), _native_build,
            _steps((2, "to 10", structured.TEN_FRAME_TO_10), (3, "to 10", structured.TEN_FRAME_TO_10),
                   (3, "to 20", structured.TEN_FRAME_TO_20), (4, "to 20", structured.TEN_FRAME_TO_20)),
            most=structured.MOST,
        ),
        Template(
            Mode.REKENREK, 3, Mechanic.SELECT_ONE, "Rekenrek: how many", "See beads slid along a rekenrek and find how many",
            (("maths.counting.objects", P),), _native_build,  # counting beads shows no bond: no missing part is asked
            _steps((2, "to 10", structured.REKENREK_TO_10), (3, "to 10", structured.REKENREK_TO_10),
                   (3, "to 20", structured.REKENREK_TO_20), (4, "to 20", structured.REKENREK_TO_20)),
            most=structured.MOST,
        ),
        Template(
            Mode.NUMBER_BOND, 1, Mechanic.SELECT_ONE, "Number bond: the missing part",
            "See a whole and one part in a bond and find the empty part",
            (("maths.composition.bonds_to_10", P),), _native_build,
            _steps((2, "to 5", structured.BOND_TO_5), (3, "to 10", structured.BOND_TO_10),
                   (4, "to 20", structured.BOND_TO_20)),
            most=structured.MOST,
        ),
        # Position and direction on a row of pictures (0.55.0, kinds/position.py): where a thing is, left and right, and
        # a frog's hops. The row is the big picture; the tiles are its pictures.
        Template(
            Mode.NEXT_TO, 2, Mechanic.SELECT_ONE, "Next to", "See a row of pictures and find the one between or next to another",
            (("maths.geometry.position_words", P),), _native_build,
            _steps((2, "between two", position.BETWEEN), (3, "between two", position.BETWEEN),
                   (3, "next to one of four", position.NEXT_TO), (4, "just left or right of one", position.NEXT_ON_SIDE)),
            most=position.MOST,
        ),
        Template(
            Mode.LEFT_RIGHT, 2, Mechanic.SELECT_ONE, "Left and right", "See a row of pictures and find the one on the left or the right",
            (("maths.geometry.left_right", P), ("maths.geometry.position_words", S)), _native_build,
            _steps((2, "the ends of three", position.ENDS_OF_THREE), (3, "the ends of three", position.ENDS_OF_THREE),
                   (4, "the ends of four", position.ENDS_OF_FOUR), (4, "left or right of a named one", position.BESIDE_NAMED)),
            most=position.MOST,
        ),
        Template(
            Mode.HOP, 1, Mechanic.SELECT_ONE, "Hops along a row", "See a frog hop along a row and find where it lands",
            (("maths.geometry.directed_moves", P), ("maths.geometry.left_right", S)), _native_build,
            _steps((2, "one hop right", position.HOP_ONE), (3, "one or two hops right", position.HOP_TWO),
                   (3, "up to three hops right", position.HOP_THREE), (4, "left or right", position.HOP_EITHER)),
            most=position.MOST,
        ),
        # The same three skills the other way (0.55.0): a picture's side said in words, which sentence about the row is
        # true, and where a frog started before it hopped.
        Template(
            Mode.NAME_PLACE, 1, Mechanic.SELECT_ONE, "Say where it is", "See a row and find in words where a picture is",
            (("maths.geometry.left_right", P),), _native_build, _picks(2, 3), held_out=True,
            most=3, read_aloud=True,
        ),
        Template(
            Mode.TRUE_SENTENCE, 1, Mechanic.SELECT_ONE, "Which is true", "See a row and find the true sentence about who is between",
            (("maths.geometry.position_words", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=position.MOST, read_aloud=True,
        ),
        Template(
            Mode.HOP_BACK, 1, Mechanic.SELECT_ONE, "Where did it start", "See where a frog landed and find where it started",
            (("maths.geometry.directed_moves", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=position.MOST,
        ),
        # Pictures of how a number or a count is made (0.57.0, kinds/charts.py and kinds/structured.py): a tally and a
        # pictogram to read, tens and ones as blocks, a dot on a number line, and equal groups.
        Template(
            Mode.TALLY_COUNT, 3, Mechanic.SELECT_ONE, "Count the tally", "See tally marks in bundles of five and find how many",
            (("maths.statistics.tally_charts", P),), _native_build,
            _steps((2, "to 10", charts.TALLY_TO_10), (3, "to 10", charts.TALLY_TO_10),
                   (3, "to 20", charts.TALLY_TO_20), (4, "to 30", charts.TALLY_TO_30)),
            most=charts.MOST,
        ),
        Template(
            Mode.PICTOGRAM_MOST, 1, Mechanic.SELECT_ONE, "Which has the most", "See a pictogram and find the row with the most or the fewest",
            (("maths.data.pictogram_one", P),), _native_build,
            _steps((2, "two rows, the most", charts.ASK_MOST), (3, "three rows, the most", charts.ASK_MOST),
                   (3, "three rows, the most or the fewest", charts.ASK_EITHER), (4, "four rows, the most or the fewest", charts.ASK_EITHER)),
            most=charts.MOST, read_aloud=True,
        ),
        Template(
            Mode.PICTOGRAM_READ, 1, Mechanic.SELECT_ONE, "Read the pictogram", "See a pictogram and find how many are in a row",
            (("maths.data.pictogram_scaled", P),), _native_build,
            _steps((2, "each picture one", charts.READ_TO_10), (3, "each picture one", charts.READ_TO_10),
                   (3, "each picture two", charts.READ_TO_20), (4, "each picture five", charts.READ_TO_50),
                   (4, "each picture ten", charts.READ_TO_100)),
            most=charts.MOST,
        ),
        Template(
            Mode.TENS_ONES, 1, Mechanic.SELECT_ONE, "Tens and ones", "See blocks of tens and ones and find how many",
            (("maths.place_value.tens_ones", P),), _native_build,
            _steps((2, "to 20", structured.BLOCKS_TO_20), (3, "to 20", structured.BLOCKS_TO_20),
                   (3, "to 50", structured.BLOCKS_TO_50), (4, "to 99", structured.BLOCKS_TO_99)),
            most=structured.MOST,
        ),
        Template(
            Mode.NUMBER_LINE, 1, Mechanic.SELECT_ONE, "Number line", "See a dot on a number line and find its number",
            (("maths.place_value.number_line", P),), _native_build,
            _steps((2, "to 10, every tick numbered", structured.LINE_TO_10), (3, "to 10, every tick numbered", structured.LINE_TO_10),
                   (3, "to 20, every fifth numbered", structured.LINE_TO_20), (4, "to 100, every tenth numbered", structured.LINE_TO_100)),
            most=structured.MOST,
        ),
        Template(
            Mode.GROUPS_OF, 2, Mechanic.SELECT_ONE, "Groups of", "See equal groups of dots and find how many in all",
            (("maths.groups.times_2_5_10", P),), _native_build,
            _steps((2, "groups of two to 10", structured.GROUPS_TO_10), (3, "groups of two to 10", structured.GROUPS_TO_10),
                   (3, "groups of two or five to 25", structured.GROUPS_TO_25), (4, "groups of two, five or ten to 50", structured.GROUPS_TO_50)),
            most=structured.MOST,
        ),
        # The same five skills the other way round (0.57.0), held out of practice: the numeral is given and a picture is
        # the answer, or the picture is gone and the sum is left.
        Template(
            Mode.BLOCKS_FOR_NUMBER, 1, Mechanic.SELECT_ONE, "Blocks for a number", "See a number and find the blocks that show it",
            (("maths.place_value.tens_ones", P),), _native_build,
            _steps((2, "to 50", 50), (3, "to 50", 50), (4, "to 99", 99)), held_out=True, most=structured.MOST, read_aloud=True,
        ),
        Template(
            Mode.LINE_FOR_NUMBER, 1, Mechanic.SELECT_ONE, "Line for a number", "See a number and find the number line with the dot on it",
            (("maths.place_value.number_line", P),), _native_build,
            _steps((2, "to 10", 10), (3, "to 10", 10), (4, "to 20", 20)), held_out=True, most=structured.MOST, read_aloud=True,
        ),
        Template(
            Mode.GROUPS_SUM, 2, Mechanic.SELECT_ONE, "Add the groups", "See a sum of equal numbers and find the total",
            (("maths.groups.times_2_5_10", P),), _native_build,
            _steps((2, "to 10", structured.GROUPS_TO_10), (3, "to 25", structured.GROUPS_TO_25), (4, "to 50", structured.GROUPS_TO_50)),
            held_out=True, most=structured.MOST,
        ),
        Template(
            Mode.PICTOGRAM_COUNT, 1, Mechanic.SELECT_ONE, "How many pictures", "See a pictogram and find how many pictures are in a row",
            (("maths.data.pictogram_one", P),), _native_build, _picks(2, 3, 4), held_out=True, most=charts.MOST,
        ),
        Template(
            Mode.TALLY_FOR_NUMBER, 2, Mechanic.SELECT_ONE, "Tally for a number", "See a number and find the tally that shows it",
            (("maths.statistics.tally_charts", P),), _native_build,
            _steps((2, "to 20", 20), (3, "to 20", 20), (4, "to 30", 30)), held_out=True, most=structured.MOST, read_aloud=True,
        ),
        # Number sentences and ten more or less (0.58.0, kinds/equations.py): text and numerals only.
        Template(
            Mode.SIGN, 1, Mechanic.SELECT_ONE, "Which sign", "See two numbers and find the sign that goes between: less, more or the same",
            (("maths.comparison.signs", P),), _native_build,
            _steps((2, "to 10, more or less", equations.SIGN_TO_10), (3, "to 10, with the same", equations.SIGN_WITH_SAME),
                   (3, "to 20, with the same", equations.SIGN_TO_20)),
            most=3,
        ),
        Template(
            Mode.WHICH_TRUE, 1, Mechanic.SELECT_ONE, "Which is true", "Find the number sentence with the same on both sides",
            (("maths.equality.balance", P),), _native_build,
            _steps((2, "a sum and its total", equations.TRUE_TOTAL), (2, "a sum on each side to 10", equations.TRUE_BOTH_TO_10),
                   (3, "a sum on each side to 10", equations.TRUE_BOTH_TO_10), (3, "a sum on each side to 20", equations.TRUE_BOTH_TO_20)),
            most=3,
        ),
        Template(
            Mode.SUM_GAP, 1, Mechanic.SELECT_ONE, "Missing in a sum", "Find the number missing from an adding or taking away sentence",
            (("maths.equality.unknown", P),), _native_build,
            _steps((2, "the gap last, to 10", equations.GAP_LAST), (3, "the gap last, to 10", equations.GAP_LAST),
                   (3, "the gap anywhere, to 20", equations.GAP_ANYWHERE), (4, "taking away to 20", equations.TAKE_AWAY_GAP),
                   (4, "adding or taking away to 20", equations.EITHER_GAP)),
            most=equations.MOST,
        ),
        Template(
            Mode.TEN_MORE, 1, Mechanic.SELECT_ONE, "Ten more, ten less", "Find the number that is ten more or ten less than another",
            (("maths.place_value.ten_more_less", P),), _native_build,
            _steps((2, "ten more to 50", equations.TEN_MORE_TO_50), (3, "ten more to 50", equations.TEN_MORE_TO_50),
                   (3, "ten more to 100", equations.TEN_MORE_TO_100), (4, "ten more or ten less to 100", equations.TEN_MORE_OR_LESS)),
            most=equations.MOST,
        ),
        # The same four skills in another form (0.58.0), held out of practice.
        Template(
            Mode.SIGN_WORDS, 1, Mechanic.SELECT_ONE, "Sign from words", "Hear that one number is more or less than another and find the number sentence",
            (("maths.comparison.signs", P),), _native_build, _picks(2, 3), held_out=True, most=3,
        ),
        Template(
            Mode.MAKE_BALANCE, 1, Mechanic.SELECT_ONE, "Make it balance", "Find the number that makes both sides of a sum the same",
            (("maths.equality.balance", P),), _native_build, _picks(2, 3, 4), held_out=True, most=equations.MOST,
        ),
        Template(
            Mode.GAP_FILLED, 1, Mechanic.SELECT_ONE, "Fill the gap", "Put a number in the gap and find the sentence that is true",
            (("maths.equality.unknown", P),), _native_build, _picks(2, 3), held_out=True, most=3,
        ),
        Template(
            Mode.TEN_APART, 2, Mechanic.SELECT_ONE, "Ten apart", "Find the two numbers that are ten apart",
            (("maths.place_value.ten_more_less", P),), _native_build, _picks(2, 3), held_out=True, most=3,
        ),
        # The early number kinds (0.58.0, kinds/early.py): zero, two parts, five and some more, the same number however
        # it is laid out, each with a held-out second form.
        Template(
            Mode.COUNT_NONE, 1, Mechanic.SELECT_ONE, "How many, even none", "See counters on a ten frame, or none, and find how many",
            (("maths.numerals.zero", P),), _native_build,
            _steps((2, "none or one", early.NONE_TO_1), (3, "none to three", early.NONE_TO_3),
                   (3, "none to five", early.NONE_TO_5), (4, "none to ten", early.NONE_TO_10)),
            most=early.MOST,
        ),
        Template(
            Mode.TWO_PARTS, 1, Mechanic.SELECT_ONE, "Two parts", "See a ten frame and find the two numbers that make it",
            (("maths.composition.part_whole", P),), _native_build,
            _steps((2, "to 5", early.PARTS_TO_5), (3, "to 5", early.PARTS_TO_5), (3, "to 10", early.PARTS_TO_10)),
            most=3,
        ),
        Template(
            Mode.FIVE_AND, 1, Mechanic.SELECT_ONE, "Five and some more", "See a ten frame with the top row full and find how many more than five",
            (("maths.subitising.conceptual", P),), _native_build,
            _steps((2, "to 8", early.FIVE_TO_8), (3, "to 8", early.FIVE_TO_8), (3, "to 10", early.FIVE_TO_10)),
            most=early.MOST,
        ),
        Template(
            Mode.SAME_NUMBER_GROUP, 1, Mechanic.SELECT_ONE, "Same number", "See a group and find the group with the same number, spread out or bunched up",
            (("maths.cardinality.conservation", P),), _native_build,
            _steps((2, "to 5", early.SAME_TO_5), (3, "to 5", early.SAME_TO_5), (3, "to 8", early.SAME_TO_8), (4, "to 8", early.SAME_TO_8)),
            most=early.MOST,
        ),
        Template(
            Mode.EMPTY_FRAME, 1, Mechanic.SELECT_ONE, "Find the empty one", "Find the ten frame that has no counters",
            (("maths.numerals.zero", P),), _native_build, _picks(2, 3), held_out=True, most=3,
        ),
        Template(
            Mode.WHICH_BOND, 2, Mechanic.SELECT_ONE, "Which bond", "Find the number bond whose parts make the whole",
            (("maths.composition.part_whole", P),), _native_build, _picks(2, 3), held_out=True, most=3,
        ),
        Template(
            Mode.FIVE_FRAME, 1, Mechanic.SELECT_ONE, "Which frame", "Find the ten frame that is five and some more",
            (("maths.subitising.conceptual", P),), _native_build, _picks(2, 3, 4), held_out=True, most=early.MOST,
        ),
        Template(
            Mode.SAME_OR_MORE, 1, Mechanic.SELECT_ONE, "Same, or more", "See two rows and find whether one has more, or they are the same",
            (("maths.cardinality.conservation", P),), _native_build, _picks(2, 3), held_out=True, most=3,
        ),
        # Numerals and quantities, and the frame that makes five or ten (0.74.0, kinds/quantity.py): `maths.numerals.quantity`
        # (a numeral shown, its group to find; frames to put with their numerals) and `maths.composition.ten_frames`, each
        # with a held-out form the other way round.
        Template(
            Mode.MATCH_NUMBER, 1, Mechanic.SELECT_ONE, "Match the number", "See a numeral and find the group with that many",
            (("maths.numerals.quantity", P),), _native_build,
            (Level(2, "numbers to 3, 2 to pick from", quantity.MATCH_TO_3), Level(3, "numbers to 5, 3 to pick from", quantity.MATCH_TO_5),
             Level(4, "numbers to 5, 4 to pick from", quantity.MATCH_TO_5), Level(3, "numbers to 8, 3 to pick from", quantity.MATCH_TO_8),
             Level(4, "numbers to 10, 4 to pick from, no voice-over", quantity.MATCH_TO_10, unaided=True)),
            most=quantity.MOST, hover=True,  # a group's tile says "4 bananas" on hover until the top step
        ),
        Template(
            Mode.FRAMES_AND_NUMBERS, 1, Mechanic.MATCH_PAIRS, "Frames and numbers", "Put each ten frame with its number",
            (("maths.numerals.quantity", P),), _native_build,
            (Level(2, "2 pairs, frames to 5", quantity.MATCH_TO_5), Level(3, "3 pairs, frames to 5", quantity.MATCH_TO_5),
             Level(3, "3 pairs, frames to 10", quantity.MATCH_TO_10), Level(4, "4 pairs, frames to 10", quantity.MATCH_TO_10)),
            most=quantity.MOST,
        ),
        Template(
            Mode.HOW_MANY_MORE, 1, Mechanic.SELECT_ONE, "How many more", "See a ten frame and find how many more make five or ten",
            (("maths.composition.ten_frames", P),), _native_build,
            _steps((2, "make five", quantity.MAKE_FIVE), (3, "make five", quantity.MAKE_FIVE),
                   (3, "make ten", quantity.MAKE_TEN), (4, "make ten", quantity.MAKE_TEN)),
            most=quantity.MOST,
        ),
        Template(
            Mode.FRAME_FOR_NUMBER, 1, Mechanic.SELECT_ONE, "Frame for this number", "See a numeral and find the ten frame with that many counters",
            (("maths.numerals.quantity", P),), _native_build, _picks(2, 3, 4), held_out=True, most=quantity.MOST,
        ),
        Template(
            Mode.FRAME_NEEDS, 1, Mechanic.SELECT_ONE, "Frame that needs more", "Find the ten frame that needs so many more to make ten",
            (("maths.composition.ten_frames", P),), _native_build, _picks(2, 3, 4), held_out=True, most=quantity.MOST,
        ),
        # Words that start the same and the two sounds of oo (0.75.0, kinds/start_sounds.py): `alliteration` (L0.3) and
        # `oo_two_sounds` (L0.4), heard and tapped over pictures, each with a held-out form.
        Template(
            Mode.ODD_START, 2, Mechanic.SELECT_ONE, "Odd one out by start", "Hear which picture starts with a different sound",
            (("literacy.phonological.alliteration", P),), _native_build,
            _steps((2, "one to compare with", None), (3, "three pictures", None), (4, "four pictures, the odd one starts with a close sound", start_sounds.SIMILAR)),
            most=start_sounds.START_MOST,
        ),
        Template(
            Mode.OO_SOUND, 2, Mechanic.AUDIO_RESPOND, "Long or short oo", "Hear the sound of oo in moon or book and tap a picture with it",
            (("literacy.gpc.oo_two_sounds", P),), _native_build,
            _steps((2, "no other oo", start_sounds.OO_NONE), (3, "one with the other oo", start_sounds.OO_ONE),
                   (3, "all with oo", start_sounds.OO_ALL)),
            most=start_sounds.OO_MOST,
        ),
        # Words that end in er (0.76.0, kinds/er_words.py): `schwa_er` (L0.4), with a held-out form.
        Template(
            Mode.READ_ER, 1, Mechanic.SELECT_ONE, "Read the er word", "Read a word that ends in er and tap its picture",
            (("literacy.gpc.schwa_er", P), ("literacy.gpc.sound_from_grapheme", S)), _native_build,
            _picks(2, 3, 4), most=phonics.MOST,
        ),
        Template(
            Mode.ER_WORD_FOR_PICTURE, 2, Mechanic.SELECT_ONE, "Er word for the picture", "See a picture and tap its written word, one that ends in er",
            (("literacy.gpc.schwa_er", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=phonics.MOST,
        ),
        # The two sounds of th (0.77.0, kinds/th_sounds.py): `th_voiced_unvoiced` (L0.4), with a held-out form.
        Template(
            Mode.TH_SOUND, 2, Mechanic.AUDIO_RESPOND, "Breathy or voiced th", "Hear the sound of th in thumb or feather and tap a picture with it",
            (("literacy.gpc.th_voiced_unvoiced", P),), _native_build,
            _steps((2, "no other th", th_sounds.NONE), (3, "one with the other th", th_sounds.ONE),
                   (3, "all with th", th_sounds.ALL)),
            most=th_sounds.MOST,
        ),
        Template(
            Mode.SAME_TH, 2, Mechanic.SELECT_ONE, "Same th", "Hear a picture's word and find the one whose th sounds the same",
            (("literacy.gpc.th_voiced_unvoiced", P),), _native_build, _picks(2, 3), held_out=True,
            most=th_sounds.MOST,
        ),
        # Stories (0.88.0): `language.listening.story` (L0.2), over `TemplateOverlay` story records from `stories-heard.toml`.
        Template(
            Mode.STORY_ANSWER, 2, Mechanic.AUDIO_RESPOND, "Hear a story and answer", "Hear a short story and a question about it, and tap the answer",
            (("language.listening.story", P),), _story("answer"), _told((2, 0), (2, 1), (2, 2), (3, 4)), most=3,
        # No read_aloud: a story and its question take longer to say than the board's prompt wait (`PROMPT_AT_MOST`, 4 s), and
        # reading the answers once the wait ran out would cut the story short (CodeRabbit on #168).
        ),
        Template(
            Mode.STORY_HEARD, 2, Mechanic.AUDIO_RESPOND, "Heard in the story", "Hear a short story and tap which sentence was in it",
            (("language.listening.story", P),), _story("heard"), _told((2, 0), (2, 1), (2, 2), (3, 4)), held_out=True,
            most=3,
        ),
        # Rounds from a story's structure (0.90.0): backed by `flashtap.story_overlay@1` and `TemplateOverlay` records.
        Template(
            Mode.STORY_FIRST, 2, Mechanic.AUDIO_RESPOND, "Which came first", "Hear a story and tap what happened first",
            (("language.listening.story", P),), _story("first"), _told((2, 1), (2, 2), (2, 4)), most=2,
        ),
        Template(
            Mode.STORY_WHO, 2, Mechanic.AUDIO_RESPOND, "Who did it", "Hear a story and tap who did something in it",
            (("language.listening.story", P),), _story("who"), _STORY_STEPS, most=2,
        ),
        Template(
            Mode.STORY_TRUEFALSE, 2, Mechanic.AUDIO_RESPOND, "True or false story", "Hear a story and a sentence, and tap true or false",
            (("language.listening.story", P),), _story("truefalse"), _STORY_STEPS, most=2,
        ),
        # Four text kinds from the same readings (0.95.0, utility@46), items from strata-python's `stories.rounds`.
        Template(
            Mode.STORY_GAP, 2, Mechanic.AUDIO_RESPOND, "Fill the story gap", "Hear a story and a sentence with a word missing, and tap the word",
            (("language.listening.story", P),), _story("gap"), _STORY_STEPS, most=2,
        ),
        Template(
            Mode.STORY_FIX, 2, Mechanic.AUDIO_RESPOND, "Fix the story", "Hear a story with one sentence changed, and tap the sentence that is wrong",
            (("language.listening.story", P),), _story("fix"), _STORY_STEPS, most=2,
        ),
        Template(
            Mode.STORY_CLUE, 2, Mechanic.AUDIO_RESPOND, "Which sentence said it", "Hear a story, then tap the sentence that says a thing",
            (("language.listening.story", P),), _plain(lambda rng, ch: _story_body("clue", rng, ch)), _picks(2, 3), most=3,
        ),
        Template(
            Mode.STORY_ORDINAL, 2, Mechanic.AUDIO_RESPOND, "Second or third", "Hear a story and tap what happened second or third",
            (("language.listening.story", P),), _story("ordinal"), _STORY_STEPS_WHOLE, most=2,
        ),
        Template(
            Mode.STORY_SUM, 2, Mechanic.AUDIO_RESPOND, "How many altogether", "Hear a story and add up what it counted",
            (("maths.calculation.add", P), ("language.listening.story", S), ("maths.number.add_sub.one_step_problems", S)), _plain(lambda rng, ch: _story_body("sum", rng, ch)),
            _picks(2, 3, 4), most=4,
        ),
        Template(
            Mode.STORY_DIFFERENCE, 2, Mechanic.AUDIO_RESPOND, "How many more", "Hear a story and tap how many more of one thing there were",
            (("maths.calculation.subtract", P), ("language.listening.story", S), ("maths.number.add_sub.one_step_problems", S)), _story("difference"),
            _told((2, 0), (2, 2), (3, 3), (4, 4)), most=4,
        ),
        # Three more kinds from the same readings (0.103.0, utility@55), composed here from the reading (no library item): how a
        # character felt, which thing the story never named, and what happened right after an event.
        Template(
            Mode.STORY_FEELINGS, 2, Mechanic.AUDIO_RESPOND, "How do they feel", "Hear a story and tap how a character felt",
            (("language.listening.story", P),), _story("feelings"), _told((2, 0), (2, 1), (2, 2), (3, 4)), most=3,
        ),
        Template(
            # Three tiles at both steps: with two, either is the odd one out (the round review, 1 January). So the step,
            # not the tiles, says how long a story is told (`Level.top`). Two are still made when two are asked for.
            Mode.STORY_NOTIN, 3, Mechanic.AUDIO_RESPOND, "Not in the story", "Hear a story and tap the one thing it never named",
            (("language.listening.story", P),), _story("notin"), _told((3, 2), (3, 4)), most=3,
        ),
        Template(
            Mode.STORY_NEXT, 2, Mechanic.AUDIO_RESPOND, "What happens next", "Hear a story and tap what happened right after something",
            (("language.listening.story", P),), _story("next"), _told((2, 0), (2, 1), (2, 2), (3, 4)), most=3,
        ),
        # Two kinds from the library's items over the new fix and change links of a reading (0.105.0): what was done about a
        # problem, and how a thing was then and is now.
        Template(
            Mode.STORY_PROBLEM_FIX, 2, Mechanic.AUDIO_RESPOND, "What did they do about it", "Hear a story and tap what was done about a problem",
            (("language.listening.story", P),), _story("problem_fix"), _STORY_STEPS_WHOLE, most=2,
        ),
        Template(
            Mode.STORY_CHANGE, 3, Mechanic.AUDIO_RESPOND, "Then and now", "Hear a story and tap how a thing is now that it was another way",
            (("language.listening.story", P),), _story("change"), _STORY_STEPS_WHOLE, most=2,
        ),
        # Find it on the map (0.98.0, kinds/maps.py): one step each, since every region of the map is in play; the steps'
        # `choices` are the maps' region counts (the tests hold them to the pack).
        Template(
            Mode.FIND_COUNTRY, 1, Mechanic.SELECT_ONE, "Find the country", "Find England, Scotland, Wales or Northern Ireland on a map",
            (("geography.location.uk_countries", P),), _native_build, (Level(4, "all four countries on the map"),), most=4,
        ),
        Template(
            Mode.FIND_CONTINENT, 1, Mechanic.SELECT_ONE, "Find the continent", "Find a continent on a map of the world",
            (("geography.location.continents", P),), _native_build, (Level(7, "all seven continents on the map"),), most=7,
        ),
        Template(
            Mode.WHICH_COUNTRY, 1, Mechanic.SELECT_ONE, "Which is a country", "Pick the country of the United Kingdom from other places",
            (("geography.location.uk_countries", P),), _native_build, _picks(2, 3, 4), held_out=True, most=4,
            read_aloud=True,
        ),
        Template(
            Mode.WHICH_CONTINENT, 1, Mechanic.SELECT_ONE, "Which is a continent", "Pick the continent from countries",
            (("geography.location.continents", P),), _native_build, _picks(2, 3, 4), held_out=True, most=4,
            read_aloud=True,
        ),
        # Things that go round (0.99.0, kinds/cycles.py): the seasons and a life cycle as a ring, over a pack's cycles, and
        # their held-out forms, which ask what follows what as a word pick with no ring.
        Template(
            Mode.SEASONS_RING, 1, Mechanic.SEQUENCE, "Seasons in a ring", "Put the four seasons in order round a ring",
            (("science.earth.seasons", P),), _native_build, (Level(4, "the four seasons round a ring"),),
        ),
        Template(
            Mode.LIFE_RING, 1, Mechanic.SEQUENCE, "Life cycles", "Put the stages of a life in order round a ring",
            (("science.biology.life_cycles", P),), _native_build, (Level(4, "the stages of a life round a ring"),),
        ),
        Template(
            Mode.SEASON_AFTER, 1, Mechanic.SELECT_ONE, "Which season comes next", "Pick the season that comes after another",
            (("science.earth.seasons", P),), _native_build, _picks(2, 3), held_out=True, most=3, read_aloud=True,
        ),
        Template(
            Mode.STAGE_AFTER, 1, Mechanic.SELECT_ONE, "Which stage comes next", "Pick the stage of a life that comes after another",
            (("science.biology.life_cycles", P),), _native_build, _picks(2, 3, 4), held_out=True, most=4, read_aloud=True,
        ),
        # Charts the learner builds (0.100.0, kinds/builds.py): a tally and a pictogram made a count at a time. Their
        # held-out forms are the reading kinds of the same skills (Count the pictures, Tally for a number).
        Template(
            Mode.MAKE_TALLY, 3, Mechanic.BUILD_CHART, "Make a tally", "Add strokes one at a time to make a tally of a number",
            (("maths.statistics.tally_charts", P),), _native_build,
            _built(("a tally to 10", helpers.TALLY_TO_10), ("a tally to 20", helpers.TALLY_TO_20),
                   ("a tally to 30", helpers.TALLY_TO_30)),
        ),
        Template(
            Mode.MAKE_PICTOGRAM, 1, Mechanic.BUILD_CHART, "Make a pictogram", "Add a picture for each one to make a pictogram of two or three things",
            (("maths.data.pictogram_one", P),), _native_build,
            _built(("two rows to 5", helpers.TWO_TO_5), ("two rows to 8", helpers.TWO_TO_8),
                   ("three rows to 4", helpers.THREE_TO_4)),
        ),
        # Try it and see (0.101.0, kinds/robot.py, mirror.py, paints.py, floating.py): a robot on a grid, a picture to
        # mirror, paints to mix and a thing to predict in a tank, each with a held-out form in words or a pick.
        Template(
            Mode.STEER_ROBOT, 2, Mechanic.SELECT_ONE, "Steer the robot", "Pick the commands that take the robot to the star",
            (("computing.robot.commands", P),), _native_build,
            (Level(2, "a 3 by 3 grid, 2 commands, 2 to pick from", helpers.ROBOT_SMALL),
             Level(3, "a 4 by 4 grid, 3 commands, 3 to pick from", helpers.ROBOT_MIDDLE),
             Level(4, "a 5 by 5 grid with walls, 4 commands, 4 to pick from", helpers.ROBOT_LARGE)),
        ),
        Template(
            Mode.ROBOT_COMMANDS, 2, Mechanic.SELECT_ONE, "Commands to the star", "Pick the commands that take a robot told about in words to the star",
            (("computing.robot.commands", P),), _native_build,
            (Level(2, "a 3 by 3 grid, 2 to pick from", helpers.ROBOT_SMALL), Level(3, "a 4 by 4 grid, 3 to pick from", helpers.ROBOT_MIDDLE),
             Level(4, "a 5 by 5 grid with walls, 4 to pick from", helpers.ROBOT_LARGE)),
            held_out=True,
        ),
        Template(
            Mode.ROBOT_ENDS, 2, Mechanic.SELECT_ONE, "Where does the robot end up", "Follow a run of commands and pick the square the robot stops on",
            (("computing.robot.predict", P),), _native_build,
            (Level(2, "a 3 by 3 grid, 2 commands, 2 to pick from", helpers.ROBOT_SMALL),
             Level(3, "a 4 by 4 grid, 3 commands, 3 to pick from", helpers.ROBOT_MIDDLE),
             Level(4, "a 5 by 5 grid with walls, 4 commands, 4 to pick from", helpers.ROBOT_LARGE)),
            read_aloud=True,
        ),
        Template(
            Mode.ROBOT_WHERE, 2, Mechanic.SELECT_ONE, "Where does the robot stop", "Follow commands told in words and pick the square the robot stops on",
            (("computing.robot.predict", P),), _native_build,
            (Level(2, "a 3 by 3 grid, 2 to pick from", helpers.ROBOT_SMALL), Level(3, "a 4 by 4 grid, 3 to pick from", helpers.ROBOT_MIDDLE),
             Level(4, "a 5 by 5 grid with walls, 4 to pick from", helpers.ROBOT_LARGE)),
            held_out=True, read_aloud=True,
        ),
        Template(
            Mode.MAKE_MIRROR, 1, Mechanic.STAMP_GRID, "Make it match", "Stamp a picture so it is the same each side of the line",
            (("maths.geometry.symmetry", P),), _native_build,
            _built(("copy a 2 by 4 picture with the mirror", helpers.MIRROR_HELPS),
                   ("finish a 2 by 4 picture", helpers.FINISH_SMALL),
                   ("finish a 3 by 4 picture", helpers.FINISH_LARGE)),
        ),
        Template(
            Mode.MIRROR_SIDE, 1, Mechanic.SELECT_ONE, "The mirror's side", "Say which column a mirror puts a square in",
            (("maths.geometry.symmetry", P),), _native_build,
            (Level(2, "4 columns, 2 to pick from", helpers.WIDE_4), Level(3, "6 columns, 3 to pick from", helpers.WIDE_6),
             Level(4, "8 columns, 4 to pick from", helpers.WIDE_8)),
            held_out=True, most=4, read_aloud=True,
        ),
        Template(
            Mode.MIX_COLOURS, 1, Mechanic.MIX_PAINTS, "Mix two paints", "Pick two paints that make a colour",
            (("art.colour.mixing", P),), _native_build,
            _built(("three paints", helpers.PAINT_PRIMARIES), ("four paints", helpers.PAINT_WITH_WHITE)),
        ),
        Template(
            Mode.MIX_MAKES, 1, Mechanic.SELECT_ONE, "What do they make", "Say what colour two paints make",
            (("art.colour.mixing", P),), _native_build,
            (Level(2, "three paints, 2 to pick from", helpers.PAINT_PRIMARIES), Level(3, "four paints, 3 to pick from", helpers.PAINT_WITH_WHITE),
             Level(4, "four paints, 4 to pick from", helpers.PAINT_WITH_WHITE)),
            held_out=True, most=4, read_aloud=True,
        ),
        Template(
            Mode.PREDICT_FLOAT, 1, Mechanic.SELECT_ONE, "Will it float", "Say whether a thing will float or sink, then run it and see",
            (("science.materials.properties", P),), _native_build,
            (Level(2, "things that are plainly light or heavy", helpers.FLOAT_PLAIN), Level(2, "things that go the other way from how they look", helpers.FLOAT_TRICKY)),
            most=2, read_aloud=True,
        ),
        Template(
            Mode.WHICH_FLOATS, 1, Mechanic.SELECT_ONE, "Which one floats", "Pick the one that floats",
            (("science.materials.properties", P),), _native_build,
            (Level(2, "plain things, 2 to pick from", helpers.FLOAT_PLAIN), Level(3, "plain things, 3 to pick from", helpers.FLOAT_PLAIN),
             Level(3, "tricky things, 3 to pick from", helpers.FLOAT_TRICKY), Level(4, "tricky things, 4 to pick from", helpers.FLOAT_TRICKY)),
            held_out=True, most=4, read_aloud=True,
        ),
        # Music (0.102.0, kinds/beats.py, tones.py, rhythm.py): a beat to tap, sounds to compare and a rhythm to switch on,
        # each with a held-out form in words.
        Template(
            Mode.TAP_BEAT, 1, Mechanic.SELECT_ONE, "Tap the beat", "Tap along with a pulse and see if the taps keep time",
            (("music.pulse.keep", P),), _native_build,
            (Level(3, "a slow pulse of 4 beats", helpers.BEAT_SLOW_4), Level(3, "a slow pulse of 6 beats", helpers.BEAT_SLOW_6),
             Level(3, "a quicker pulse of 8 beats", helpers.BEAT_QUICK_8)),
            most=3,
        ),
        Template(
            Mode.WHICH_STEADY, 1, Mechanic.SELECT_ONE, "Which is steady", "Pick the steady beat from taps written out",
            (("music.pulse.keep", P),), _native_build,
            (Level(2, "2 to pick from"), Level(3, "3 to pick from"), Level(4, "4 to pick from")),
            held_out=True, most=4,
        ),
        Template(
            Mode.HEAR_HIGHER, 1, Mechanic.SELECT_ONE, "Which sound is higher", "Hear sounds and pick the higher one",
            (("music.pitch.high_low", P),), _native_build,
            (Level(2, "two sounds an octave apart", helpers.TONE_TWO_FAR), Level(2, "two sounds close together", helpers.TONE_TWO_NEAR),
             Level(3, "three sounds close together", helpers.TONE_THREE_NEAR)),
            most=3,
        ),
        Template(
            Mode.WHICH_HIGHER, 1, Mechanic.SELECT_ONE, "Which is higher, in words", "Say which thing makes the higher sound",
            (("music.pitch.high_low", P),), _native_build,
            (Level(2, "2 to pick from"), Level(3, "3 to pick from"), Level(4, "4 to pick from")),
            held_out=True, most=4, read_aloud=True,
        ),
        Template(
            Mode.HEAR_LOUDER, 1, Mechanic.SELECT_ONE, "Which sound is louder", "Hear sounds and pick the louder one",
            (("music.dynamics.loud_quiet", P),), _native_build,
            (Level(2, "two sounds a lot different", helpers.TONE_TWO_FAR), Level(2, "two sounds a little different", helpers.TONE_TWO_NEAR),
             Level(3, "three sounds close together", helpers.TONE_THREE_NEAR)),
            most=3,
        ),
        Template(
            Mode.WHICH_LOUDER, 1, Mechanic.SELECT_ONE, "Which is louder, in words", "Say which thing makes the louder sound",
            (("music.dynamics.loud_quiet", P),), _native_build,
            (Level(2, "2 to pick from"), Level(3, "3 to pick from"), Level(4, "4 to pick from")),
            held_out=True, most=4, read_aloud=True,
        ),
        Template(
            Mode.COPY_RHYTHM, 2, Mechanic.STEP_PATTERN, "Copy the rhythm", "Switch on the beats to make a rhythm",
            (("music.rhythm.make", P),), _native_build,
            _built(("a row of 4 steps", helpers.RHYTHM_FOUR), ("a row of 6 steps", helpers.RHYTHM_SIX), ("two rows of 3 steps", helpers.RHYTHM_TWO_ROWS)),
        ),
        Template(
            Mode.WHICH_RHYTHM, 1, Mechanic.SELECT_ONE, "Which rhythm", "Pick the rhythm whose beats are on the steps named",
            (("music.rhythm.make", P),), _native_build,
            (Level(2, "4 steps, 2 to pick from", helpers.RHYTHM_FOUR), Level(3, "6 steps, 3 to pick from", helpers.RHYTHM_SIX),
             Level(4, "8 steps, 4 to pick from", helpers.RHYTHM_TWO_ROWS)),
            held_out=True, most=4,
        ),
        Template(
            Mode.STORY_COUNT, 2, Mechanic.AUDIO_RESPOND, "How many in the story", "Hear a story and tap how many there were",
            (("language.listening.story", P), ("maths.numerals.recognise", S)), _story("count"),
            _told((2, 0), (2, 2), (3, 3), (4, 4)), most=4,
        ),
        Template(
            Mode.STORY_COMPARE, 2, Mechanic.AUDIO_RESPOND, "More in the story", "Hear a story and tap which there were more of",
            (("language.listening.story", P),), _story("compare"), _STORY_STEPS, most=2,
        ),
        Template(
            Mode.STORY_ORDER, 3, Mechanic.SEQUENCE, "Story in order", "Hear a story and put what happened in order",
            (("language.listening.story", P),), _story("order"),
            # Four at most: five labels ran into each other on the board. The last step climbs in the story.
            (Level(3, "3 events from a short story", 2), Level(4, "4 events", 3), Level(4, "4 events from any story", 4)),
        ),
        Template(
            Mode.STORY_ROUTE, 3, Mechanic.SEQUENCE, "Where the story went", "Hear a story and put the places in the order they went",
            (("language.listening.story", P),), _plain(lambda rng, ch: _story_body("route", rng, ch)), tuple(Level(n, f"{n} places") for n in (3,)),  # the library gives every place the story visits: the shipped stories visit three
        ),
        Template(
            Mode.STORY_CAUSE, 2, Mechanic.MATCH_PAIRS, "Cause and effect", "Hear a story and match each cause to what it made happen",
            (("language.listening.story", P),), _plain(lambda rng, ch: _story_body("cause", rng, ch)), (Level(2, "2 pairs from a short story"), Level(3, "up to 3 pairs"), Level(4, "up to 4 pairs from any story")),  # most stories tell two causes: a step says the most it lays out
        ),
        Template(
            Mode.STORY_SCENE, 2, Mechanic.SORT, "Where things were", "Hear a story and put each thing where the story put it",
            (("language.listening.story", P),), _plain(lambda rng, ch: _story_body("scene", rng, ch)), (Level(2, "2 things from a short story"), Level(3, "up to 3 things"), Level(4, "up to 4 things from any story")),
        ),
        Template(
            Mode.SAME_START, 3, Mechanic.SELECT_ONE, "Same start", "See a picture and find the one that starts the same way",
            (("literacy.phonological.alliteration", P),), _native_build, _picks(2, 3, 4), held_out=True,
            most=start_sounds.START_MOST,
        ),
        Template(
            Mode.SAME_OO, 2, Mechanic.SELECT_ONE, "Same oo", "Hear a picture's word and find the one whose oo sounds the same",
            (("literacy.gpc.oo_two_sounds", P),), _native_build, _picks(2, 3), held_out=True, most=start_sounds.OO_MOST,
        ),
        # Repeating patterns and paying with coins (0.58.0, kinds/everyday.py).
        Template(
            Mode.WHAT_NEXT, 1, Mechanic.SELECT_ONE, "What comes next", "See a row of pictures that repeats and find the picture that comes next",
            (("maths.patterns.repeating", P),), _native_build,
            _steps((2, "AB", everyday.PATTERN_AB), (3, "AB, AAB, ABB", everyday.PATTERN_THREE),
                   (3, "and ABC", everyday.PATTERN_ABC), (4, "and ABC", everyday.PATTERN_ABC)),
            most=everyday.MOST,
        ),
        Template(
            Mode.PAY_EXACTLY, 2, Mechanic.SELECT_ONE, "Pay exactly", "Find the coins that pay an amount up to 10p",
            (("maths.money.pay", P),), _native_build,
            _steps((2, "to 5p", everyday.PAY_TO_5), (3, "to 5p", everyday.PAY_TO_5),
                   (3, "to 10p", everyday.PAY_TO_10), (3, "to 10p, up to four coins", everyday.PAY_FOUR_COINS)),
            most=3,
        ),
        Template(
            Mode.MISSING_IN_PATTERN, 1, Mechanic.SELECT_ONE, "Missing in a pattern", "Find the picture missing from the middle of a repeating row",
            (("maths.patterns.repeating", P),), _native_build, _picks(2, 3, 4), held_out=True, most=everyday.MOST,
        ),
        Template(
            Mode.COINS_TOTAL, 1, Mechanic.SELECT_ONE, "How much are the coins", "See some coins and find how much they make",
            (("maths.money.pay", P), ("maths.measurement.money.count_amounts", S)), _native_build, _picks(2, 3), held_out=True, most=3,
        ),
        # Opposites (0.58.0, kinds/opposites.py): a spoken word, pictures to pick from.
        Template(
            Mode.OPPOSITE_OF, 2, Mechanic.SELECT_ONE, "Opposite of", "Hear a word, see its picture and find the picture of its opposite",
            (("language.vocabulary.opposites", P),), _native_build, _aided(_picks(2, 3, 4), until=2), most=opposites.MOST, hover=True,
        ),
        Template(
            Mode.OPPOSITE_HEARD, 3, Mechanic.SELECT_ONE, "Opposite from the word", "Hear a word and find the picture of its opposite, with no picture of the word shown",
            (("language.vocabulary.opposites", P),), _native_build, _aided(_picks(2, 3, 4), until=2), held_out=True, most=opposites.MOST, hover=True,
        ),
        # Put in order by length and sort in two (0.64.0, kinds/sizes.py): the first rounds whose pieces are drawings
        # (strata-react 2.4.0 PlaceBoard `drawings`), each with a held-out second form.
        Template(
            Mode.ORDER_SIZES, 1, Mechanic.SEQUENCE, "Put in order by length", "Put ribbons or pencils in order, shortest first",
            (("maths.measures.order_by_size", P),), _native_build,
            (Level(3, "three far apart, shortest first", sizes.ORDER_FAR), Level(3, "three, closer together", sizes.ORDER_NEAR),
             Level(4, "four, shortest or longest first", sizes.ORDER_EITHER), Level(5, "five, one cube apart", sizes.ORDER_CLOSE)),
        ),
        Template(
            Mode.SORT_IN_TWO, 1, Mechanic.SORT, "Sort in two", "Put things into two groups by their colour, shape or length",
            (("maths.data.sort_by_attribute", P),), _native_build,
            (Level(4, "four shapes, by colour", sizes.BY_COLOUR), Level(4, "four shapes, by shape", sizes.BY_SHAPE),
             Level(5, "five ribbons, long and short", sizes.BY_LENGTH), Level(6, "six ribbons, nearer the middle", sizes.BY_LENGTH_NEAR)),
        ),
        Template(
            Mode.NEXT_LONGER, 1, Mechanic.SELECT_ONE, "Next longer", "See a length and find the one that comes next in a row from short to long",
            (("maths.measures.order_by_size", P),), _native_build, _picks(2, 3, 4), held_out=True, most=sizes.MOST,
        ),
        Template(
            Mode.LONG_OR_SHORT, 1, Mechanic.SELECT_ONE, "Long or short", "See one length and say whether it is long or short",
            (("maths.data.sort_by_attribute", P),), _native_build, _picks(2), held_out=True, most=2,
        ),
        *_lesson_templates(),
    ]
}  # fmt: skip

# Kinds set aside (never opened, never picked by Mixed). Held the spoken-sound kinds until 0.60.0: the spoken-sound kinds (Sounds, Sound talk,
# Two bits, Robot talk, Robot bits, Same first sound, Count the sounds, Sounds to picture) were held back while the
# phonics recordings were prepared, and the phoneme_audio clips (`soundclips.py`) are those recordings. A kind put
# here again is set aside from utility@24 (`policy.DISABLED_FROM`).
#
# Tap the beat (`tap_beat`) is retired (the owner, 2026-12-29: no round may rest on exact timing or fine dexterity). It
# stays here so logged attempts still read, but it is never offered, and its stored templates are left out of the
# catalogue (`templates/runtime.py`).
#
# Fix the story and Which sentence said it are retired too (the owner, 1 January): the round reviews found the one a
# test of holding a whole story word for word and the other a reading round (docs/story-rounds.md).
DISABLED: frozenset[Mode] = frozenset({Mode.TAP_BEAT, Mode.STORY_FIX, Mode.STORY_CLUE})
# (0.104.0) Empty: every story kind can be built from the 69-story pack. The five held back through utility@55 (a scene, a
# cause, a comparison, a sum, a difference) are set aside by those policy versions (`policy.STORY_HELD_KINDS`) and open
# from utility@56. A kind no story can build belongs here again. A literal, not read from the
# pack, so importing `rounds` never loads content (a broken pack must still let `content check` start);
# tests/unit/test_story_structure.py checks that a kind no story can build is always in it.

PLAYABLE = tuple(TEMPLATES)
PRACTICE = tuple(m for m, t in TEMPLATES.items() if not t.held_out)  # every non-transfer kind
ENABLED_PRACTICE = tuple(m for m in PRACTICE if m not in DISABLED)  # what Mixed picks from
# Each transfer kind's skill, and each skill's transfer kinds: grouped in template order so dedicated transfer kinds
# keep slot 0 (`TRANSFER[skill]`) when a lesson kind also holds out the same skill (`TRANSFERS[skill]` keeps all of them).
HELD_OUT: dict[Mode, str] = {
    m: next(s for s, r in t.skills if r is QRole.PRIMARY) for m, t in TEMPLATES.items() if t.held_out
}
_transfers_by_skill: dict[str, list[Mode]] = {}
for _mode, _skill in HELD_OUT.items():
    _transfers_by_skill.setdefault(_skill, []).append(_mode)
TRANSFERS: dict[str, tuple[Mode, ...]] = {s: tuple(ms) for s, ms in _transfers_by_skill.items()}
TRANSFER: dict[str, Mode] = {s: ms[0] for s, ms in TRANSFERS.items()}
# One picture per kind, for the tiles a learner picks between when offered a choice of two (engine/policy.py): what
# the round looks like, since a learner who cannot read yet picks by the picture and the spoken name.
PICTURES: dict[Mode, str] = {
    Mode.SAME_PICTURE: "noto:dog-face",  # dog face
    Mode.SAME_COLOUR: "noto:red-circle",  # red circle
    Mode.SAME_LETTER: "noto:a-button-blood-type",  # A button
    Mode.SAME_NUMBER: "noto:keycap-1",  # keycap 1
    Mode.PICTURE_TWINS: "noto:people-with-bunny-ears",  # people with bunny ears: a pair
    Mode.SAME_SHAPE: "noto:red-square",  # red square
    Mode.COLOUR_TWINS: "noto:rainbow",  # rainbow
    Mode.SHAPE_TWINS: "noto:large-orange-diamond",  # orange diamond
    Mode.LETTER_TWINS: "noto:memo",  # memo
    Mode.NUMBER_TWINS: "noto:game-die",  # die
    Mode.MATCHING: "noto:cow",  # cow
    Mode.COLOURS: "noto:artist-palette",  # palette
    Mode.SHAPES: "noto:red-triangle-pointed-up",  # red triangle
    Mode.LETTERS: "noto:input-latin-letters",  # abc
    Mode.COUNTING: "noto:input-numbers",  # 1234
    Mode.FIND_NUMBER: "noto:megaphone",  # a number said aloud
    Mode.HEAR_NUMBER: "noto:loudspeaker",  # loudspeaker
    Mode.MISSING: "noto:red-question-mark",  # question mark
    Mode.QUICK_LOOK: "noto:eyes",  # eyes
    Mode.LISTEN: "noto:ear",  # ear
    Mode.GIVE: "noto:basket",  # basket
    Mode.ORDER: "noto:ladder",  # ladder
    Mode.CAPITALS: "noto:input-latin-uppercase",  # ABCD
    Mode.SORT_SOUNDS: "noto:card-index-dividers",  # card index dividers
    Mode.SOUNDS: "noto:speaker-high-volume",  # speaker
    Mode.HEAR_FIND: "noto:speaking-head",  # speaking head
    Mode.COLOUR_BOX: "noto:crayon",  # crayon
    Mode.SHAPE_BOX: "noto:large-blue-diamond",  # blue diamond
    Mode.WHICH_GROUP: "noto:abacus",  # abacus
    Mode.QUICK_DOTS: "noto:blue-circle",  # blue circle
    Mode.ONE_MORE: "noto:plus",  # plus
    Mode.BIGGEST: "noto:elephant",  # elephant
    Mode.NUMBER_CARD: "noto:joker",  # card
    Mode.SMALL_LETTERS: "noto:input-latin-lowercase",  # abcd
    Mode.LETTER_BOX: "noto:postbox",  # postbox
    Mode.SAME_SOUND: "noto:musical-note",  # music note
    Mode.FIRST_SOUNDS: "noto:puzzle-piece",  # puzzle piece
    Mode.DAYS: "noto:calendar",  # calendar
    Mode.MISSING_DAY: "noto:spiral-calendar",  # spiral calendar
    Mode.TOMORROW: "noto:sunrise",  # sunrise
    Mode.MONTHS: "noto:tear-off-calendar",  # tear-off calendar
    Mode.MISSING_MONTH: "noto:fallen-leaf",  # fallen leaf: the seasons
    Mode.FIRST_DAY: "noto:1st-place-medal",  # first place medal
    Mode.DAY_AFTER: "noto:right-arrow",  # right arrow
    Mode.TODAY: "noto:sun",  # sun
    Mode.FIRST_MONTH: "noto:snowflake",  # snowflake: January
    Mode.MONTH_AFTER: "noto:next-track-button",  # next track
    Mode.CLOCK_HOURS: "noto:three-oclock",  # three o'clock
    Mode.CLOCK_QUARTERS: "noto:three-thirty",  # half past three
    Mode.CLOCK_FIVES: "noto:stopwatch",  # stopwatch
    Mode.READ_HOURS: "noto:mantelpiece-clock",  # mantelpiece clock
    Mode.READ_QUARTERS: "noto:alarm-clock",  # alarm clock
    Mode.READ_FIVES: "noto:watch",  # watch
    Mode.SET_HOURS: "noto:twelve-oclock",  # twelve o'clock
    Mode.SET_QUARTERS: "noto:ten-oclock",  # nine o'clock
    Mode.SET_FIVES: "noto:four-thirty",  # four-thirty
    Mode.CLOCK_DIGITS: "noto:input-numbers",  # input numbers
    Mode.CLOCK_MINUTES: "noto:magnifying-glass-tilted-left",  # magnifying glass: counting the marks
    Mode.LATER: "noto:fast-forward-button",  # fast-forward
    Mode.HOW_LONG: "noto:hourglass-not-done",  # hourglass
    Mode.TIME_FACTS: "noto:straight-ruler",  # ruler
    Mode.DAY_PARTS: "noto:sunset",  # sunset
    Mode.DAY_ORDER: "noto:bowl-with-spoon",  # bowl with spoon: breakfast first
    Mode.TWENTY_FOUR: "noto:pager",  # pager: digits
    Mode.ROMAN_CLOCK: "noto:classical-building",  # classical building
    Mode.STATION_HOURS: "noto:station",  # station
    Mode.STATION_QUARTERS: "noto:train",  # train
    Mode.STATION_FIVES: "noto:metro",  # metro
    Mode.DIGITS_FOR_CLOCK: "noto:mobile-phone",  # mobile phone
    Mode.READ_MINUTES: "noto:compass",  # compass
    Mode.EARLIER: "noto:fast-reverse-button",  # rewind
    Mode.HOW_LONG_DIGITS: "noto:hourglass-done",  # hourglass done
    Mode.FACTS_BACK: "noto:counterclockwise-arrows-button",  # arrows round
    Mode.DAY_DOING: "noto:crescent-moon",  # moon
    Mode.DAY_FIRST: "noto:alarm-clock",  # alarm clock: waking first
    Mode.TWENTY_FOUR_WORDS: "noto:left-speech-bubble",  # speech bubble
    Mode.ROMAN_NUMBER: "noto:amphora",  # amphora
    Mode.HALVES: "noto:pizza",  # pizza: a slice of a whole
    Mode.QUARTERS: "noto:pie",  # pie
    Mode.HALF_OF: "noto:red-apple",  # apple
    Mode.QUARTER_OF: "noto:tangerine",  # tangerine
    Mode.FAIR_SHARE: "noto:fork-and-knife-with-plate",  # plate
    Mode.NAME_HALF: "noto:croissant",  # croissant: a half moon
    Mode.NAME_QUARTER: "noto:cheese-wedge",  # cheese wedge
    Mode.HALF_COUNT: "noto:strawberry",  # strawberry
    Mode.QUARTER_COUNT: "noto:cherries",  # cherries
    Mode.SHARE_COUNT: "noto:handshake",  # handshake
    Mode.MORE_FEWER: "noto:balance-scale",  # balance scale
    Mode.BONDS_5: "noto:hand-with-fingers-splayed",  # hand with fingers splayed: five
    Mode.BONDS_10: "noto:open-hands",  # open hands: ten
    Mode.DOUBLES: "noto:mirror",  # mirror
    Mode.ODD_EVEN: "noto:socks",  # socks: pairs
    Mode.ADD: "noto:inbox-tray",  # inbox tray: more come in
    Mode.TAKE_AWAY: "noto:minus",  # minus
    Mode.MORE_OR_SAME: "noto:heavy-equals-sign",  # heavy equals sign
    Mode.PAIRS_5: "noto:raised-back-of-hand",  # raised back of hand
    Mode.PAIRS_10: "noto:keycap-10",  # keycap ten
    Mode.DOUBLE_WHAT: "noto:women-holding-hands",  # two people holding hands
    Mode.FIND_EVEN: "noto:gloves",  # gloves: a pair
    Mode.ADD_MISSING: "noto:white-question-mark",  # white question mark
    Mode.TAKE_MISSING: "noto:hole",  # hole
    Mode.COUNT_ON: "noto:hundred-points",  # hundred points
    Mode.COUNT_STEPS: "noto:kangaroo",  # kangaroo: hops
    Mode.NUMBER_WORDS: "noto:open-book",  # open book
    Mode.NEXT_NUMBER: "noto:backhand-index-pointing-right",  # pointing right
    Mode.COUNT_GROUPS: "noto:egg",  # egg: they come in boxes
    Mode.WORD_TO_NUMBER: "noto:label",  # label
    Mode.SOUND_TALK: "noto:parrot",  # parrot: it says it back
    Mode.ONSET_RIME: "noto:parrot",
    Mode.BLEND_CONTINUOUS: "noto:parrot",
    Mode.WHICH_WORD: "noto:ear",
    Mode.SOUND_POSITION: "noto:ear",
    Mode.BEATS: "noto:clapping-hands",
    Mode.CHANGE_SOUND: "noto:counterclockwise-arrows-button",
    Mode.ROBOT_END: "noto:robot",
    Mode.BEATS_PICTURE: "noto:clapping-hands",
    Mode.ROBOT_CHANGE: "noto:robot",
    Mode.CAPITAL_SOUND: "noto:input-latin-uppercase",
    Mode.DOUBLE_LETTERS: "noto:speaker-high-volume",
    Mode.ROBOT_CAPITAL: "noto:robot",
    Mode.DOUBLE_COUNT: "noto:input-latin-letters",
    Mode.READ_CLUSTER: "noto:books",
    Mode.CLUSTER_WORD_FOR_PICTURE: "noto:bookmark",
    Mode.COUNT_CLUSTER_SOUNDS: "noto:clapping-hands",
    Mode.CLUSTER_SOUNDS_PICTURE: "noto:headphone",
    Mode.READ_LONG_WORD: "noto:books",
    Mode.LONG_WORD_FOR_PICTURE: "noto:bookmark",
    Mode.SPELL_WORD: "noto:pencil",
    Mode.READ_ER: "noto:straight-ruler",  # ruler
    Mode.ER_WORD_FOR_PICTURE: "noto:kick-scooter",
    Mode.TH_SOUND: "noto:tooth",
    Mode.SAME_TH: "noto:thumbs-up",
    Mode.STORY_ANSWER: "noto:open-book",  # a story told aloud
    Mode.STORY_HEARD: "noto:speaker-high-volume",  # what was heard
    Mode.STORY_ORDER: "noto:input-numbers",
    Mode.STORY_FIRST: "noto:1st-place-medal",
    Mode.STORY_ROUTE: "noto:world-map",
    Mode.STORY_SCENE: "noto:framed-picture",
    Mode.STORY_COUNT: "noto:input-numbers",
    Mode.STORY_COMPARE: "noto:balance-scale",
    Mode.STORY_WHO: "noto:speech-balloon",
    Mode.STORY_CAUSE: "noto:link",
    Mode.STORY_TRUEFALSE: "noto:check-mark-button",
    Mode.STORY_GAP: "noto:puzzle-piece",
    Mode.STORY_FIX: "noto:hammer-and-wrench",
    Mode.STORY_CLUE: "noto:magnifying-glass-tilted-left",
    Mode.STORY_ORDINAL: "noto:3rd-place-medal",
    Mode.STORY_SUM: "noto:heavy-plus-sign",
    Mode.STORY_DIFFERENCE: "noto:heavy-minus-sign",
    Mode.STORY_FEELINGS: "noto:slightly-smiling-face",
    Mode.STORY_NOTIN: "noto:magnifying-glass-tilted-right",
    Mode.STORY_NEXT: "noto:right-arrow",
    Mode.STORY_PROBLEM_FIX: "noto:wrench",
    Mode.STORY_CHANGE: "noto:seedling",
    Mode.FIND_COUNTRY: "noto:world-map",
    Mode.FIND_CONTINENT: "noto:globe-showing-europe-africa",
    Mode.SEASONS_RING: "noto:fallen-leaf",
    Mode.LIFE_RING: "noto:frog",
    Mode.MAKE_TALLY: "noto:ballot-box-with-check",  # tally
    Mode.MAKE_PICTOGRAM: "noto:bar-chart",  # chart
    Mode.STEER_ROBOT: "noto:robot",
    Mode.ROBOT_COMMANDS: "noto:robot",
    Mode.ROBOT_ENDS: "noto:direct-hit",
    Mode.ROBOT_WHERE: "noto:direct-hit",
    Mode.MAKE_MIRROR: "noto:butterfly",  # the same each side
    Mode.MIRROR_SIDE: "noto:butterfly",
    Mode.MIX_COLOURS: "noto:artist-palette",
    Mode.MIX_MAKES: "noto:artist-palette",
    Mode.PREDICT_FLOAT: "noto:sailboat",
    Mode.WHICH_FLOATS: "noto:sailboat",
    Mode.TAP_BEAT: "noto:drum",
    Mode.WHICH_STEADY: "noto:drum",
    Mode.HEAR_HIGHER: "noto:musical-note",
    Mode.WHICH_HIGHER: "noto:musical-note",
    Mode.HEAR_LOUDER: "noto:loudspeaker",
    Mode.WHICH_LOUDER: "noto:loudspeaker",
    Mode.COPY_RHYTHM: "noto:musical-notes",
    Mode.WHICH_RHYTHM: "noto:musical-notes",
    Mode.SEASON_AFTER: "noto:fallen-leaf",
    Mode.STAGE_AFTER: "noto:frog",
    Mode.WHICH_COUNTRY: "noto:world-map",
    Mode.WHICH_CONTINENT: "noto:globe-showing-europe-africa",
    Mode.ODD_START: "noto:musical-note",  # hearing how words start
    Mode.OO_SOUND: "noto:crescent-moon",  # moon: the long oo
    Mode.SAME_START: "noto:ear",
    Mode.SAME_OO: "noto:open-book",  # book: the short oo
    Mode.MATCH_NUMBER: "noto:game-die",  # a die, its dots a quantity
    Mode.FRAMES_AND_NUMBERS: "noto:admission-tickets",  # tickets to put together
    Mode.HOW_MANY_MORE: "noto:puzzle-piece",  # the piece that fills the gap
    Mode.FRAME_FOR_NUMBER: "noto:ticket",
    Mode.FRAME_NEEDS: "noto:brick",
    Mode.SPELLED_RIGHT: "noto:label",
    Mode.BOOK_PARTS: "noto:open-book",
    Mode.ROBOT_BOOK: "noto:robot",
    Mode.LETTER_NAME: "noto:speaker-high-volume",
    Mode.NEXT_LETTER: "noto:input-latin-letters",
    Mode.ROBOT_LETTER_NAME: "noto:robot",
    Mode.ROBOT_ALPHABET: "noto:robot",
    Mode.DIGRAPH_SOUNDS: "noto:speaker-high-volume",
    Mode.LONG_VOWEL_SOUNDS: "noto:speaker-high-volume",
    Mode.R_VOWEL_SOUNDS: "noto:speaker-high-volume",
    Mode.DIPHTHONG_SOUNDS: "noto:speaker-high-volume",
    Mode.CENTRING_SOUNDS: "noto:speaker-high-volume",
    Mode.WORD_WITH_LETTERS: "noto:magnifying-glass-tilted-left",
    Mode.TWO_SOUNDS_LETTERS: "noto:speaker-high-volume",
    Mode.ROBOT_DIGRAPH: "noto:robot",
    Mode.ROBOT_VOWEL_LETTERS: "noto:robot",
    Mode.ROBOT_R_LETTERS: "noto:robot",
    Mode.ROBOT_DIPHTHONG: "noto:robot",
    Mode.ROBOT_CENTRING: "noto:robot",
    Mode.ROBOT_WORD_WITH: "noto:robot",
    Mode.ROBOT_TWO_SOUNDS: "noto:robot",
    Mode.RHYME: "noto:musical-notes",  # musical notes
    Mode.COUNT_SOUNDS: "noto:clapping-hands",  # clapping hands: a clap for each sound
    Mode.READ_WORD: "noto:books",  # books
    Mode.TRICKY_WORDS: "noto:face-with-monocle",  # face with monocle
    Mode.ROBOT_TALK: "noto:robot",  # robot
    Mode.ROBOT_BITS: "noto:robot",
    Mode.ROBOT_BLEND: "noto:robot",
    Mode.SAME_DIFFERENT: "noto:ear",
    Mode.ODD_RHYME: "noto:microphone",  # microphone
    Mode.SOUNDS_PICTURE: "noto:headphone",  # headphones
    Mode.WORD_FOR_PICTURE: "noto:bookmark",  # bookmark
    Mode.MISSING_WORD: "noto:detective",  # detective
    Mode.LONGER: "noto:straight-ruler",  # straight ruler
    Mode.HEAVIER: "noto:balance-scale",  # balance scale
    Mode.FULLER: "noto:glass-of-milk",  # glass of milk
    Mode.FIND_COIN: "noto:coin",  # coin
    Mode.WORTH_MORE: "noto:money-bag",  # money bag
    Mode.SHAPES_3D: "noto:ice",  # ice cube
    Mode.TURNS: "noto:counterclockwise-arrows-button",  # anticlockwise arrows
    Mode.HOW_MANY_CUBES: "noto:brick",  # brick
    Mode.WHICH_BALANCE: "noto:elephant",  # elephant
    Mode.HOW_FULL: "noto:pouring-liquid",  # pouring liquid
    Mode.NAME_COIN: "noto:pound-banknote",  # pound banknote
    Mode.MORE_PENCE: "noto:shopping-bags",  # shopping bags
    Mode.NAME_SHAPE_3D: "noto:game-die",  # die
    Mode.NAME_TURN: "noto:compass",  # compass
    Mode.TEN_FRAME: "noto:blue-square",  # blue square
    Mode.REKENREK: "noto:prayer-beads",  # prayer beads
    Mode.NUMBER_BOND: "noto:link",  # link
    Mode.NEXT_TO: "noto:input-numbers",  # input numbers
    Mode.LEFT_RIGHT: "noto:left-right-arrow",  # left-right arrow
    Mode.HOP: "noto:frog",  # frog
    Mode.NAME_PLACE: "noto:round-pushpin",  # round pushpin
    Mode.TRUE_SENTENCE: "noto:check-mark-button",  # tick
    Mode.HOP_BACK: "noto:right-arrow-curving-left",  # arrow back
    Mode.TALLY_COUNT: "noto:ballot-box-with-check",  # tally
    Mode.PICTOGRAM_MOST: "noto:bar-chart",  # chart
    Mode.PICTOGRAM_READ: "noto:chart-increasing",  # chart
    Mode.TENS_ONES: "noto:input-numbers",  # numbers
    Mode.NUMBER_LINE: "noto:straight-ruler",  # ruler
    Mode.GROUPS_OF: "noto:blue-circle",  # dots
    Mode.BLOCKS_FOR_NUMBER: "noto:abacus",  # abacus
    Mode.LINE_FOR_NUMBER: "noto:straight-ruler",  # ruler
    Mode.GROUPS_SUM: "noto:heavy-plus-sign",  # plus
    Mode.PICTOGRAM_COUNT: "noto:bar-chart",  # chart
    Mode.TALLY_FOR_NUMBER: "noto:memo",  # tally
    Mode.SIGN: "noto:balance-scale",  # scales
    Mode.WHICH_TRUE: "noto:check-mark-button",  # tick
    Mode.SUM_GAP: "noto:puzzle-piece",  # the missing piece
    Mode.TEN_MORE: "noto:ladder",  # up
    Mode.SIGN_WORDS: "noto:balance-scale",  # scales
    Mode.MAKE_BALANCE: "noto:balance-scale",  # scales
    Mode.GAP_FILLED: "noto:puzzle-piece",  # the missing piece
    Mode.TEN_APART: "noto:ladder",  # up
    Mode.COUNT_NONE: "noto:white-circle",  # an empty circle
    Mode.TWO_PARTS: "noto:puzzle-piece",  # two pieces
    Mode.FIVE_AND: "noto:raised-hand",  # five fingers
    Mode.SAME_NUMBER_GROUP: "noto:balance-scale",  # the same
    Mode.EMPTY_FRAME: "noto:white-circle",
    Mode.WHICH_BOND: "noto:puzzle-piece",
    Mode.FIVE_FRAME: "noto:raised-hand",
    Mode.SAME_OR_MORE: "noto:balance-scale",
    Mode.WHAT_NEXT: "noto:repeat-button",  # repeating
    Mode.PAY_EXACTLY: "noto:coin",  # a coin
    Mode.MISSING_IN_PATTERN: "noto:repeat-button",
    Mode.COINS_TOTAL: "noto:coin",
    Mode.OPPOSITE_OF: "noto:left-right-arrow",  # two ways
    Mode.OPPOSITE_HEARD: "noto:left-right-arrow",
    Mode.ORDER_SIZES: "noto:straight-ruler",  # a ruler
    Mode.SORT_IN_TWO: "noto:card-index-dividers",  # two groups
    Mode.NEXT_LONGER: "noto:straight-ruler",
    Mode.LONG_OR_SHORT: "noto:straight-ruler",
}
PICTURES.update(  # the lesson kinds: one picture a round type, whichever skill
    {
        Mode(lessonmodes.value(k, s)): {
            "detail": "noto:open-book",
            "truefalse": "noto:check-mark-button",
            "gap": "noto:memo",
            "new": "noto:light-bulb",
        }[k]
        for s in lessonmodes.skills()
        for k in lessonmodes.KINDS
    }
)
# What each kind asks, for the list a person picks from (GET /api/modes), Mixed last.
MODE_NAMES: dict[Mode, tuple[str, str]] = {
    **{m: (t.name, t.description) for m, t in TEMPLATES.items()},
    Mode.MIXED: ("Mixed", "A different kind of round each time"),
}
# The skills each kind gives evidence on (any role), for the Content screen; tests/unit/test_content.py checks they exist.
MODE_SKILLS: dict[Mode, tuple[str, ...]] = {m: tuple(s for s, _ in t.skills) for m, t in TEMPLATES.items()}


@cache
def _content(mode: Mode) -> tuple[tuple[str, int], ...]:
    t = TEMPLATES[mode]
    named = {s for s, _ in t.skills}
    # Every kind counts the packs behind the lexicon (words and the phonics inventory) as drawn from, even the two that
    # only use numbers (Missing number, Order): over-claiming only refuses a rebuild that would have matched, while
    # under-claiming would judge an old answer against a changed round, which is the bug this guards against.
    # The sentences are the exception: only Hear and find says one, and counting them for every kind would refuse
    # every other kind's rebuild each time a sentence is written.
    says = mode is Mode.HEAR_FIND
    stories = mode.value.startswith(
        "story_"
    )  # the pack of stories is read by these kinds only, as the sentences are by Hear and find
    return tuple(
        sorted(
            (p.pack, p.version)
            for p in content.load().packs
            if p.words
            or p.phonics
            or (says and p.sentences)
            or (stories and p.stories)
            or (mode in helpers.MAP_MODES and p.maps)  # a pack that only supplies the maps still changes a seeded round
            or (mode in helpers.CYCLE_MODES and p.cycles)  # likewise the cycles
            or (mode.value.startswith("lesson_") and p.lessons)  # and the lessons, whose skill another pack may define
            or any(s.id in named for s in p.skills)
        )
    )


def content_of(mode: Mode) -> dict[str, int]:
    """The packs a round of this kind draws from, each with its version: `{"words": 1, ...}`. Read from the packs on
    first use, not at import, so a broken pack still lets `flashtap content check` start and name the problem."""
    return dict(_content(mode))


def _versions(c: Mapping[str, int]) -> str:
    return ", ".join(f"{k}@{v}" for k, v in sorted(c.items())) or "no packs"


def generate(
    mode: Mode,
    choices: int,
    seed: int | None = None,
    version: int | None = None,
    content: Mapping[str, int] | None = None,
    level: int | None = None,
) -> Round:
    """One checked round. `seed` None picks one (returned in the round); the same mode, choices, seed, version, content
    and level give the same round, and the round's own (mode, version, choices, seed, content, level) rebuild it.
    `version` and `content` None are the current ones; any other is refused (only the current template and packs are
    kept). `level` None is a round with no step (the grown-up's choices, the kind's fixed range); a step must be one
    of the kind's and `choices` its step's (`at_level` makes such a round)."""
    if not MIN_CHOICES <= choices <= MAX_CHOICES:
        raise ValueError(f"choices must be between {MIN_CHOICES} and {MAX_CHOICES}, not {choices}")
    if level is not None and mode is Mode.MIXED:
        raise ValueError("a step of difficulty belongs to one kind of round, not to Mixed")
    if seed is None:
        seed = random.randrange(SEED_LIMIT)
    played = mode
    if mode is Mode.MIXED:
        # Mixed picks the kind and then the round's own seed from `seed`, so the round carries a (kind, seed) that
        # rebuilds it without going through Mixed. (0.2 drew the round from the same generator after picking the kind,
        # so a Mixed round's reported kind and seed rebuilt a different round.)
        from flashtap.templates import native_body
        from flashtap.templates.families import overlays as ov_fam

        available = native_body.available_template_ids()
        has_stories = bool(ov_fam._active_story_cache().overlays)  # pyright: ignore[reportPrivateUsage]
        has_lessons = bool(ov_fam._active_lesson_cache().overlays)  # pyright: ignore[reportPrivateUsage]
        pool = tuple(
            m
            for m in ENABLED_PRACTICE
            if (m.value in available and (not m.value.startswith("story_") or has_stories))
            if not m.value.startswith("lesson_") or has_lessons
        )
        if not pool:
            raise KeyError(
                "No practice templates are loaded in the database. Run 'flashtap templates import <bundle.json>' first."
            )
        pick = random.Random(seed)
        played = pick.choice(pool)  # never a transfer kind or a disabled kind
        seed = pick.randrange(SEED_LIMIT)
    rng = random.Random(seed)
    t = TEMPLATES[played]
    if version is not None and version != t.version:
        raise ValueError(f"{played} is at version {t.version}; version {version} is not kept")
    now = content_of(played)
    if content is not None and dict(content) != now:
        raise ValueError(
            f"{played} was made from {_versions(content)}; the packs are now {_versions(now)} and the earlier ones are "
            "not kept"
        )
    top = None
    step: Level | None = None
    if level is not None:
        if not 0 <= level < len(t.levels):
            raise ValueError(f"{played} has steps 0 to {len(t.levels) - 1}, not {level}")
        if choices != t.levels[level].choices:
            raise ValueError(f"{played} step {level} lays out {t.levels[level].choices}, not {choices}")
        step = t.levels[level]
        top = step.top
    if t.build is _native_build:
        from flashtap.templates.native_body import build_native_round

        return build_native_round(
            played,
            version=t.version,
            content_versions=now,
            choices=choices,
            seed=seed,
            level=level,
            mechanic=t.mechanic,
            skills=[SkillRole(skill=s, role=r) for s, r in t.skills],
            tpl_read_aloud=t.read_aloud,
            tpl_hover=t.hover,
            tpl_words_shown=(
                t.cue is kinds.words and (step is None or step.cue is None or step.cue >= kinds.WORDS_SHOWN)
            ),
            rng=rng,
        )
    b = t.build(rng, choices, top)
    if t.cue is not None:
        b = t.cue(b, None if step is None else step.cue)
    # Every arrangement is laid out so the pile never reads as its own answer (0.26.0, `mechanics.looks_solved`): done
    # here once for every place kind, from the round's own generator, so the round stays a function of its seed.
    pieces = unsolved(rng, b.pieces, b.places)
    heard = step is not None and step.heard
    unaided = step is not None and step.unaided
    if heard:  # the target is said and no longer shown (`kinds.heard`)
        b = kinds.heard(b)
    exposure_ms, peeks = b.exposure_ms, b.peeks
    if step is not None and step.exposure_ms is not None:  # a quick look's step sets its time and looks again
        exposure_ms, peeks = step.exposure_ms, step.peeks
    # Imported here: `nudges` is read by the template builders, which import this module.
    from flashtap.templates.nudges import nudged
    from flashtap.templates.quiet import with_names

    made = check(
        Round(
            mode=played,
            version=t.version,
            content=now,
            choices=choices,
            seed=seed,
            level=level,
            mechanic=t.mechanic,
            skills=[SkillRole(skill=storypictures.credited(s, b.show), role=r) for s, r in t.skills],
            prompt=b.prompt,
            say=b.say or b.prompt,
            lead=b.lead,
            hear=b.hear,
            show=b.show,
            clock=b.clock,
            until=b.until,
            fraction=b.fraction,
            drawing=b.drawing,
            map=b.map,
            ring=b.ring,
            chart=b.chart,
            grid=b.grid,
            stamps=b.stamps,
            mixer=b.mixer,
            experiment=b.experiment,
            ladder=b.ladder,
            sequencer=b.sequencer,
            run=b.run,
            display=b.display,
            exposure_ms=exposure_ms,
            peeks=peeks,
            options=b.options,
            answer=b.answer,
            pieces=pieces,
            places=b.places,
            done_feedback=b.done_feedback,
            miss=b.miss,
            read_aloud=(t.read_aloud and not unaided) or b.read_aloud,
            say_on_hover=((t.read_aloud or t.hover) and not unaided) or b.say_on_hover,
        )
    )
    return nudged(played.value, with_names(made))


def at_level(
    mode: Mode,
    level: int,
    seed: int | None = None,
    version: int | None = None,
    content: Mapping[str, int] | None = None,
) -> Round:
    """A round of `mode` at step `level`, with the step's number of choices."""
    if mode is Mode.MIXED:
        raise ValueError("a step of difficulty belongs to one kind of round, not to Mixed")
    t = TEMPLATES[mode]
    if not 0 <= level < len(t.levels):
        raise ValueError(f"{mode} has steps 0 to {len(t.levels) - 1}, not {level}")
    return generate(mode, t.levels[level].choices, seed, version, content, level)


def tries_allowed(tries: int, r: Round) -> int | None:
    """How many tries a round allows before it counts as missed: None for no limit (tries 0). A choose round counts
    taps, at most one fewer than its options so the last one is never a give-away; a place round counts checks."""
    if tries <= 0:
        return None
    if r.mechanic in PLACE:
        return tries
    return max(1, min(tries, len(r.options) - 1))

"""Voice clips: every line Flashtap says, recorded once in one UK voice, with the browser's voice as the fallback.

Browser voices differ by device, some read "Find the" in an American accent, and none can say a phonics sound alone
(/ʃ/ comes out as "es aitch" or nothing). So each line a round can say is made once by strata-models' `speak` role
(`flashtap voice build`, through `strata_python.clients.models`) and kept with its provenance; the web app plays the
clips (strata-react's `speak(parts)`) and the browser says only what has no clip.

- **Lines** are sentences and sounds. `say` text is split by `segments`: a sound on its own is written `/IPA/`
  (`kinds.choose.sound_token`), everything else is cut into sentences, and a list of numbers ("0, 1, 8 and 10.") into
  its numbers, since every list would be a line of its own. The web app splits the same way (`web/play/voice.ts`;
  both are tested against `web/tests/fixtures/voice-segments.json`), so a clip is found by the sentence's own text.
  A sentence that ends in a noun is made as two clips, its head and the noun phrase (`split`, 0.45.0), and a
  player joins them (`parts`; see "slots" below).
- **Rounds made overnight** (`engine/made.py`) say every line as one whole clip, with no join (`check_whole`,
  0.130.0): the night job makes them and checks each is there, of a sensible length and heard back.
- **Which lines** (`lines()`): what every template says and answers over a sweep of seeds, choices and steps of difficulty, the sentences the
  web app builds around them (`web/play/turns.ts`, `web/play/Board.tsx`; kept in step by hand, see `APP_LINES`), and each
  sound of the phonics inventory, with each kind's own sentences (`lines_for`: the server's voice build makes only the
  kinds learners can reach, `policy.within_reach`, 0.45.0), kept in `lines.json` beside the clips under a hash of the code and packs (0.44.0), so
  the minutes-long sweep runs again only when either changes. A template that is no built-in kind is swept too, once
  learners can be offered it (`sweep_templates`), as are its lines for the learners its band is near (`jobs.reachable`). tests/unit/test_voice.py checks that rounds from seeds outside the sweep say nothing
  new, so a line is never silently left to the browser.
- **Sounds**: every phonics sound is made by `speak`'s `sound` (strata-models #112, 2026-11-24). A vowel is said from
  its IPA as written; a consonant is said at the start of a carrier syllable and cut from before the vowel, so /m/ is
  "mmm", not "muh": Kokoro asked for a lone consonant wraps it in a vowel ("uh-sh-uh"), the mistake phonics teaching
  works to undo, which is why consonants were recorded by a person until 0.17.0. A person can still record any sound
  in the app (the Sounds screen, `PUT /api/v1/voice/recordings`), and a recording always wins over a made clip. Until a
  sound has a clip the browser says a description ("the first sound in ship"), never the letters, which would give the
  answer.
- **Talk** (`talk.py`): the varied lines around a round (cheers, have another go, the kind coming up), written ahead
  of time by strata-models' `write` role, with the learner's nickname filled in here. `build` makes them like any
  other line; `wanted()` adds them for the learners there are.
- **The store** is a folder beside the settings (`~/.flashtap/voice/`, moved with `FLASHTAP_HOME`): `manifest.json`
  (line -> file, source, voice, model, settings hash) and `clips/<sha256 of the file>.wav`, named by content so the
  browser may cache a clip forever. A recording is never replaced by `build`. Nothing here is in git: a recording is
  a person's voice (AGENTS.md rule 8).
"""

import hashlib
import json
import logging
import multiprocessing
import os
import re
from collections.abc import Callable, Container, Iterable, Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache, partial
from itertools import repeat
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import BaseModel
from strata_python import files, oslib
from strata_python.clients.models import RoleSettings, Unavailable, role_settings
from strata_python.contracts import ApiModel
from strata_python.wav import read_wav
from strata_python.wer import word_errors

from flashtap import blend, cues, lexicon, rounds, settings, talk, wordsource
from flashtap.mechanics import InvalidRound, Mechanic
from flashtap.templates.domains import dates, timekeeping
from flashtap.templates.quiet import QUIET_TILES

if TYPE_CHECKING:
    from strata_python.templates import Step

    from flashtap.templates.runtime import BuiltTemplateRound, RuntimeTemplate

APP = "flashtap"  # the app name strata-models files the jobs under
DEFAULT_VOICE = "bf_emma"  # Kokoro's UK English voices start b (bf_ female, bm_ male); a clear, unhurried one
LANGUAGE = "en-gb"
MAX_RECORDING_S = 10.0
MAX_RECORDING_BYTES = 4_000_000

Source = Literal["generated", "recorded"]

_SOUND = re.compile(r"(/[^/\s]+/)")
_SENTENCE_END = re.compile(r"(?<=[.?!])\s+")
_EDGE = re.compile(r"^[\s.,;:!?]+|\s+$")
_NUMBER_LIST = re.compile(r"^\d+(?:, \d+)* and \d+[.?!]$")  # "0, 1, 8 and 10." (Order's answer)
# IPA vowel letters of the inventory (traditional British transcription): a sound with one is said from its IPA.
_VOWEL_LETTERS = set("aeiouæɪɒʌʊəɜɑɔ")


def segments(text: str) -> list[str]:
    """The lines of a sentence or prompt, in order: each `/IPA/` sound on its own, the rest cut into sentences."""
    out: list[str] = []
    for piece in _SOUND.split(text):
        if _SOUND.fullmatch(piece):
            out.append(piece)
            continue
        for sentence in _SENTENCE_END.split(piece):
            s = " ".join(sentence.split())
            if not _EDGE.sub("", s):  # a lone "." left between two sounds is not a line
                continue
            s = s.lstrip(" .,;:")
            if _NUMBER_LIST.match(s):  # a list of numbers is its numbers, one clip each: 11 lines, not every list
                out.extend(re.findall(r"\d+", s))
            else:
                out.append(s)
    return out


def phoneme_of(line: str) -> str | None:
    """The IPA of a sound line (`/ʃ/` -> `ʃ`), None for a sentence."""
    return line[1:-1] if _SOUND.fullmatch(line) else None


def is_vowel(phoneme: str) -> bool:
    return any(c in _VOWEL_LETTERS for c in phoneme)


_CLUSTERS = frozenset({"ks", "kw"})  # one grapheme, two consonant sounds (tʃ and dʒ are one sound each)


def describe(phoneme: str) -> str:
    """What the browser says for a sound with no clip: where it is heard in an example word ("the first sound in
    ship"). Never the letters, which are the answer, and never the sound itself, which a browser voice cannot say."""
    gpcs = [g for g in lexicon.words().gpcs if g.phoneme == phoneme and g.example]
    # x is /ks/ and qu /kw/: two sounds, so "the last sound in fox" would name /s/ alone, which an s tile also makes
    what = "two sounds" if phoneme in _CLUSTERS else "sound"
    for g in gpcs:
        if g.example.startswith(g.grapheme):
            return f"the first {what} in {g.example}"
    for g in gpcs:
        if g.example.endswith(g.grapheme):
            return f"the last {what} in {g.example}"
    return f"the sound in {gpcs[0].example}" if gpcs else "a sound"


# ---- slots: a sentence made of two clips --------------------------------------------------------------------------
#
# The owner, 2026-12-01: "perhaps some can be templated? Sure "that's N ducks" is an example of one where fine to swap
# in the number", and "by only allowing nouns to be substituted then it avoids the choppiness, especially if we tweak
# the generation to optimise gap length". So a sentence that ends in a noun phrase (a picture's word, with its number
# or article; a number or an amount; a time; a kind's name) is made as two clips: its head ("No, that’s") and the noun
# phrase with the sentence's end ("twenty to nine."). Never more than one cut, never inside the noun phrase, and the
# noun phrase keeps its own article, so "the" is said with its noun. Both clips are made with `PART_EDGE` of silence
# at their ends, not the service's 0.05 s, so the join is a word gap. On the full sweep this made 16,879 round
# sentences into 11,197 clips, and the 16,512 choices of two ("Counting or Listen?") into a head and a tail per kind.
#
# Only the build knows the nouns (`split`). A player finds the join from the clips it has (`parts`, and its twin
# `partsOf` in web/play/voice.ts, both walked through web/tests/fixtures/voice-segments.json): a line's own clip first,
# else the last space where both sides have one. So a sentence voiced whole before 0.45.0 keeps its clip.

PART_EDGE = 0.02  # seconds of silence the speak role keeps at each end of a part (its default is 0.05 s)

_WORD_NUMBER = (
    r"(?:(?:twenty|thirty|forty|fifty)(?:-(?:one|two|three|four|five|six|seven|eight|nine))?|one|two|three|four|five|"
    r"six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)"
)
_TIME = (
    rf"(?:(?:{_WORD_NUMBER} minutes? |quarter |half |{_WORD_NUMBER} )(?:past|to) {_WORD_NUMBER}|{_WORD_NUMBER} o’clock)"
    r"(?: in the (?:morning|afternoon|evening)| at night)?"
)
_AMOUNT = r"(?:£?\d+(?::\d+)?(?:p| am| pm)?)"


@cache
def _slot() -> re.Pattern[str]:
    """A noun phrase that ends a sentence, after a space: what `split` cuts off."""
    words = lexicon.words().all
    nouns = {w for t in words for w in (t.word, t.many)} | {t.name for t in rounds.TEMPLATES.values()}
    noun = "|".join(re.escape(n) for n in sorted(nouns, key=len, reverse=True))
    phrase = rf"(?:(?:the |a |an )?(?:{_AMOUNT} )?(?:{noun})|{_TIME}|{_AMOUNT})"
    return re.compile(rf"(?:^|(?<= ))(?:{phrase})[.?!]?$")


def split(line: str) -> tuple[str, ...]:
    """The clips the build makes for `line`: its head and its closing noun phrase, or the line alone. The phrase is
    the longest one that ends the line, so a time is never cut inside ("eleven minutes past" + "two"), and a line
    that is all one phrase stays whole. A head with a number in it stays with its tail: "No, 3 and 4 make" is said
    for one sum only, so cutting it saves nothing and puts a join between a sum and its answer; nor is a list cut
    before its last item ("as in ship, shop and" + "fish.")."""
    m = _slot().search(line)
    if m is None or m.start() == 0 or phoneme_of(line) is not None:
        return (line,)
    head = line[: m.start()].rstrip()
    if re.search(r"\d", head) or head.endswith((",", " and")):  # a list's last item stays with the list
        return (line,)
    return (head, m.group())


def clip_edges(lines: Iterable[str]) -> dict[str, float | None]:
    """The clips `lines` are made as (each `split`, in order, once) and the silence each is made with at its ends:
    `PART_EDGE` for a part of a line, None (the speak role's own) for a line made whole."""
    out: dict[str, float | None] = {}
    for line in lines:
        cut = split(line)
        for part in cut:
            if len(cut) > 1:
                out[part] = PART_EDGE  # also a line said whole somewhere ("Listen?"): its ends join it here
            else:
                out.setdefault(part, None)
    return out


def made(lines: Iterable[str]) -> list[str]:
    """The clips `lines` are made as, in order (`clip_edges`)."""
    return list(clip_edges(lines))


def parts(line: str, have: Container[str]) -> list[str] | None:
    """The clips a player says `line` with: its own, else a head and a tail it has both of (the last such space),
    else None (the browser says it). The twin of `partsOf`'s lookup in web/play/voice.ts."""
    if line in have:
        return [line]
    at = len(line)
    while (at := line.rfind(" ", 0, at)) > 0:
        if line[:at] in have and line[at + 1 :] in have:
            return [line[:at], line[at + 1 :]]
    return None


RUN_GAP_SAID = "missing"  # how a run's gap ("?") is said as Play reads the run (web/play/turns.ts `RUN_GAP_SAID`)


# Sentences the web app says that no round carries, or builds from a round's own (web/play/turns.ts feedback and
# placeFeedback, PlayScreen's pick, break and faces). Kept in step by hand: a sentence missing here is said by the
# browser, which still works, and tests/unit/test_voice.py pins these against play.ts's wording.
GIVE_N_SAID = ("That’s too many.", "That’s not enough.")  # after the count in a give-a-number round (turns.ts)
APP_LINES = (
    # the worked examples shown before a first placing round (web/play/WatchFirst.tsx)
    "Watch. Tap a picture, then tap where it goes.",
    "Watch. Put them in order, the first one first.",
    "Watch. Put each picture with its partner.",
    "Watch. Put each picture where it belongs.",
    "Try again.",
    "Not yet.",
    "Here is the answer.",
    *GIVE_N_SAID,
    "Which one next?",
    "How was the last round?",
    "Time for a break?",
)

# What the web app asks when it offers a game between rounds, one for each of `games.GAMES` (web/src/games.tsx). Apart
# from `APP_LINES` because a journey (player/journey.py) carries those, and nothing offers a game there.
GAME_LINES = ("Shall we play Post Island, or do more of these?",)

# What strata-react's exercise boards print or say whatever the round: their fixed buttons, which Play says as one is
# pointed at or pressed (web/play/SaidButtons.tsx), and what Play says of a check the server had no words for
# (web/play/TemplateBoard.tsx). Apart from `APP_LINES` because a journey carries no such board.
BOARD_LINES = (
    "Not quite yet.",
    "Have another try.",
    "Have another go.",
    "Thank you.",
    "This one is not marked.",
    "Check",
    "Undo",
    "Clear",
    "Start again",
    "Same",
    "Yes",
    "No",
    "None",
    "Nobody",
    "Bigger numbers",  # the number line and keys under a board with a box to type in (strata-react `TypingPad`)
    "Next box",
    "Delete",
    "Space",
    "Capitals",
    "Small letters",
    *(f"{colour} way" for colour in ("blue", "red", "green", "purple", "orange", "pink")),  # a route, by its line
    *("corner", "edge", "square", "side"),  # a part of a shape, pressed to count it: each alike, so no name counts them
    *(str(n) for n in range(21)),
)

SWEEP_SEEDS = (
    1200  # seeds per template and number of choices: at 1,000 the rounds already said everything (test_voice.py)
)
# Seeds per step of difficulty. A step is one number of choices, not seven, and the higher steps pair every countable
# picture with every number to 10, so they need more seeds each to say everything (at 1,200, "Put 10 peppers" was missed).
STEP_SEEDS = 6000
# Seeds for a kind over the week or the year (0.32.0): 7 days or 12 months say every line within 50 seeds, and the
# full counts made the sweep, one cold call per test process, run past CI's 300 s timeout on Windows with coverage.
# The clock kinds (0.33.0) keep the full counts: up to 144 times each, and 300 seeds missed some ("Find twenty to
# four."); they are quick to build, so the sweep took 105 s with them, against 100 s without.
DATE_SEEDS = 300
# Seeds for a Set the clock kind (0.34.0): its rounds lay out every time on the hand's grid whatever the number of
# choices, so one number of choices is swept, and 1,500 seeds ask every one of its at most 144 times (about 720 are
# needed on average); swept like the others, its 144 options per round took the sweep from 105 s to over 200 s.
SET_SEEDS = 1500
BUILT = frozenset(
    {Mechanic.SET_CLOCK, Mechanic.BUILD_CHART, Mechanic.STAMP_GRID, Mechanic.MIX_PAINTS, Mechanic.STEP_PATTERN}
)  # kinds that lay out every answer, swept at SET_SEEDS
# The other kinds of telling the time in full (0.34.0) are swept at their most choices only: the times and words a
# round can say do not depend on how many it lays out, and the most choices say the most of them per round (the
# sweep's count of lines is the same as with every number of choices). With every number of choices the sweep took
# over 200 s, against 105 s before them; this way 143 s. Their steps keep every seed: at 1,200, 318 lines went unsaid.


@cache
def _cut(text: str) -> tuple[str, ...]:
    """`segments`, kept: the sweep cuts the same few thousand sentences hundreds of thousands of times."""
    return tuple(segments(text))


def round_lines(r: rounds.Round) -> Iterable[str]:
    yield from _cut(r.say)
    yield from _cut(r.hear)  # what the big speaker replays, where it is not the question
    for o in r.options:
        yield from _cut(o.feedback)
    if r.options:  # a choose round missed: play.ts adds where the answer was
        right = next(o for o in r.options if o.correct)
        yield from _cut(
            right.reveal or f"The right one was {right.word if right.word.isdigit() else f'the {right.word}'}."
        )
    if r.done_feedback:
        yield from _cut(r.done_feedback)
    if r.miss:
        yield from _cut(r.miss)
    if r.run:  # read a part at a time after the question, the gap as "missing" (0.32.0)
        yield from (RUN_GAP_SAID if p == "?" else p for p in r.run)
    if r.read_aloud or r.say_on_hover:  # each tile's word, said as Play reads the tiles in turn and on hover (0.32.0)
        yield from (t.word for t in (*r.options, *r.pieces, *r.places))
    if r.mechanic is Mechanic.GIVE_N:
        basket = r.places[0]
        for n in range(len(r.pieces) + 1):
            yield f"You put {n} in {basket.word}."


log = logging.getLogger(__name__)


def _lines_of(made: Callable[[], Iterable[str]], round_of: str) -> list[str] | None:
    """One swept round's lines, or None for a round that cannot be made: it is logged, and every other line is still
    voiced (one such round had stopped the whole build)."""
    try:
        return list(made())
    except InvalidRound as why:
        log.error("left out of the voice sweep: %s: %s", round_of, why)
        return None


def sweep(seeds: Iterable[int], step_seeds: Iterable[int] | None = None) -> set[str]:
    """Every line the rounds of these seeds say (`sweep_kinds`, joined)."""
    return set[str]().union(*sweep_kinds(seeds, step_seeds).values())


def _is_sweepable(mode: rounds.Mode) -> bool:
    """True when `mode` has its template or overlay loaded in scoped context or the database."""
    from flashtap import lessonmodes
    from flashtap.templates import native_body
    from flashtap.templates.families import overlays as ov_fam

    if mode.value.startswith("story_"):
        kind = mode.value.removeprefix("story_")
        cache_obj = ov_fam._active_story_cache()  # pyright: ignore[reportPrivateUsage]
        if not cache_obj.overlays:
            return False
        if kind == "answer":
            return bool(cache_obj.questions())
        if kind == "heard":
            return len(cache_obj.ordered) >= 1
        return bool(cache_obj.pool(kind))
    if mode.value.startswith("lesson_"):
        cache_obj = ov_fam._active_lesson_cache()  # pyright: ignore[reportPrivateUsage]
        if not cache_obj.overlays:
            return False
        pair = next(
            ((k, s) for s in lessonmodes.skills() for k in lessonmodes.KINDS if lessonmodes.value(k, s) == mode.value),
            None,
        )
        if pair is None:
            return False
        return bool(cache_obj.pool(pair[0], skill=pair[1]))  # type: ignore[arg-type]
    return mode.value in native_body.available_template_ids()


# The most processes a sweep takes, however many cores there are: it runs beside the game it is making clips for,
# and one per core drove the machine to a load of 52 and rounds to 19 s to load (the owner, 2026-12-30).
SWEEP_WORKERS = 4


def sweep_workers(kinds: int) -> int:
    """How many processes share out `kinds` kinds."""
    return min(kinds, os.cpu_count() or 1, SWEEP_WORKERS)


def sweep_kinds(seeds: Iterable[int], step_seeds: Iterable[int] | None = None) -> dict[rounds.Mode, set[str]]:
    """Every line the rounds of these seeds say, over every loaded template and number of choices, and every step of
    difficulty (the engine's steps reach numbers the rounds by hand never ask about: "Put 8 ducks in the basket.").

    One kind per process (0.34.0): the sweep builds about two million rounds, which took 270 s of the tests' 300 s
    limit under coverage once telling the time in full came in. A kind's lines depend only on the kind and the
    seeds, so the kinds are shared out (at most SWEEP_WORKERS at once) and their lines joined; spawned, not forked,
    so every OS runs it the same way."""
    from flashtap.templates import native_body

    every = list(seeds)
    stepped = every if step_seeds is None else list(step_seeds)
    kinds = [m for m in rounds.PLAYABLE if m not in rounds.DISABLED and _is_sweepable(m)]
    if not kinds:
        return {}
    workers = sweep_workers(len(kinds))
    if workers < 2 or len(kinds) < 2 or native_body.has_scoped_override():
        return {mode: _sweep_kind(mode, every, stepped) for mode in kinds}
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        # Slowest first (the kinds with the most steps), so no process is left with a long kind at the end.
        kinds.sort(key=lambda m: -len(rounds.TEMPLATES[m].levels))
        return dict(zip(kinds, pool.map(_sweep_kind, kinds, repeat(every), repeat(stepped)), strict=True))


def _swept_round(mode: rounds.Mode, choices: int, seed: int) -> list[str]:
    made = _lines_of(
        lambda: round_lines(rounds.generate(mode, choices, seed)), f"{mode.value} choices {choices} seed {seed}"
    )
    return made or []


def _swept_step(mode: rounds.Mode, level: int, seed: int) -> list[str]:
    where = f"{mode.value} step {level} seed {seed}"
    return _lines_of(lambda: round_lines(rounds.at_level(mode, level, seed)), where) or []


def _sweep_kind(mode: rounds.Mode, every: list[int], stepped: list[int]) -> set[str]:
    """`sweep` for one kind of round."""
    from flashtap.templates import native_body

    declared = native_body.every_native_round(mode)
    if declared is not None:  # its template says what fills it, so nothing has to be searched for
        return {line for r in declared for line in round_lines(r)}
    seen: set[str] = set()
    t = rounds.TEMPLATES[mode]
    dated = t.cue is dates.cue
    widest = t.skills[0][0] in timekeeping.SKILLS  # every number of choices says the same lines (above)
    if rounds.TEMPLATES[mode].mechanic in BUILT:
        sets = stepped[:SET_SEEDS]  # all 1,500 in the real sweep, which steps through 6,000; fewer in a small one
        for seed in sets:
            seen.update(_swept_round(mode, rounds.MIN_CHOICES, seed))
        tops: dict[int | None, int] = {}  # a step's cue changes what is drawn, never said: one step per `top`
        for level, step in enumerate(rounds.TEMPLATES[mode].levels):
            tops.setdefault(step.top, level)
        for level in tops.values():
            for seed in sets:
                seen.update(_swept_step(mode, level, seed))
        return seen
    for choices in [rounds.MAX_CHOICES] if widest else range(rounds.MIN_CHOICES, rounds.MAX_CHOICES + 1):
        for seed in every[:DATE_SEEDS] if dated else every:
            seen.update(_swept_round(mode, choices, seed))
    # A step's rounds are a function of its seed, its number of choices and its `top`: the rest of a step (its cue,
    # how long a quick look shows) changes what is drawn or when, never what is said, so steps that share those two
    # are swept once (the day and month kinds' cue steps had made the sweep run past CI's timeout on Windows).
    swept: set[tuple[int, int | None]] = set()
    for level, step in enumerate(rounds.TEMPLATES[mode].levels):
        if (step.choices, step.top) in swept:
            continue
        swept.add((step.choices, step.top))
        for seed in stepped[:DATE_SEEDS] if dated else stepped:
            seen.update(_swept_step(mode, level, seed))
    return seen


# A template's rounds are built this many seeds at a time, until that many in a row say nothing new (or `STEP_SEEDS` is
# reached): most say their few dozen lines within the first hundred seeds, at about 3 ms a round.
TEMPLATE_BLOCK = 300


def template_only() -> dict[str, "RuntimeTemplate"]:
    """The templates learners can be offered (live, or on trial) that are no built-in kind: they exist only in the
    database, so a sweep of `rounds.PLAYABLE` never meets them."""
    from flashtap.templates import native_body

    return {
        tid: t
        for tid, t in native_body.load_active_runtime_templates().items()
        if tid not in rounds.Mode._value2member_map_ and (t.status in ("live", "trial") or t.trial_version is not None)
    }


# The fields of a board's stimulus that print or name a button; the last two are a sorting round's boxes ("odd", "even").
BOARD_WORDS = frozenset({"label", "name", "word", "matching_label", "complement_label"})
BUTTON_WORDS = 6  # a longer label is a passage, not a button


def board_lines(stimulus: Mapping[str, Any]) -> Iterable[str]:
    """What one of strata-react's exercise boards says besides its question: its own instruction, where that is another
    sentence, and the words of its tiles, cards and groups, which Play says as one is pointed at or pressed. Nothing for
    a round with no board of its own (`kind`)."""
    if not isinstance(stimulus.get("kind"), str):
        return
    yield from _cut(str(stimulus.get("instruction") or stimulus.get("prompt") or ""))
    yield from _button_words(stimulus)


def _button_words(at: object) -> Iterable[str]:
    if isinstance(at, Mapping):
        found = cast("Mapping[str, object]", at)
        token = found.get("token")
        if isinstance(token, str):  # a pattern's tile, named as `patternItemName` in strata-react does
            shape, colour, count = found.get("shape"), found.get("colour"), found.get("count")
            what = str(shape) if shape else token if count is None else f"{count} {token}"
            yield f"{colour} {what}" if colour and colour != what else what
        kind = found.get("kind")
        if "id" in found and not found.get("name") and isinstance(kind, str) and kind.replace(" ", "").isalpha():
            yield kind  # a figure with no name is said as what it is ("duck")
        for key, value in found.items():
            if key in BOARD_WORDS and isinstance(value, str):
                if 0 < len(value.split()) <= BUTTON_WORDS and any(c.isalpha() for c in value):
                    yield value
            else:
                yield from _button_words(value)
    elif isinstance(at, list | tuple):
        for each in cast("Iterable[object]", at):
            yield from _button_words(each)


def unmade(store: "Store", texts: Iterable[str]) -> list[str]:
    """The lines of `texts` that no clip says, whole or in parts: what the browser's voice is saying instead."""
    have = store.read().clips
    return list(dict.fromkeys(line for text in texts for line in segments(text) if parts(line, have) is None))


def template_lines(b: "BuiltTemplateRound", step: "Step") -> Iterable[str]:
    """`round_lines` for a round built from a template, as `web/play/TemplateBoard.tsx` lays it out."""
    r = b.built
    from flashtap.templates.runtime import says_names

    yield from _cut(r.say or r.prompt)
    yield from _cut(r.hear)  # what the big speaker replays, where it is not the question
    for o in r.options:
        yield from _cut(o.feedback)
    right = next((o for o in r.options if o.correct), None)
    if right is not None:
        yield from _cut(
            right.reveal or f"The right one was {right.word if right.word.isdigit() else f'the {right.word}'}."
        )
    yield from _cut(r.done_feedback)
    yield from _cut(str(r.stimulus.get("miss") or ""))
    yield from board_lines(r.stimulus)
    yield from (RUN_GAP_SAID if p == "?" else p for p in r.stimulus.get("run") or ())
    if (step.aids.read_aloud and not r.stimulus.get(QUIET_TILES)) or says_names(b, step.aids.say_on_hover):
        yield from (t.word for t in (*r.options, *r.pieces, *r.places) if t.word)
    if b.spec.mechanics.interaction == Mechanic.GIVE_N and r.places:
        yield from (f"You put {n} in {r.places[0].word}." for n in range(len(r.pieces) + 1))


def _built_lines(made: Callable[[], "BuiltTemplateRound"], step: "Step") -> Iterable[str]:
    return template_lines(made(), step)


def sweep_templates(step_seeds: int = STEP_SEEDS) -> dict[str, set[str]]:
    """Every line the rounds of each `template_only` template say, at every step, the version on trial included."""
    from flashtap.templates import native_body
    from flashtap.templates.runtime import build_template_round, expand_candidates, resolve_template_spec

    engine = native_body.active_db_engine()
    only = template_only()
    out: dict[str, set[str]] = {tid: set() for tid in only}
    for t in expand_candidates(only):
        specs = [(t.version, t.spec)]
        if t.trial_version is not None and t.trial_version != t.version:
            specs.append((t.trial_version, resolve_template_spec(engine, t.id, t.trial_version)[0]))
        seen = out[t.id]
        for version, spec in specs:
            for level, step in enumerate(spec.steps):
                for block in range(0, step_seeds, TEMPLATE_BLOCK):
                    before, left_out = len(seen), False
                    for seed in range(block, min(block + TEMPLATE_BLOCK, step_seeds)):
                        made = partial(
                            build_template_round,
                            engine,
                            t.id,
                            version=version,
                            level=level,
                            seed=seed,
                            spec_override=spec,
                            target_skill=t.target_skill,
                        )
                        where = f"{t.id} v{version} step {level} seed {seed}"
                        said = _lines_of(partial(_built_lines, made, step), where)
                        left_out = left_out or said is None
                        seen.update(said or ())
                    if len(seen) == before and not left_out:  # a left-out seed may have held a line: look further
                        break
    return out


def swept_seeds(mode: rounds.Mode) -> int:
    """How many seeds of each step of `mode` the sweep voices (`_sweep_kind`): a round made at a step with a seed below
    this says only lines the voice build has made, which is how a journey's rounds are chosen (player/journey.py)."""
    if rounds.TEMPLATES[mode].mechanic in BUILT:
        return SET_SEEDS
    return min(STEP_SEEDS, DATE_SEEDS) if rounds.TEMPLATES[mode].cue is dates.cue else STEP_SEEDS


# `lines()` kept beside the clips (0.44.0): the sweep is about four minutes of one core (two million rounds), run at
# every server start and in three integration tests at once, which with the measures kinds passed CI's 300 s limit on
# Windows. The lines are a function of the code and the packs alone, so they are kept under a hash of both and swept
# again only when either changes.
LINES_FILE = "lines.json"


class Swept(BaseModel):
    """`LINES_FILE`: every line (`lines()`), the sentences each kind of round says (`kinds`, by mode, or by id for a
    template that is no built-in kind), and the
    `fingerprint` of the code and packs they were swept from."""

    key: str
    lines: list[str]
    kinds: dict[str, list[str]] = {}


@cache
def _source_fingerprint() -> bytes:
    """Digest of package Python, TOML, and snapshot files (computed once per process)."""
    root = Path(__file__).parent
    h = hashlib.sha256()
    for f in sorted([*root.rglob("*.py"), *root.rglob("*.toml"), *(root / "snapshots").glob("*")]):
        if f.is_file():
            h.update(f.relative_to(root).as_posix().encode())
            h.update(f.read_bytes())
    return h.digest()


def fingerprint() -> str:
    """A hash of every file and active DB template/overlay revision the lines can depend on (not the voice's clips)."""
    from flashtap.templates import native_body
    from flashtap.templates.families import overlays as ov_fam

    h = hashlib.sha256(_source_fingerprint())
    for live in (
        wordsource.kept(),
        wordsource.kept_sounds(),
        wordsource.kept_spelling(),
    ):  # words read live change what rounds say
        h.update(json.dumps(live, sort_keys=True).encode())
    try:
        catalog = native_body.load_active_runtime_templates()
    except Exception:
        catalog = {}
    for tid, rt in sorted(catalog.items()):
        h.update(f"tpl:{tid}@{rt.version}:{rt.content_hash}".encode())
        if tid not in rounds.Mode._value2member_map_:  # swept only once learners can be offered it (`template_only`)
            h.update(f":{rt.status}:{rt.trial_version}".encode())
        elif rt.trial_version is not None:  # a built-in kind's trial may bring a short cue of its own (`_add_cues`)
            h.update(f":trial:{rt.trial_version}".encode())
    try:
        active_overlays = (
            *ov_fam._active_story_cache().overlays,  # pyright: ignore[reportPrivateUsage]
            *ov_fam._active_lesson_cache().overlays,  # pyright: ignore[reportPrivateUsage]
        )
    except Exception:
        active_overlays = ()
    for ov in sorted(active_overlays, key=lambda o: (o.overlay_kind, o.id)):
        h.update(f"ov:{ov.overlay_kind}:{ov.id}:{ov.status}".encode())
    return h.hexdigest()


def choices_of_two(modes: Iterable[str]) -> set[str]:
    """What Play asks when it offers a choice of two of these kinds ("Counting or Listen?", PlayScreen PickOne)."""
    named = template_only()
    titles = [
        rounds.TEMPLATES[rounds.Mode(m)].name if m in rounds.Mode._value2member_map_ else named[m].title
        for m in modes
        if m in rounds.Mode._value2member_map_ or m in named
    ]
    return {f"{a} or {b}?" for a in titles for b in titles if a != b}


def _add_cues(kinds: dict[str, set[str]]) -> None:
    """Each kind's short cue among its lines (`cues.py`), a version on trial's too: the round does not carry it, so its
    sweep never meets it."""
    from flashtap.templates import native_body
    from flashtap.templates.runtime import resolve_template_spec

    try:
        templates = native_body.load_active_runtime_templates()
    except Exception:  # as `fingerprint`: with no database there are no templates, and the built-in cues still stand
        templates = {}
    for kind, said in kinds.items():
        tpl = templates.get(kind)
        declared = [tpl.spec.extensions if tpl is not None else None]
        if tpl is not None and tpl.trial_version is not None and tpl.trial_version != tpl.version:
            declared.append(
                resolve_template_spec(native_body.active_db_engine(), kind, tpl.trial_version)[0].extensions
            )
        said.update(found[1] for x in declared if (found := cues.of(kind, x)) is not None and found[1])


def swept(seeds: int = SWEEP_SEEDS, step_seeds: int = STEP_SEEDS) -> Swept:
    """`kept()` worked out afresh, with no cache: the sweep, the app's own sentences, a choice of two and the sounds,
    with each kind's own sentences. Fewer seeds make a small sweep with the same shape, which is how the tests check
    everything but its reach."""
    kinds: dict[str, set[str]] = {m.value: said for m, said in sweep_kinds(range(seeds), range(step_seeds)).items()}
    kinds |= sweep_templates(step_seeds)
    _add_cues(kinds)
    said = (
        set[str]().union(*kinds.values())
        | set(APP_LINES)
        | set(GAME_LINES)
        | set(BOARD_LINES)
        | choices_of_two([*(m for m in rounds.PLAYABLE if m not in rounds.DISABLED), *template_only()])
    )
    sounds: list[str] = []
    for g in lexicon.words().gpcs:
        token = f"/{g.phoneme}/"
        if token not in sounds:
            sounds.append(token)
    return Swept(
        key=fingerprint(),
        lines=sorted(s for s in said if not _is_sound(s)) + sounds,
        kinds={kind: sorted(x for x in lines if not _is_sound(x)) for kind, lines in kinds.items()},
    )


@cache
def kept() -> Swept:
    """The lines, read from `LINES_FILE` when it was written by this code over these packs, else swept and kept there."""
    return kept_or_made(home() / LINES_FILE, fingerprint(), swept)


def _is_sound(line: str) -> bool:
    """A phonics sound on its own: made for every build, whatever the kinds. A blend (`/k.æ.t@70/`, `flashtap.blend`) is
    written like one but belongs to the kind that says it, so it is swept and wanted with that kind's sentences."""
    return phoneme_of(line) is not None and blend.parse(line) is None


def lines() -> list[str]:
    """Every line Flashtap says, sentences first (sorted), then the phonics sounds in the inventory's order."""
    return kept().lines


def lines_for(modes: Iterable[str]) -> list[str]:
    """The lines these kinds of round need (their sentences, a choice of two of them, the app's own sentences and
    every sound), in `lines()`'s order: what a build for the kinds learners can reach makes (the owner, 2026-12-01:
    clips "made on an as needed basis - ie within a suitable distance of current learners only")."""
    chosen = list(modes)
    k = kept()
    need = (
        set(APP_LINES)
        | set(GAME_LINES)
        | set(BOARD_LINES)
        | choices_of_two(chosen)
        | set[str]().union(*(k.kinds.get(str(m), []) for m in chosen))
    )
    return [line for line in k.lines if line in need or _is_sound(line)]


def kept_or_made(path: Path, key: str, make: Callable[[], Swept]) -> Swept:
    """The lines kept at `path` when they were kept under `key`, else `make()`'s, kept there under `key`."""
    if path.exists():
        kept = Swept.model_validate_json(path.read_text(encoding="utf-8"))
        if kept.key == key:
            return kept
    said = make().model_copy(update={"key": key})
    path.parent.mkdir(parents=True, exist_ok=True)
    files.write_text_atomic(path, said.model_dump_json())
    return said


def wanted(
    nicknames: Iterable[str | None] = (), modes: Iterable[str] | None = None, spoken: Iterable[str] = ()
) -> list[str]:
    """What the voice build makes: `lines()` (or `lines_for(modes)`), then every line of talk (`talk.py`) for no
    learner and for each of `nicknames`, cut into lines the same way, so "Brilliant, Fox! There are 5 ducks." finds
    both of its clips, then the text of `spoken` (chosen stories' sentences, questions and answers: `stories.spoken`),
    cut the same way."""
    out = dict.fromkeys(lines() if modes is None else lines_for(modes))
    for said in talk.said(talk.Store(home()).read(), nicknames):
        out.update(dict.fromkeys(segments(said)))
    for text in spoken:
        out.update(dict.fromkeys(segments(text)))
    return list(out)


# ---- the store ------------------------------------------------------------------------------------------------------


class Clip(BaseModel):
    file: str  # clips/<sha256[:16]>.wav
    source: Source
    voice: str  # a Kokoro voice name, or "recording"
    model: str = ""  # the strata-models model that made it; empty for a recording
    settings_hash: str = ""  # the model's settings when it ran (strata-models #103): a change remakes the clip
    edge: float | None = None  # seconds of silence asked for at each end (`PART_EDGE` for a part); None: the service's
    seconds: float
    made: str  # ISO date and time
    heard: str | None = None  # what the speech model heard in it (`check_whole`); None: not played back to it yet


class Manifest(BaseModel):
    version: int = 1
    clips: dict[str, Clip] = {}


def home() -> Path:
    return Path(settings.SETTINGS.home()) / "voice"


@dataclass
class _Cached:
    key: tuple[int, int, int] | None  # the manifest file's inode, size and modified time when it was parsed
    manifest: Manifest
    files: dict[str, str]  # served name (`<hash>.wav`) -> the clip's file under the store
    served: bytes | None = None  # `GET /api/v1/voice` as JSON, made on first ask


_PARSED: dict[Path, _Cached] = {}


@dataclass
class Store:
    root: Path

    @property
    def manifest_path(self) -> Path:
        return self.root / "manifest.json"

    def _load(self) -> Manifest:
        try:
            return Manifest.model_validate_json(self.manifest_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return Manifest()

    def _cached(self) -> _Cached:
        """The manifest as last parsed, parsed again only when the file changed (every write replaces it atomically, so
        its inode, size or time moves). With tens of thousands of clips it is 17 MB: parsing it for every clip served
        took 0.4 s a clip, and 0.45 s again for the clip list (0.123.1)."""
        try:
            st = self.manifest_path.stat()
            key: tuple[int, int, int] | None = (st.st_ino, st.st_size, st.st_mtime_ns)
        except FileNotFoundError:
            key = None
        hit = _PARSED.get(self.root)
        if hit is not None and hit.key == key:
            return hit
        m = self._load()
        made = _Cached(key, m, {Path(c.file).name: c.file for c in m.clips.values()})
        _PARSED[self.root] = made
        return made

    def read(self) -> Manifest:
        """The manifest. Shared between readers: do not change it (`_edit` reads its own copy)."""
        return self._cached().manifest

    def clip(self, line: str) -> Clip | None:
        return self.read().clips.get(line)

    def path_of(self, name: str) -> Path | None:
        """The file of a clip by its served name (`<hash>.wav`), or None for any name the manifest does not hold."""
        files = self._cached().files
        return self.root / files[name] if name in files else None

    def _edit(self, change: Callable[[Manifest], None]) -> None:
        """Read, change and write the manifest under a lock: `build` and a recording from the app can overlap."""
        self.root.mkdir(parents=True, exist_ok=True)
        with (self.root / ".lock").open("a+") as lock, oslib.file_lock(lock):
            m = self._load()
            change(m)
            files.write_text_atomic(self.manifest_path, m.model_dump_json(indent=1))

    def put(
        self,
        line: str,
        wav: bytes,
        *,
        source: Source,
        voice: str,
        model: str = "",
        settings_hash: str = "",
        edge: float | None = None,
        replaces: Callable[[Clip], bool] | None = None,
    ) -> Clip:
        """Keep `wav` as the clip of `line` (any earlier clip of it is replaced; its file stays if another line uses it)
        and return the clip the line now has. A made clip never replaces a recording: that is checked under the lock,
        so a recording kept while `build` runs is not undone by it, and the recording is returned. With `replaces`, an
        existing clip is replaced only when it says yes, also under the lock: the sound fetch keeps a person's recording
        saved while it was downloading."""
        info = read_wav(wav, max_seconds=MAX_RECORDING_S if source == "recorded" else None)
        name = f"clips/{hashlib.sha256(wav).hexdigest()[:16]}.wav"
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            files.write_bytes_atomic(target, wav)
        clip = Clip(
            file=name,
            source=source,
            voice=voice,
            model=model,
            settings_hash=settings_hash,
            edge=edge,
            seconds=round(info.seconds, 3),
            made=datetime.now(UTC).isoformat(timespec="seconds"),
        )

        kept = clip

        def change(m: Manifest) -> None:
            nonlocal kept
            now = m.clips.get(line)
            if source == "generated" and now is not None and now.source == "recorded":
                kept = now
                return
            if replaces is not None and now is not None and not replaces(now):
                kept = now
                return
            m.clips[line] = clip

        self._edit(change)
        return kept

    def note_heard(self, heard: dict[str, tuple[str, str]]) -> None:
        """Keep what the speech model heard in each line's clip (line -> the clip's file and the words), in one write.
        A clip made again since it was played back has another file, and keeps no word of the old one."""

        def change(m: Manifest) -> None:
            for line, (file, words) in heard.items():
                now = m.clips.get(line)
                if now is not None and now.file == file:
                    m.clips[line] = now.model_copy(update={"heard": words})

        self._edit(change)

    def remove(self, line: str, file: str | None = None) -> bool:
        """Forget a line's clip. With `file`, only while the line still has that clip: checked under the lock, so a
        recording kept since the caller looked is not the one forgotten."""
        removed = False

        def change(m: Manifest) -> None:
            nonlocal removed
            now = m.clips.get(line)
            if now is not None and (file is None or now.file == file):
                del m.clips[line]
                removed = True

        self._edit(change)
        return removed


# ---- making clips ---------------------------------------------------------------------------------------------------


class Built(BaseModel):
    made: list[str] = []
    kept: list[str] = []  # already there in this voice and settings (or recorded)
    failed: dict[str, str] = {}
    left: list[str] = []  # not reached: asked to stop first (a job cancelled, or the server shutting down)


Speak = Callable[..., tuple[dict[str, Any], Any]]  # clients.models.run_with_provenance's shape


def _speak_default(text: str, **params: Any) -> tuple[dict[str, Any], Any]:
    from strata_python.clients import models

    return models.run_with_provenance("speak", {**params, "text": text}, APP)


def _stale(c: Clip, now: RoleSettings | None) -> bool:
    """Made by another model, or by the same one under other settings. A hash only one side knows (a clip from before
    the service recorded it, or `--model` named, whose settings the registry does not report) compares the model alone."""
    if now is None:
        return False
    if c.model != now.model:
        return True
    return bool(c.settings_hash and now.settings_hash and c.settings_hash != now.settings_hash)


def speak_settings(model: str | None = None) -> RoleSettings | None:
    """What made clips are compared with: the speak role's model and settings now, or the model `model` names (whose
    settings the registry does not report, so only the model is compared). With the service out of reach, None: each
    line then fails on its own and is named, as it would without this read."""
    if model:
        return RoleSettings(model, None)
    try:
        return role_settings("speak")
    except Unavailable:
        return None


def build(
    store: Store,
    wanted: Iterable[str],
    *,
    voice: str = DEFAULT_VOICE,
    model: str | None = None,
    force: bool = False,
    now: RoleSettings | None = None,
    speak: Speak = _speak_default,
    say: Callable[[str], None] = lambda _: None,
    stop: Callable[[], bool] = lambda: False,
    whole: bool = False,
) -> Built:
    """Make the missing clips of `wanted` with strata-models. A clip is remade when it is in another voice, from another
    model or other model settings than `now` (the speak role's as the service reports them, `models.role_settings`), or
    `force`; a recording never is. Without `now` (the service out of reach, or older) only the voice is compared.
    A sound is made pure by `speak`'s `sound` (a consonant with no vowel after it). `stop` is asked before each line;
    once it says yes the rest are
    `left`, so a job stops between clips, never inside one. `wanted` are lines as said: each is made as `split` cuts
    it (`made`), and `made`, `kept`, `failed` and `left` name the clips; a part is made with `PART_EDGE` of silence
    at its ends, so its join is a word gap, and a clip made with other ends is made again.

    With `whole` (a round made overnight, `check_whole`) no line is cut: each is one clip with the service's own ends.
    A clip the line already has is kept whatever its ends, since the same words may be a part of another line, and
    the two builds would otherwise make it again in turn every night."""
    out = Built()
    have = store.read().clips
    edges = dict.fromkeys(wanted) if whole else clip_edges(wanted)
    # blends last: they are joined from the sounds' clips, which this same build may be making just before
    todo = sorted(edges, key=lambda x: blend.parse(x) is not None)
    for i, line in enumerate(todo):
        if stop():
            out.left = todo[i:]
            break
        old = have.get(line)
        if old is not None and old.source == "recorded":
            out.kept.append(line)
            continue
        if blend.parse(line) is not None:  # sounds run together: made from the sounds' own clips, not spoken
            if old is not None and not force:
                out.kept.append(line)
                continue
            try:
                blend.make_for(
                    store, line, put=lambda wav, line=line: store.put(line, wav, source="generated", voice="blend")
                )
                out.made.append(line)
                say(f"made  {line}")
            except (ValueError, OSError, RuntimeError) as e:  # a sound with no clip yet: the next build tries again
                out.failed[line] = str(e) or type(e).__name__
                say(f"FAILED {line}: {out.failed[line]}")
            continue
        ph = phoneme_of(line)
        edge = edges[line]
        same_ends = whole or old is None or old.edge == edge
        if old is not None and old.voice == voice and not force and not _stale(old, now) and same_ends:
            out.kept.append(line)
            continue
        params: dict[str, Any] = {"voice": voice, "language": LANGUAGE, "seed": 0}
        if edge is not None:
            params["edge"] = edge
        if ph is not None:  # the sound alone: a vowel as written, a consonant cut from a carrier (strata-models #112)
            params["sound"] = ph
        if model:
            params["model"] = model
        try:
            result, prov = speak(line, **params)
            wav = Path(str(result["path"])).read_bytes()
            got = store.put(
                line,
                wav,
                source="generated",
                voice=str(result.get("voice") or voice),
                model=str(getattr(prov, "model", "") or ""),
                settings_hash=str(getattr(prov, "settings_hash", "") or ""),
                edge=edge,
            )
            if got.source == "recorded":  # recorded while this line was being made: the recording stands
                out.kept.append(line)
                say(f"kept  {line} (recorded meanwhile)")
                continue
            out.made.append(line)
            say(f"made  {line}")
        except Exception as e:  # one line failing (a refused param, a missing file) must not lose the rest
            out.failed[line] = str(e) or type(e).__name__
            say(f"FAILED {line}: {out.failed[line]}")
    return out


# ---- whole clips for rounds made overnight --------------------------------------------------------------------------
#
# A round made by the night job (`engine/made.py`) says every line as one clip (the owner, 2026-12-31: learning-research
# `design/flashtap-way-forward.md`, phase 2 step 6): no head joined to a closing noun. A player already says a line's
# own clip before any join (`parts`), so making the whole clip is all it takes. Step 7's checks on the clips are here
# too: there, of a sensible length, and played back to the speech model.

MIN_CLIP_S = 0.1  # shorter is a click or an empty file, not a word
CLIP_S = 3.0  # the longest a clip of no words may run (a sound, a pause at each end)
WORD_S = 1.0  # and what each word may add: a slow, clear word is about half of this
# Whether a line the speech model heard as other words drops its round. Not yet: a single word out of any sentence is
# the hardest thing for a recogniser ("ewe", "pear", "4"), and those lines are most of a reading round, so what it
# mishears is counted and named in the job's result until real nights say how often it is the clip that is wrong.
HEARD_DROPS = False

Hear = Callable[[Path], str]


HEAR_WAIT_S = 120.0  # a clip of a few seconds is heard in about one; past this the recogniser is stuck, not busy
HEAR_GIVE_UP = 3  # clips in a row the recogniser may fail on before the night stops asking it


class GaveUp(Exception):
    """The speech model was not asked: it has failed too often tonight (`MadeVoice`)."""


def _hear_default(path: Path) -> str:
    """What strata-models' `transcribe` role hears in a clip. The wait is bounded: a job left queued or running would
    otherwise hold the night job, and every job behind it, for good."""
    from strata_python.clients import models

    heard = models.run("transcribe", {"path": str(path.resolve()), "language": "en"}, APP, timeout=HEAR_WAIT_S)
    return models.Transcript.from_json(heard).text


def _run_again(run: Iterable[str]) -> str:
    """A run as the board says it when its replay is tapped: one line (`runSaid` in web/play/turns.ts)."""
    return ", ".join(RUN_GAP_SAID if p == "?" else p for p in run)


def _sent_lines(tr: Mapping[str, Any]) -> Iterable[str]:
    """`template_lines` read from a template's round as it is stored and sent, which holds everything it says (the
    right tile, each tile's answer and the reveal included): building it again would cost a second read of its
    snapshots, and make a good round depend on a second build."""
    from flashtap.templates.sentence_build import CAPITAL, STOP

    stim: Mapping[str, Any] = tr.get("stimulus") or {}
    options: list[Mapping[str, Any]] = tr.get("options") or []
    tiles: list[Mapping[str, Any]] = [*options, *(tr.get("pieces") or []), *(tr.get("places") or [])]
    yield from _cut(tr.get("say") or tr.get("prompt") or "")
    yield from _cut(tr.get("hear") or "")
    for o in options:
        yield from _cut(o.get("feedback") or "")
    right = next((o for o in options if o.get("correct")), None)
    if right is not None:
        word = str(right.get("word") or "")
        yield from _cut(right.get("reveal") or f"The right one was {word if word.isdigit() else f'the {word}'}.")
    yield from _cut(tr.get("done_feedback") or "")
    yield from _cut(str(stim.get("miss") or ""))
    yield from board_lines(stim)
    yield from (RUN_GAP_SAID if p == "?" else str(p) for p in stim.get("run") or ())
    if (tr.get("read_aloud") or tr.get("say_on_hover")) and not stim.get(QUIET_TILES):
        yield from (str(t.get("word") or "") for t in tiles)
    if stim.get("builder"):  # a sentence's word is said as it is picked up, whatever the aids (Board.tsx `onSayWord`)
        pieces: list[Mapping[str, Any]] = tr.get("pieces") or []
        yield from (str(p.get("word") or "") for p in pieces if p.get("id") not in (CAPITAL, STOP))
    if tr.get("interaction") == Mechanic.GIVE_N and tr.get("places"):
        basket = tr["places"][0].get("word")
        yield from (f"You put {n} in {basket}." for n in range(len(tr.get("pieces") or []) + 1))


def made_lines(payload: Mapping[str, Any]) -> list[str]:
    """Every line a made round can say, once each, in order: `payload` is a made round as stored
    (`{"round": ...}` or `{"template_round": ...}`), with its short cue as `cue` where it has one. More than the sweep's `round_lines`: a run is also said as one
    line when its replay is tapped, and a sentence's words as they are picked up, and a made round must have a clip
    for both; so must what a give-a-number round says of the count. The words around every round alike ("Not yet.",
    "Try again.", the cheers: `APP_LINES`, talk.py) are the voice build's, not a made round's."""
    if (r := payload.get("round")) is not None:
        native = rounds.Round.model_validate(r)
        said, run = round_lines(native), native.run
        given = native.mechanic == Mechanic.GIVE_N
    else:
        tr: Mapping[str, Any] = payload["template_round"]
        stim: Mapping[str, Any] = tr.get("stimulus") or {}
        said, run = _sent_lines(tr), [str(p) for p in stim.get("run") or ()]
        given = tr.get("interaction") == Mechanic.GIVE_N
    # a give-a-number round says one of these after its count (web/play/turns.ts `placeFeedback`)
    counted = GIVE_N_SAID if given else ()
    return list(
        dict.fromkeys(
            x
            for x in (*said, *([_run_again(run)] if run else []), *counted, str(payload.get("cue") or ""))
            if x.strip()
        )
    )


def _hearable(line: str, c: Clip) -> bool:
    """A clip the speech model can be asked about: made words. Not a lone sound or sounds run together, which are no
    words, and not a person's recording, which is theirs to get right."""
    return c.source == "generated" and phoneme_of(line) is None and blend.parse(line) is None


def clip_problem(line: str, c: Clip) -> str | None:
    """What is wrong with the length of a line's clip, as a sentence, or None."""
    longest = CLIP_S + WORD_S * len(line.split())
    if c.source == "recorded" or MIN_CLIP_S <= c.seconds <= longest:
        return None
    return f"The clip of “{line}” is {c.seconds:g} s long; between {MIN_CLIP_S:g} and {longest:g} was expected."


def misheard(line: str, c: Clip) -> bool:
    """Whether the speech model heard other words in the clip than the line's. Not played back yet is not misheard."""
    return c.heard is not None and _hearable(line, c) and word_errors(line, c.heard).errors > 0


@dataclass
class Whole:
    """What `check_whole` found for some lines."""

    made: list[str] = field(default_factory=list[str])
    wrong: dict[str, str] = field(default_factory=dict[str, str])  # line -> why its round cannot be played
    misheard: dict[str, str] = field(default_factory=dict[str, str])  # line -> what the speech model heard instead
    unheard: list[str] = field(default_factory=list[str])  # the speech model did not answer for these


def check_whole(
    store: Store,
    lines: Iterable[str],
    *,
    voice: str = DEFAULT_VOICE,
    now: RoleSettings | None = None,
    speak: Speak = _speak_default,
    hear: Hear = _hear_default,
    deaf: set[str] | None = None,
) -> Whole:
    """Make each of `lines` as one whole clip where it has none (`build` with `whole`), then check every one: there,
    of a sensible length (`clip_problem`), and heard back by the speech model as its own words. What was heard is kept
    on the clip, so a clip is played back once, and a line said on an earlier night costs nothing. A clip whose file
    has gone from the store is made again first: the manifest alone would pass it, and play would find nothing to say.
    `deaf` holds the clips the speech model failed on (by file) and is added to: with the same set given for a whole
    night, a clip is tried once, not once for every round that says its line while the model is down."""
    wanted = list(dict.fromkeys(lines))
    for line in wanted:
        c = store.clip(line)
        if c is not None and c.source == "generated" and not (store.root / c.file).is_file():
            store.remove(line, c.file)
    built = build(store, wanted, voice=voice, now=now, speak=speak, whole=True)
    out = Whole(made=built.made)
    heard: dict[str, tuple[str, str]] = {}
    clips = dict(store.read().clips)
    for line in wanted:
        c = clips.get(line)
        if c is None:
            out.wrong[line] = f"“{line}” has no clip: {built.failed.get(line, 'it was not made')}."
            continue
        if (short := clip_problem(line, c)) is not None:
            out.wrong[line] = short
            continue
        if not (store.root / c.file).is_file():  # a recording whose file has gone: nothing here can make it again
            out.wrong[line] = f"The clip of “{line}” is in the manifest, but its file is missing."
            continue
        if c.heard is None and _hearable(line, c):
            if deaf is not None and c.file in deaf:
                out.unheard.append(line)
                continue
            try:
                c = c.model_copy(update={"heard": hear(store.root / c.file)})
            except Exception as e:  # the recogniser is down or refused the file: the clip is there, so the round plays
                if not isinstance(e, GaveUp):  # said once, when it gave up, not for every line after
                    log.warning("could not hear back “%s”: %s", line, e)
                out.unheard.append(line)
                if deaf is not None:
                    deaf.add(c.file)
                continue
            heard[line] = (c.file, c.heard or "")
        if misheard(line, c):
            out.misheard[line] = c.heard or ""
            if HEARD_DROPS:
                out.wrong[line] = f"“{line}” was heard back as “{c.heard}”."
    if heard:
        store.note_heard(heard)
    return out


@dataclass
class MadeVoice:
    """The night job's check of a made round's voice (`made.make`'s `voiced`): called with each round, it makes and
    checks the round's clips and answers what is wrong with them, and keeps the night's counts for the job's result."""

    store: Store
    now: RoleSettings | None = None
    speak: Speak = _speak_default
    hear: Hear = _hear_default
    lines: set[str] = field(default_factory=set[str])
    made: set[str] = field(default_factory=set[str])
    misheard: dict[str, str] = field(default_factory=dict[str, str])
    unheard: set[str] = field(default_factory=set[str])
    deaf: set[str] = field(default_factory=set[str])  # clips the speech model failed on tonight: not asked again
    failed: int = 0  # how many clips in a row it has failed on

    def _hear(self, path: Path) -> str:
        """`hear`, until it has failed `HEAR_GIVE_UP` times running: a recogniser that is stuck costs `HEAR_WAIT_S` a
        clip, which over a night's lines is hours, so the rest are left unheard for another night."""
        if self.failed >= HEAR_GIVE_UP:
            raise GaveUp
        try:
            heard = self.hear(path)
        except Exception:
            self.failed += 1
            if self.failed == HEAR_GIVE_UP:
                log.error("the speech model failed on %d clips running: no more are played back tonight", self.failed)
            raise
        self.failed = 0
        return heard

    def __call__(self, payload: Mapping[str, Any]) -> list[str]:
        said = made_lines(payload)
        found = check_whole(self.store, said, now=self.now, speak=self.speak, hear=self._hear, deaf=self.deaf)
        self.lines.update(said)
        self.made.update(found.made)
        self.misheard.update(found.misheard)
        self.unheard.update(found.unheard)
        return list(found.wrong.values())

    def result(self) -> dict[str, Any]:
        """For the job's result: how many lines the night's rounds say, how many clips were made for them tonight,
        and what the speech model heard differently (a few named, to listen to)."""
        return {
            "checked": True,
            "lines": len(self.lines),
            "made": len(self.made),
            "unheard": len(self.unheard),
            "misheard": len(self.misheard),
            "misheard_first": dict(sorted(self.misheard.items())[:10]),
        }


def made_voice() -> MadeVoice | None:
    """The check for tonight, or None when strata-models does not answer: no clip can be made or heard then, and the
    rounds are still made, to be said as they are today (a head and a noun joined, or the browser's voice) until a
    night when it is back."""
    from strata_python.clients import models

    if not models.available():
        return None
    return MadeVoice(Store(home()), speak_settings())


# ---- what the web app reads -----------------------------------------------------------------------------------------


class SoundRow(ApiModel):
    line: str  # "/ʃ/"
    phoneme: str
    graphemes: list[str]  # the letters that write it in the inventory: sh; c, k, ck
    example: str  # a word that shows it
    describe: str  # what the browser says until it has a clip
    vowel: bool  # a vowel is said as written; a consonant is cut from a carrier syllable (both by `build`)
    clip: str | None  # the clip's URL (relative: the web app puts it through withBase), None for none
    source: Source | None


class VoiceOut(ApiModel):
    clips: dict[str, str]  # line -> clip URL, for every line that has one
    sounds: list[SoundRow]  # every phonics sound, recorded or not, in the inventory's order


def clip_url(c: Clip) -> str:
    return f"api/v1/voice/clips/{Path(c.file).name}"


def sound_rows(m: Manifest) -> list[SoundRow]:
    rows: dict[str, SoundRow] = {}
    for g in lexicon.words().gpcs:
        line = f"/{g.phoneme}/"
        if line in rows:
            if g.grapheme not in rows[line].graphemes:
                rows[line].graphemes.append(g.grapheme)
            continue
        c = m.clips.get(line)
        rows[line] = SoundRow(
            line=line,
            phoneme=g.phoneme,
            graphemes=[g.grapheme],
            example=g.example,
            describe=describe(g.phoneme),
            vowel=is_vowel(g.phoneme),
            clip=clip_url(c) if c else None,
            source=c.source if c else None,
        )
    return list(rows.values())


BLEND_KINDS = (rounds.Mode.BLEND_CONTINUOUS, rounds.Mode.ROBOT_BLEND, rounds.Mode.ONSET_RIME, rounds.Mode.ROBOT_BITS)
BLEND_SEEDS = (
    2000  # seeds per step to find every blend line of the blend kinds: about a hundred and fifty, from forty words
)


def sweep_blend_lines() -> tuple[str, ...]:
    """Every blend line (`flashtap.blend`) the kinds that say one can say, directly from the pure phonics domain
    functions (zero DB template dependency). `blend_lines` reads the result from `blend_lines.txt`, so a request
    never pays for the sweep; a unit test compares the two and `UPDATE_FIXTURES=1` rewrites the file."""
    import random

    from flashtap.templates.domains import phonics

    said: set[str] = set()
    for seed in range(BLEND_SEEDS):

        def _rng(s: int = seed) -> random.Random:
            return random.Random(s)  # noqa: S311 - deterministic content sweep

        for c in range(rounds.MIN_CHOICES, rounds.MAX_CHOICES + 1):
            for body in (
                phonics.blend_continuous(_rng(), c),
                phonics.robot_blend(_rng(), c),
                phonics.onset_rime(_rng(), c),
                phonics.robot_bits(_rng(), c),
            ):
                said.update(_cut(body.say or body.prompt))
        for top in (
            phonics.BLEND_RUN,
            phonics.BLEND_EASY,
            phonics.BLEND_LOOSE,
            phonics.BLEND_JOINED,
            phonics.BLEND_APART,
        ):
            body = phonics.blend_continuous(_rng(), 4, top)
            said.update(_cut(body.say or body.prompt))
        for top in (phonics.BITS_APART, phonics.BITS_RHYME, phonics.BITS_BOTH):
            body = phonics.onset_rime(_rng(), 4, top)
            said.update(_cut(body.say or body.prompt))
    return tuple(sorted(x for x in said if blend.parse(x)))


BLEND_LINES_FILE = Path(__file__).with_name("blend_lines.txt")


@cache
def blend_lines() -> tuple[str, ...]:
    """The blend lines the blend kinds can say, as swept ahead of time (`sweep_blend_lines`)."""
    return tuple(BLEND_LINES_FILE.read_text(encoding="utf-8").split())


def unvoiced(m: Manifest) -> list[str]:
    """The lines a kind that says sounds in a row waits for (`policy.SAYS_SOUNDS`), where describing a sound by a word
    it is heard in gives the answer away: the phonics sounds with no clip yet (`/b/`), then the blends with none
    (`/k.æ.t@70/`), which the blend kinds wait for as well."""
    sounds = [r.line for r in sound_rows(m) if r.clip is None]
    return sounds + [x for x in blend_lines() if x not in m.clips]


def voice_json(store: Store) -> bytes:
    """`GET /api/v1/voice` already encoded: 64,000 lines take 0.4 s to build and 5 MB to write, so it is made once for
    each version of the manifest."""
    c = store._cached()  # pyright: ignore[reportPrivateUsage]
    if c.served is None:
        c.served = voice_out(store).model_dump_json(by_alias=True).encode()
    return c.served


def voice_out(store: Store) -> VoiceOut:
    m = store.read()
    return VoiceOut(clips={k: clip_url(c) for k, c in m.clips.items()}, sounds=sound_rows(m))

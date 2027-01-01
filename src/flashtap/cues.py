"""The short layers of a round's instructions (learning-research `design/flashtap-way-forward.md`, phase 1, "Taps,
speech and the ready light", a and b): a sign from strata-react's small fixed set (`CueSign`), shown beside the question
on every round, and a cue of a few spoken words, said in place of the whole sentence once a learner knows the kind.

- **A short cue never leaves the question out.** A kind has one only where what to find is on the board already (the
  letter shown large, the run with its gap) or the kind always asks the same thing ("How many?"). Where the sentence
  carries the target ("Find the cow", "Which has fewer?"), or the answer is in something heard, the kind has a sign and
  no short cue: its sentence is said whole and the board opens once it has been, as the plan asks for a round "where
  the answer depends on something heard".
- **When the board opens** is the web app's (`web/play/Board.tsx`), from what `Cue` says: a known kind at once, any
  other once the short cue has been said. The whole sentence follows over the open board while `explain` holds.
- A template that is no built-in kind carries its own as `extensions.cue`, `{"sign": "count", "say": "How many?"}`
  (`say` left out where the sentence is needed), which also stands in for a built-in kind's from `NATIVE`. A template
  with neither plays as it did before: the sentence said, then the board opened.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Literal, cast, get_args

from strata_python.contracts import ApiModel

MARK = "cue"  # the key in a template's `extensions`: Flashtap's, and no generator's
Sign = Literal[
    "same", "different", "listen", "say", "most", "fewest", "next", "count", "find", "order", "match", "sort"
]
SIGNS: tuple[str, ...] = get_args(
    Sign
)  # strata-react's `CUE_SIGNS`; web/tests/unit/cues.test.ts holds the two together
LABELS: Mapping[str, str] = {  # the sign in words, for a screen reader; never spoken by the voice
    "same": "Find the same",
    "different": "Find the different one",
    "listen": "Listen",
    "say": "Say it",
    "most": "Find the most",
    "fewest": "Find the fewest",
    "next": "What comes next",
    "count": "Count",
    "find": "Find it",
    "order": "Put in order",
    "match": "Match",
    "sort": "Sort",
}
MOST_WORDS = 5  # a short cue is a second of speech: the plan's two to four words, and one more for a small word

EXPLAINED = 3  # a kind's first rounds, which get the whole sentence
KNOWN_ROUNDS = 5  # rounds of a kind played before it can be a known one...
KNOWN_RIGHT = 2  # ...with this many of the latest right at the first answer

SAME, DIFFERENT, LISTEN, COUNT, NEXT = (
    "Find the same.",
    "Which is different?",
    "Listen.",
    "How many?",
    "What comes next?",
)
GAP = "Which is missing?"
READ = "Read, then tap."

# Each built-in practice kind's sign, with its short cue where the board shows the rest of the question.
NATIVE: Mapping[str, tuple[Sign, str]] = {
    "same_picture": ("same", SAME),
    "same_colour": ("same", SAME),
    "same_shape": ("same", SAME),
    "same_letter": ("same", SAME),
    "same_number": ("same", SAME),
    "matching": ("find", ""),
    "colours": ("find", ""),
    "shapes": ("find", ""),
    "letters": ("match", "Which starts with this?"),
    "counting": ("count", COUNT),
    "find_number": ("find", ""),
    "missing": ("next", GAP),
    "quick_look": ("count", ""),
    "listen": ("listen", ""),
    "give": ("count", ""),
    "order": ("order", ""),
    "capitals": ("match", "Match the letters."),
    "sort_sounds": ("sort", ""),
    "sounds": ("listen", ""),
    "days": ("order", ""),
    "missing_day": ("next", GAP),
    "tomorrow": ("next", ""),
    "months": ("order", ""),
    "missing_month": ("next", GAP),
    "clock_hours": ("find", ""),
    "clock_quarters": ("find", ""),
    "clock_fives": ("find", ""),
    "set_hours": ("find", ""),
    "set_quarters": ("find", ""),
    "set_fives": ("find", ""),
    "clock_digits": ("same", "Which shows the same?"),
    "clock_minutes": ("find", ""),
    "later": ("next", ""),
    "how_long": ("count", ""),
    "time_facts": ("count", ""),
    "day_parts": ("match", ""),
    "day_order": ("order", "Put them in order."),
    "twenty_four": ("same", ""),
    "roman_clock": ("find", ""),
    "halves": ("find", "Find the half."),
    "quarters": ("find", "Find the quarter."),
    "half_of": ("count", ""),
    "quarter_of": ("count", ""),
    "fair_share": ("same", ""),
    "more_fewer": ("find", ""),  # the sentence says which: a most or fewest sign would be wrong half the time
    "bonds_5": ("count", ""),
    "bonds_10": ("count", ""),
    "doubles": ("count", COUNT),
    "odd_even": ("find", "Odd or even?"),
    "add": ("count", "How many altogether?"),
    "take_away": ("count", "How many are left?"),
    "count_on": ("next", GAP),
    "count_steps": ("next", GAP),
    "number_words": ("match", "Find the word."),
    "blend_continuous": ("listen", ""),
    "onset_rime": ("listen", ""),
    "sound_talk": ("listen", ""),
    "which_word": ("listen", ""),
    "sound_position": ("listen", ""),
    "beats": ("listen", ""),
    "change_sound": ("listen", ""),
    "capital_sound": ("listen", ""),
    "double_letters": ("listen", ""),
    "letter_name": ("listen", ""),
    "next_letter": ("next", NEXT),
    "read_cluster": ("match", READ),
    "count_cluster_sounds": ("listen", ""),
    "read_long_word": ("match", READ),
    "spell_word": ("order", ""),
    "book_parts": ("find", "What part is this?"),
    "digraph_sounds": ("listen", ""),
    "long_vowel_sounds": ("listen", ""),
    "r_vowel_sounds": ("listen", ""),
    "diphthong_sounds": ("listen", ""),
    "centring_sounds": ("listen", ""),
    "word_with_letters": ("find", "Which has these letters?"),
    "two_sounds_letters": ("listen", ""),
    "rhyme": ("listen", ""),
    "count_sounds": ("listen", ""),
    "read_word": ("match", READ),
    "tricky_words": ("listen", ""),
    "longer": ("find", ""),
    "heavier": ("find", ""),
    "fuller": ("find", ""),
    "find_coin": ("find", ""),
    "worth_more": ("find", ""),
    "shapes_3d": ("find", ""),
    "turns": ("next", ""),
    "ten_frame": ("count", COUNT),
    "rekenrek": ("count", COUNT),
    "number_bond": ("count", ""),
    "next_to": ("find", ""),
    "left_right": ("find", ""),
    "hop": ("next", ""),
    "tally_count": ("count", COUNT),
    "pictogram_most": ("find", ""),
    "pictogram_read": ("count", ""),
    "tens_ones": ("count", COUNT),
    "number_line": ("find", "Which number?"),
    "groups_of": ("count", ""),
    "sign": ("find", "Which sign?"),
    "which_true": ("find", "Which is true?"),
    "sum_gap": ("count", GAP),
    "ten_more": ("next", ""),
    "count_none": ("count", COUNT),
    "two_parts": ("match", ""),
    "five_and": ("count", ""),
    "same_number_group": ("same", "Which has the same number?"),
    "match_number": ("match", "Find this many."),
    "frames_and_numbers": ("match", "Match them up."),
    "how_many_more": ("count", "How many more?"),
    "odd_start": ("different", ""),
    "oo_sound": ("listen", ""),
    "read_er": ("match", READ),
    "th_sound": ("listen", ""),
    "find_country": ("find", ""),
    "find_continent": ("find", ""),
    "seasons_ring": ("order", ""),
    "life_ring": ("order", ""),
    "make_tally": ("count", ""),
    "make_pictogram": ("count", ""),
    "steer_robot": ("next", ""),
    "robot_ends": ("next", ""),
    "make_mirror": ("same", ""),
    "mix_colours": ("find", ""),
    "predict_float": ("find", ""),
    "hear_higher": ("listen", ""),
    "hear_louder": ("listen", ""),
    "copy_rhythm": ("same", ""),
    "what_next": ("next", NEXT),
    "pay_exactly": ("count", ""),
    "opposite_of": ("different", ""),
    "order_sizes": ("order", ""),
    "sort_in_two": ("sort", ""),
}


class Cue(ApiModel):
    """A round's sign and short cue, and how much of its instructions this learner needs now."""

    sign: Sign
    label: str  # the sign in words, for a screen reader
    say: str  # the short cue; empty where the round's own sentence has to be said whole
    known: bool  # the learner knows the kind: with a short cue, the board opens at once
    explain: bool  # the whole sentence follows the short cue, over the open board


def declared(extensions: Mapping[str, Any] | None) -> tuple[Sign, str] | None:
    """What a template's `extensions.cue` says, or None where it has none. Raises ValueError, in words, for a sign that
    is not one of the twelve or a cue too long to be short."""
    raw: Any = (extensions or {}).get(MARK)
    if raw is None:
        return None
    wrong = f'extensions.{MARK} is {{"sign": one of {", ".join(SIGNS)}, "say": {MOST_WORDS} words at most}}'
    if not isinstance(raw, Mapping):
        raise ValueError(f"{wrong}, not {raw!r}.")
    given = cast("Mapping[str, Any]", raw)
    sign, say = given.get("sign"), given.get("say", "")
    if given.keys() - {"sign", "say"} or sign not in SIGNS or not isinstance(say, str):
        raise ValueError(f"{wrong}, not {raw!r}.")
    if len(say.split()) > MOST_WORDS:
        raise ValueError(f"{wrong}: {say!r} has {len(say.split())} words.")
    return cast("Sign", sign), " ".join(say.split())


def of(mode: str, extensions: Mapping[str, Any] | None = None) -> tuple[Sign, str] | None:
    """The sign and short cue of a kind, or of the template `mode`. A cue that cannot be read counts as none: saving
    such a template is refused (`templates/wanted.py`), and a round must still play."""
    try:
        return declared(extensions) or NATIVE.get(mode)
    except ValueError:
        return NATIVE.get(mode)


def needs_words(prompt: str, hear: str, lead: Sequence[str]) -> bool:
    """Whether this round's answer is in what is said, whatever its kind's cue: a step that only says its target
    ("Listen, then tap..."), a sound to hear, or a question set out in steps."""
    return bool(hear or lead) or prompt.lower().startswith("listen")


def for_round(
    mode: str,
    extensions: Mapping[str, Any] | None,
    *,
    prompt: str,
    hear: str,
    lead: Sequence[str],
    first_answers: Sequence[bool],
) -> Cue | None:
    """The round's cue for a learner whose first answers to the kind so far were `first_answers`, oldest first."""
    found = of(mode, extensions)
    if found is None:
        return None
    sign, say = found
    if needs_words(prompt, hear, lead):
        say = ""
    latest = first_answers[-KNOWN_RIGHT:]
    return Cue(
        sign=sign,
        label=LABELS[sign],
        say=say,
        known=len(first_answers) >= KNOWN_ROUNDS and all(latest),
        explain=len(first_answers) < EXPLAINED or not first_answers[-1],
    )

"""What a wrong tap says after naming what was tapped: the question again, then a push towards how to answer it.

The owner, 2026-12-22: "No, not 4." gives a learner nothing to do next; a wrong tap should restate the question and
prod in the right direction. It is added here, to every generator's round, so no template can leave it out and no
generator has to repeat it. The question and each nudge are whole sentences, so the voice makes each clip once
(`voice.segments`). A nudge says how to work it out and never what the answer is.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from typing import Any, Protocol, TypeVar, cast

from pydantic import BaseModel

from flashtap import distractors as dx

DEFAULT = "Look at each one again, then have another go."

_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Count on from the number you can see until you reach the total.", ("bonds_5", "bonds_10")),
    ("Make two groups that are the same, then count them all.", ("doubles",)),
    ("Say the word slowly and count each sound.", ("count_sounds", "count_cluster_sounds")),
    ("Say the word and clap once for each beat.", ("beats", "beats_picture")),
    ("Look at the frame. Touch each counter you can see.", ("count_none",)),
    ("Touch each one as you count.", ("counting", "give", "more_fewer", "same_number")),
    ("Put your finger on the first number, then count on.", ("count_on",)),
    ("Say the numbers in order and listen for the gap.", ("missing",)),
    ("Say the days in order and listen for where you are.", ("days", "day_after", "missing_day", "first_day")),
    ("Say the months in order and listen for where you are.", ("months", "first_month")),
    ("Think about what you do at that time of day.", ("day_parts",)),
    ("Look at the short hand first, then the long hand.", ("clock_hours", "clock_quarters")),
    ("Read the hour, then count round in fives for the long hand, then in ones.", ("clock_minutes", "read_minutes")),
    ("Each plate needs the same number. Count each plate.", ("fair_share",)),
    (
        "Set the short hand for the hour and the long hand for the minutes.",
        ("set_hours", "set_quarters", "set_fives", "station_hours", "station_quarters", "station_fives"),
    ),
    ("Look for the piece that splits it into two equal parts.", ("halves",)),
    ("Say the word slowly and listen to the first sound.", ("odd_start", "same_start", "listen", "same_sound")),
    ("Say the words out loud and listen to how they end.", ("rhyme", "odd_rhyme")),
    ("Say each sound, then push them together.", ("sound_talk", "tricky_words")),
    (
        "Say the sound slowly and think how it is written.",
        ("sounds", "digraph_sounds", "centring_sounds", "double_letters"),
    ),
    ("Look at the shape of each letter.", ("letters", "letter_name", "capitals", "same_letter")),
    ("Count the sides and the corners.", ("shapes", "same_shape")),
    ("Look at how it would feel to hold, flat or solid.", ("shapes_3d",)),
    ("Look at the one you were shown, then find its match.", ("matching", "same_picture", "same_colour", "colours")),
    ("Look where each one is, from left to right.", ("left_right", "next_to")),
    ("Think about what would be the other way round.", ("opposite_of",)),
    ("Say the pattern out loud and hear what comes next.", ("what_next",)),
    ("Line them up in your head, from one end to the other.", ("order", "longer")),
    ("Picture them again, and count in small groups.", ("quick_look",)),
    ("Say the word and think what it looks like.", ("hear_find",)),
)
# Rounds that are only heard have nothing to "look at".
_HEARD: dict[str, str] = {
    "same_different": "Listen to both words again, then have another go.",
    **dict.fromkeys(
        (
            "robot_capital",
            "robot_letter_name",
            "robot_alphabet",
            "robot_talk",
            "robot_bits",
            "robot_blend",
            "robot_end",
            "robot_change",
            "robot_two_sounds",
            "robot_word_with",
            "robot_digraph",
            "robot_vowel_letters",
            "robot_r_letters",
            "robot_diphthong",
            "robot_centring",
        ),
        "Listen to the robot again, then have another go.",
    ),
    "sounds_picture": "Say the word slowly and count each sound.",
    "hear_higher": "Listen to the sounds again, then have another go.",
    "hear_louder": "Listen to the sounds again, then have another go.",
}
NUDGES: dict[str, str] = {kind: nudge for nudge, kinds in _GROUPS for kind in kinds} | _HEARD


# For the variants of the family generators, which are no kind of round of their own.
VARIANT_NUDGES: dict[str, str] = {
    "tally_count": "Count the fives, then the rest.",
    "pictogram": "Look at what each picture stands for, then count along the row.",
    "tens_ones": "Count the tens first, then the ones.",
    "number_line": "Count the tens first, then the ones.",
    "sign": "Work out each side, then see which is more.",
    "which_true": "Work out each side, then see which is more.",
    "ten_more": "Think about which digit changes when you add or take ten.",
    "add": "Count them all, one at a time.",
    "take_away": "Start with them all, then take some away.",
    "odd_even": "Put them into pairs and see if one is left over.",
    "count_groups": "Count every thing in every group.",
    "missing_month": "Say the months in order and listen for where you are.",
    "same_sound": "Read each word aloud and listen for the same sound.",
    "hear_word": "Say the word slowly, then look at each letter.",
    "how_full": "Look at how high the water is.",
    "long_or_short": "Look at how far it reaches.",
    "quick_dots": "Picture the dots again, and count in small groups.",
    "predict_float": "Think about whether it is heavy for its size.",
}
# What the tapped tile says about the slip: said instead of the kind's nudge, and true of every round that offers it.
SLIPS: dict[str, str] = {
    dx.WRONG_WAY: "Check which way the numbers are going.",
    dx.IN_ONES: "Look at how big each jump is.",
    dx.ENDS_COUNTED: "Count only the ones in the middle.",
    dx.GROUPS_COUNTED: "Count every thing, not only the groups.",
    dx.GROUP_SIZE: "Count all the groups, not only one.",
    dx.PICTURES_COUNTED: "Look at what each picture stands for.",
    dx.GATES_COUNTED: "Each group of crossed lines is five.",
    dx.COINS_COUNTED: "Add up what each coin is worth.",
    dx.LETTERS_COUNTED: "Count the sounds, not the letters.",
    dx.ONES_DROPPED: "Count the tens and then the ones.",
    dx.WRONG_OPERATION: "Check whether to add or to take away.",
    dx.TEEN_TY: "Listen for teen or ty at the end.",
    dx.LEFT_FOR_RIGHT: "Check which is left and which is right.",
    dx.MIRROR_COPIED: "A mirror turns the picture the other way round.",
    dx.SAME_RIME: "Listen to the first sound.",
    dx.SAME_START: "It starts the same. Check the rest of the word.",
    dx.SPELT_ALIKE: "Look at each letter in turn.",
}


# A clock with Roman numbers: where the long hand goes for the kind of time asked, by the words that ask it.
_ROMAN: tuple[tuple[str, str], ...] = (
    ("o'clock", "For o'clock, the long hand points straight up. Then look for the short hand."),
    ("o’clock", "For o'clock, the long hand points straight up. Then look for the short hand."),
    ("half past", "For half past, the long hand points straight down. Then look for the short hand."),
    ("quarter past", "For quarter past, the long hand points to the right. Then look for the short hand."),
    ("quarter to", "For quarter to, the long hand points to the left. Then look for the short hand."),
    (" past ", "For minutes past, count round in fives from the top with the long hand."),
    (" to ", "For minutes to, count back in fives from the top with the long hand."),
)


def _roman_hint(question: str) -> str:
    hint = next((hint for words, hint in _ROMAN if words in question.lower()), "")
    return hint or "The short hand is the hour and the long hand the minutes."


class _Option(Protocol):
    @property
    def correct(self) -> bool: ...
    @property
    def feedback(self) -> str: ...
    @property
    def distractor(self) -> str | None: ...


class _Round(Protocol):
    @property
    def say(self) -> str: ...
    @property
    def prompt(self) -> str: ...
    @property
    def options(self) -> Sequence[_Option]: ...


_R = TypeVar("_R", bound=_Round)


def _restated(question: str) -> str:
    """The question as it still reads after a tap: no timing order for a picture that has gone, and no cue word said
    on its own before the sentence that names it again ("elephant. Which letter does elephant start with?")."""
    question = question.strip().removeprefix("Look quickly! ")
    return re.sub(r"^(\S+)\. (?=.*\b\1\b)", "", question)


def _nudged_feedback(feedback: str, question: str, nudge: str) -> str:
    first = feedback.removesuffix(" Count them.")
    end = "" if question.endswith((".", "?", "!")) else "."
    return f"{first} {question}{end} {nudge}"


def _is_bare(feedback: str) -> bool:
    """Whether the line only says no. One that already explains or asks again in a second sentence is left as written."""
    first = feedback.removesuffix(" Count them.")
    return first.startswith(("No,", "Not ")) and not re.search(r"[.?!] ", first)


def _with(value: Any, **changes: Any) -> Any:
    """A copy with `changes`: a template's round is a dataclass, a built-in kind's is a pydantic model."""
    return value.model_copy(update=changes) if isinstance(value, BaseModel) else replace(value, **changes)


def _wrong_line(option: _Option, question: str, nudge: str, slips: Mapping[str, str] = SLIPS) -> str:
    feedback = option.feedback or "Not that one."  # a generator with no line would leave the tap unanswered
    hint = slips.get(option.distractor or "", nudge)
    if hint == DEFAULT and "again" in feedback:  # "count them again. … have another go … again"
        hint = "Look carefully, then have another go."
    return _nudged_feedback(feedback, question, hint)


def nudged[R: _Round](template_id: str, built: R, variant: str = "") -> R:
    """`built` with every wrong option's "No …" line followed by the question and a nudge: the slip's own where the tile
    says one, else the template's kind's, else its generator variant's."""
    question = _restated(built.say or built.prompt)
    nudge = NUDGES.get(template_id) or VARIANT_NUDGES.get(variant) or NUDGES.get(variant, DEFAULT)
    if "roman_clock" in (template_id, variant):
        nudge = _roman_hint(question)
    # Here the wrong pictures start like each other, not like the answer, so the kind's own nudge is the true one.
    slips = {} if "odd_start" in (template_id, variant) else SLIPS
    options = tuple(
        _with(o, feedback=_wrong_line(o, question, nudge, slips))
        if not o.correct and (not o.feedback or _is_bare(o.feedback))
        else o
        for o in built.options
    )
    # The same kind of sequence as it had: `model_copy` does not validate, and a tuple is not equal to a list.
    return cast(R, _with(built, options=type(cast(Any, built.options))(options)))

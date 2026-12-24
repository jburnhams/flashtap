"""What a wrong tap says after naming what was tapped: the question again, then a push towards how to answer it.

The owner, 2026-12-22: "No, not 4." gives a learner nothing to do next; a wrong tap should restate the question and
prod in the right direction. It is added here, to every generator's round, so no template can leave it out and no
generator has to repeat it. The question and each nudge are whole sentences, so the voice makes each clip once
(`voice.segments`). A nudge says how to work it out and never what the answer is.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import replace
from typing import Any, Protocol, TypeVar, cast

from pydantic import BaseModel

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
    "roman_clock": "Look at the short hand first, then the long hand.",
}
NUDGES: dict[str, str] = {kind: nudge for nudge, kinds in _GROUPS for kind in kinds} | _HEARD


class _Option(Protocol):
    @property
    def correct(self) -> bool: ...
    @property
    def feedback(self) -> str: ...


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


def nudged[R: _Round](template_id: str, built: R) -> R:
    """`built` with every wrong option's "No …" line followed by the question and a nudge."""
    question = _restated(built.say or built.prompt)
    nudge = NUDGES.get(template_id, DEFAULT)
    options = tuple(
        _with(o, feedback=_nudged_feedback(o.feedback, question, nudge))
        if not o.correct and _is_bare(o.feedback)
        else o
        for o in built.options
    )
    # The same kind of sequence as it had: `model_copy` does not validate, and a tuple is not equal to a list.
    return cast(R, _with(built, options=type(cast(Any, built.options))(options)))

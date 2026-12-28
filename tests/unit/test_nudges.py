from __future__ import annotations

from dataclasses import replace

from strata_python.templates.model import BuiltOption, BuiltRound

from flashtap import distractors as dx
from flashtap.mechanics import Mode
from flashtap.templates.nudges import DEFAULT, NUDGES, SLIPS, VARIANT_NUDGES, nudged


def _built(say: str = "4 and how many make 5?") -> BuiltRound:
    return BuiltRound(
        prompt=say,
        say=say,
        options=(
            BuiltOption(id="a", correct=True, feedback="Yes! 4 and 1 make 5."),
            BuiltOption(id="b", feedback="No, not 4."),
            BuiltOption(id="c", feedback="No, that has 3. Count them."),
            BuiltOption(id="d", feedback=""),
        ),
    )


def test_a_wrong_tap_restates_the_question_and_nudges() -> None:
    right, plain, counted, silent = nudged("bonds_5", _built()).options
    assert right.feedback == "Yes! 4 and 1 make 5."
    assert plain.feedback == f"No, not 4. 4 and how many make 5? {NUDGES['bonds_5']}"
    assert counted.feedback == f"No, that has 3. 4 and how many make 5? {NUDGES['bonds_5']}"
    assert silent.feedback == f"Not that one. 4 and how many make 5? {NUDGES['bonds_5']}"


def test_a_kind_without_its_own_nudge_and_a_question_without_a_stop() -> None:
    assert nudged("new_kind", _built("Find it")).options[1].feedback == f"No, not 4. Find it. {DEFAULT}"


def test_a_slip_the_tile_names_and_a_variant_pick_the_nudge() -> None:
    slipped = replace(_built(), options=(BuiltOption(id="a", feedback="No, not 3.", distractor=dx.GROUP_SIZE),))
    assert nudged("groups", slipped).options[0].feedback.endswith(SLIPS[dx.GROUP_SIZE])
    assert nudged("made", _built(), "tally_count").options[1].feedback.endswith(VARIANT_NUDGES["tally_count"])
    again = replace(_built(), options=(BuiltOption(id="a", feedback="No, count them again."),))
    assert nudged("made", again).options[0].feedback.endswith("Look carefully, then have another go.")


def test_every_nudge_names_a_kind_of_round() -> None:
    assert set(NUDGES) <= {m.value for m in Mode}


def test_a_line_that_already_explains_is_left_alone() -> None:
    line = "No, that's s. s says /s/. Listen again."
    built = replace(_built(), options=(BuiltOption(id="a", feedback=line),))
    assert nudged("sounds", built).options[0].feedback == line


def test_the_restated_question_drops_what_no_longer_applies() -> None:
    quick = nudged("quick_look", _built("Look quickly! How many chickens?")).options[1].feedback
    assert quick == f"No, not 4. How many chickens? {NUDGES['quick_look']}"
    cued = nudged("letters", _built("elephant. Which letter does elephant start with?")).options[1].feedback
    assert cued == f"No, not 4. Which letter does elephant start with? {NUDGES['letters']}"

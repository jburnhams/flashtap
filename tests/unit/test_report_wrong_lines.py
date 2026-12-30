"""Wrong-tap lines, answers and distractors reported by the authoring agents (groups 3, 10 and 11)."""

import random

from flashtap import distractors as dx
from flashtap.templates.domains import charts, everyday, phonics, sizes, structured, timekeeping

SEEDS = range(60)


def _wrong(body: object) -> list[str]:
    return [o.feedback for o in body.options if not o.correct]  # type: ignore[attr-defined]


def test_wrong_lines_say_what_the_tapped_tile_is() -> None:
    for seed in SEEDS:
        rng = random.Random(seed)
        assert set(_wrong(structured.number_bond(rng, 3))) == {"No, not that one."}
        assert all(line.startswith("No, not ") for line in _wrong(sizes.long_or_short(rng, 2)))
        assert all(" beat" in line for line in _wrong(phonics.beats_picture(rng, 3)))
        assert all(" ends with " in line or " in the middle" in line for line in _wrong(phonics.sound_position(rng, 3)))


def test_start_time_tile_does_not_contradict_the_question() -> None:
    for seed in SEEDS:
        body = timekeeping.earlier(random.Random(seed), 4)
        for option in body.options:
            if option.distractor == dx.GIVEN:
                assert "the time now" in option.feedback


def test_missing_in_pattern_is_not_said_to_come_next() -> None:
    body = everyday.missing_in_pattern(random.Random(1), 3)
    assert next(o.feedback for o in body.options if o.correct) == "Yes! That is what was missing."


def test_vowel_letters_are_never_offered_a_consonant_sound() -> None:
    consonants = {f"/{p}/" for p in ("ʃ", "tʃ", "θ", "ð", "ŋ", "k", "s", "t")}
    claimed_wrongly = 0
    for seed in range(300):
        body = phonics.robot_group(tuple(phonics.GROUPS), random.Random(seed), 2)
        if body.names["letters"][0] in "aeiou":
            assert body.hear not in consonants  # `hear` is what the robot says; `names` has the true sound
            claimed_wrongly += body.answer == "no"
    assert claimed_wrongly


def test_chart_rows_cannot_take_each_other_in() -> None:
    assert not {"birds", "bugs", "flowers"} & {p.title_plural for p in charts.things(random.Random(0), 100)}

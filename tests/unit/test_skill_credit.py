"""Each kind is credited with the skill its round shows (the owner, 2026-12-31)."""

import random

from flashtap import content, rounds
from flashtap.mechanics import Mode, NumberLineDrawing
from flashtap.templates.domains import structured


def test_tally_and_bead_kinds_credit_what_they_show() -> None:
    for mode in (Mode.TALLY_COUNT, Mode.TALLY_FOR_NUMBER, Mode.MAKE_TALLY):
        assert rounds.MODE_SKILLS[mode] == ("maths.statistics.tally_charts",)
    assert rounds.MODE_SKILLS[Mode.REKENREK] == ("maths.counting.objects",)
    assert rounds.TRANSFER["maths.statistics.tally_charts"] is Mode.TALLY_FOR_NUMBER
    assert "maths.data.pictogram_scaled" not in rounds.TRANSFER


def test_groups_of_says_the_multiplication_fact() -> None:
    for seed in range(20):
        made = structured.groups_of(random.Random(seed), 4)
        assert " times " in next(o.feedback for o in made.options if o.correct)


def test_the_grammar_words_skill_is_listed() -> None:
    assert "english.grammar.terminology_ks1" in {s.id for p in content.load().packs for s in p.skills}


def test_line_for_number_reaches_the_hundred_its_skill_says() -> None:
    for seed in range(20):
        body = structured.line_for_number(random.Random(seed), 4, 100)
        marks = [o.drawing.mark for o in body.options if isinstance(o.drawing, NumberLineDrawing)]
        assert len(marks) == 4
        assert all(m % 10 == 5 for m in marks)

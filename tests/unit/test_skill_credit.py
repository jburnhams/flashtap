"""Each kind is credited with the skill its round shows (the owner, 2026-12-31)."""

import random

from flashtap import content, rounds
from flashtap.mechanics import GroupsDrawing, Mode
from flashtap.templates.domains import structured
from flashtap.templates.domains.counting import word


def test_tally_and_bead_kinds_credit_what_they_show() -> None:
    for mode in (Mode.TALLY_COUNT, Mode.TALLY_FOR_NUMBER, Mode.MAKE_TALLY):
        assert rounds.MODE_SKILLS[mode] == ("maths.statistics.tally_charts",)
    assert rounds.MODE_SKILLS[Mode.REKENREK] == ("maths.counting.objects",)
    assert rounds.TRANSFER["maths.statistics.tally_charts"] is Mode.TALLY_FOR_NUMBER
    assert "maths.data.pictogram_scaled" not in rounds.TRANSFER


def test_groups_of_says_the_multiplication_fact() -> None:
    for seed in range(20):
        made = structured.groups_of(random.Random(seed), 4)
        assert isinstance(made.drawing, GroupsDrawing)
        groups, per = made.drawing.groups, made.drawing.per_group
        g, p, n = word(groups).capitalize(), word(per), word(groups * per)
        expected = f"Yes! {g} groups of {p} make {n}. {g} times {p} is {n}."
        assert next(o.feedback for o in made.options if o.correct) == expected


def test_the_grammar_words_skill_is_listed() -> None:
    assert "english.grammar.terminology_ks1" in {s.id for p in content.load().packs for s in p.skills}

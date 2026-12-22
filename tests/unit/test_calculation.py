"""More and fewer, bonds, doubles, odd and even, adding and taking away (kinds/calculation.py, 0.36.0): what each kind
asks, what its steps change, and the wrong answers each slip would give."""

import re

import pytest

from flashtap import distractors as dx
from flashtap import lexicon, mistakes, rounds
from flashtap.mechanics import Mode
from flashtap.templates.domains import calculation as calc

SEEDS = range(300)


def right(r: rounds.Round) -> rounds.Option:
    return next(o for o in r.options if o.correct)


def numbers(text: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", text)]


def size(picture: str) -> int:
    """How many pictures: a picture name (noto:cat, lucide:dices) is one picture; otherwise each code point, less the
    spaces and the emoji variation selector some pictures carry."""
    return len(re.findall(r"(?:noto|lucide):[a-z0-9-]+|[^\s\ufe0f]", picture))


def test_more_or_fewer_asks_for_more_first_then_either_then_sets_the_spread_out_trap():
    for seed in SEEDS:
        first = rounds.at_level(Mode.MORE_FEWER, 0, seed)
        assert first.prompt == "Which has more?"
        counts = [int(o.id[1:]) for o in first.options]
        assert max(counts) <= 5
        assert int(right(first).id[1:]) == max(counts)
        assert all(calc.WIDE not in o.picture for o in first.options)  # no trap before the last step
    asked = {rounds.at_level(Mode.MORE_FEWER, 2, s).prompt for s in SEEDS}
    assert asked == {"Which has more?", "Which has fewer?"}
    for seed in SEEDS:
        r = rounds.at_level(Mode.MORE_FEWER, 3, seed)
        counts = {o.id: int(o.id[1:]) for o in r.options}
        fewer = r.prompt == "Which has fewer?"
        assert counts[r.answer] == (min if fewer else max)(counts.values())
        trap = [o for o in r.options if o.distractor == dx.SPREAD_OUT]
        assert len(trap) == 1
        # the trap is the group with fewest drawn wide when more is asked; when fewer is, the answer is drawn wide
        spread = {o.id for o in r.options if calc.WIDE in o.picture}
        assert spread == ({r.answer} if fewer else {trap[0].id})
        assert mistakes.traps(r) == {mistakes.LONGER_IS_MORE: [trap[0].id]}
        # the trap is the group a learner judging by length would pick: asked for fewer, the next smallest after the
        # answer (the shortest of those bunched up); asked for more, the fewest (spread out)
        assert int(trap[0].id[1:]) == (sorted(counts.values())[1] if fewer else min(counts.values()))
    assert all(size(o.picture) == int(o.id[1:]) for o in rounds.at_level(Mode.MORE_FEWER, 3, 1).options)


def test_more_or_the_same_compares_two_kinds_of_thing_and_is_sometimes_the_same():
    answers = set()
    for seed in SEEDS:
        r = rounds.generate(Mode.MORE_OR_SAME, 3, seed)
        answers.add(r.answer)
        a, b = r.show.split(calc.WIDE * 3)
        na, nb = len(a) // len(r.options[0].picture), len(b) // len(r.options[1].picture)
        assert r.answer == ("a" if na > nb else "b" if nb > na else "same")
        assert len(rounds.generate(Mode.MORE_OR_SAME, 2, seed).options) == 2
    assert answers == {"a", "b", "same"}


@pytest.mark.parametrize(("mode", "wholes"), [(Mode.BONDS_5, {2, 3, 4, 5}), (Mode.BONDS_10, {6, 7, 8, 9, 10})])
def test_a_bond_shows_one_part_and_asks_for_the_other_with_spots_for_it_at_first(mode, wholes):
    seen = set()
    for seed in SEEDS:
        r = rounds.at_level(mode, 0, seed)
        part, whole = numbers(r.prompt)
        seen.add(whole)
        n = whole - part
        assert int(right(r).word) == n
        assert r.show.count(calc.SLOT) == n
        why = {int(o.word): o.distractor for o in r.options}
        assert part == n or why.get(part, dx.GIVEN) == dx.GIVEN
        assert why.get(whole, dx.WHOLE_AMOUNT) == dx.WHOLE_AMOUNT
        assert calc.SLOT not in rounds.at_level(mode, 2, seed).show
    assert seen == wholes


@pytest.mark.parametrize(("mode", "wholes"), [(Mode.PAIRS_5, {4, 5}), (Mode.PAIRS_10, {8, 9, 10})])
def test_pairs_find_the_two_that_make_a_number_among_pairs_one_out(mode, wholes):
    seen = set()
    for seed in SEEDS:
        r = rounds.generate(mode, 4, seed)
        whole = numbers(r.prompt)[0]
        seen.add(whole)
        for o in r.options:
            assert (sum(numbers(o.picture)) == whole) == o.correct
            assert abs(sum(numbers(o.picture)) - whole) <= 1
    assert seen == wholes


def test_doubles_go_from_two_groups_to_numerals_to_doubles_to_20():
    for seed in SEEDS:
        r = rounds.at_level(Mode.DOUBLES, 0, seed)
        n = numbers(r.prompt)[0]
        assert n <= 5
        assert int(right(r).word) == 2 * n
        assert sum(size(g) for g in r.show.split(calc.PAIR)) == 2 * n
        assert {o.distractor for o in r.options if int(o.word) == n} <= {dx.NOT_DOUBLED}
        assert rounds.at_level(Mode.DOUBLES, 2, seed).show.startswith(str(n))
        assert re.fullmatch(r"\d+ \+ \d+", rounds.at_level(Mode.DOUBLES, 2, seed).show)
    assert max(numbers(rounds.at_level(Mode.DOUBLES, 3, s).prompt)[0] for s in SEEDS) == 10


def test_double_what_finds_the_half_of_a_double():
    for seed in SEEDS:
        r = rounds.generate(Mode.DOUBLE_WHAT, 4, seed)
        assert int(right(r).word) * 2 == numbers(r.prompt)[0]


def test_odd_or_even_sets_the_pictures_out_in_pairs_then_shows_the_numeral():
    for seed in SEEDS:
        r = rounds.at_level(Mode.ODD_EVEN, 0, seed)
        k = numbers(r.prompt)[0]
        assert k <= 6
        assert r.answer == ("even" if k % 2 == 0 else "odd")
        groups = r.show.split(calc.PAIR)
        assert [size(g) for g in groups[: k // 2]] == [2] * (k // 2)
        assert [o.word for o in r.options] == ["odd", "even"]
        late = rounds.at_level(Mode.ODD_EVEN, 2, seed)
        assert late.show == str(numbers(late.prompt)[0])


def test_find_the_even_number_offers_one_among_the_other_kind():
    for seed in SEEDS:
        r = rounds.generate(Mode.FIND_EVEN, 4, seed)
        want = 0 if "even" in r.prompt else 1
        assert [int(o.word) % 2 == want for o in r.options] == [o.correct for o in r.options]


@pytest.mark.parametrize("mode", [Mode.ADD, Mode.TAKE_AWAY])
def test_adding_and_taking_away_start_with_pictures_and_go_to_20(mode):
    take = mode is Mode.TAKE_AWAY
    for seed in SEEDS:
        r = rounds.at_level(mode, 0, seed)
        a, b = numbers(r.prompt)
        n = a - b if take else a + b
        assert int(right(r).word) == n
        assert (a if take else n) <= 5
        assert min(a, b) >= 1
        if take:
            assert r.show.count(calc.GONE) == b
            assert size(r.show.replace(calc.GONE, "")) == a  # every one is drawn, those taken away crossed out
        else:
            assert size(r.show.replace("+", "")) == n
        why = {int(o.word): o.distractor for o in r.options}
        other = a + b if take else abs(a - b)
        assert why.get(other, dx.WRONG_OPERATION) in (dx.WRONG_OPERATION, "") or other == n
        assert rounds.at_level(mode, 2, seed).show == ""
    tops = [numbers(rounds.at_level(mode, 3, s).prompt) for s in SEEDS]
    assert max(a if take else a + b for a, b in tops) == 20
    assert max(b for _, b in tops) <= 9  # Year 1: a one-digit number to or from a two-digit one


@pytest.mark.parametrize("mode", [Mode.ADD_MISSING, Mode.TAKE_MISSING])
def test_the_missing_number_makes_the_sentence_true(mode):
    for seed in SEEDS:
        r = rounds.generate(mode, 4, seed)
        a, c = numbers(r.prompt)
        n = int(right(r).word)
        assert (a + n == c) if mode is Mode.ADD_MISSING else (a - n == c)


def test_every_number_kind_has_a_transfer_kind_and_four_tiles_at_most():
    for m in (Mode.MORE_FEWER, Mode.BONDS_5, Mode.BONDS_10, Mode.DOUBLES, Mode.ODD_EVEN, Mode.ADD, Mode.TAKE_AWAY):
        primary = rounds.HELD_OUT.get(rounds.TRANSFER[rounds.TEMPLATES[m].skills[0][0]])
        assert primary == rounds.TEMPLATES[m].skills[0][0]
        assert primary in calc.SKILLS
        assert len(rounds.generate(m, rounds.MAX_CHOICES, 3).options) <= calc.MOST


def test_picture_only_kinds_draw_from_the_catalogue_and_more_fewer_keeps_the_checked_words() -> None:
    # Odd or even, bonds, doubles, double what, add and take away may show any Noto catalogue picture (their prompts
    # never say a plural); more or fewer and counting say "more cats", so they keep the words a teacher has checked.
    catalogue_ids = {p.id for p in lexicon.picture_pool()}
    word_pictures = {t.picture for t in lexicon.words().everything}
    name = re.compile(r"(?:noto|lucide):[a-z0-9-]+")
    seen: set[str] = set()
    for seed in SEEDS:
        for mode in (Mode.ODD_EVEN, Mode.BONDS_5, Mode.DOUBLES, Mode.ADD, Mode.TAKE_AWAY):
            pics = name.findall(rounds.at_level(mode, 0, seed).show)
            assert pics, mode
            assert set(pics) - {calc.SLOT} <= catalogue_ids, mode  # the empty slot is not a picture of the set
            seen |= set(pics)
        # More or fewer draws its groups into the options (its show is empty), so read the options' pictures.
        options = rounds.at_level(Mode.MORE_FEWER, 0, seed).options
        pics = [p for o in options for p in name.findall(o.picture)]
        assert pics, "more or fewer shows no picture to check"
        assert set(pics) <= word_pictures
    assert not any(p.startswith("lucide:") for p in seen)  # rounds draw Noto only; Lucide waits for dark-mode theming


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(
        syn.synthetic_templates_for_modes(
            [
                Mode.ADD,
                Mode.ADD_MISSING,
                Mode.BONDS_10,
                Mode.BONDS_5,
                Mode.DOUBLES,
                Mode.DOUBLE_WHAT,
                Mode.FIND_EVEN,
                Mode.MORE_FEWER,
                Mode.MORE_OR_SAME,
                Mode.ODD_EVEN,
                Mode.PAIRS_10,
                Mode.PAIRS_5,
                Mode.TAKE_AWAY,
                Mode.TAKE_MISSING,
            ]
        )
    ):
        yield

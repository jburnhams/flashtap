import random

import pytest
from hypothesis import given
from hypothesis import strategies as st
from strata_python.arrange import Kind
from strata_python.stories.rounds import CannotBuild

from flashtap import distractors as dx
from flashtap import kinds, lexicon, mistakes, rounds, voice
from flashtap import mechanics as mx
from flashtap.engine import policy
from flashtap.laidout import lay_out
from flashtap.mechanics import (
    CHOOSE,
    PLACE,
    ArrangedDisplay,
    InvalidRound,
    Mechanic,
    Mode,
    Option,
    Piece,
    Place,
    QRole,
    Round,
    SkillRole,
)
from flashtap.rounds import MAX_CHOICES, MIN_CHOICES, TEMPLATES
from flashtap.templates.domains import choose, clocks, dates
from flashtap.templates.domains.place import first_sounds
from flashtap.templates.families import overlays as story_overlays

_SCOPED_MODES = [m for m in Mode if m is not Mode.MIXED and not m.value.startswith("lesson_")]
modes = st.sampled_from([m for m in _SCOPED_MODES if m not in rounds.DISABLED])
choice_counts = st.integers(MIN_CHOICES, MAX_CHOICES)
seeds = st.integers(0, rounds.SEED_LIMIT - 1)


# The plan's exit for the mechanics (PR 3): every template, 1,000 seeds, every choice count, no ambiguous key. generate()
# runs mechanics.check on each; the loop restates the rules that matter from the outside.
@pytest.mark.parametrize(
    "mode", [m for m in rounds.PLAYABLE if m not in rounds.DISABLED and not m.value.startswith("lesson_")]
)
def test_a_thousand_seeds_of_every_template_give_one_unmistakable_answer(mode):
    for seed in range(1000):
        choices = MIN_CHOICES + seed % (MAX_CHOICES - MIN_CHOICES + 1)
        r = rounds.generate(mode, choices, seed)
        assert (r.mode, r.version, r.mechanic) == (mode, TEMPLATES[mode].version, TEMPLATES[mode].mechanic)
        if r.mechanic is Mechanic.SET_CLOCK:  # every time on the hand's grid is an option: the clock is set, not picked
            assert [o.id for o in r.options if o.correct] == [r.answer]
            assert len({o.picture for o in r.options}) == len(r.options) == 12 * 60 // (r.clock.step or 1)
        elif r.chart is not None:  # every set of counts the chart holds is an option: the chart is built, not picked
            assert [o.id for o in r.options if o.correct] == [r.answer]
            assert len({o.picture for o in r.options}) == len(r.options) == (r.chart.max + 1) ** len(r.chart.categories)
        elif r.mechanic in (
            Mechanic.STAMP_GRID,
            Mechanic.MIX_PAINTS,
            Mechanic.STEP_PATTERN,
        ):  # every grid, pair or pattern the board can reach is an option
            assert [o.id for o in r.options if o.correct] == [r.answer]
            assert len({o.picture for o in r.options}) == len(r.options)
        elif r.mechanic in CHOOSE:
            assert [o.id for o in r.options if o.correct] == [r.answer]
            shown = len(r.map.regions) if r.map else min(choices, TEMPLATES[mode].most)  # a map shows every region
            assert len(r.options) == shown
            assert len({o.picture for o in r.options}) == shown
        else:
            homes = [k for s in r.places for k in s.takes]
            assert len(homes) == len(set(homes))  # no piece belongs in two places
            assert not mx.arranged_right(r, {})  # nothing is right before the learner moves anything
            assert not mx.looks_solved(r.pieces, r.places)  # the pile never reads as its own answer
            assert mx.arranged_right(r, {k: s.id for s in r.places for k in s.takes[: s.holds]})


@given(modes, choice_counts, seeds)
def test_the_same_kind_choices_and_seed_give_the_same_round(mode, choices, seed):
    r = rounds.generate(mode, choices, seed)
    assert r == rounds.generate(mode, choices, seed)
    assert rounds.generate(r.mode, r.choices, r.seed, r.version) == r  # what the round carries rebuilds it
    assert r.mode in rounds.PLAYABLE


def test_another_version_of_a_template_is_refused_not_answered_differently():
    with pytest.raises(ValueError, match="counting is at version 1; version 2 is not kept"):
        rounds.generate(Mode.COUNTING, 4, 1, version=2)


def test_every_template_names_a_primary_skill_that_exists():
    from flashtap import content

    skills = content.load().skills
    for t in TEMPLATES.values():
        assert [s for s, role in t.skills if role is QRole.PRIMARY], t.mode
        assert all(s in skills for s, _ in t.skills), t.mode
    assert {t.mechanic for t in TEMPLATES.values()} == set(Mechanic)  # all eight mechanics have a template


@given(choice_counts, seeds)
def test_colours_never_offers_a_second_shape_of_the_named_colour(choices, seed):
    """The 0.1 generator drew distractors from every shape, so "Which one is red?" could show two red ones."""
    r = rounds.generate(Mode.COLOURS, choices, seed)
    colour = r.show.lower()
    colours = {t.id: t.colour for t in lexicon.words().shapes}
    assert [o.id for o in r.options if colours[o.id] == colour] == [r.answer]


@given(choice_counts, seeds)
def test_letters_has_one_word_with_the_sound_and_no_digraph_words(choices, seed):
    r = rounds.generate(Mode.LETTERS, choices, seed)
    by_id = {t.id: t for t in lexicon.words().everything}
    answer = by_id[r.answer]
    assert answer.letter == r.show
    assert [o.id for o in r.options if by_id[o.id].onset == answer.onset] == [r.answer]
    assert not {"chicken", "cheese"} & {o.id for o in r.options}  # "ch" is not the sound of C


def test_letters_offers_look_alike_and_near_sound_words_first():
    """D: a word starting with b or p (the letter turned over) or /t/ or /n/ (one sound feature away) is offered."""
    found = {"confusable_grapheme": 0, "phonological_neighbour": 0}
    for seed in range(300):
        r = rounds.generate(Mode.LETTERS, 4, seed)
        for o in r.options:
            if o.distractor in found:
                found[o.distractor] += 1
    assert all(found.values())


@given(seeds)
def test_counting_works_at_the_most_choices(seed):
    """The 0.1 generator looped forever above ten choices; eight is now the most, and it always fills."""
    r = rounds.generate(Mode.COUNTING, MAX_CHOICES, seed)
    n = int(r.answer[1:])
    assert 1 <= n <= 5
    assert len(r.show.split(" ")) == n
    assert all(1 <= int(o.picture) <= 10 for o in r.options)


def test_counting_offers_a_near_number_and_says_one_and_many_properly():
    seen: dict[int, str] = {}
    for seed in range(400):
        r = rounds.generate(Mode.COUNTING, 4, seed)
        right = next(o for o in r.options if o.correct)
        seen[int(right.picture)] = right.feedback
        n = int(right.picture)
        assert any(o.distractor == "near_number" and abs(int(o.picture) - n) == 1 for o in r.options)
    assert seen[1].startswith("Yes! There is 1 ")
    assert seen[3].startswith("Yes! There are 3 ")
    assert "sheeps" not in " ".join(rounds.generate(Mode.COUNTING, 4, s).prompt for s in range(400))


@pytest.mark.parametrize(("top", "kind"), [(3, "line"), (5, "line"), (8, "array"), (10, "circle"), (20, "scattered")])
def test_counting_is_laid_out_harder_as_the_numbers_grow(top: int, kind: Kind):
    body = choose.counting(random.Random(3), 4, top)
    assert isinstance(body.display, ArrangedDisplay)
    n = len(body.display.items)
    assert body.answer == f"n{n}"
    points = body.display.points
    if kind != "scattered":
        assert points == lay_out(kind, n, top).points
    else:
        assert len(points) == n
        assert all(points != lay_out(other, n, top).points for other in ("line", "array", "circle") if n > 1)


def test_a_quick_look_has_room_for_more_than_eight_when_a_step_shows_more():
    for build in (choose.quick_look, choose.quick_dots):
        shown = [build(random.Random(seed), 4, 10).display for seed in range(40)]
        assert max(len(display.points) for display in shown if isinstance(display, ArrangedDisplay)) > 8


@pytest.mark.parametrize(("top", "kind"), [(3, "line"), (5, "scattered")])
def test_a_quick_look_at_dots_is_a_line_to_three_and_scattered_past_it(top: int, kind: Kind):
    for seed in range(20):
        body = choose.quick_dots(random.Random(seed), 4, top)
        assert isinstance(body.display, ArrangedDisplay)
        assert body.display.dots
        level = {y for _, y in body.display.points}
        if kind == "line":
            assert level == {0.5}
        elif len(body.display.points) > 1:
            assert len(level) > 1


def test_matching_stays_in_one_category_and_uses_articles():
    for seed in range(200):
        r = rounds.generate(Mode.MATCHING, 4, seed)
        cats = {t.category for t in lexicon.words().all if t.id in {o.id for o in r.options}}
        assert len(cats) == 1
        assert r.show == ""  # 0.121.0: the picture is not shown above the tiles, so the round is not copying
    elephant = next(t for t in lexicon.words().animals if t.id == "elephant")
    assert elephant.a == "an elephant"


@given(choice_counts, seeds)
def test_missing_shows_one_gap_in_a_run_and_its_number_is_the_answer(choices, seed):
    r = rounds.generate(Mode.MISSING, choices, seed)
    run = r.show.split(" ")
    assert run.count("?") == 1
    i = run.index("?")
    known = [int(x) for x in run if x != "?"]
    start = known[0] - (1 if i == 0 else 0)
    assert [start + k for k in range(len(run))] == [int(x) if x != "?" else start + i for x in run]
    assert r.answer == f"n{start + i}"
    assert all(0 <= int(o.picture) <= 10 for o in r.options)


def test_missing_offers_the_reversal_of_six_and_nine():
    rs = [rounds.generate(Mode.MISSING, 4, s) for s in range(600)]
    six = [r for r in rs if r.answer == "n6"]
    assert six
    assert all(any(o.picture == "9" and o.distractor == "reversal" for o in r.options) for r in six)


@given(choice_counts, seeds)
def test_quick_look_hides_up_to_five_after_a_moment(choices, seed):
    r = rounds.generate(Mode.QUICK_LOOK, choices, seed)
    assert (r.exposure_ms, r.peeks) == (1500, 1)  # played by hand: no step, one look again
    assert 1 <= len(r.show.split(" ")) <= 5
    assert r.answer == f"n{len(r.show.split(' '))}"
    assert r.say != r.prompt


@given(choice_counts, seeds)
def test_listen_never_offers_a_second_letter_for_the_same_sound_and_never_prints_the_word(choices, seed):
    r = rounds.generate(Mode.LISTEN, choices, seed)
    letters = {g.grapheme: g.phoneme for g in lexicon.words().letters}
    right = next(o for o in r.options if o.correct)
    assert [o.picture for o in r.options if letters[o.picture] == letters[right.picture]] == [right.picture]
    word = r.say.split(".")[0]
    assert word not in r.prompt.lower().replace(",", "").replace(".", "").split()
    assert r.show != word  # the picture, not the spelling


def test_listen_offers_k_for_neither_c_word_nor_c_for_a_k_sound():
    for seed in range(400):
        r = rounds.generate(Mode.LISTEN, 8, seed)
        pictures = {o.picture for o in r.options}
        assert not {"c", "k"} <= pictures or r.answer not in {"l_c", "l_k"}


@given(choice_counts, seeds)
def test_give_asks_for_fewer_than_the_pile_so_all_of_them_is_wrong(choices, seed):
    r = rounds.generate(Mode.GIVE, choices, seed)
    (basket,) = r.places
    assert 1 <= basket.holds <= 5
    assert len(r.pieces) >= basket.holds + 2
    assert set(basket.takes) == {p.id for p in r.pieces}
    assert not mx.arranged_right(r, {p.id: "basket" for p in r.pieces})
    assert mx.arranged_right(r, {p.id: "basket" for p in r.pieces[-basket.holds :]})
    assert f"Put {basket.holds} " in r.prompt


@given(choice_counts, seeds)
def test_order_wants_the_numbers_smallest_first(choices, seed):
    r = rounds.generate(Mode.ORDER, choices, seed)
    wanted = [int(s.takes[0][1:]) for s in r.places]
    assert wanted == sorted(wanted)
    assert len(set(wanted)) == len(wanted) == max(3, min(5, choices))
    assert [s.word for s in r.places][:3] == ["first", "second", "third"]


def test_capitals_brings_look_alike_letters_together():
    together = 0
    for seed in range(300):
        r = rounds.generate(Mode.CAPITALS, 4, seed)
        small = {p.picture for p in r.pieces}
        assert all(s.picture == s.takes[0].removeprefix("small_").upper() for s in r.places)
        assert len(r.pieces) == len(r.places) + 1  # one to leave out
        matching = [p for p in r.pieces if any(p.id in s.takes for s in r.places)]
        assert not mx.looks_solved(matching, r.places)  # the spare must not hide an ordered pile
        together += bool({"b", "d"} <= small or {"m", "w"} <= small or {"n", "u"} <= small)
    assert together > 30


@given(choice_counts, seeds)
def test_sort_by_sound_puts_each_picture_with_one_letter_of_its_first_sound(choices, seed):
    r = rounds.generate(Mode.SORT_SOUNDS, choices, seed)
    by_id = {t.id: t for t in lexicon.words().everything}
    assert len(r.places) == 2
    assert len(r.pieces) == max(4, min(6, choices))
    sounds = set()
    for s in r.places:
        for k in s.takes:
            onset = by_id[k].onset
            assert onset is not None
            assert onset.grapheme == s.picture
            sounds.add(onset.phoneme)
        assert s.holds == len(s.takes) >= 2
    assert len(sounds) == 2


def test_mixed_plays_every_practice_kind_and_never_a_transfer_kind():
    played = {rounds.generate(Mode.MIXED, 4, s).mode for s in range(2500)}
    assert played == {m for m in rounds.ENABLED_PRACTICE if not m.value.startswith("lesson_")}
    assert not played & set(rounds.HELD_OUT)
    assert not played & rounds.DISABLED


def test_an_unseeded_round_reports_the_seed_that_rebuilds_it():
    r = rounds.generate(Mode.SHAPES, 3)
    assert rounds.generate(Mode.SHAPES, 3, r.seed) == r


@pytest.mark.parametrize("choices", [1, 9])
def test_choices_outside_the_range_are_refused(choices):
    with pytest.raises(ValueError, match="choices must be between 2 and 8"):
        rounds.generate(Mode.MATCHING, choices, 1)


PRIMARY = [SkillRole(skill="x", role=QRole.PRIMARY)]


def _choose(options: list[Option], answer: str = "a", **kw: object) -> Round:
    fields = {"mechanic": Mechanic.SELECT_ONE, "skills": PRIMARY, "options": options, "answer": answer} | kw
    return Round.model_validate(
        {
            "mode": Mode.MATCHING,
            "version": 1,
            "content": {},
            "choices": 2,
            "seed": 1,
            "prompt": "p",
            "say": "p",
            **fields,
        }
    )


def _opt(id_: str, correct: bool, picture: str | None = None, distractor: str = "random") -> Option:
    return Option(id=id_, picture=picture or id_, word=id_, correct=correct, feedback="", distractor=distractor)


@pytest.mark.parametrize(
    ("options", "answer", "message"),
    [
        ([_opt("a", True), _opt("b", True)], "a", "2 right answers"),
        ([_opt("a", False), _opt("b", False)], "a", "0 right answers"),
        ([_opt("a", True), _opt("b", False)], "b", "is not the right option"),
        ([_opt("a", True), _opt("b", False, picture="a")], "a", "repeated options"),
        ([_opt("a", True)], "a", "only 1 options"),
        ([_opt("a", True), _opt("b", False, distractor="")], "a", "no distractor named"),
    ],
)
def test_check_refuses_broken_choose_rounds(options, answer, message):
    with pytest.raises(InvalidRound, match=message):
        mx.check(_choose(options, answer))


def test_check_refuses_a_round_without_a_primary_skill_and_misplaced_exposure():
    ok = [_opt("a", True), _opt("b", False)]
    with pytest.raises(InvalidRound, match="no primary skill"):
        mx.check(_choose(ok, skills=[SkillRole(skill="x", role=QRole.CONFOUND)]))
    with pytest.raises(InvalidRound, match="only a brief exposure"):
        mx.check(_choose(ok, exposure_ms=100))
    with pytest.raises(InvalidRound, match="only a brief exposure has looks again"):
        mx.check(_choose(ok, peeks=1))
    with pytest.raises(InvalidRound, match="needs something to show"):
        mx.check(_choose(ok, mechanic=Mechanic.BRIEF_EXPOSURE))
    with pytest.raises(InvalidRound, match="no pieces or places"):
        mx.check(_choose(ok, pieces=[Piece(id="p", picture="p", word="p")]))


def _place(pieces: list[Piece], places: list[Place], **kw: object) -> Round:
    fields = {"mechanic": Mechanic.SORT, "skills": PRIMARY, "pieces": pieces, "places": places, "done_feedback": "Yes!"}
    return Round.model_validate(
        {
            "mode": Mode.SORT_SOUNDS,
            "version": 1,
            "content": {},
            "choices": 2,
            "seed": 1,
            "prompt": "p",
            "say": "p",
            **(fields | kw),
        }
    )


def _pc(id_: str, picture: str | None = None) -> Piece:
    return Piece(id=id_, picture=picture or id_, word=picture or id_)


def _pl(id_: str, takes: list[str], holds: int = 1, picture: str | None = None) -> Place:
    return Place(id=id_, picture=picture or id_, word=id_, takes=takes, holds=holds)


@pytest.mark.parametrize(
    ("pieces", "places", "message"),
    [
        ([_pc("a"), _pc("a")], [_pl("x", ["a"])], "repeated ids"),
        ([_pc("a")], [_pl("x", ["a"])], "too few pieces or places"),
        ([_pc("a"), _pc("b")], [_pl("x", ["c"])], "takes c, which is not a piece"),
        ([_pc("a"), _pc("b")], [_pl("x", ["a"]), _pl("y", ["a"])], "a belongs in x and y"),
        ([_pc("a"), _pc("b")], [_pl("x", ["a"], holds=2)], "must hold 2 but takes 1"),
        ([_pc("a", "🍎"), _pc("b", "🍎")], [_pl("x", ["a"]), _pl("y", ["b"])], "look the same belong in different"),
        ([_pc("b"), _pc("a")], [_pl("x", ["a"], picture="s"), _pl("x2", ["b"], picture="s")], None),
        ([_pc("a"), _pc("b")], [_pl("x", ["a"]), _pl("y", ["b"])], "already in the places' order"),
    ],
)
def test_check_refuses_ambiguous_place_rounds(pieces, places, message):
    r = _place(pieces, places)
    if message is None:  # two places with the same picture but different words are told apart by their words
        mx.check(r)
        return
    with pytest.raises(InvalidRound, match=message):
        mx.check(r)


def test_check_refuses_a_place_round_with_options_twin_places_or_no_words_for_done():
    pieces, places = [_pc("a"), _pc("b")], [_pl("x", ["a"]), _pl("y", ["b"])]
    with pytest.raises(InvalidRound, match="has no options"):
        mx.check(_place(pieces, places, answer="a"))
    twins = [
        Place(id="x", picture="s", word="s", takes=["a"], holds=1),
        Place(id="y", picture="s", word="s", takes=["b"], holds=1),
    ]
    with pytest.raises(InvalidRound, match="two places look the same"):
        mx.check(_place(pieces, twins))
    with pytest.raises(InvalidRound, match="no words for a right arrangement"):
        mx.check(_place(pieces, places, done_feedback=""))


@pytest.mark.parametrize(
    ("pile", "places", "solved"),
    [
        ("ab", [("x", "a"), ("y", "b")], True),  # two pairs: the one order that gives it away
        ("ba", [("x", "a"), ("y", "b")], False),
        ("abc", [("x", "a"), ("y", "b"), ("z", "c")], True),
        ("acb", [("x", "a"), ("y", "b"), ("z", "c")], False),  # one piece already under its place is fine
        ("abcd", [("x", "ab"), ("y", "cd")], True),  # sort: every x picture before every y one
        ("bacd", [("x", "ab"), ("y", "cd")], True),  # the order inside a group gives nothing away
        ("acbd", [("x", "ab"), ("y", "cd")], False),
        ("abq", [("x", "a"), ("y", "b")], True),  # a piece no place takes reads as after them all
        ("qab", [("x", "a"), ("y", "b")], False),
        ("abc", [("basket", "abc")], False),  # one place: no order to give away
        ("ab", [("x", "ab"), ("y", "")], False),  # every piece goes to one place: no order to give away
    ],
)
def test_looks_solved_reads_the_pile_in_the_order_of_its_places(pile, places, solved):
    pieces = [_pc(k) for k in pile]
    assert (
        mx.looks_solved(pieces, [Place(id=i, picture=i, word=i, takes=list(t), holds=1) for i, t in places]) is solved
    )


class _Counting(random.Random):
    """A generator that counts its shuffles, to show `unsolved` does not draw from it for a pile that is fine."""

    shuffles = 0

    def shuffle(self, x, *args, **kw):  # type: ignore[override]
        self.shuffles += 1
        super().shuffle(x)


def test_unsolved_leaves_a_fine_pile_and_its_generator_alone_and_reshuffles_one_that_gives_it_away():
    places = [_pl("x", ["a"]), _pl("y", ["b"]), _pl("z", ["c"])]
    rng = _Counting(3)
    fine = [_pc("c"), _pc("a"), _pc("b")]
    assert mx.unsolved(rng, fine, places) == fine
    assert rng.shuffles == 0
    for seed in range(50):
        pile = mx.unsolved(random.Random(seed), [_pc("a"), _pc("b"), _pc("c")], places)
        assert not mx.looks_solved(pile, places)
        assert sorted(p.id for p in pile) == ["a", "b", "c"]
    two = [_pl("x", ["a"]), _pl("y", ["b"])]
    assert [p.id for p in mx.unsolved(random.Random(1), [_pc("a"), _pc("b")], two)] == ["b", "a"]


@pytest.mark.parametrize(
    "mode",
    [
        m
        for m in rounds.PLAYABLE
        if TEMPLATES[m].mechanic in PLACE and m not in rounds.DISABLED and not m.value.startswith("lesson_")
    ],
)
def test_no_step_of_a_placing_kind_lays_its_pile_out_in_the_answers_order(mode):
    # The owner (2026-11-28): "put X on its twin" and "put in the right order" must never start in the answer's order.
    # Two pairs used to start solved half the time; every step, many seeds, since a small step is where it bit.
    for level in range(len(TEMPLATES[mode].levels)):
        for seed in range(300):
            r = rounds.at_level(mode, level, seed)
            assert not mx.looks_solved(r.pieces, r.places)


def test_arranged_right_wants_each_place_full_of_what_it_takes():
    r = _place([_pc("a"), _pc("b"), _pc("c")], [_pl("x", ["a", "b"], holds=2), _pl("y", ["c"])])
    assert mx.arranged_right(r, {"a": "x", "b": "x", "c": "y"})
    assert not mx.arranged_right(r, {"a": "x", "c": "y"})  # x holds one too few
    assert not mx.arranged_right(r, {"a": "x", "b": "y", "c": "x"})  # wrong pieces


@pytest.mark.parametrize(
    ("tries", "mode", "allowed"),
    [(0, Mode.COUNTING, None), (1, Mode.COUNTING, 1), (2, Mode.COUNTING, 2), (5, Mode.COUNTING, 3), (3, Mode.GIVE, 3)],
)
def test_tries_allowed_never_reaches_the_last_option_and_counts_checks_on_place_rounds(tries, mode, allowed):
    assert rounds.tries_allowed(tries, rounds.generate(mode, 4, 1)) == allowed


def test_the_place_and_choose_families_cover_the_mechanics_once():
    assert set(Mechanic) == CHOOSE | PLACE
    assert not CHOOSE & PLACE


def test_a_round_names_the_packs_it_drew_from_and_rebuilds_only_from_them() -> None:
    r = rounds.generate(Mode.LETTERS, 4, 7)
    # The phonics behind the letters, and the packs of the skills it names; never a curriculum.
    assert set(r.content) == {"phonics.letters_and_sounds", "literacy.early", "language"}
    assert rounds.generate(Mode.LETTERS, 4, 7, r.version, r.content) == r
    with pytest.raises(ValueError, match=r"made from .*phonics\.letters_and_sounds@0.*not kept"):
        rounds.generate(Mode.LETTERS, 4, 7, r.version, {**r.content, "phonics.letters_and_sounds": 0})
    mixed = rounds.generate(Mode.MIXED, 4, 3)
    assert mixed.content == rounds.content_of(mixed.mode)  # the kind played, not Mixed


# Steps of difficulty (0.11.0): every step of every template, a few hundred seeds each, one unmistakable answer, the
# step's own number of choices, and the number asked about kept within the step's top.
def _asked(r: Round) -> int:
    """The number a number round is about: the right numeral, how many go in the basket, or the largest to order."""
    if r.mechanic is Mechanic.GIVE_N:
        return r.places[0].holds
    if r.mechanic in (Mechanic.SEQUENCE, Mechanic.MATCH_PAIRS):  # Number twins: the largest numeral to pair
        return max(int(p.word) if p.drawing is None else 0 for p in r.pieces)
    right = next(o for o in r.options if o.correct)
    return (
        int(right.word) if right.word.isdigit() else int(right.id.removeprefix("n"))
    )  # a drawn tile's id holds the number


WORD_LEVELS = {Mode.MATCHING, Mode.HEAR_FIND, Mode.LISTEN}  # `top` is a word level (packs/words.toml `level`)


@pytest.mark.parametrize(
    "mode", [m for m in rounds.PLAYABLE if m not in rounds.DISABLED and not m.value.startswith("lesson_")]
)
def test_every_step_of_every_template_gives_one_answer_at_its_own_size(mode):
    t = TEMPLATES[mode]
    assert t.levels, "every template has steps"
    for level, step in enumerate(t.levels):
        assert MIN_CHOICES <= step.choices <= MAX_CHOICES
        assert step.says
        for seed in range(300):
            r = rounds.at_level(mode, level, seed)
            assert (r.level, r.choices) == (level, step.choices)
            assert rounds.generate(r.mode, r.choices, r.seed, r.version, r.content, r.level) == r  # it rebuilds
            if r.mechanic in CHOOSE:
                assert len(r.options) == step.choices or r.mechanic in (
                    Mechanic.SET_CLOCK,
                    Mechanic.BUILD_CHART,
                    Mechanic.STAMP_GRID,
                    Mechanic.MIX_PAINTS,
                    Mechanic.STEP_PATTERN,
                )
                assert [o.id for o in r.options if o.correct] == [r.answer]
            if step.top is not None and mode in CLOCK_SETS:  # the first set of times, then all of them
                right = next(o for o in r.options if o.correct).clock
                assert right is not None
                assert right.minutes in CLOCK_SETS[mode][step.top]
            # the time kinds say what `top` means in test_timekeeping, the fraction kinds in test_fractions, the number
            # kinds of 0.36.0 in test_calculation
            elif step.top is not None and mode in WORD_LEVELS:  # `top` is the latest word level the step draws from
                level_of = {t.id: t.level for t in lexicon.words().all}
                heard = {
                    t.id for t in lexicon.words().all if r.say.startswith(f"{t.word}.")
                }  # Listen says its word first
                answered = {o.id for o in r.options} if mode is not Mode.LISTEN else heard
                assert max(level_of[i] for i in answered) <= step.top
            elif (
                step.top is not None
                and mode
                not in DATES
                | FULL_TIME
                | FRACTION_TOPS
                | CALCULATION
                | {
                    Mode.PICTOGRAM_MOST,
                    Mode.MAKE_PICTOGRAM,  # `top` is a shape of the chart, tested in test_builds
                    Mode.STEER_ROBOT,
                    Mode.ROBOT_COMMANDS,
                    Mode.ROBOT_ENDS,
                    Mode.ROBOT_WHERE,
                    Mode.MAKE_MIRROR,
                    Mode.MIRROR_SIDE,
                    Mode.MIX_COLOURS,
                    Mode.MIX_MAKES,
                    Mode.PREDICT_FLOAT,
                    Mode.TAP_BEAT,
                    Mode.WHICH_STEADY,
                    Mode.HEAR_HIGHER,
                    Mode.WHICH_HIGHER,
                    Mode.HEAR_LOUDER,
                    Mode.WHICH_LOUDER,
                    Mode.COPY_RHYTHM,
                    Mode.WHICH_RHYTHM,  # `top` is a step of the sounds, pulses and rhythms: test_music
                    Mode.WHICH_FLOATS,  # `top` is a size of the grid, a step of the picture, the paints or the things: test_explore
                    Mode.SIGN,
                    Mode.WHICH_TRUE,
                    Mode.SUM_GAP,
                    Mode.TEN_MORE,  # `top` is a step of the kind, tested in test_equations
                    Mode.TWO_PARTS,
                    Mode.OPPOSITE_OF,
                    Mode.WHAT_NEXT,
                    Mode.PAY_EXACTLY,
                    Mode.SAME_NUMBER_GROUP,  # answers are pairs and groups, tested in test_early
                    Mode.WHICH_WORD,  # `top` is how far apart the words may be, tested in test_phonics
                    Mode.ONSET_RIME,  # `top` is which pictures sit beside it, tested in test_phonics
                    Mode.BLEND_CONTINUOUS,  # `top` is the overlap in percent, tested in test_phonics
                    Mode.SOUNDS,  # `top` is how many of the sequence's sounds it draws from, tested in test_phonics
                    Mode.SOUND_POSITION,  # `top` is which place the sound is asked at, tested in test_phonics
                    Mode.BEATS,  # answers are numbers of beats, tested in test_phonics
                    Mode.CHANGE_SOUND,  # `top` is which sound may change, tested in test_phonics
                    Mode.CAPITAL_SOUND,  # the answer is a capital, tested in test_phonics
                    Mode.DOUBLE_LETTERS,  # the answer is two letters, tested in test_phonics
                    Mode.LETTER_NAME,  # the answer is a letter, tested in test_phonics
                    Mode.NEXT_LETTER,
                    Mode.DIGRAPH_SOUNDS,  # the answers are letters, tested in test_phonics
                    Mode.LONG_VOWEL_SOUNDS,
                    Mode.R_VOWEL_SOUNDS,
                    Mode.DIPHTHONG_SOUNDS,
                    Mode.CENTRING_SOUNDS,
                    Mode.TWO_SOUNDS_LETTERS,
                    Mode.WORD_WITH_LETTERS,  # the answer is a picture, tested in test_phonics
                    Mode.BOOK_PARTS,  # the answers are names of parts, tested in test_print_concepts
                    Mode.READ_CLUSTER,  # `top` is where the cluster sits, tested in test_phase4
                    Mode.COUNT_CLUSTER_SOUNDS,
                    Mode.READ_LONG_WORD,  # `top` is whether the syllables are shown apart, tested in test_phase4
                    Mode.SPELL_WORD,  # `top` is how many sounds the word has, tested in test_spelling
                    Mode.ORDER_SIZES,  # `top` is the step (how close the lengths are), tested in test_sizes
                    Mode.SORT_IN_TWO,  # `top` is the attribute sorted by, tested in test_sizes
                    Mode.ODD_START,  # `top` is how close the odd start is, tested in test_start_sounds
                    Mode.OO_SOUND,  # `top` is how many pictures have an oo, tested in test_start_sounds
                    Mode.TH_SOUND,  # `top` is how many pictures have a th, tested in test_th_sounds
                    Mode.STORY_FIRST,
                    Mode.STORY_ANSWER,
                    Mode.STORY_HEARD,
                    Mode.STORY_FEELINGS,
                    Mode.STORY_NEXT,
                    Mode.STORY_COUNT,
                    Mode.STORY_DIFFERENCE,
                    Mode.STORY_WHO,
                    Mode.STORY_TRUEFALSE,
                    Mode.STORY_GAP,
                    Mode.STORY_FIX,
                    Mode.STORY_ORDINAL,
                    Mode.STORY_PROBLEM_FIX,
                    Mode.STORY_CHANGE,
                    Mode.STORY_NOTIN,
                    Mode.STORY_COMPARE,
                    Mode.STORY_ORDER,  # `top` is the step's place on the story ladder, tested in test_story_repairs
                }
            ):
                assert _asked(r) <= step.top


@pytest.mark.parametrize("mode", [Mode.QUICK_LOOK, Mode.QUICK_DOTS])
def test_quick_look_steps_set_how_long_it_shows_and_the_looks_again(mode):
    """The owner (2026-11-28): the time shown and the free looks again are difficulty the engine sets from success."""
    steps = TEMPLATES[mode].levels
    assert [(s.exposure_ms, s.peeks) for s in steps] == [
        (3000, 2),
        (2000, 1),
        (2500, 1),
        (1500, 1),
        (1500, 0),
        (1000, 0),
    ]
    assert steps[0].says == "numbers to 3, 3 to pick from, 3 seconds to look, 2 looks again"
    assert steps[-1].says == "numbers to 5, 6 to pick from, 1 second to look, no looks again"
    for level, step in enumerate(steps):
        r = rounds.at_level(mode, level, 7)
        assert (r.exposure_ms, r.peeks) == (step.exposure_ms, step.peeks)
    # Every other kind's steps leave the round's own: no time, no looks again.
    r = rounds.at_level(Mode.COUNTING, 0, 7)
    assert (r.exposure_ms, r.peeks) == (None, 0)


def test_number_steps_lay_out_what_they_say():
    for seed in range(300):
        count = rounds.at_level(Mode.COUNTING, 0, seed)  # up to 3 pictures, among the numerals to 5
        assert len(count.show.split()) <= 3
        assert all(1 <= int(o.word) <= 5 for o in count.options)
        give = rounds.at_level(Mode.GIVE, 3, seed)  # up to 10 asked for, always more in the pile
        assert len(give.pieces) > give.places[0].holds
        order = rounds.at_level(Mode.ORDER, 3, seed)
        assert len(order.pieces) == 5
        assert all(0 <= int(p.word) <= 20 for p in order.pieces)
        missing = rounds.at_level(Mode.MISSING, 0, seed)
        assert all(0 <= int(o.word) <= 5 for o in missing.options)
    assert max(rounds.at_level(Mode.GIVE, 3, s).places[0].holds for s in range(300)) == 10  # the top is reached


def test_a_round_with_no_step_is_built_as_before_steps_existed():
    # A step is a new part of the rebuild key, so a round made before 0.11.0 (no step) rebuilds unchanged: the
    # numbers come from the kinds' fixed ranges, whatever the grown-up's choices.
    for seed in range(200):
        r = rounds.generate(Mode.COUNTING, 8, seed)
        assert r.level is None
        assert len(r.show.split()) <= 5
        assert all(1 <= int(o.word) <= 10 for o in r.options)


def test_counting_and_giving_reach_twenty_at_their_last_step():
    """0.73.0: the research's `count_things` scale puts 20 at its second band (L0.3); both kinds stop below it until the
    last step, and the steps before it are the rounds they always were."""
    counted = {len(rounds.at_level(Mode.COUNTING, 4, seed).show.split()) for seed in range(300)}
    assert max(counted) == 20
    assert max(len(rounds.at_level(Mode.COUNTING, 3, s).show.split()) for s in range(300)) <= 10
    for seed in range(100):
        r = rounds.at_level(Mode.COUNTING, 4, seed)
        assert all(1 <= int(o.word) <= 20 for o in r.options)
        assert len(r.options) == 6
    # The pool itself widens, not only the answer: a small count has numerals past ten among its wrong ones, and the
    # step before never does.
    wide = [rounds.at_level(Mode.COUNTING, 4, s) for s in range(300)]
    assert any(len(r.show.split()) <= 10 and any(int(o.word) > 10 for o in r.options) for r in wide)
    assert all(int(o.word) <= 10 for s in range(300) for o in rounds.at_level(Mode.COUNTING, 3, s).options)
    asked = {next(p.holds for p in rounds.at_level(Mode.GIVE, 4, s).places) for s in range(300)}
    assert max(asked) == 20
    assert max(next(p.holds for p in rounds.at_level(Mode.GIVE, 3, s).places) for s in range(300)) <= 10


def test_a_step_out_of_range_or_with_other_choices_is_refused():
    with pytest.raises(ValueError, match="counting has steps 0 to 4, not 5"):
        rounds.at_level(Mode.COUNTING, 5, 1)
    with pytest.raises(ValueError, match="counting has steps 0 to 4, not 9"):
        rounds.generate(Mode.COUNTING, 4, 1, level=9)
    with pytest.raises(ValueError, match="counting step 0 lays out 3, not 4"):
        rounds.generate(Mode.COUNTING, 4, 1, level=0)
    with pytest.raises(ValueError, match="not to Mixed"):
        rounds.generate(Mode.MIXED, 4, 1, level=0)
    with pytest.raises(ValueError, match="not to Mixed"):
        rounds.at_level(Mode.MIXED, 0, 1)


# Transfer kinds (0.13.0): a second form of every skill a practice kind assesses, held out of practice.
def test_every_skill_a_practice_kind_assesses_has_one_transfer_kind_of_another_form():
    practised = {s for t in TEMPLATES.values() if not t.held_out for s, r in t.skills if r is QRole.PRIMARY}
    # Scaled pictograms lost theirs when the tally kinds were credited to tallies (the owner, 2026-12-31: credit what
    # rounds show); a form of their own is in docs/implementation-plan.md. Named, so adding one fails here until removed.
    assert practised - set(rounds.TRANSFER) == {"maths.data.pictogram_scaled"}
    assert set(rounds.TRANSFER) <= practised
    for skill, mode in rounds.TRANSFER.items():
        held = TEMPLATES[mode]
        assert held.held_out
        assert rounds.HELD_OUT[mode] == skill
        homes = [t for t in TEMPLATES.values() if not t.held_out and (skill, QRole.PRIMARY) in t.skills]
        # another mechanic, or the same mechanic with another prompt and picture (Quick dots, Hear and find)
        assert all(t.description != held.description for t in homes)
    assert set(rounds.PRACTICE) | set(rounds.HELD_OUT) == set(rounds.PLAYABLE)


@pytest.mark.parametrize("seed", range(200))
def test_hear_find_never_shows_or_prints_the_word(seed):
    r = rounds.generate(Mode.HEAR_FIND, 4, seed)
    right = next(o for o in r.options if o.correct)
    assert right.word not in r.prompt
    assert right.picture != r.show
    assert right.word in r.say
    categories = {t.category for t in lexicon.words().all if t.id in {o.id for o in r.options}}
    assert len(categories) == 1


@pytest.mark.parametrize("mode", [Mode.COLOUR_BOX, Mode.SHAPE_BOX, Mode.LETTER_BOX])
def test_a_box_takes_every_piece_that_fits_and_never_all_of_them(mode):
    things = {t.id: t for t in lexicon.words().everything}
    for seed in range(300):
        r = rounds.generate(mode, 6, seed)
        (box,) = r.places
        assert 1 <= box.holds == len(box.takes) < len(r.pieces)
        inside = [things[k] for k in box.takes]
        outside = [things[p.id] for p in r.pieces if p.id not in box.takes]
        if mode is Mode.COLOUR_BOX:
            assert len({t.colour for t in inside}) == 1
            assert "white" not in {t.colour for t in (*inside, *outside)}  # drawn in greys
            assert all(t.colour != inside[0].colour for t in outside)
        elif mode is Mode.SHAPE_BOX:
            assert len({t.shape for t in inside}) == 1
            assert all(t.shape != inside[0].shape for t in outside)
        else:
            onset = inside[0].onset
            assert onset is not None
            assert box.picture == onset.grapheme
            assert all(t.onset == onset for t in inside)
            assert all(t.onset is not None and t.onset.phoneme != onset.phoneme for t in outside)  # no kite for c


def test_which_group_asks_for_a_number_and_offers_groups_to_count():
    for seed in range(300):
        r = rounds.at_level(Mode.WHICH_GROUP, 2, seed)
        for o in r.options:
            assert len(o.picture.split()) == int(o.word)
        assert r.prompt == f"Which group has {_asked(r)}?"


def test_quick_dots_shows_dots_for_a_moment():
    r = rounds.generate(Mode.QUICK_DOTS, 4, 3)
    assert set(r.show.split()) == {"\U0001f535"}
    assert r.exposure_ms


def test_one_more_asks_one_either_way_and_offers_the_number_itself():
    ways = set()
    for seed in range(300):
        r = rounds.generate(Mode.ONE_MORE, 4, seed)
        n, answer = int(r.show), _asked(r)
        ways.add(answer - n)
        assert ("more" in r.prompt) == (answer == n + 1)
    assert ways == {-1, 1}
    offered = [{int(o.word) for o in rounds.generate(Mode.ONE_MORE, 6, s).options} for s in range(50)]
    assert sum(int(rounds.generate(Mode.ONE_MORE, 6, s).show) in o for s, o in enumerate(offered)) > 40


def test_biggest_wants_one_end_of_the_numbers():
    for seed in range(300):
        r = rounds.generate(Mode.BIGGEST, 5, seed)
        numbers = [int(o.word) for o in r.options]
        assert _asked(r) == (max(numbers) if "biggest" in r.prompt else min(numbers))


def test_number_card_shows_the_numeral_and_never_says_it():
    for seed in range(100):
        r = rounds.at_level(Mode.NUMBER_CARD, 3, seed)
        assert int(r.show) == r.places[0].holds < len(r.pieces)
        assert r.show not in r.say


def test_small_letters_offers_look_alikes_first():
    r = next(
        rounds.generate(Mode.SMALL_LETTERS, 4, s)
        for s in range(500)
        if rounds.generate(Mode.SMALL_LETTERS, 4, s).show == "B"
    )
    assert {o.word for o in r.options if o.distractor == "confusable_grapheme"} <= {"d", "p", "q"}
    assert r.answer == "l_b"


def test_same_sound_has_one_picture_with_the_named_ones_first_sound():
    things = {t.id: t for t in lexicon.words().everything}
    for seed in range(300):
        r = rounds.generate(Mode.SAME_SOUND, 4, seed)
        cue = next(t for t in things.values() if t.picture == r.show)
        assert cue.onset is not None
        assert cue.word in r.prompt
        same = [o for o in r.options if (t := things[o.id]).onset and t.onset.phoneme == cue.onset.phoneme]
        assert [o.id for o in same] == [r.answer]
        assert all(len(o.picture) <= 2 or o.picture.startswith("noto:") for o in r.options)  # pictures, never letters


def test_first_sounds_always_has_a_two_letter_sound_and_tempts_with_its_first_letter():
    lured = 0
    for seed in range(300):
        r = rounds.generate(Mode.FIRST_SOUNDS, 4, seed)
        graphemes = [p.picture for p in r.places]
        assert any(len(g) == 2 for g in graphemes)
        lured += any(len(g) == 2 and g[0] in graphemes for g in graphemes)
    assert lured > 200


def test_first_sounds_can_keep_to_sounds_of_one_letter():
    for seed in range(100):
        body = first_sounds(random.Random(seed), 4, 0)
        assert len(body.places) == 4
        assert all(len(p.picture) == 1 for p in body.places)
        assert len(body.pieces) == 5


def test_first_sounds_can_start_with_one_letter_and_two_pictures():
    onsets = {t.id: t.onset.grapheme for t in lexicon.words().everything if t.onset}
    first = set[bool]()
    for seed in range(200):
        body = first_sounds(random.Random(seed), 2, 1)
        (letter,) = body.places
        assert len(body.pieces) == 2
        assert len(letter.picture) == 1
        starts = [onsets[p.id] == letter.picture for p in body.pieces]
        assert sum(starts) == 1
        assert letter.takes == [p.id for p, right in zip(body.pieces, starts, strict=True) if right]
        first.add(starts[0])
    assert first == {True, False}


def test_first_sounds_asks_no_picture_that_fits_a_second_letter():
    unsure = {t.id for t in lexicon.words().everything if t.ambiguous}
    assert {"nut", "rat"} <= unsure  # also a peanut; drawn much like a mouse
    for top in (1, 0, None):
        for seed in range(300):
            assert not unsure & {p.id for p in first_sounds(random.Random(seed), 4, top).pieces}, seed


# First steps (0.14.0): matching by look, with wrong options that are always unlike the right one


FIRST_STEPS = (Mode.SAME_PICTURE, Mode.SAME_COLOUR, Mode.SAME_SHAPE, Mode.SAME_LETTER, Mode.SAME_NUMBER)


@pytest.mark.parametrize("mode", FIRST_STEPS)
def test_first_steps_start_at_two_tiles_and_never_go_past_four(mode):
    levels = TEMPLATES[mode].levels
    assert levels[0].choices == 2
    assert max(x.choices for x in levels) <= 4
    assert not TEMPLATES[mode].held_out
    assert rounds.TRANSFER[TEMPLATES[mode].skills[0][0]] in rounds.HELD_OUT  # each has its twins kind


@pytest.mark.parametrize("mode", [Mode.SAME_PICTURE, Mode.PICTURE_TWINS])
def test_same_picture_and_its_twins_show_animals_only(mode):
    """0.15.0: the very first rounds are numbers to five, colours, shapes and animals."""
    things = {t.id: t for t in lexicon.words().everything}
    for seed in range(300):
        r = rounds.generate(mode, 4, seed)
        shown = [o.id for o in r.options] or [p.id for p in r.pieces]
        assert {things[i].category for i in shown} == {"animals"}
        assert len({things[i].picture for i in shown}) == len(shown)  # never two alike
        if r.options:
            assert r.show == things[r.answer].picture


def test_same_shape_asks_for_the_shape_not_the_colour_from_three_tiles():
    things = {t.id: t for t in lexicon.words().shapes}
    lured = 0
    for seed in range(300):
        two = rounds.at_level(Mode.SAME_SHAPE, 0, seed)
        assert next(o for o in two.options if o.correct).picture == two.show  # two tiles: the same picture
        r = rounds.at_level(Mode.SAME_SHAPE, 1, seed)
        seen = next(t for t in things.values() if t.picture == r.show)
        assert [o.id for o in r.options if things[o.id].shape == seen.shape] == [r.answer]
        right = things[r.answer]
        assert right.colour != seen.colour or seen.shape == "diamond"  # the diamond comes in one colour
        lured += any(things[o.id].colour == seen.colour for o in r.options if not o.correct)
    assert lured > 150  # a wrong tile in the shown colour, whenever there is one
    for choices in range(2, rounds.MAX_CHOICES + 1):  # a grown-up's choices: a round of that many tiles
        assert len(rounds.generate(Mode.SAME_SHAPE, choices, 7).options) == choices


def test_shape_twins_puts_each_shape_on_the_same_shape():
    things = {t.id: t for t in lexicon.words().shapes}
    for seed in range(200):
        r = rounds.generate(Mode.SHAPE_TWINS, 3, seed)
        assert len({things[p.id].shape for p in r.pieces}) == len(r.pieces) == 3
        for place in r.places:
            (piece,) = place.takes
            target = things[place.id.removeprefix("twin_")]
            assert target.shape == things[piece].shape


def test_same_colour_asks_for_the_colour_not_the_picture_from_three_tiles():
    things = {t.id: t for t in lexicon.words().shapes}
    other_shape = 0
    for seed in range(300):
        two = rounds.at_level(Mode.SAME_COLOUR, 0, seed)
        assert next(o for o in two.options if o.correct).picture == two.show  # two tiles: the same picture
        r = rounds.at_level(Mode.SAME_COLOUR, 2, seed)
        colour = next(t.colour for t in things.values() if t.picture == r.show)
        assert [o.id for o in r.options if things[o.id].colour == colour] == [r.answer]
        assert len({things[o.id].colour for o in r.options}) == len(r.options)  # a colour per tile
        other_shape += next(o for o in r.options if o.correct).picture != r.show
    assert other_shape > 150  # red square for a red circle, whenever the colour comes in two shapes


@pytest.mark.parametrize("mode", [Mode.SAME_LETTER, Mode.LETTER_TWINS])
def test_letter_matching_never_puts_look_alikes_together(mode):
    for seed in range(300):
        r = rounds.generate(mode, 4, seed)
        shown = [o.picture for o in r.options] or [p.picture for p in r.pieces]
        assert all(b not in dx.confusable_graphemes(a) for a in shown for b in shown)


def test_same_letter_says_the_letters_name_when_asked_and_answered():
    # Version 3 (0.47.1): says the letter name only while isolated-phoneme recordings are prepared.
    for seed in range(200):
        r = rounds.generate(Mode.SAME_LETTER, 3, seed)
        g = r.show
        assert r.version == 3
        assert r.prompt == "Find the same letter."  # what is printed does not change
        assert r.say == f"Find the same letter: {g}."
        right = next(o for o in r.options if o.correct)
        assert right.feedback == f"Yes! That's {g}."
        assert right.reveal == f"The right one was {g}."
        for o in r.options:
            if not o.correct:
                assert o.feedback.startswith(f"No, that's {o.picture}. {r.say} ")
                assert o.reveal == ""
        assert voice.segments(r.say) == [f"Find the same letter: {g}."]


def test_same_number_starts_with_one_to_three():
    for seed in range(300):
        r = rounds.at_level(Mode.SAME_NUMBER, 0, seed)
        assert {int(o.picture) for o in r.options} <= {1, 2, 3}
        assert next(o for o in r.options if o.correct).picture == r.show


def test_colour_twins_puts_each_shape_on_the_square_of_its_colour():
    things = {t.id: t for t in lexicon.words().shapes}
    for seed in range(200):
        r = rounds.generate(Mode.COLOUR_TWINS, 3, seed)
        for place in r.places:
            (piece,) = place.takes
            assert things[place.id].shape == "square"
            assert things[piece].shape != "square"
            assert things[piece].colour == things[place.id].colour


# Days and months (0.32.0, kinds/dates.py)

# The clock kinds' sets of minutes by step `top` (0.33.0), and the kinds that show a clock and read times aloud.
CLOCK_SETS = {
    Mode.CLOCK_HOURS: clocks.HOUR_MINUTES,
    Mode.CLOCK_QUARTERS: clocks.QUARTER_MINUTES,
    Mode.CLOCK_FIVES: clocks.FIVE_MINUTES,
}
READ_CLOCKS = frozenset({Mode.READ_HOURS, Mode.READ_QUARTERS, Mode.READ_FIVES})
FULL_TIME = policy.FULL_TIME_KINDS
# The time kinds (0.34.0) whose tiles are words, read aloud as the read-a-clock tiles are: reading is not the skill.
TIME_WORDS = frozenset(
    {
        Mode.DAY_PARTS,
        Mode.DAY_DOING,
        Mode.DAY_ORDER,
        Mode.DAY_FIRST,
        Mode.HOW_LONG,
        Mode.HOW_LONG_DIGITS,
        Mode.FACTS_BACK,
        Mode.READ_MINUTES,
        Mode.TWENTY_FOUR_WORDS,
    }
)
DATES = frozenset(
    {
        Mode.DAYS,
        Mode.MISSING_DAY,
        Mode.TOMORROW,
        Mode.MONTHS,
        Mode.MISSING_MONTH,
        Mode.FIRST_DAY,
        Mode.DAY_AFTER,
        Mode.TODAY,
        Mode.FIRST_MONTH,
        Mode.MONTH_AFTER,
    }
)


def _names(mode: Mode) -> tuple[str, ...]:
    return dates.DAYS if mode in {Mode.DAYS, Mode.MISSING_DAY} else dates.MONTHS


@pytest.mark.parametrize("mode", [Mode.DAYS, Mode.MONTHS])
def test_days_and_months_in_order_start_where_the_step_says_and_go_round_past_the_end(mode):
    names = _names(mode)
    starts: set[str] = set()
    for level, step in enumerate(TEMPLATES[mode].levels):
        for seed in range(200):
            r = rounds.at_level(mode, level, seed)
            run = [next(p.word for p in r.pieces if p.id == s.takes[0]) for s in r.places]
            first = names.index(run[0])
            assert run == [names[(first + i) % len(names)] for i in range(len(run))]  # a run, in order, round the end
            assert r.prompt.endswith(f"starting with {run[0]}.")  # the first is named, so one order is right
            assert first <= (step.top or 0)
            if step.top:
                starts.add(run[0])
    assert len(starts) == len(names)  # the later steps start anywhere


@pytest.mark.parametrize("mode", [Mode.MISSING_DAY, Mode.MISSING_MONTH])
def test_a_missing_day_or_month_offers_the_names_beside_the_gap(mode):
    names = _names(mode)
    for seed in range(300):
        r = rounds.at_level(mode, 2, seed)
        run = r.show.split(", ")
        assert len(run) == dates.RUN
        assert run.count("?") == 1
        gap = run.index("?")
        right = next(o.word for o in r.options if o.correct)
        k = names.index(right)
        assert all(w == "?" or w == names[(k - gap + i) % len(names)] for i, w in enumerate(run))
        beside = {names[(k - 1) % len(names)], names[(k + 1) % len(names)]}
        assert beside <= {o.word for o in r.options}  # three to pick from: both neighbours
        assert r.run == run  # read a name at a time after the question, the gap said "missing" by Play
        assert r.say == r.prompt  # so the run is not in what is said first
    for seed in range(50):  # the first steps: the run starts at the start of the week or year
        r = rounds.at_level(mode, 0, seed)
        right = names.index(next(o.word for o in r.options if o.correct))
        assert right == r.show.split(", ").index("?")


def test_tomorrow_asks_only_for_tomorrow_first_and_always_offers_yesterday():
    for level, step in enumerate(TEMPLATES[Mode.TOMORROW].levels):
        asked: set[str] = set()
        for seed in range(200):
            r = rounds.at_level(Mode.TOMORROW, level, seed)
            today = dates.DAYS.index(r.show)
            after = r.prompt.endswith("tomorrow?")
            asked.add("tomorrow" if after else "yesterday")
            right = next(o for o in r.options if o.correct)
            assert right.word == dates.DAYS[(today + (1 if after else -1)) % 7]
            other = next(o for o in r.options if o.distractor == dx.OTHER_SIDE)  # even at two tiles
            assert other.word == dates.DAYS[(today + (-1 if after else 1)) % 7]
            assert mistakes.traps(r) == {mistakes.YESTERDAY_TOMORROW: [other.id]}
        assert asked == ({"tomorrow"} if step.top == dates.TOMORROW_ONLY else {"tomorrow", "yesterday"})


def test_today_is_found_from_yesterday_or_tomorrow_with_the_wrong_way_offered():
    for seed in range(300):
        r = rounds.generate(Mode.TODAY, 4, seed)
        given = dates.DAYS.index(r.show)
        step = 1 if r.prompt.startswith("Pretend yesterday") else -1
        assert next(o.word for o in r.options if o.correct) == dates.DAYS[(given + step) % 7]
        wrong = next(o for o in r.options if o.distractor == dx.OTHER_SIDE)
        assert wrong.word == dates.DAYS[(given - step) % 7]
        assert mistakes.shows(r, wrong) == mistakes.YESTERDAY_TOMORROW


@pytest.mark.parametrize("mode", [Mode.DAY_AFTER, Mode.MONTH_AFTER])
def test_the_one_after_or_before_is_asked_straight_out(mode):
    names = dates.DAYS if mode is Mode.DAY_AFTER else dates.MONTHS
    for seed in range(300):
        r = rounds.generate(mode, 3, seed)
        given = names.index(r.show)
        step = 1 if " after " in r.prompt else -1
        assert next(o.word for o in r.options if o.correct) == names[(given + step) % len(names)]
        other = next(o for o in r.options if o.distractor == dx.OTHER_SIDE)
        assert mistakes.shows(r, other) is None  # before for after is the skill itself, not yesterday for tomorrow


@pytest.mark.parametrize("mode", [Mode.FIRST_DAY, Mode.FIRST_MONTH])
def test_first_or_last_picks_one_end_of_the_week_or_year(mode):
    names = dates.DAYS if mode is Mode.FIRST_DAY else dates.MONTHS
    for seed in range(300):
        r = rounds.generate(mode, 4, seed)
        at = sorted(names.index(o.word) for o in r.options)
        right = names.index(next(o.word for o in r.options if o.correct))
        end = "first" if " first " in r.prompt else "last"
        assert right == (at[0] if end == "first" else at[-1])
        # asked of the tiles, never of the whole week or year: January or Sunday may not be among them
        assert r.prompt.startswith("Which of these ")
        assert next(o.feedback for o in r.options if o.correct) == f"Yes! Of these, {names[right]} comes {end}."


def test_a_day_round_lays_out_the_whole_week_at_most():
    r = rounds.generate(Mode.DAY_AFTER, MAX_CHOICES, 1)
    words = [o.word for o in r.options]
    assert len(words) == len(dates.DAYS) - 1  # every day but the one asked about
    assert set(words) < set(dates.DAYS)


@pytest.mark.parametrize("mode", [Mode.DAYS, Mode.MISSING_DAY, Mode.TOMORROW, Mode.MONTHS, Mode.MISSING_MONTH])
def test_the_first_steps_cue_the_names_and_the_later_ones_take_the_cues_away(mode):
    """A day has its number under its name, a month its season's picture and "12 December" under it; the steps take
    the picture away, then the number, and every tile of a round has the same cue (the owner, 2026-11-29)."""
    names = dates.DAYS if mode in {Mode.DAYS, Mode.MISSING_DAY, Mode.TOMORROW} else dates.MONTHS
    cues = [step.cue for step in TEMPLATES[mode].levels]
    assert cues == sorted(cues, reverse=True)  # easiest first: never a cue back once it has gone
    # A number under each tile found the gap by counting, so the missing kinds have none (the owner, 2027-01-01).
    numbered = mode not in {Mode.MISSING_DAY, Mode.MISSING_MONTH}
    plain = dates.CUE_NUMBER if numbered else dates.CUE_NONE
    assert cues[0] == (plain if names is dates.DAYS else dates.CUE_PICTURE)
    assert cues[-1] == dates.CUE_NONE
    for level, cue in enumerate(cues):
        for seed in range(30):
            r = rounds.at_level(mode, level, seed)
            assert r.read_aloud == (not TEMPLATES[mode].levels[level].unaided)  # the top step reads them to itself
            # Over the end of the week a day's number would point the other way, so the round has none.
            wrapped = mode == Mode.TOMORROW and (
                ("today is Sunday" in r.prompt and "tomorrow" in r.prompt)
                or ("today is Monday" in r.prompt and "yesterday" in r.prompt)
            )
            shown = dates.CUE_NONE if wrapped else cue
            for t in [*r.options, *r.pieces]:
                i = names.index(t.word)
                if shown == dates.CUE_PICTURE:
                    assert (t.picture, t.caption) == (
                        dates.MONTH_PICTURES[i],
                        f"{i + 1} {t.word}" if numbered else t.word,
                    )
                elif shown == dates.CUE_NUMBER:
                    assert (t.picture, t.caption) == (t.word, str(i + 1))
                else:
                    assert (t.picture, t.caption) == (t.word, "")


def test_a_round_played_by_hand_has_every_cue_and_a_transfer_round_none():
    r = rounds.generate(Mode.MONTHS, 4, 1)
    assert all(p.picture in dates.MONTH_PICTURES and p.caption for p in r.pieces)
    r = rounds.generate(Mode.TOMORROW, 4, 1)
    assert all(o.caption == str(dates.DAYS.index(o.word) + 1) for o in r.options)
    for mode in (Mode.FIRST_DAY, Mode.DAY_AFTER, Mode.TODAY, Mode.FIRST_MONTH, Mode.MONTH_AFTER):
        r = rounds.generate(mode, 4, 1)
        assert r.read_aloud  # still read aloud: reading is not the skill
        assert all(o.picture == o.word and not o.caption for o in r.options)


def test_month_pictures_tell_every_month_apart():
    assert len(set(dates.MONTH_PICTURES)) == len(dates.MONTHS)


FRACTION_TOPS = {Mode.HALVES, Mode.QUARTERS, Mode.FAIR_SHARE}  # `top` is what is drawn, or an amount shared
NAME_FRACTIONS = {Mode.NAME_HALF, Mode.NAME_QUARTER}  # a fraction's words, read as the clock's are (0.35.0)
# `top` is a kind's own step (kinds/calculation.py, kinds/counting.py, kinds/phonics.py), not the largest number
# (0.36.0, 0.37.0, 0.42.0, 0.44.0)
CALCULATION = (
    policy.NUMBER_KINDS | policy.COUNTING_KINDS | policy.PHONICS_KINDS | policy.MEASURE_KINDS | policy.POSITION_KINDS
)
SAID_WORDS = {Mode.ODD_EVEN, Mode.MORE_OR_SAME}  # "odd", "even", "more apples", "the same": words, read aloud


# A name would answer these: what is asked for by name, what is to be read, and what a picture shows how much of.
# A kind that joins this list needs its reason; the rule is `quiet.names_said`.
NAME_IS_THE_ANSWER = {
    Mode.SAME_LETTER,
    Mode.SAME_NUMBER,
    Mode.MATCHING,
    Mode.COLOURS,
    Mode.FIND_NUMBER,
    Mode.LISTEN,
    Mode.CAPITALS,
    Mode.SOUNDS,
    Mode.CLOCK_HOURS,
    Mode.CLOCK_QUARTERS,
    Mode.CLOCK_FIVES,
    Mode.CLOCK_DIGITS,
    Mode.CLOCK_MINUTES,
    Mode.LATER,
    Mode.TWENTY_FOUR,
    Mode.ROMAN_CLOCK,
    Mode.HEAR_NUMBER,
    Mode.HEAR_FIND,
    Mode.COLOUR_BOX,
    Mode.SHAPE_BOX,
    Mode.WHICH_GROUP,
    Mode.SMALL_LETTERS,
    Mode.LETTER_TWINS,
    Mode.NUMBER_TWINS,
    Mode.DIGITS_FOR_CLOCK,
    Mode.EARLIER,
    Mode.HALVES,
    Mode.QUARTERS,
    Mode.FAIR_SHARE,
    Mode.MORE_FEWER,
    Mode.NUMBER_WORDS,
    Mode.WORD_TO_NUMBER,
    Mode.WHICH_WORD,
    Mode.CAPITAL_SOUND,
    Mode.DOUBLE_LETTERS,
    Mode.LETTER_NAME,
    Mode.CLUSTER_WORD_FOR_PICTURE,
    Mode.LONG_WORD_FOR_PICTURE,
    Mode.SPELL_WORD,
    Mode.SPELLED_RIGHT,
    Mode.DIGRAPH_SOUNDS,
    Mode.LONG_VOWEL_SOUNDS,
    Mode.R_VOWEL_SOUNDS,
    Mode.DIPHTHONG_SOUNDS,
    Mode.CENTRING_SOUNDS,
    Mode.TWO_SOUNDS_LETTERS,
    Mode.TRICKY_WORDS,
    Mode.WORD_FOR_PICTURE,
    Mode.MISSING_WORD,
    Mode.LONGER,
    Mode.FULLER,
    Mode.FIND_COIN,
    Mode.WORTH_MORE,
    Mode.SHAPES_3D,
    Mode.WHICH_BALANCE,
    Mode.SAME_NUMBER_GROUP,
    Mode.EMPTY_FRAME,
    Mode.WHICH_BOND,
    Mode.FIVE_FRAME,
    Mode.FRAMES_AND_NUMBERS,
    Mode.FRAME_FOR_NUMBER,
    Mode.FRAME_NEEDS,
    Mode.ER_WORD_FOR_PICTURE,
    Mode.FIND_COUNTRY,
    Mode.FIND_CONTINENT,
    Mode.PAY_EXACTLY,
    Mode.ORDER_SIZES,
    Mode.SORT_IN_TWO,
    Mode.NEXT_LONGER,
}
# The same once the step takes the aid away: the picture, the word, the turn or the amount is then known by itself.
AT_THE_TOP = {Mode.MATCHING, Mode.SHAPES, Mode.SPELL_WORD, Mode.TURNS, Mode.MATCH_NUMBER}


def test_only_word_and_first_sound_tiles_are_read_aloud():
    """Hearing a tile must never give the answer away: Listen and Sounds tiles are the skill, so they are never read."""
    for mode in (m for m in rounds.PLAYABLE if m not in rounds.DISABLED and not m.value.startswith("lesson_")):
        r = rounds.generate(mode, 4, 1)
        words = (
            mode in DATES | TIME_WORDS
            or mode
            in {
                Mode.SAME_SOUND,
                Mode.SORT_SOUNDS,
                *READ_CLOCKS,
                *NAME_FRACTIONS,
                *SAID_WORDS,
                Mode.RHYME,  # 0.42.0: the pictures' words are heard, which is the round
                Mode.ODD_RHYME,
                Mode.ODD_START,  # 0.75.0: the pictures' words are heard, as in Odd one out
                Mode.SAME_START,
                Mode.SAME_OO,
                Mode.SAME_TH,  # 0.77.0: the picture and its word are heard, as in Same oo
                Mode.SOUNDS_PICTURE,
                Mode.BEATS_PICTURE,  # 0.148.0: the words are heard to count their beats
                Mode.CLUSTER_SOUNDS_PICTURE,  # 0.69.0: the words are heard to count their sounds, as in Sounds to picture
                Mode.HOW_FULL,  # 0.44.0: words naming a glass, a coin, a shape or a turn, for a learner not yet reading
                Mode.NAME_COIN,
                Mode.MORE_PENCE,
                Mode.NAME_SHAPE_3D,
                Mode.LONG_OR_SHORT,  # 0.64.1: the tiles are the words "long" and "short", read aloud for a learner not yet reading
                Mode.BOOK_PARTS,  # 0.68.0: the names of a book's parts, read to a learner not yet reading them
                Mode.NAME_TURN,
                Mode.NAME_PLACE,  # 0.55.0: a picture's side said in words
                Mode.TRUE_SENTENCE,
                Mode.PICTOGRAM_MOST,  # 0.57.0: the rows' names, read to a learner who cannot yet read them
                Mode.BLOCKS_FOR_NUMBER,  # drawn tiles told apart by their place ("the first")
                Mode.LINE_FOR_NUMBER,
                Mode.TALLY_FOR_NUMBER,
                Mode.WHICH_COUNTRY,  # 0.98.0: the place names are words, read to a learner not yet reading them
                Mode.SEASON_AFTER,  # 0.99.0: the season names are words, read to a learner not yet reading them
                Mode.STAGE_AFTER,
                Mode.WHICH_CONTINENT,
                Mode.ROBOT_ENDS,  # 0.101.0: the squares and the options are words, read to a learner not yet reading them
                Mode.ROBOT_WHERE,
                Mode.MIRROR_SIDE,
                Mode.MIX_MAKES,
                Mode.PREDICT_FLOAT,
                Mode.WHICH_FLOATS,
                Mode.WHICH_HIGHER,  # 0.102.0: the things named are read to a learner not yet reading them
                Mode.WHICH_LOUDER,
            }
        )
        assert r.read_aloud == words, mode
        # 0.147.0: every other kind says its names on hover (the owner: "should be exception not to have it")
        if mode not in {
            Mode.SHAPES,
            Mode.LETTER_BOX,
            Mode.LIFE_RING,
            Mode.STEER_ROBOT,
            Mode.ROBOT_COMMANDS,
        }:  # by the round
            assert r.say_on_hover == (mode not in NAME_IS_THE_ANSWER), mode


def test_a_missed_day_says_where_the_answer_was_by_its_name():
    r = rounds.generate(Mode.TOMORROW, 3, 5)
    right = next(o for o in r.options if o.correct)
    assert right.reveal == f"The right one was {right.word}."


def test_missing_number_gives_its_run_to_read_a_part_at_a_time():
    for seed in range(100):
        r = rounds.generate(Mode.MISSING, 4, seed)
        assert r.run == r.show.split(" ")
        assert r.run.count("?") == 1
    assert rounds.generate(Mode.MATCHING, 4, 1).run == []  # one picture is not a run


@pytest.mark.parametrize("mode", [Mode.SAME_SOUND, Mode.SORT_SOUNDS])
def test_first_sound_pictures_lose_their_printed_word_first_and_their_speech_last(mode):
    """The owner, 2026-11-29: the word under each picture and the words read out at the first steps; the word goes
    first, then the reading out, and a picture still says its name on hover at the hardest step."""
    cues = [step.cue for step in TEMPLATES[mode].levels]
    assert cues[0] == kinds.WORDS_SHOWN
    assert cues == sorted(cues, reverse=True)
    assert cues[-1] == kinds.WORDS_ON_HOVER
    assert kinds.WORDS_SAID in cues
    for level, cue in enumerate(cues):
        for seed in range(20):
            r = rounds.at_level(mode, level, seed)
            tiles = [*r.options, *r.pieces]
            assert all(t.caption == (t.word if cue == kinds.WORDS_SHOWN else "") for t in tiles)
            assert r.read_aloud == (cue >= kinds.WORDS_SAID)
            assert r.say_on_hover
    by_hand = rounds.generate(mode, 4, 1)
    assert by_hand.read_aloud
    assert all(t.caption == t.word for t in [*by_hand.options, *by_hand.pieces])


def test_mixed_never_picks_disabled_modes_and_unbuildable_story_kinds_say_so(monkeypatch):
    picked = {rounds.generate(Mode.MIXED, 4, seed).mode for seed in range(500)}
    assert not (picked & rounds.DISABLED)
    monkeypatch.setattr(story_overlays, "_active_story_cache", lambda override=None: story_overlays._StoryPoolCache(()))
    with pytest.raises(CannotBuild):
        rounds.generate(Mode.STORY_FIRST, 2, 1)


def test_a_later_word_is_met_only_by_the_kinds_that_name_it_and_only_from_its_step():
    """words.toml `level` 1 to 3: Matching, Hear and find and Listen open them one step at a time; every other kind (and
    `lexicon.everything`) holds level 0 only, so adding a word never moves a kind that does not ask for it."""
    words = lexicon.words()
    assert words.later
    assert all(t.level == 0 for t in words.everything)
    assert all(t.level >= 1 for t in words.later)
    for mode in (Mode.MATCHING, Mode.HEAR_FIND):
        for step, level in enumerate(TEMPLATES[mode].levels):
            met = {i for seed in range(300) for i in (o.id for o in rounds.at_level(mode, step, seed).options)}
            assert all(t.level <= level.top for t in words.later if t.id in met)
    by_word = {t.word: t for t in words.all}

    def listened(step: int) -> set[int]:
        """The level of each word Listen says at a step (it says its word first: "bear. Which letter...")."""
        return {by_word[rounds.at_level(Mode.LISTEN, step, seed).say.split(".")[0]].level for seed in range(600)}

    assert listened(0) == {0}  # the first step hears no later word
    assert max(listened(len(TEMPLATES[Mode.LISTEN].levels) - 1)) >= 1  # the last step hears later words too
    # every later word is said and shown by Hear and find at the last step
    seen = {o.id for seed in range(2000) for o in rounds.generate(Mode.HEAR_FIND, 6, seed).options}
    assert {t.id for t in words.later} <= seen


HEARD = (Mode.MATCHING, Mode.SHAPES)


@pytest.mark.parametrize("mode", HEARD)
def test_the_picture_is_only_shown_at_the_first_steps_and_after_that_only_heard(mode):
    """Matching and Shapes showed the very picture that was one of the tiles, so the round tested copying (the owner,
    2026-12-09). From the third step the target is a speaker and the printed prompt does not name it; the word is said."""
    steps = TEMPLATES[mode].levels
    assert [lv.heard for lv in steps] == [False, False, True, True, True]
    for level, lv in enumerate(steps):
        for seed in range(30):
            r = rounds.at_level(mode, level, seed)
            right = next(o for o in r.options if o.correct)
            if lv.heard:
                assert r.show == "noto:speaker-high-volume"
                assert right.word not in r.prompt
                assert right.word in r.say
                assert not r.say_on_hover  # naming a tile would be the answer
                assert not r.read_aloud
            else:
                assert r.show == ("" if mode is Mode.MATCHING else right.picture)  # Matching shows none (0.121.0)


def test_a_round_played_by_hand_keeps_its_picture():
    assert rounds.generate(Mode.SHAPES, 4, 1).show.startswith("noto:")


HOVER = [m for m, t in TEMPLATES.items() if t.hover]


def test_a_top_step_takes_reading_in_turn_away_but_a_name_only_where_it_answers():
    assert {
        Mode.LETTERS,
        Mode.TURNS,
        Mode.BONDS_5,
        Mode.BONDS_10,
        Mode.DOUBLES,
        Mode.ADD,
        Mode.TAKE_AWAY,
        Mode.MATCH_NUMBER,
        Mode.OPPOSITE_OF,
        Mode.OPPOSITE_HEARD,
    } == set(HOVER)
    for mode in [*HOVER, Mode.DAYS, Mode.MISSING_DAY, Mode.TOMORROW, Mode.MONTHS, Mode.MISSING_MONTH]:
        steps = TEMPLATES[mode].levels
        assert not steps[0].unaided, mode
        assert steps[-1].unaided, mode
        flags = [lv.unaided for lv in steps]
        assert flags == sorted(flags), mode  # an aid never comes back once it has gone
        for level, lv in enumerate(steps):
            r = rounds.at_level(mode, level, 3)
            assert not (r.read_aloud and lv.unaided), (mode, level)
            assert r.say_on_hover == (not lv.unaided or mode not in AT_THE_TOP), (mode, level)
        assert rounds.generate(mode, 4, 3).say_on_hover  # by hand, the aid is on


def test_order_includes_zero_only_now_and_then():
    zero = sum(
        1
        for seed in range(800)
        for lvl in range(4)
        if "n0" in {p.id for p in rounds.at_level(Mode.ORDER, lvl, seed).pieces}
    )
    assert 0 < zero < 800 * 4 * 0.3  # it can still appear (the numeral is taught), but is no cue


def test_empty_template_store_raises_key_error_on_generate():
    from flashtap.templates import native_body

    with native_body.use_template_specs({}):
        with pytest.raises(KeyError):
            rounds.generate(Mode.MIXED, 4, 0)
        with pytest.raises(KeyError):
            rounds.generate(Mode.COUNTING, 4, 0)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with (
        native_body.use_template_specs(syn.synthetic_templates_for_modes(_SCOPED_MODES)),
        story_overlays.use_overlay_pool(
            stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()
        ),
    ):
        yield

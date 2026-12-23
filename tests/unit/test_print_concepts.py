"""Parts of a book and Robot book (kinds/print_concepts.py, 0.68.0)."""

import random

import pytest

from flashtap import rounds
from flashtap.mechanics import Mode
from flashtap.templates.domains import print_concepts as pc

SEEDS = range(200)


def test_cover_step_names_the_highlighted_part_of_a_closed_book():
    seen = set()
    for seed in SEEDS:
        r = pc.book_parts(random.Random(seed), 3, pc.BOOK_COVER)
        assert r.drawing is not None
        assert r.drawing.kind == "book"
        assert r.drawing.view == "closed"
        assert r.drawing.highlight == r.answer
        assert {o.id for o in r.options} == {"front", "back", "spine"}
        assert [o.id for o in r.options if o.correct] == [r.answer]
        seen.add(r.answer)
    assert seen == {"front", "back", "spine"}


def test_text_step_highlights_a_word_a_letter_or_a_full_stop_in_invented_text():
    seen = set()
    for seed in SEEDS:
        r = pc.book_parts(random.Random(seed), 3, pc.BOOK_TEXT)
        d = r.drawing
        assert d is not None
        assert d.kind == "book"
        assert d.view == "open"
        assert d.highlight
        assert d.highlight.split("-")[0] == r.answer
        assert (d.grain == "letter") == (r.answer == "letter")
        for line in d.text:  # invented words: none is a real word the lexicon knows, and a line fits the scene
            assert len(line) <= 10
            assert line.endswith(".")
            assert all(w.strip(".") in pc.WORDS for w in line.split())
        seen.add(r.answer)
    assert seen == {"word", "letter", "stop"}


def test_way_step_is_left_to_right_with_the_other_way_as_the_wrong_answer():
    for seed in SEEDS:
        r = pc.book_parts(random.Random(seed), 3, pc.BOOK_WAY)
        assert r.answer == "left-to-right"
        assert {o.id for o in r.options} == {"left-to-right", "right-to-left"}
        assert next(o for o in r.options if o.id == "right-to-left").distractor == "other_way_round"
    assert pc.book_parts(random.Random(1), 3).drawing.highlight in {
        "front",
        "back",
        "spine",
    }  # the default is the cover


def test_the_robot_is_right_about_the_highlighted_part_only_when_it_names_it():
    assert {rounds.generate(Mode.ROBOT_BOOK, 2, s).answer for s in SEEDS} == {"yes", "no"}
    for seed in SEEDS:
        r = rounds.generate(Mode.ROBOT_BOOK, 2, seed)
        assert r.drawing is not None
        assert r.drawing.kind == "book"
        assert r.drawing.highlight
        part = r.drawing.highlight.split("-")[0]
        names = {
            "front": "the front cover",
            "back": "the back cover",
            "spine": "the spine",
            "word": "a word",
            "letter": "a letter",
            "stop": "a full stop",
        }
        said = r.say.removeprefix("The robot says the highlighted part is ").split(". ")[0]
        assert (said == names[part]) == (r.answer == "yes")


def test_a_missed_round_reveals_the_answer_on_the_correct_option() -> None:
    """`web/play/turns.ts` reads the reveal from the correct option, so that is where it must be."""
    body = pc.book_parts(random.Random(3), 3, pc.BOOK_COVER)
    right = next(o for o in body.options if o.correct)
    assert right.reveal.startswith("It was ")
    assert all(not o.reveal for o in body.options if not o.correct)


def test_every_book_is_seen_from_an_angle_that_shows_what_is_highlighted():
    covers, opens = set(), set()
    for seed in SEEDS:
        for r in (
            pc.book_parts(random.Random(seed), 3, pc.BOOK_COVER),
            pc.book_parts(random.Random(seed), 3, pc.BOOK_TEXT),
            pc.book_parts(random.Random(seed), 2, pc.BOOK_WAY),
            pc.robot_book(random.Random(seed), 2),
        ):
            d = r.drawing
            assert d is not None
            if d.view == "closed":
                assert d.angle in pc.ANGLES_SHOWING[d.highlight]
                covers.add((d.highlight, d.angle))
            else:
                assert d.angle in pc.OPEN_ANGLES
                opens.add(d.angle)
    assert {a for h, a in covers if h == "spine"} == {"front-spine", "back-spine"}
    assert opens == set(pc.OPEN_ANGLES)


@pytest.fixture(scope="module", autouse=True)
def _synthetic_specs():
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    with native_body.use_template_specs(syn.synthetic_templates_for_modes([Mode.ROBOT_BOOK])):
        yield

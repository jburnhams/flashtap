"""`flashtap.authored_choice` draws the questions a template writes."""

from __future__ import annotations

import random

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, Wording

from flashtap.mechanics import JumpsDrawing, LineJump, NumberLineDrawing
from flashtap.templates.domains.structured import line_for_number, number_line
from flashtap.templates.registry import default_registry
from flashtap.templates.runtime import TemplateRoundOut, build_template_round, built_round_to_api
from tests._synthetic import synthetic_template

POOL = [
    {"question": "Which day is written correctly?", "answer": "Monday", "others": ["monday", "Munday"]},
    {"question": "Which has a capital?", "answer": "Sam", "others": ["sam"], "why": "Names start with a capital."},
]


def test_a_round_draws_one_authored_question_with_one_right_tile() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate({"one_of": POOL})
    step = Step.model_construct(id="s", choices=3, params={}, level=0)
    seen: set[str] = set()
    for seed in range(40):
        built = generator.generate(
            None, params, generator.DataModel(), Wording(success="{answer} it is."), step, random.Random(seed)
        )
        right = [o for o in built.options if o.correct]
        assert [o.id for o in right] == [built.answer]
        assert right[0].feedback == f"{right[0].label} it is."
        assert len(built.options) == (3 if built.prompt == POOL[0]["question"] else 2)
        assert generator.check(built.key, {"option_id": built.answer}).correct
        seen.add(right[0].label)
    assert seen == {"Monday", "Sam"}


def test_a_wrong_tile_may_not_repeat_the_answer() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    with pytest.raises(ValidationError, match="different"):
        generator.ParamsModel.model_validate({"question": "Q?", "answer": "cat", "others": ["cat"]})


def test_one_question_keeps_its_own_lines_and_marks_a_wrong_tile() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate(
        {
            "question": "Which is a name?",
            "say": "Find the name.",
            "hear": "name",
            "picture": "noto:cat",
            "answer": "Sam",
            "others": ["sun"],
            "why": "Names start with a capital.",
        }
    )
    step = Step.model_construct(id="s", choices=2, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert (built.say, built.hear, built.pictures) == ("Find the name.", "name", ("cat",))
    wrong = next(o for o in built.options if not o.correct)
    assert wrong.feedback == "“sun” is not right. Have another go. Which is a name?"  # no hint: ask again
    assert next(o for o in built.options if o.correct).feedback == "“Sam” is right. Names start with a capital."
    assert not generator.check(built.key, {"option_id": wrong.id}).correct
    assert generator.check(built.key, {"option": built.answer}).correct
    assert not generator.check({}, {}).correct


def test_a_picture_without_its_set_is_refused() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    with pytest.raises(ValidationError, match="picture"):
        generator.ParamsModel.model_validate({"question": "Q?", "answer": "a", "others": ["b"], "picture": "cat"})


def test_a_heading_does_not_hide_the_question_and_tiles_default_to_all() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate(
        {"question": "Which is a fruit?", "answer": "fig", "others": ["cup", "pen"]}
    )
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    plain = generator.generate(
        None, params, generator.DataModel(), Wording(prompt="Tap it.", say="Tap."), step, random.Random(1)
    )
    assert (plain.prompt, plain.say, len(plain.options)) == ("Which is a fruit?", "Which is a fruit?", 3)
    kept = generator.generate(
        None, params, generator.DataModel(), Wording(prompt="Look! {prompt}"), step, random.Random(1)
    )
    assert kept.prompt == "Look! Which is a fruit?"


def test_a_hint_teaches_after_a_wrong_tap_and_sentence_tiles_keep_one_stop() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate(
        {"question": "Which is right?", "answer": "I am Sam.", "others": ["i am sam."], "hint": "Names start big."}
    )
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    said = {o.correct: o.feedback for o in built.options}
    assert said[True] == "Yes, that is right: I am Sam."
    assert said[False] == "Not this one: i am sam. Names start big."


def test_a_wrong_tile_may_have_its_own_hint() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    base = {"question": "Which is right?", "answer": "a, b and c", "others": ["a b c", "a, b, c,"], "hint": "Look."}
    params = generator.ParamsModel.model_validate({**base, "hints": {"a b c": "Commas go between things."}})
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    said = {o.label: o.feedback for o in built.options}
    assert said["a b c"] == "“a b c” is not right. Commas go between things."
    assert said["a, b, c,"] == "“a, b, c” is not right. Look."
    with pytest.raises(ValidationError, match="hints"):
        generator.ParamsModel.model_validate({**base, "hints": {"zzz": "No."}})


def test_one_template_line_does_not_hide_a_questions_own_why_and_hint() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate(
        {"question": "Which is a fruit?", "answer": "fig", "others": ["cup"], "why": "A fig grows.", "hint": "Eat it."}
    )
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(
        None, params, generator.DataModel(), Wording(success="Well done.", wrong="Not that."), step, random.Random(1)
    )
    assert {o.feedback for o in built.options} == {"“fig” is right. A fig grows.", "“cup” is not right. Eat it."}


@pytest.mark.parametrize(("answer", "said"), [("Is it?", "Yes, that is right: Is it?"), ("a, b,", "“a, b” is right.")])
def test_a_right_tile_is_named_by_its_own_stop(answer: str, said: str) -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate({"question": "Q?", "answer": answer, "others": ["x"]})
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert next(o.feedback for o in built.options if o.correct) == said


def test_a_printed_gap_is_a_pause_when_said() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate({"question": "I am ___.", "answer": "Sam", "others": ["sam"]})
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert (built.prompt, built.say) == ("I am ___.", "I am ...")
    assert next(o.feedback for o in built.options if not o.correct).endswith("I am ...")


def test_every_tile_may_carry_a_picture_or_none_do() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    base = {"question": "Which swims?", "answer": "fish", "others": ["cat"]}
    params = generator.ParamsModel.model_validate({**base, "pictures": {"fish": "noto:fish", "cat": "noto:cat"}})
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert {o.picture for o in built.options} == {"fish", "cat"}
    for bad in ({"fish": "noto:fish"}, {"fish": "noto:fish", "cat": "cat"}):
        with pytest.raises(ValidationError, match="pictures"):
            generator.ParamsModel.model_validate({**base, "pictures": bad})


def test_part_of_a_question_can_be_marked_and_the_mistakes_say_why() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    base = {"question": "What sound is the s in usual?", "answer": "zh", "others": ["s"]}
    params = generator.ParamsModel.model_validate({**base, "highlight": "u[s]ual"})
    step = Step.model_validate({"label": "s", "scaffolding": "supported"})
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert built.stimulus == {"mark": "u[s]ual"}
    for bad, why in (("z[o]o", "0 times"), ("u[]sual", "marked part"), ("[u][s]ual", "marked part"), ("s", "times")):
        with pytest.raises(ValueError, match=why):
            generator.ParamsModel.model_validate({**base, "highlight": bad})


@pytest.mark.parametrize(
    ("given", "said"),
    [
        ({"question": "I ate ___ biscuit."}, ("I ate ... biscuit.", "")),
        ({"question": "___ is big."}, ("... is big.", "")),
        ({"question": "Q?", "say": "The ___, ran.", "hear": "A ___ dog."}, ("The ..., ran.", "A ... dog.")),
    ],
)
def test_an_authors_own_lines_pause_at_a_gap_too(given: dict[str, str], said: tuple[str, str]) -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate({**given, "answer": "one", "others": ["seven"], "why": "A ___ b."})
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert (built.say, built.hear) == said
    assert not any("_" in o.feedback for o in built.options)


@pytest.mark.parametrize(
    ("answer", "other", "quiet"),
    [
        ("cities", "citys", True),
        ("cat", "cot", True),
        ("Monday", "monday", True),
        ("a lot", "alot", True),
        ("freind", "friend", True),
        ("solid", "liquid", False),
        ("yes", "no", False),
        ("12", "13", False),
        (",", ";", False),
        ("The cat sat.", "The cat sat up.", False),
    ],
)
def test_near_spellings_are_not_read_out_before_the_tap(answer: str, other: str, quiet: bool) -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate({"question": "Q?", "answer": answer, "others": [other]})
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert bool(built.stimulus.get("quiet_tiles")) is quiet


def test_picture_tiles_are_still_named() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate(
        {
            "question": "Q?",
            "answer": "cat",
            "others": ["cap"],
            "pictures": {"cat": "noto:cat", "cap": "noto:billed-cap"},
        }
    )
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert "quiet_tiles" not in built.stimulus


@pytest.mark.parametrize(
    ("question", "said"),
    [
        ("Find the ___s.", "Find the ..."),
        ("It is ___cm long.", "It is ... cm long."),
        ("Read ___000 aloud.", "Read ... 000 aloud."),
        ("Ready...go!", "Ready...go!"),
        ("A ___...can you guess?", "A ... can you guess?"),
        ("I see a ___.", "I see a ..."),
    ],
)
def test_a_gap_takes_an_ending_stuck_to_it_and_nothing_else(question: str, said: str) -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate({"question": question, "answer": "cats", "others": ["pig"]})
    step = Step.model_construct(id="s", choices=None, params={}, level=0)
    built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(1))
    assert built.say == said


def test_only_the_tiles_drawn_decide_whether_they_are_read() -> None:
    generator = default_registry().get("flashtap.authored_choice", 1)
    params = generator.ParamsModel.model_validate({"question": "Q?", "answer": "cat", "others": ["cot", "pig"]})
    step = Step.model_construct(id="s", choices=2, params={}, level=0)
    quiet = {}
    for seed in range(20):
        built = generator.generate(None, params, generator.DataModel(), Wording(), step, random.Random(seed))
        quiet[next(o.label for o in built.options if not o.correct)] = bool(built.stimulus.get("quiet_tiles"))
    assert quiet == {"cot": True, "pig": False}


def test_a_built_in_kind_written_on_it_still_shows_its_picture() -> None:
    template = synthetic_template(
        "spelled_right",  # a built-in kind's id: the board draws that kind's picture from `show`, which this never sets
        "flashtap.authored_choice",
        params={"question": "Which one says cat?", "answer": "cat", "others": ["kat", "cot"], "picture": "noto:cat"},
    )
    shown = built_round_to_api(build_template_round(None, template.id, level=0, seed=3, spec_override=template))
    assert (shown.stimulus or {})["show"] == "noto:cat"


def test_a_picture_with_no_artwork_yet_is_left_out_and_not_printed() -> None:
    template = synthetic_template(
        "syn_no_art",
        "flashtap.authored_choice",
        params={"question": "Where does rain come from?", "answer": "clouds", "others": ["soil"]}
        | {"picture": "diagram:nobody-has-drawn-this"},
    )
    shown = built_round_to_api(build_template_round(None, template.id, level=0, seed=3, spec_override=template))
    assert not (shown.stimulus or {}).get("show")
    assert shown.pictures == []


def _served(params: dict[str, object]) -> TemplateRoundOut:
    template = synthetic_template("syn_drawn", "flashtap.authored_choice", params=params)
    return built_round_to_api(build_template_round(None, template.id, level=0, seed=3, spec_override=template))


COUNTED = {"question": "How many altogether?", "answer": "5", "others": ["4", "6"]}


def test_a_maths_picture_is_drawn_above_the_tiles() -> None:
    line = {"kind": "number_line", "low": 0, "high": 10, "mark": 5, "label_every": 1}
    out = _served({**COUNTED, "drawing": line})
    assert (out.stimulus or {})["drawing"] == line
    assert "show" not in (out.stimulus or {})  # the board draws one thing above the tiles


@pytest.mark.parametrize("kind", ["blocks", "table"])
def test_a_chart_reaches_the_board_with_the_pictures_it_has(kind: str) -> None:
    rows = [
        {"label": "cats", "value": 5, "picture": "noto:cat"},
        {"label": "moons", "value": 2, "picture": "picture:nobody-has-drawn-this"},
        {"label": "dogs", "value": 1},
    ]
    chart = {"kind": kind, "rows": rows} | ({"headings": ["Pet", "How many"]} if kind == "table" else {})
    shown = _served({**COUNTED, "drawing": chart}).stimulus["drawing"]
    assert [r.get("picture") for r in shown["rows"]] == ["noto:cat", None, None]
    on_tiles = _served({**COUNTED, "drawings": dict.fromkeys(("5", "4", "6"), chart)})
    on_each = [[r.get("picture") for r in (o.drawing or {})["rows"]] for o in on_tiles.options]
    assert on_each
    assert all(row == ["noto:cat", None, None] for row in on_each)


def test_things_to_count_reach_the_board_with_their_picture_set() -> None:
    groups = {"kind": "groups", "groups": [["noto:cat", "noto:cat"], ["noto:dog"]]}
    assert _served({**COUNTED, "things": groups}).stimulus["display"] == groups
    gone = {
        "kind": "take_away",
        "items": [{"picture": "noto:cat", "gone": False}, {"picture": "noto:cat", "gone": True}],
    }
    assert _served({**COUNTED, "things": gone}).stimulus["display"] == gone
    nothing = {"kind": "plate", "items": []}
    assert _served({**COUNTED, "answer": "0", "things": nothing}).stimulus["display"] == nothing


def test_each_tile_may_be_drawn_and_keeps_its_name() -> None:
    drawings = {n: {"kind": "ten_frame", "count": int(n)} for n in ("5", "4", "6")}
    out = _served({**COUNTED, "drawings": drawings})
    assert out.options
    assert all(o.drawing == drawings[o.word] for o in out.options)
    assert "option_drawings" not in (out.stimulus or {})


@pytest.mark.parametrize(
    ("extra", "says"),
    [
        ({"picture": "noto:cat", "drawing": {"kind": "tally", "count": 5}}, "only one is drawn"),
        ({"hear": "five", "drawing": {"kind": "tally", "count": 5}}, "takes no `drawing`"),
        ({"things": {"kind": "picture_row", "items": []}}, "nothing to count"),
        ({"things": {"kind": "rows", "rows": [["a cat"]]}}, "one name with its set"),
        ({"drawings": {"5": {"kind": "tally", "count": 5}}}, "for every tile"),
        (
            {
                "drawings": {n: {"kind": "tally", "count": int(n)} for n in ("5", "4", "6")},
                "pictures": {n: f"noto:{w}" for n, w in (("5", "cat"), ("4", "dog"), ("6", "cow"))},
            },
            "not both",
        ),
    ],
)
def test_what_is_drawn_is_one_thing_and_whole(extra: dict[str, object], says: str) -> None:
    with pytest.raises(ValidationError, match=says):
        default_registry().get("flashtap.authored_choice", 1).ParamsModel.model_validate({**COUNTED, **extra})


def test_a_line_is_judged_on_the_numerals_it_shows() -> None:
    assert NumberLineDrawing(low=1, high=100, mark=6, label_every=5).label_every == 5  # 1, 6, ... 96: no 100
    with pytest.raises(ValidationError, match="runs into the next"):
        NumberLineDrawing(low=0, high=100, mark=5, label_every=5)  # 95 and 100 touch


@pytest.mark.parametrize("top", [5, 10, 20, 37, 50, 99, 100])
def test_lines_to_choose_from_can_be_drawn_at_every_length(top: int) -> None:
    for seed in range(5):
        tiles = [o.drawing for o in line_for_number(random.Random(seed), 3, top).options]
        every = 1 if top <= 10 else 5 if top < 100 else 10
        assert [t.label_every for t in tiles if isinstance(t, NumberLineDrawing)] == [every] * 3
        assert number_line(random.Random(seed), 3, top).drawing


def test_a_long_line_numbers_only_the_ticks_it_has_room_for():
    every = [JumpsDrawing(high=high, jumps=[LineJump(start=0, end=3)]).label_every for high in (10, 20, 30, 50, 100)]
    assert every == [1, 1, 2, 5, 10]


@pytest.mark.parametrize(
    ("drawing", "says"),
    [
        ({"kind": "jumps", "high": 10, "jumps": [{"start": 8, "end": 11}]}, "two numbers on the line"),
        ({"kind": "jumps", "high": 10, "jumps": [{"start": 3, "end": 3}]}, "two numbers on the line"),
        (
            {
                "kind": "jumps",
                "high": 10,
                "jumps": [{"start": 1, "end": 9, "label": "+8"}, {"start": 2, "end": 8, "label": "+6"}],
            },
            "over each other",
        ),
        (
            {"kind": "jumps", "high": 10, "jumps": [{"start": 2, "end": 5}, {"start": 5, "end": 2}]},
            "over each other",
        ),
        (
            {
                "kind": "jumps",
                "high": 33,
                "label_every": 5,
                "jumps": [{"start": 2, "end": 6, "label": "+4"}, {"start": 0, "end": 5, "label": "+5"}],
            },
            "over each other",
        ),
        ({"kind": "jumps", "high": 100, "label_every": 2, "jumps": [{"start": 1, "end": 9}]}, "runs into the next"),
        ({"kind": "number_line", "low": 0, "high": 50, "mark": 5, "label_every": 1}, "runs into the next"),
        ({"kind": "number_line", "low": 0, "high": 101, "mark": 5}, "up to 100 long"),
        ({"kind": "number_line", "low": 0, "high": 10, "mark": 11}, "mark on it"),
        ({"kind": "length", "length": 11}, "does not fit"),
        ({"kind": "bond", "whole": 5, "parts": [None, 6]}, "add up to its whole"),
        ({"kind": "bond", "whole": 5, "parts": [2, 2]}, "add up to its whole"),
        ({"kind": "bond", "whole": None, "parts": [None, 2]}, "needs both parts"),
        ({"kind": "pictogram", "rows": [{"label": "Cats", "value": 3}], "each": 2}, "whole pictures"),
        ({"kind": "pictogram", "rows": [{"label": "Cats", "value": 13}]}, "up to 12"),
        ({"kind": "daylight", "position": 0}, "generator made for it"),
        ({"kind": "ruler", "length": 9, "start": 2}, "past the end"),
        ({"kind": "thermometer", "value": 31}, "not on a scale"),
        ({"kind": "blocks", "rows": [{"label": "Cats", "value": 13}]}, "at most 12"),
        ({"kind": "blocks", "rows": [{"label": "Cats", "value": 1, "picture": "cat"}]}, "one name with its set"),
        ({"kind": "blocks", "rows": [{"label": "Cats", "value": 1}] * 2}, "same name"),
        ({"kind": "table", "headings": ["Pet", "How many"], "rows": [{"label": "Cats", "value": 1}] * 2}, "same name"),
        ({"kind": "table", "headings": ["Pet", "pet"], "rows": [{"label": "Cats", "value": 1}]}, "different headings"),
        ({"kind": "parts", "shape": "circle", "parts": 4, "shaded": [4]}, "parts from 0 to 3"),
        ({"kind": "shape", "shape": "square", "ratio": 2}, "a square has one shape"),
        ({"kind": "shape", "shape": "rectangle", "ratio": 1}, "ask for that, or stretch it"),
        ({"kind": "shape", "shape": "ellipse", "ratio": 1}, "ask for that, or stretch it"),
        ({"kind": "shape", "shape": "rhombus", "ratio": 1}, "ask for that, or stretch it"),
        ({"kind": "shape", "shape": "circle", "sides": 4}, "only for a `regular` shape"),
    ],
)
def test_a_picture_to_read_from_that_cannot_be_drawn_is_refused(drawing: dict[str, object], says: str) -> None:
    with pytest.raises(ValidationError, match=says):
        default_registry().get("flashtap.authored_choice", 1).ParamsModel.model_validate(
            {**COUNTED, "drawing": drawing}
        )


@pytest.mark.parametrize(
    "drawing",
    [
        {"kind": "jumps", "low": 0, "high": 10, "jumps": [{"start": 4, "end": 5, "label": ""}], "label_every": 1},
        {"kind": "ruler", "length": 5, "start": 0, "ruler": 10, "look": "ribbon"},
        {"kind": "thermometer", "value": 5, "low": 0, "high": 30, "step": 1, "label_every": 5},
        {"kind": "blocks", "rows": [{"label": "Cats", "value": 5}], "axis": True},
        {"kind": "table", "rows": [{"label": "Cats", "value": 5}], "headings": ["Pet", "How many"]},
        {"kind": "parts", "shape": "square", "parts": 2, "shaded": [0], "cut": "unequal"},
        {"kind": "shape", "shape": "rectangle", "sides": 5, "ratio": 3, "size": 40, "rotate": 30},
    ],
)
def test_a_picture_to_read_from_reaches_the_board(drawing: dict[str, object]) -> None:
    assert (_served({**COUNTED, "drawing": drawing}).stimulus or {})["drawing"] == drawing

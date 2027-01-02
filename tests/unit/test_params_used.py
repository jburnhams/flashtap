"""Every param a generator declares changes its rounds: a step's setting that is silently dropped is what authoring
agents reported (2026-12-30).

`strata.maths.*` are strata-python's generators and are tested there."""

from __future__ import annotations

import json
import random
import types
from functools import cache
from typing import Any, Literal, Union, get_args, get_origin

import pytest
from strata_python.templates import RoundTemplate, Step, VerificationContext, Wording

from flashtap.templates.families.overlays import use_overlay_pool
from flashtap.templates.own_wording import CONTROLS
from flashtap.templates.registry import default_registry
from flashtap.templates.unused_params import WARNING, unused_params
from tests import _synthetic as syn

TOPS = (None, 0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 20, 30, 50, 60, 100)
# Variants whose questions have one fixed range, so `top` is rightly dropped (and a template that sets it is warned).
NO_TOP = {
    "flashtap.arrangement_maths": "capitals sort_sounds shape_box letter_box picture_twins "
    "colour_twins shape_twins letter_twins",
    "flashtap.calculation": "more_or_same pairs_5 pairs_10 double_what find_even",
    "flashtap.charts": "pictogram_count",
    "flashtap.choose": "small_letters",
    "flashtap.counting_sequence": "count_groups",
    "flashtap.dates": "first_day day_after today first_month month_after",
    "flashtap.early_quantity": "empty_frame five_frame same_or_more frame_needs same_letter",
    "flashtap.equations": "sign_words gap_filled ten_apart",
    "flashtap.er_words": "read_er",
    "flashtap.fair_share": "half_count quarter_count share_count",
    "flashtap.fraction_shape": "name_half name_quarter",
    "flashtap.measure_pick": "how_many_cubes which_balance how_full next_longer long_or_short",
    "flashtap.money_pick": "name_coin more_pence coins_total",
    "flashtap.pattern_next": "missing_in_pattern",
    "flashtap.phase4": "cluster_sounds_picture",
    "flashtap.phonics_blend": "beats_picture odd_rhyme",
    "flashtap.phonics_letters": "double_count word_with_letters two_sounds_letters",
    "flashtap.phonics_words": "missing_word",
    "flashtap.print_concepts": "robot_book",
    "flashtap.row_position": "name_place true_sentence hop_back",  # how_many_between: its own case below
    "flashtap.solid_pick": "name_shape_3d",
    "flashtap.timekeeping": "clock_minutes day_parts day_order read_minutes day_doing day_first twenty_four_words "
    "roman_number",
    "flashtap.tone_words": "high loud",
    "flashtap.turn_pick": "name_turn",
}
_VARIANT_KEYS = ("variant", "mode", "kind")
# What a generator needs before it builds at all, where a variant name alone is not enough.
BASE: dict[str, dict[str, Any]] = {
    "flashtap.clock_read": {"mode": "clock_hours", "time_set": "fives", "direction": "read"},
    "flashtap.clock_set": {"mode": "set_hours", "time_set": "fives"},
    "flashtap.fraction_give": {"parts": 4},
    "flashtap.fraction_shape": {"parts": 4},
    "flashtap.robot_grid": {"drawn": True},
    "flashtap.letters_for_sound": {"graphemes": ["j", "v", "w", "sh", "ch", "ee"]},
    "flashtap.pool_pick": {"pool": "odd_start"},
    "flashtap.digraph_pair": {"digraph": "oo"},
    "flashtap.phonics_group": {"group": "diphthong"},
    "flashtap.arrangement_maths": {"choices": 3},
}


_ITEMS = [("cat", "animal"), ("dog", "animal"), ("hen", "animal"), ("fir", "plant"), ("oak", "plant"), ("ivy", "plant")]
DATA: dict[str, dict[str, Any]] = {
    "flashtap.science_classify": {
        "items": [
            {"id": n, "label": n, "picture": f"noto:{n}", "category": c, "fact": f"A {n} is one.", "trap": trap}
            for (n, c), trap in zip(_ITEMS, (None, None, "looks_like", None, None, "looks_like"), strict=True)
        ],
        "prompts": [{"category": c, "prompt": f"Which is a {c}?"} for c in ("animal", "plant")],
    }
}


def _ref(ref: str) -> Any:
    """The newest version: the one a template being written now takes."""
    return [g for g in default_registry().list() if g.ref == ref][-1]


def _variants(ref: str) -> list[dict[str, Any]]:
    fields = _ref(ref).ParamsModel.model_fields
    for key in _VARIANT_KEYS:
        if key in fields and get_origin(fields[key].annotation) is Literal:
            return [{**BASE.get(ref, {}), key: value} for value in get_args(fields[key].annotation)]
    return [dict(BASE.get(ref, {}))]


@cache
def _rounds(ref: str, params: str) -> tuple[str, ...] | None:
    gen = _ref(ref)
    step = Step(label="s", scaffolding="independent", choices=3)
    try:
        model = gen.ParamsModel.model_validate(json.loads(params))
        data = gen.DataModel.model_validate(DATA.get(ref, {}))
        with use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()):
            built = [
                gen.generate(VerificationContext(), model, data, Wording(), step, random.Random(s)) for s in range(25)
            ]
    except Exception:  # a step code this generator has no step for fails the build, which the check reports
        return None
    return tuple(map(repr, built))


def _build(ref: str, params: dict[str, Any]) -> tuple[str, ...] | None:
    return _rounds(ref, json.dumps(params, sort_keys=True))


def _top_refs() -> list[str]:
    return sorted(
        ref
        for (ref, _), gen in default_registry()._items.items()
        # The other two need the packs' data to build at all, which their own tests give them.
        if ref.startswith("flashtap.") and "top" in gen.ParamsModel.model_fields
        if ref not in ("flashtap.colour_mix", "flashtap.experiment")
        # A story step's `top` picks among the stories by length and shows a story's picture, which the two synthetic
        # stories (equally long, with no picture) cannot show: tests/unit/test_story_repairs.py builds with it.
        if ref != "flashtap.story_overlay"
    )


@pytest.mark.parametrize("ref", _top_refs())
def test_top_changes_the_rounds_or_the_variant_is_listed_as_having_none(ref: str) -> None:
    if ref == "flashtap.steady_beat":
        pytest.skip("retired: Flashtap plays no round that needs exact timing")
    dead = set()
    for base in _variants(ref):
        built = {_build(ref, base if top is None else {**base, "top": top}) for top in TOPS} - {None}
        if len(built) < 2:
            dead.add(next((str(base[k]) for k in _VARIANT_KEYS if k in base), ""))
    assert dead == set(NO_TOP.get(ref, "").split())


@pytest.mark.parametrize(
    ("ref", "params", "largest"),
    [
        ("flashtap.early_quantity", {"variant": "which_bond", "top": 20}, 20),
        ("flashtap.early_quantity", {"variant": "frame_for_number", "top": 5}, 5),
        ("flashtap.early_quantity", {"variant": "frame_for_number", "top": 20}, 20),
        ("flashtap.early_quantity", {"variant": "which_bond", "top": 5}, 5),
        ("flashtap.equations", {"variant": "make_balance", "top": 10}, 10),
        ("flashtap.counting_sequence", {"variant": "next_number", "top": 20}, 20),
    ],
)
def test_top_is_the_largest_number(ref: str, params: dict[str, Any], largest: int) -> None:
    gen = _ref(ref)
    step = Step(label="s", scaffolding="independent", choices=3)
    seen = set()
    for seed in range(300):
        model = gen.ParamsModel.model_validate(params)
        built = gen.generate(VerificationContext(), model, gen.DataModel(), Wording(), step, random.Random(seed))
        seen.add(int("".join(c for c in built.answer if c.isdigit())))
        for option in built.options:  # the wrong tiles keep within it too
            assert int("".join(c for c in option.id if c.isdigit())) <= largest
    assert max(seen) <= largest
    assert max(seen) > largest - 3


@pytest.mark.parametrize(
    ("variant", "top", "tiles"),
    [
        ("frame_for_number", 1, {"f0", "f1", "f2"}),
        ("frame_for_number", 30, None),
        ("which_bond", 3, {"b2", "b3", "b4"}),
    ],
)
def test_a_tiny_or_huge_top_still_fills_the_tiles(variant: str, top: int, tiles: set[str] | None) -> None:
    gen = _ref("flashtap.early_quantity")
    step = Step(label="s", scaffolding="independent", choices=3)
    params = gen.ParamsModel.model_validate({"variant": variant, "top": top})
    for seed in range(100):
        built = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(seed))
        ids = {o.id for o in built.options}
        assert len(ids) == 3
        assert tiles is None or ids == tiles


def test_a_large_top_keeps_the_wrong_frames_near() -> None:
    gen = _ref("flashtap.early_quantity")
    step = Step(label="s", scaffolding="independent", choices=3)
    params = gen.ParamsModel.model_validate({"variant": "frame_for_number", "top": 20})
    near = set()
    for seed in range(300):
        built = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(seed))
        right = int(built.answer[1:])
        if right > 12:
            near |= {abs(int(o.id[1:]) - right) for o in built.options} - {0}
    assert near
    assert max(near) <= 2


def test_an_arrangement_step_sets_its_own_number_of_tiles() -> None:
    gen = _ref("flashtap.arrangement_maths")
    params = gen.ParamsModel(variant="order", choices=3)
    for over, expected in (({}, 5), ({"choices": 3}, 3)):
        step = Step(label="s", scaffolding="independent", choices=5, params=over)
        built = gen.generate(VerificationContext(), params, gen.DataModel(), Wording(), step, random.Random(1))
        assert len(built.pieces) == expected


def test_a_param_that_changes_nothing_is_warned_about() -> None:
    spec: dict[str, Any] = {
        "schema_version": 1,
        "id": "pairs",
        "role": "practice",
        "title": "Pairs",
        "description": "Pairs that make ten.",
        "icon": {"picture": "noto:star"},
        "area": "maths",
        "curriculum": {},
        "inputs": {},
        "mechanics": {"stimulus": {}, "interaction": "select_one", "scoring": "option_match"},
        "generator": {"ref": "flashtap.calculation", "version": 1, "params": {"variant": "pairs_10"}},
        "wording": {},
        "steps": [{"label": "one", "scaffolding": "independent", "choices": 3, "params": {"top": 20}}],
    }
    RoundTemplate.model_validate(spec)
    [issue] = unused_params(spec, VerificationContext())
    assert (issue.code, issue.path) == (WARNING, "/steps/0/params/top")
    spec["generator"]["params"] = {"variant": "more_fewer"}
    spec["steps"][0]["params"] = {"top": 0}
    assert unused_params(spec, VerificationContext()) == []
    assert unused_params({}, VerificationContext()) == []


_SORT = {"groups": {"odd": ["1", "3", "5"], "even": ["2", "4", "6"]}}
_CHOICE = {"question": "Which is a fruit?", "answer": "apple", "others": ["car", "shoe", "cup"]}
_BUILD = {"answer": "cat", "parts": ["c", "a", "t"]}
_SENTENCE = {"words": ["the", "cat", "sat"]}
_GROUP = {"group": "diphthong"}
_SOUND = {"group": "gpc_alt_ai"}
_SPELL = {"group": "gpc_alt_er"}
# Params no value can be guessed for: what to build with and without, {(generator, param): (params, what is added)}.
CASES: dict[tuple[str, str], tuple[dict[str, Any], dict[str, Any]]] = {}


def _cases(ref: str, base: dict[str, Any], **added: Any) -> None:
    CASES.update({(ref, name): (base, {name: value}) for name, value in added.items()})


_cases(
    "flashtap.authored_choice",
    _CHOICE,
    one_of=[{"answer": "pear"}, {"answer": "plum"}],
    question="Which grows on a tree?",
    say="Tap a fruit.",
    hear="fruit",
    answer="pear",
    others=["bus", "hat", "pan"],
    picture="noto:red-apple",
    highlight="fruit",
    why="It grows.",
    hint="Think of food.",
    hints={"car": "A car is driven."},
    said={"apple": "an apple"},
    drawing={"kind": "ten_frame", "count": 3},
    things={"kind": "picture_row", "items": ["noto:cat", "noto:cat"]},
    drawings={w: {"kind": "tally", "count": n} for n, w in enumerate(("apple", "car", "shoe", "cup"), 1)},
)
_cases(
    "flashtap.authored_build",
    _BUILD,
    one_of=[{"question": "Make it."}, {"question": "Spell it."}],
    parts=["ca", "t"],
    spare=["x"],
    say="Make cat.",
    question="Which word?",
    picture="noto:cat",
    why="It meows.",
    hint="Listen.",
)
CASES["flashtap.authored_build", "answer"] = (_BUILD, {"answer": "act", "parts": ["a", "c", "t"]})
_cases(
    "flashtap.authored_sort",
    _SORT,
    one_of=[{"question": "Sort these numbers."}, {"question": "Sort them."}],
    groups={"low": ["1", "2", "3"], "high": ["7", "8", "9"]},
    question="Sort these.",
    why="Halve them.",
    hint="Count in twos.",
)
_cases(
    "flashtap.sentence_build",
    _SENTENCE,
    one_of=[{"words": ["a", "dog", "ran"]}, {"words": ["a", "pig", "hid"]}],
    words=["a", "dog", "ran"],
    capital=False,
    stop=False,
    picture="noto:cat",
    hint="Who sat?",
)
_cases("flashtap.daylight", {}, positions=[90])
_cases("flashtap.early_quantity", {"variant": "count_none", "top": 3}, plate=True)
_cases("flashtap.counting_sequence", {"variant": "count_on", "top": 0}, at_end=True)
_cases("flashtap.tempo_compare", {}, ask="slower", near=True)
_cases("flashtap.globe", {}, ask="ocean", names=["Africa", "Asia"])
_KEY = {
    "ask": "Legs?",
    "yes_says": "It has legs.",
    "no_says": "It has no legs.",
    "yes": {"name": "bee"},
    "no": {
        "ask": "Shell?",
        "yes_says": "It has a shell.",
        "no_says": "It has no shell.",
        "yes": {"name": "snail"},
        "no": {"name": "worm"},
    },
}
_cases("flashtap.sorting_key", {"key": _KEY}, thing="creature", key={**_KEY, "yes": {"name": "ant"}})
_WEB = [
    ["grass", "rabbit"],
    ["grass", "mouse"],
    ["rabbit", "fox"],
    ["mouse", "owl"],
    ["rabbit", "owl"],
    ["grass", "snail"],
]
_AFTER = {"variant": "after", "skill": "science.biology.life_cycles", "noun": "stage"}
_cases("flashtap.phonics_group", _GROUP, graphemes=["ow"])
_cases("flashtap.phonics_group", _GROUP, wrong_graphemes=["j", "v", "w", "qu"])
_cases("flashtap.phonics_words", {"variant": "read_word"}, words=["cat", "dog", "pig", "bus"])
_cases("flashtap.spelling_build", {}, words=["cat", "dog"])
_cases("flashtap.fraction_give", {"parts": 4}, count=12)
_cases("flashtap.cycle_wheel", {"variant": "after", "cycle_id": "cycle.seasons", "noun": "one"}, noun="season")
_SEASONS = {"variant": "ring", "cycle_id": "cycle.seasons"}
_cases("flashtap.cycle_wheel", _SEASONS, cycle_id="cycle.butterfly")
CASES["flashtap.cycle_wheel", "skill"] = (
    {"variant": "ring", "skill": "science.biology.life_cycles"},
    {"skill": "science.earth.seasons"},
)
_cases("flashtap.cycle_wheel", _AFTER, named=True, same_cycle=True)
_cases("flashtap.science_classify", {}, categories=["animal"], include_traps=False)
_cases("flashtap.food_web", {"arrows": _WEB}, arrows=[["leaf" if a == "grass" else a, b] for a, b in _WEB])
_cases("flashtap.hotspot_map", {"map_id": "uk", "variant": "which"}, map_id="world", noun="a UK country")
_cases("flashtap.hotspot_map", {"map_id": "uk"}, hints={"Wales": "It is in the west."})
_cases("flashtap.sound_reading", _SOUND, group="gpc_alt_oa")
_cases("flashtap.sound_reading", {"group": "gpc_alt_oa"}, spellings=["ow"])
_cases("flashtap.sound_reading", {"group": "gpc_alt_air_ear"}, sound="/\u026a\u0259/")
_cases("flashtap.spelling_pattern", _SPELL, group="gpc_alt_oa", spellings=["ur"], length="longer", gap=True)
_cases("flashtap.cluster_decode", {"position": "initial"}, highlight_cluster=True)
_cases("flashtap.clock_read", {"mode": "clock_hours", "time_set": "hours", "direction": "read"}, own_minutes=True)
_cases("flashtap.grapheme_sound", {}, graphemes=["sh", "ch", "th"])
_cases("flashtap.grapheme_sound", {"graphemes": ["m", "n", "s", "f", "t", "d"]}, wrong="near")
_cases("flashtap.letters_for_sound", {"graphemes": ["j", "v", "w", "x", "y"]}, graphemes=["sh", "ch", "ng", "ee", "oa"])
_cases("flashtap.lesson_overlay", {"round_kind": "detail"}, round_kind="truefalse", choices=2)
_cases("flashtap.story_overlay", {"round_kind": "answer"}, round_kind="who", choices=2)
_cases("flashtap.pool_pick", {"pool": "letters"}, pool="same_start")
_cases("flashtap.pool_pick", {"pool": "one_category", "distractor": "same_category"}, distractor="looks_alike")
_cases("flashtap.pool_pick", {"pool": "letters"}, show="{answer_word}")
_cases("flashtap.early_quantity", {"variant": "count_none"}, none_share=0.9)
_cases("flashtap.arrangement_maths", {"variant": "give", "choices": 3}, least=4)
_cases("flashtap.pattern_next", {"variant": "missing_in_pattern"}, units=["AB"])
_cases("flashtap.robot_plan", {"variant": "make", "width": 4, "height": 4, "turns": 1}, cards=4)

# Declared and rightly without effect here, each with its reason.
INERT = {
    ("flashtap.arrangement_maths", "choices"): "a step's own `choices` wins over it",
    ("flashtap.pool_pick", "cue"): "no pool takes a cue; kept so stored templates that set it still load",
    ("flashtap.lesson_overlay", "target_skill"): "picks among a pack's skills, set by the server for each round",
    ("flashtap.lesson_overlay", "overlay_id"): "picks one stored lesson, tested in test_template_overlays",
    ("flashtap.story_overlay", "overlay_id"): "picks one stored story, tested in test_template_overlays",
}


# Params without which these cases' generators build nothing, though the model does not require them.
_NEEDED = {"cycle_id", "noun", "arrows"}


def _params() -> list[tuple[str, str]]:
    return sorted(
        {
            (ref, name)
            for ref, gen in ((g.ref, _ref(g.ref)) for g in default_registry().list())
            if ref.startswith("flashtap.")
            # `top` and the variant have tests of their own, above.
            for name in gen.ParamsModel.model_fields
            if name not in CONTROLS and name not in ("top", *_VARIANT_KEYS)
        }
    )


def _guesses(ref: str, name: str) -> list[Any]:
    annotation = _ref(ref).ParamsModel.model_fields[name].annotation
    union = get_origin(annotation) in (Union, types.UnionType)
    out: list[Any] = []
    for kind in get_args(annotation) if union else (annotation,):
        if kind is bool:
            out += [True, False]
        elif kind is int:
            out += range(9)
        elif get_origin(kind) is Literal:
            out += get_args(kind)
    return out


@pytest.mark.parametrize(("ref", "name"), _params())
def test_every_declared_param_changes_the_rounds(ref: str, name: str) -> None:
    if (case := CASES.get((ref, name))) is not None:
        base, added = case
        with_it, without = _build(ref, {**base, **added}), _build(ref, base)
        assert with_it is not None
        # A param the generator requires has no rounds without it; anything else builds without.
        assert (
            without is not None
            or name in {n for n, f in _ref(ref).ParamsModel.model_fields.items() if f.is_required()} | _NEEDED
        )
        assert with_it != without
        return
    live = any(
        len({_build(ref, base), *(_build(ref, {**base, name: g}) for g in _guesses(ref, name))} - {None}) > 1
        for base in _variants(ref)
    )
    assert live != ((ref, name) in INERT), INERT.get((ref, name), "changes nothing: fix it, or say why in INERT")

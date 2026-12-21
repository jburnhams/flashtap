"""Native template builders for Track A Wave 3 Slice 1 (`wave3_twins`, 67 modes).

All 67 modes are transfer twins or sibling variants that cleanly reuse existing Wave 2 generators
(`GENERATORS` is empty):
- `flashtap.dates@1` (5): `first_day`, `day_after`, `today`, `first_month`, `month_after`.
- `flashtap.timekeeping@1` (12): `clock_minutes`, `day_parts`, `day_order`, `digits_for_clock`, `read_minutes`,
  `earlier`, `how_long_digits`, `facts_back`, `day_doing`, `day_first`, `twenty_four_words`, `roman_number`.
- `flashtap.fraction_shape@1` (2): `name_half`, `name_quarter`.
- `flashtap.fair_share@1` (3): `half_count`, `quarter_count`, `share_count`.
- `flashtap.measure_pick@1` (5): `how_many_cubes`, `which_balance`, `how_full`, `next_longer`, `long_or_short`.
- `flashtap.money_pick@1` (3): `name_coin`, `more_pence`, `coins_total`.
- `flashtap.solid_pick@1` (1): `name_shape_3d`.
- `flashtap.turn_pick@1` (1): `name_turn`.
- `flashtap.pattern_next@1` (1): `missing_in_pattern`.
- `flashtap.row_position@1` (3): `name_place`, `true_sentence`, `hop_back`.
- `flashtap.calculation@1` (7): `more_or_same`, `pairs_5`, `pairs_10`, `double_what`, `find_even`, `add_missing`,
  `take_missing`.
- `flashtap.counting_sequence@1` (3): `next_number`, `count_groups`, `word_to_number`.
- `flashtap.early_quantity@1` (7): `empty_frame`, `which_bond`, `five_frame`, `same_or_more`, `frame_for_number`,
  `frame_needs`, `same_letter`.
- `flashtap.equations@1` (4): `sign_words`, `make_balance`, `gap_filled`, `ten_apart`.
- `flashtap.arrangement_maths@1` (10): `capitals`, `sort_sounds`, `colour_box`, `shape_box`, `letter_box`,
  `first_sounds`, `picture_twins`, `colour_twins`, `shape_twins`, `letter_twins`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from strata_python.templates import (
    CurriculumSpec,
    Generator,
    GeneratorSpec,
    IconRef,
    InputBinding,
    ManualChoices,
    MechanicsSpec,
    RoundTemplate,
    SchedulingSpec,
    SkillLink,
    Step,
    StepAids,
    StimulusSpec,
    Wording,
)

from flashtap import kinds, rounds
from flashtap.mechanics import PLACE, Mode, QRole
from flashtap.templates.registry import strip_icon_prefix
from flashtap.templates.seed import canonical_skill, scaffolding

_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}


@dataclass(frozen=True)
class _ModeSpec:
    generator_ref: str
    params: dict[str, Any]
    area: str
    option_renderer: str | None
    uses_etch: bool = False
    read_aloud_override: bool = False
    hover_override: bool = False
    choices_in_params: bool = False


def _specs() -> dict[Mode, _ModeSpec]:
    items: dict[Mode, _ModeSpec] = {}
    # dates (5)
    for m in (Mode.FIRST_DAY, Mode.DAY_AFTER, Mode.TODAY, Mode.FIRST_MONTH, Mode.MONTH_AFTER):
        items[m] = _ModeSpec("flashtap.dates", {"mode": m.value}, "dates", "word_tile")
    # timekeeping (12)
    tk_meta: dict[Mode, tuple[str | None, bool]] = {
        Mode.CLOCK_MINUTES: ("picture_tile", False),
        Mode.DAY_PARTS: ("picture_tile", True),
        Mode.DAY_ORDER: (None, True),
        Mode.DIGITS_FOR_CLOCK: ("picture_tile", False),
        Mode.READ_MINUTES: ("word_tile", False),
        Mode.EARLIER: ("picture_tile", False),
        Mode.HOW_LONG_DIGITS: ("word_tile", False),
        Mode.FACTS_BACK: ("word_tile", False),
        Mode.DAY_DOING: ("picture_tile", True),
        Mode.DAY_FIRST: ("picture_tile", True),
        Mode.TWENTY_FOUR_WORDS: ("word_tile", False),
        Mode.ROMAN_NUMBER: ("numeral_tile", False),
    }
    for m, (renderer, uses_etch) in tk_meta.items():
        items[m] = _ModeSpec("flashtap.timekeeping", {"mode": m.value}, "timekeeping", renderer, uses_etch=uses_etch)
    # fractions (5)
    items[Mode.NAME_HALF] = _ModeSpec(
        "flashtap.fraction_shape", {"parts": 2, "variant": "name_half"}, "fractions", "word_tile"
    )
    items[Mode.NAME_QUARTER] = _ModeSpec(
        "flashtap.fraction_shape", {"parts": 4, "variant": "name_quarter"}, "fractions", "word_tile"
    )
    for m in (Mode.HALF_COUNT, Mode.QUARTER_COUNT, Mode.SHARE_COUNT):
        items[m] = _ModeSpec("flashtap.fair_share", {"kind": m.value}, "fractions", "numeral_tile", uses_etch=True)
    # measures (7) & sizes (2)
    items[Mode.HOW_MANY_CUBES] = _ModeSpec(
        "flashtap.measure_pick", {"kind": "how_many_cubes"}, "measures", "numeral_tile"
    )
    items[Mode.WHICH_BALANCE] = _ModeSpec(
        "flashtap.measure_pick", {"kind": "which_balance"}, "measures", "drawing_tile", uses_etch=True
    )
    items[Mode.HOW_FULL] = _ModeSpec("flashtap.measure_pick", {"kind": "how_full"}, "measures", "word_tile")
    items[Mode.NAME_COIN] = _ModeSpec("flashtap.money_pick", {"kind": "name_coin"}, "money", "word_tile")
    items[Mode.MORE_PENCE] = _ModeSpec("flashtap.money_pick", {"kind": "more_pence"}, "money", "word_tile")
    items[Mode.NAME_SHAPE_3D] = _ModeSpec("flashtap.solid_pick", {"variant": "name_shape_3d"}, "geometry", "word_tile")
    items[Mode.NAME_TURN] = _ModeSpec("flashtap.turn_pick", {"variant": "name_turn"}, "geometry", "word_tile")
    items[Mode.NEXT_LONGER] = _ModeSpec("flashtap.measure_pick", {"kind": "next_longer"}, "measures", "drawing_tile")
    items[Mode.LONG_OR_SHORT] = _ModeSpec(
        "flashtap.measure_pick",
        {"kind": "long_or_short"},
        "statistics",
        "word_tile",
        read_aloud_override=True,
        hover_override=True,
    )
    # everyday (2)
    items[Mode.MISSING_IN_PATTERN] = _ModeSpec(
        "flashtap.pattern_next", {"variant": "missing_in_pattern"}, "patterns", "picture_tile", uses_etch=True
    )
    items[Mode.COINS_TOTAL] = _ModeSpec("flashtap.money_pick", {"kind": "coins_total"}, "money", "numeral_tile")
    # position (3)
    items[Mode.NAME_PLACE] = _ModeSpec(
        "flashtap.row_position", {"kind": "name_place"}, "position", "word_tile", uses_etch=True
    )
    items[Mode.TRUE_SENTENCE] = _ModeSpec(
        "flashtap.row_position", {"kind": "true_sentence"}, "position", "word_tile", uses_etch=True
    )
    items[Mode.HOP_BACK] = _ModeSpec(
        "flashtap.row_position", {"kind": "hop_back"}, "position", "picture_tile", uses_etch=True
    )
    # calculation (7)
    calc_meta: dict[Mode, tuple[str, bool]] = {
        Mode.MORE_OR_SAME: ("word_tile", True),
        Mode.PAIRS_5: ("word_tile", False),
        Mode.PAIRS_10: ("word_tile", False),
        Mode.DOUBLE_WHAT: ("numeral_tile", True),
        Mode.FIND_EVEN: ("numeral_tile", False),
        Mode.ADD_MISSING: ("numeral_tile", False),
        Mode.TAKE_MISSING: ("numeral_tile", False),
    }
    for m, (renderer, uses_etch) in calc_meta.items():
        items[m] = _ModeSpec("flashtap.calculation", {"variant": m.value}, "calculation", renderer, uses_etch=uses_etch)
    # counting (3)
    for m in (Mode.NEXT_NUMBER, Mode.COUNT_GROUPS, Mode.WORD_TO_NUMBER):
        items[m] = _ModeSpec(
            "flashtap.counting_sequence",
            {"variant": m.value},
            "counting",
            "numeral_tile",
            uses_etch=m is Mode.COUNT_GROUPS,
        )
    # equations (4)
    for m in (Mode.SIGN_WORDS, Mode.MAKE_BALANCE, Mode.GAP_FILLED, Mode.TEN_APART):
        items[m] = _ModeSpec(
            "flashtap.equations",
            {"variant": m.value},
            "equations",
            "numeral_tile" if m is Mode.MAKE_BALANCE else "word_tile",
        )
    # early (4) & quantity (2) & starter select_one (1)
    early_meta: dict[Mode, tuple[str, str, bool]] = {
        Mode.EMPTY_FRAME: ("early_quantity", "drawing_tile", False),
        Mode.WHICH_BOND: ("early_quantity", "drawing_tile", False),
        Mode.FIVE_FRAME: ("early_quantity", "drawing_tile", False),
        Mode.SAME_OR_MORE: ("early_quantity", "word_tile", True),
        Mode.FRAME_FOR_NUMBER: ("early_quantity", "drawing_tile", False),
        Mode.FRAME_NEEDS: ("early_quantity", "drawing_tile", False),
        Mode.SAME_LETTER: ("literacy", "word_tile", False),
    }
    for m, (area, renderer, uses_etch) in early_meta.items():
        items[m] = _ModeSpec("flashtap.early_quantity", {"variant": m.value}, area, renderer, uses_etch=uses_etch)
    # place (6) & starter twins (4)
    arr_meta: dict[Mode, tuple[str, bool]] = {
        Mode.CAPITALS: ("literacy", False),
        Mode.SORT_SOUNDS: ("literacy", True),
        Mode.COLOUR_BOX: ("language", True),
        Mode.SHAPE_BOX: ("geometry", True),
        Mode.LETTER_BOX: ("literacy", True),
        Mode.FIRST_SOUNDS: ("literacy", True),
        Mode.PICTURE_TWINS: ("language", True),
        Mode.COLOUR_TWINS: ("language", True),
        Mode.SHAPE_TWINS: ("geometry", True),
        Mode.LETTER_TWINS: ("literacy", False),
    }
    for m, (area, uses_etch) in arr_meta.items():
        items[m] = _ModeSpec(
            "flashtap.arrangement_maths",
            {"variant": m.value},
            area,
            None,
            uses_etch=uses_etch,
            choices_in_params=True,
        )
    return items


_MODE_SPECS: Mapping[Mode, _ModeSpec] = _specs()


def build_twin_template(mode: Mode) -> RoundTemplate:
    """Build a native `RoundTemplate` for one of the 67 Wave 3 Slice 1 modes."""
    spec = _MODE_SPECS[mode]
    tpl = rounds.TEMPLATES[mode]
    skills = tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    scoring: Literal["option_match", "arrangement_match"] = (
        "arrangement_match" if tpl.mechanic in PLACE else "option_match"
    )
    total = len(tpl.levels)
    steps: list[Step] = []
    for idx, lv in enumerate(tpl.levels):
        step_params: dict[str, Any] = {}
        if spec.choices_in_params:
            step_params["choices"] = lv.choices
        if lv.cue is not None:
            step_params["cue"] = lv.cue
        if tpl.cue is kinds.words:
            cue_level = kinds.WORDS_SHOWN if lv.cue is None else lv.cue
            read_aloud = cue_level >= kinds.WORDS_SAID
            say_on_hover = True
        else:
            read_aloud = (tpl.read_aloud and not lv.unaided) or spec.read_aloud_override
            say_on_hover = ((tpl.read_aloud or tpl.hover) and not lv.unaided) or spec.hover_override
        steps.append(
            Step(
                label=lv.says,
                scaffolding=scaffolding(idx, total, heard=lv.heard),
                choices=None if spec.choices_in_params else lv.choices,
                aids=StepAids(
                    read_aloud=read_aloud,
                    say_on_hover=say_on_hover,
                    hide_cue=lv.heard,
                    worked_example=False,
                ),
                params=step_params,
                traps=(),
            )
        )
    inputs: dict[str, InputBinding] = {"items": InputBinding(source="procedural")}
    if spec.uses_etch:
        inputs["pictures"] = InputBinding(source="etch", look="early")
    return RoundTemplate(
        schema_version=1,
        id=mode.value,
        role="transfer" if tpl.held_out else "practice",
        title=tpl.name,
        description=tpl.description,
        icon=IconRef(picture=strip_icon_prefix(rounds.PICTURES[mode]), look="early"),
        area=spec.area,
        curriculum=CurriculumSpec(
            skills=skills,
            dynamic_skills=False,
            scales=(),
            misconceptions=(),
            transfer_for=(canonical_skill(primary),) if tpl.held_out else (),
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="none", prompt_modality="spoken_and_text"),
            interaction=tpl.mechanic.value,
            scoring=scoring,
            option_renderer=spec.option_renderer,
        ),
        inputs=inputs,
        generator=GeneratorSpec(ref=spec.generator_ref, version=1, params=dict(spec.params), data={}),
        wording=Wording(),
        steps=tuple(steps),
        scheduling=SchedulingSpec(
            manual_choices=ManualChoices(min=rounds.MIN_CHOICES, max=tpl.most),
        ),
        extensions={},
    )


GENERATORS: tuple[Generator, ...] = ()

BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = dict.fromkeys(_MODE_SPECS, build_twin_template)

"""Track B Part 2: DB-backed `RoundTemplate` builders wired to `strata_python.maths` (`strata.maths.*@1`).

Reuses all 21 product-neutral MEP maths generators and pure `Verdict` checkers from `strata_python.maths` without
duplicating generation or verification logic in Flashtap. Every template maps to canonical `learning-research` skill
IDs present in Flashtap's pinned `bundle.json` and uses verified descriptive `strata-etch` icon names.
"""

from __future__ import annotations

from sqlalchemy.engine import Engine
from strata_python.maths import MATHS_GENERATORS, register_maths_generators
from strata_python.templates import (
    CurriculumSpec,
    GeneratorRegistry,
    GeneratorSpec,
    IconRef,
    InputBinding,
    MechanicsSpec,
    RoundTemplate,
    SkillLink,
    Step,
    StimulusSpec,
    Wording,
)
from strata_python.templates.store import TemplateStore

from flashtap.learners import models


def _mep_template(
    tid: str,
    title: str,
    description: str,
    generator_ref: str,
    skills: tuple[SkillLink, ...],
    steps: tuple[Step, ...],
    *,
    area: str = "maths",
    interaction: str = "encode_compose",
    base_params: dict[str, object] | None = None,
    wording: Wording | None = None,
) -> RoundTemplate:
    return RoundTemplate(
        schema_version=1,
        id=tid,
        role="practice",
        title=title,
        description=description,
        icon=IconRef(picture="abacus", look="early"),
        area=area,
        curriculum=CurriculumSpec(skills=skills),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage=tid, prompt_modality="spoken_and_text"),
            interaction=interaction,
            scoring="verifier_check",
            option_renderer=None,
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref=generator_ref, version=1, params=base_params or {}, data={}),
        wording=wording or Wording(),
        steps=steps,
    )


def build_mep_maths_templates() -> tuple[RoundTemplate, ...]:
    """Return all 21 Track B Part 2 MEP maths templates backed by `strata_python.maths`."""
    add_sub = (
        SkillLink(skill="maths.number.add_sub.add_within_20", role="primary"),
        SkillLink(skill="maths.number.add_sub.subtract_within_20", role="secondary"),
    )
    return (
        _mep_template(
            "number_pyramid",
            "Number pyramid",
            "Fill missing bricks where each brick equals the sum of the two beneath it.",
            "strata.maths.number_pyramid",
            add_sub,
            (
                Step(
                    label="3-row pyramid, base visible",
                    scaffolding="supported",
                    params={"height": 3, "hide_mode": "upper_only", "max_base": 5},
                ),
                Step(
                    label="3-row pyramid, one hidden child",
                    scaffolding="independent",
                    params={"height": 3, "hide_mode": "one_child", "max_base": 8},
                ),
                Step(
                    label="4-row pyramid, mixed missing",
                    scaffolding="stretch",
                    params={"height": 4, "hide_mode": "mixed", "max_base": 10},
                ),
            ),
            area="number",
            base_params={"min_base": 0},
            wording=Wording(prompt="Fill in the missing numbers. Each brick is the two bricks below added together."),
        ),
        _mep_template(
            "bar_model_missing",
            "Bar model: find the missing number",
            "Find a missing part or whole on a proportional bar model with a relational equation.",
            "strata.maths.bar_model",
            (
                SkillLink(skill="maths.number.equality.unknown_in_equation", role="primary"),
                SkillLink(skill="maths.number.composition.part_whole", role="secondary"),
            ),
            (
                Step(
                    label="missing part to 10", scaffolding="supported", params={"hide_mode": "part", "max_whole": 10}
                ),
                Step(
                    label="missing whole to 20",
                    scaffolding="independent",
                    params={"hide_mode": "whole", "max_whole": 20},
                ),
                Step(
                    label="3-part mixed to 20",
                    scaffolding="stretch",
                    params={"hide_mode": "mixed", "parts_count": 3, "min_whole": 3, "max_whole": 20},
                ),
            ),
            area="number",
            base_params={"min_whole": 2, "allow_zero": False},
        ),
        _mep_template(
            "fact_family_add_sub",
            "Fact family: addition and subtraction",
            "Write all related addition and subtraction equations from two parts and their whole.",
            "strata.maths.fact_family",
            add_sub,
            (
                Step(label="parts up to 5", scaffolding="supported", params={"max_part": 5, "allow_doubles": True}),
                Step(
                    label="parts up to 12, no doubles",
                    scaffolding="independent",
                    params={"max_part": 12, "allow_doubles": False},
                ),
            ),
            area="number",
        ),
        _mep_template(
            "column_addition",
            "Column addition",
            "Add whole numbers in place-value columns, recording carries and total digits.",
            "strata.maths.column_addition",
            (
                SkillLink(skill="maths.number.place_value.to_100", role="primary"),
                SkillLink(skill="maths.number.add_sub.add_within_20", role="secondary"),
            ),
            (
                Step(
                    label="no carry, digits only",
                    scaffolding="supported",
                    params={"require_carry": "never", "check_carries": False, "min_term": 10, "max_term": 44},
                ),
                Step(
                    label="carry checked",
                    scaffolding="independent",
                    params={"require_carry": "always", "check_carries": True, "min_term": 15, "max_term": 99},
                ),
                Step(
                    label="3 terms, mixed carries",
                    scaffolding="stretch",
                    params={
                        "num_terms": 3,
                        "require_carry": "any",
                        "check_carries": True,
                        "min_term": 10,
                        "max_term": 99,
                    },
                ),
            ),
            area="number",
        ),
        _mep_template(
            "missing_equation",
            "Missing number in an equation",
            "Solve exact integer equations with one missing operand or result.",
            "strata.maths.missing_equation",
            (
                SkillLink(skill="maths.number.equality.unknown_in_equation", role="primary"),
                SkillLink(skill="maths.number.add_sub.add_within_20", role="secondary"),
            ),
            (
                Step(
                    label="add/sub missing result",
                    scaffolding="supported",
                    params={"operations": ["+", "-"], "missing_slot": "result"},
                ),
                Step(
                    label="add/sub any slot",
                    scaffolding="independent",
                    params={"operations": ["+", "-"], "missing_slot": "mixed"},
                ),
                Step(
                    label="all four ops, any slot",
                    scaffolding="stretch",
                    params={"operations": ["+", "-", "*", "/"], "missing_slot": "mixed", "max_value": 12},
                ),
            ),
            area="number",
        ),
        _mep_template(
            "comparison_signs",
            "Compare numbers with <, > or =",
            "Place the matching inequality or equals sign between neighbouring numbers.",
            "strata.maths.comparison_signs",
            (
                SkillLink(skill="maths.number.comparison.inequality_signs", role="primary"),
                SkillLink(skill="maths.number.comparison.order_numbers", role="secondary"),
            ),
            (
                Step(label="pairs without ties", scaffolding="supported", params={"count": 2, "allow_equal": False}),
                Step(label="pairs with ties", scaffolding="independent", params={"count": 2, "allow_equal": True}),
                Step(
                    label="4-number signed chain",
                    scaffolding="stretch",
                    params={"count": 4, "min_value": -10, "max_value": 10, "allow_negative": True},
                ),
            ),
            area="number",
        ),
        _mep_template(
            "number_sequence",
            "Continue a counting sequence",
            "Enter missing terms in an arithmetic sequence with whole numbers or tenths.",
            "strata.maths.number_sequence",
            (
                SkillLink(skill="maths.number.verbal.steps", role="primary"),
                SkillLink(skill="maths.number.verbal.forwards_backwards", role="secondary"),
            ),
            (
                Step(
                    label="missing end, whole steps",
                    scaffolding="supported",
                    params={"steps": [1, 2, 5], "hidden_mode": "end"},
                ),
                Step(
                    label="missing middle, counting back",
                    scaffolding="independent",
                    params={"steps": [-2, -5], "hidden_mode": "middle", "hidden_count": 2},
                ),
                Step(
                    label="mixed gaps in tenths",
                    scaffolding="stretch",
                    params={"steps": [1, 2, -5], "use_tenths": True, "hidden_mode": "mixed", "hidden_count": 2},
                ),
            ),
            area="number",
        ),
        _mep_template(
            "operation_chain",
            "Follow an operation chain",
            "Apply ordered arrow operations forward or work backwards to find the starting number.",
            "strata.maths.operation_chain",
            add_sub,
            (
                Step(
                    label="end value, add/sub",
                    scaffolding="supported",
                    params={"operations": ["+", "-"], "hide_mode": "end"},
                ),
                Step(
                    label="intermediate values",
                    scaffolding="independent",
                    params={"operations": ["+", "-", "*"], "hide_mode": "intermediates"},
                ),
                Step(
                    label="hidden start, all ops",
                    scaffolding="stretch",
                    params={"operations": ["+", "-", "*", "/"], "hide_mode": "start", "chain_length": 3},
                ),
            ),
            area="number",
        ),
        _mep_template(
            "fraction_shading",
            "Shade equal parts",
            "Select equal-area cells matching a fraction, including subdivided grids and distinct arrangements.",
            "strata.maths.fraction_shading",
            (
                SkillLink(skill="maths.number.fractions.quarter_shape", role="primary"),
                SkillLink(skill="maths.number.fractions.half_shape", role="secondary"),
            ),
            (
                Step(
                    label="cells match denominator",
                    scaffolding="supported",
                    params={"denominators": [2, 4], "subdivide_max": 1, "arrangements": 1},
                ),
                Step(
                    label="subdivided cells",
                    scaffolding="independent",
                    params={"denominators": [2, 3, 4], "subdivide_max": 3, "arrangements": 1},
                ),
                Step(
                    label="3 distinct arrangements",
                    scaffolding="stretch",
                    params={"denominators": [2, 3, 4], "subdivide_max": 2, "arrangements": 3},
                ),
            ),
            area="fractions",
            interaction="select_match",
        ),
        _mep_template(
            "number_grid",
            "Fill in a number grid",
            "Find missing values on a stepped rows-by-columns number grid.",
            "strata.maths.number_grid",
            (
                SkillLink(skill="maths.number.place_value.ten_more_less", role="primary"),
                SkillLink(skill="maths.number.verbal.steps", role="secondary"),
            ),
            (
                Step(
                    label="3x5 grid, steps of 1, scattered",
                    scaffolding="supported",
                    params={
                        "rows": 3,
                        "columns": 5,
                        "steps": [1],
                        "min_start": 1,
                        "max_start": 30,
                        "min_hidden": 1,
                        "max_hidden": 2,
                        "hide_mode": "scattered",
                    },
                ),
                Step(
                    label="4x5 grid, steps of 2, 5, 10, row hidden",
                    scaffolding="independent",
                    params={
                        "rows": 4,
                        "columns": 5,
                        "steps": [2, 5, 10],
                        "min_start": 0,
                        "max_start": 40,
                        "min_hidden": 2,
                        "max_hidden": 4,
                        "hide_mode": "row",
                    },
                ),
                Step(
                    label="5x5 grid, signed steps, adjacent hidden",
                    scaffolding="stretch",
                    params={
                        "rows": 5,
                        "columns": 5,
                        "steps": [-1, -2, -5, 10],
                        "min_start": -10,
                        "max_start": 50,
                        "min_hidden": 3,
                        "max_hidden": 5,
                        "hide_mode": "adjacent",
                        "allow_negative": True,
                    },
                ),
            ),
            area="number",
        ),
        _mep_template(
            "place_value",
            "Place-value table",
            "Break numerals or expanded forms into place-value column digits.",
            "strata.maths.place_value",
            (
                SkillLink(skill="maths.number.place_value.to_100", role="primary"),
                SkillLink(skill="maths.number.place_value.magnitude", role="secondary"),
            ),
            (
                Step(
                    label="2-digit numerals",
                    scaffolding="supported",
                    params={"width": 2, "row_count": 2, "min_value": 10, "max_value": 99, "display_mode": "numeral"},
                ),
                Step(
                    label="3-digit with internal zero",
                    scaffolding="independent",
                    params={
                        "width": 3,
                        "row_count": 2,
                        "min_value": 100,
                        "max_value": 999,
                        "require_internal_zero": True,
                        "display_mode": "mixed",
                    },
                ),
                Step(
                    label="4-digit expanded form",
                    scaffolding="stretch",
                    params={
                        "width": 4,
                        "row_count": 3,
                        "min_value": 1000,
                        "max_value": 9999,
                        "display_mode": "expanded",
                    },
                ),
            ),
            area="number",
        ),
        _mep_template(
            "number_order",
            "Order numbers",
            "Arrange numbers in ascending or descending order, including ties and signed values.",
            "strata.maths.number_order",
            (
                SkillLink(skill="maths.number.comparison.order_numbers", role="primary"),
                SkillLink(skill="maths.number.place_value.magnitude", role="secondary"),
            ),
            (
                Step(
                    label="4 numbers ascending, no ties",
                    scaffolding="supported",
                    params={"count": 4, "min_value": 0, "max_value": 20, "direction": "ascending", "allow_ties": False},
                ),
                Step(
                    label="5 numbers descending with ties",
                    scaffolding="independent",
                    params={
                        "count": 5,
                        "min_value": 0,
                        "max_value": 100,
                        "direction": "descending",
                        "allow_ties": True,
                    },
                ),
                Step(
                    label="6 signed numbers, mixed direction",
                    scaffolding="stretch",
                    params={
                        "count": 6,
                        "min_value": -50,
                        "max_value": 50,
                        "direction": "mixed",
                        "allow_ties": True,
                        "allow_negative": True,
                    },
                ),
            ),
            area="number",
            interaction="place_sequence",
        ),
        _mep_template(
            "classification",
            "Sort numbers by a rule",
            "Classify numbers into matching and non-matching groups by parity, multiples, bounds, or digits.",
            "strata.maths.classification",
            (
                SkillLink(skill="maths.statistics.sort_by_attribute", role="primary"),
                SkillLink(skill="maths.number.multiplication.odd_even", role="secondary"),
            ),
            (
                Step(
                    label="odd or even to 20",
                    scaffolding="supported",
                    params={"count": 6, "min_value": 1, "max_value": 20, "predicates": ["even", "odd"]},
                ),
                Step(
                    label="multiples and comparisons to 50",
                    scaffolding="independent",
                    params={
                        "count": 8,
                        "min_value": 0,
                        "max_value": 50,
                        "predicates": ["even", "odd", "multiple_of", "lt"],
                    },
                ),
                Step(
                    label="all rules to 100",
                    scaffolding="stretch",
                    params={
                        "count": 10,
                        "min_value": 0,
                        "max_value": 100,
                        "predicates": ["even", "odd", "multiple_of", "lt", "contains_digit"],
                    },
                ),
            ),
            area="number",
            interaction="place_sort",
        ),
        _mep_template(
            "branching_arrows",
            "Branching arrow spider",
            "Apply independent arithmetic arrows fanning out from one starting number.",
            "strata.maths.branching_arrows",
            add_sub,
            (
                Step(
                    label="one missing add/sub branch",
                    scaffolding="supported",
                    params={
                        "min_start": 10,
                        "max_start": 40,
                        "min_branches": 2,
                        "max_branches": 3,
                        "operations": ["+", "-"],
                        "max_add_sub": 15,
                        "hide_mode": "one",
                    },
                ),
                Step(
                    label="some missing, add/sub/mul",
                    scaffolding="independent",
                    params={
                        "min_start": 12,
                        "max_start": 60,
                        "min_branches": 3,
                        "max_branches": 4,
                        "operations": ["+", "-", "*"],
                        "max_add_sub": 30,
                        "max_mul_div": 6,
                        "hide_mode": "some",
                    },
                ),
                Step(
                    label="all missing, four operations",
                    scaffolding="stretch",
                    params={
                        "min_start": 12,
                        "max_start": 100,
                        "min_branches": 4,
                        "max_branches": 5,
                        "operations": ["+", "-", "*", "/"],
                        "max_add_sub": 40,
                        "max_mul_div": 9,
                        "hide_mode": "all",
                    },
                ),
            ),
            area="number",
        ),
        _mep_template(
            "missing_digit",
            "Missing digits in column addition",
            "Deduce hidden digits in a written addition puzzle, including a 0-9 pandigital challenge.",
            "strata.maths.missing_digit",
            (
                SkillLink(skill="maths.number.place_value.to_100", role="primary"),
                SkillLink(skill="maths.number.equality.unknown_in_equation", role="secondary"),
            ),
            (
                Step(
                    label="2-digit, no carry, first addend",
                    scaffolding="supported",
                    params={
                        "width": 2,
                        "min_hidden": 1,
                        "max_hidden": 1,
                        "hide_rows": "first_addend",
                        "require_carry": "never",
                    },
                ),
                Step(
                    label="3-digit, carry required, mixed",
                    scaffolding="independent",
                    params={
                        "width": 3,
                        "min_hidden": 1,
                        "max_hidden": 3,
                        "hide_rows": "mixed",
                        "require_carry": "always",
                    },
                ),
                Step(
                    label="4-digit sum, use all digits 0-9",
                    scaffolding="stretch",
                    params={"width": 4, "use_all_digits": True},
                ),
            ),
            area="number",
        ),
        # Closest available skills in `bundle.json` (which currently ends at L2.1 before KS2 conversion skills).
        _mep_template(
            "measurement_conversion",
            "Convert units of measure",
            "Convert length, mass, capacity, and money amounts between smaller and larger units.",
            "strata.maths.measurement_conversion",
            (
                SkillLink(skill="maths.measurement.measures.compare_length", role="primary"),
                SkillLink(skill="maths.measurement.money.compare_values", role="secondary"),
            ),
            (
                Step(
                    label="length and money to smaller units",
                    scaffolding="supported",
                    params={
                        "dimensions": ["length", "money"],
                        "direction": "to_smaller",
                        "min_count": 1,
                        "max_count": 2,
                        "max_value": 100,
                        "require_integer_result": True,
                    },
                ),
                Step(
                    label="all units, integer results",
                    scaffolding="independent",
                    params={
                        "dimensions": ["length", "mass", "capacity", "money"],
                        "direction": "both",
                        "min_count": 2,
                        "max_count": 3,
                        "max_value": 500,
                        "require_integer_result": True,
                    },
                ),
                Step(
                    label="mixed decimal conversions",
                    scaffolding="stretch",
                    params={
                        "dimensions": ["length", "mass", "capacity", "money"],
                        "direction": "both",
                        "min_count": 2,
                        "max_count": 4,
                        "max_value": 800,
                        "require_integer_result": False,
                    },
                ),
            ),
            area="measures",
        ),
        _mep_template(
            "roman_numerals",
            "Roman numerals",
            "Convert between standard numerals and canonical Roman numerals up to 3999.",
            "strata.maths.roman_numerals",
            (
                SkillLink(skill="maths.measurement.time.roman", role="primary"),
                SkillLink(skill="maths.number.numerals.read_write", role="secondary"),
            ),
            (
                Step(
                    label="I to XII (clock numerals)",
                    scaffolding="supported",
                    params={"min_value": 1, "max_value": 12, "direction": "to_roman", "min_count": 1, "max_count": 2},
                ),
                Step(
                    label="1 to 100 with subtractive pairs",
                    scaffolding="independent",
                    params={
                        "min_value": 1,
                        "max_value": 100,
                        "direction": "mixed",
                        "min_count": 2,
                        "max_count": 3,
                        "require_subtractive": True,
                    },
                ),
                Step(
                    label="1 to 1000 bidirectional",
                    scaffolding="stretch",
                    params={
                        "min_value": 1,
                        "max_value": 1000,
                        "direction": "mixed",
                        "min_count": 2,
                        "max_count": 4,
                        "require_subtractive": False,
                    },
                ),
            ),
            area="time",
        ),
        # Closest available skills in `bundle.json` (which currently ends at L2.1 before KS2 factor/prime skills).
        _mep_template(
            "factor_list",
            "List all factors",
            "Find every positive factor of a whole number, including composite and square numbers.",
            "strata.maths.factor_list",
            (
                SkillLink(skill="maths.number.multiplication.tables.2_5_10", role="primary"),
                SkillLink(skill="maths.number.multiplication.equal_groups_sharing", role="secondary"),
            ),
            (
                Step(
                    label="numbers up to 20",
                    scaffolding="supported",
                    params={"min_value": 4, "max_value": 20, "kind": "any"},
                ),
                Step(
                    label="composite numbers up to 60",
                    scaffolding="independent",
                    params={"min_value": 6, "max_value": 60, "kind": "composite"},
                ),
                Step(
                    label="square numbers up to 144",
                    scaffolding="stretch",
                    params={"min_value": 4, "max_value": 144, "kind": "square"},
                ),
            ),
            area="number",
        ),
        _mep_template(
            "prime_list",
            "Find prime numbers in a range",
            "List every prime number within an integer interval, distinguishing 1 as non-prime.",
            "strata.maths.prime_list",
            (
                SkillLink(skill="maths.number.multiplication.tables.2_5_10", role="primary"),
                SkillLink(skill="maths.number.multiplication.odd_even", role="secondary"),
            ),
            (
                Step(
                    label="primes starting from 1",
                    scaffolding="supported",
                    params={"min_first": 1, "max_first": 1, "min_width": 10, "max_width": 20, "include_one": True},
                ),
                Step(
                    label="short intervals up to 50",
                    scaffolding="independent",
                    params={"min_first": 2, "max_first": 30, "min_width": 10, "max_width": 20},
                ),
                Step(
                    label="wider intervals up to 100",
                    scaffolding="stretch",
                    params={"min_first": 10, "max_first": 70, "min_width": 20, "max_width": 30},
                ),
            ),
            area="number",
        ),
        _mep_template(
            "shape_properties",
            "Shape properties: solids and grids",
            "Count faces, vertices, and edges of 3D solids and area and perimeter of unit-grid shapes.",
            "strata.maths.shape_properties",
            (
                SkillLink(skill="maths.geometry.shapes.name_3d", role="primary"),
                SkillLink(skill="maths.geometry.shapes.name_2d", role="secondary"),
            ),
            (
                Step(label="3D solid properties", scaffolding="supported", params={"mode": "solids"}),
                Step(label="unit-grid area and perimeter", scaffolding="independent", params={"mode": "grid"}),
                Step(label="mixed solids and grids", scaffolding="stretch", params={"mode": "mixed"}),
            ),
            area="shapes",
        ),
        _mep_template(
            "fold_lines",
            "Find lines of symmetry",
            "Identify every reflection fold line of a shape and optionally colour matching halves.",
            "strata.maths.fold_lines",
            (
                SkillLink(skill="maths.geometry.shapes.line_symmetry", role="primary"),
                SkillLink(skill="maths.geometry.shapes.name_2d", role="secondary"),
            ),
            (
                Step(
                    label="square and rectangle fold lines",
                    scaffolding="supported",
                    params={"shapes": ["square", "non-square-rectangle"], "require_halves_colours": False},
                ),
                Step(
                    label="all shapes with red/blue halves",
                    scaffolding="independent",
                    params={"require_halves_colours": True},
                ),
            ),
            area="shapes",
            interaction="trace_draw",
        ),
    )


def register_mep_generators(registry: GeneratorRegistry) -> None:
    """Register all 21 `strata.maths.*@1` generators on `registry`."""
    register_maths_generators(registry)


def seed_mep_maths(engine: Engine) -> dict[str, int]:
    """Idempotently seed all 21 MEP maths templates into `round_templates` as drafts."""
    store = TemplateStore(engine, models.TEMPLATES)
    seeded = 0
    skipped = 0
    for tpl in build_mep_maths_templates():
        if store.get_template(tpl.id) is not None:
            skipped += 1
            continue
        store.save_version(tpl, author="human", note="seeded Track B MEP maths template")
        seeded += 1
    return {"seeded": seeded, "skipped": skipped}


__all__ = [
    "MATHS_GENERATORS",
    "build_mep_maths_templates",
    "register_mep_generators",
    "seed_mep_maths",
]

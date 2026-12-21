"""Track B Part 2: DB-backed `RoundTemplate` builders wired to `strata_python.maths` (`strata.maths.*@1`).

Reuses all nine product-neutral MEP maths generators and pure `Verdict` checkers from `strata_python.maths` without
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
    """Return all nine Track B Part 2 MEP maths templates backed by `strata_python.maths`."""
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
    )


def register_mep_generators(registry: GeneratorRegistry) -> None:
    """Register all nine `strata.maths.*@1` generators on `registry`."""
    register_maths_generators(registry)


def seed_mep_maths(engine: Engine) -> dict[str, int]:
    """Idempotently seed all nine MEP maths templates into `round_templates` as drafts."""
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

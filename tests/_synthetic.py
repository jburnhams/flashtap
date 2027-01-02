"""Minimal synthetic test fixtures (zero real curriculum templates, stories, or lessons in Git).

Provides:
- Small synthetic data models (`synthetic_experiment_data`, `synthetic_colour_mix_data`, `synthetic_science_data`).
- Two tiny fictional story overlays covering all 22 story round affordances (`synthetic_story_overlays`).
- Two tiny fictional spoken-lesson overlays covering all 4 lesson round kinds, including one unchecked source
  (`synthetic_lesson_overlays`).
- One minimal valid `RoundTemplate` for every one of the 101 registered generators in `default_registry()`
  (`synthetic_templates_for_all_generators`).
- Minimal synthetic mode-keyed `RoundTemplate`s covering all 13 mechanics and modes exercised by system tests
  (`synthetic_legacy_mode_templates`).
- `seed_synthetic_db(...)` and `run_generator(...)` helpers for unit and integration tests.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Literal, cast

from sqlalchemy.engine import Engine
from strata_python import lessons as sl
from strata_python.stories import model as sm
from strata_python.templates import (
    CurriculumSpec,
    GeneratorSpec,
    IconRef,
    InputBinding,
    MechanicsSpec,
    RoundTemplate,
    SchedulingSpec,
    SkillLink,
    Step,
    StepAids,
    StimulusSpec,
    TemplateOverlay,
    VerificationContext,
    Wording,
)
from strata_python.templates.overlay import (
    OverlayProvenance,
    overlay_from_lesson,
    overlay_from_story,
    overlay_manifest,
    overlay_manifest_hash,
)
from strata_python.templates.store import OverlayStore, TemplateStore

from flashtap.learners import models
from flashtap.mechanics import Mechanic, Mode, QRole
from flashtap.templates import (
    OVERLAY_SOURCE_LESSON,
    OVERLAY_SOURCE_STORY,
    build_verification_context,
    canonical_skill,
    default_registry,
    save_default_snapshots,
)
from flashtap.templates.families.overlays import use_overlay_pool

Scaffolding = Literal["worked_example", "supported", "independent", "stretch"]
Scoring = Literal["option_match", "arrangement_match", "verifier_check", "capture_only", "rubric"]
Role = Literal["practice", "transfer", "placement", "diagnostic"]

_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}

SYNTHETIC_STORY_IDS = ("synth-pond", "synth-park")
SYNTHETIC_LESSON_IDS = ("synth-lesson-seasons", "synth-lesson-materials")


def synthetic_experiment_data() -> dict[str, Any]:
    """Minimal synthetic float-or-sink dataset (3 floaters, 3 sinkers at level 0, 2 borderline items at level 1)."""
    return {
        "title": "Synthetic tank",
        "fluid_density": 1.0,
        "things": [
            {"picture": "feather", "name": "feather", "density": 0.4, "level": 0},
            {"picture": "wood", "name": "wood block", "density": 0.6, "level": 0},
            {"picture": "duck", "name": "rubber duck", "density": 0.5, "level": 0},
            {"picture": "rock", "name": "pebble", "density": 2.6, "level": 0},
            {"picture": "pen", "name": "metal pen", "density": 4.0, "level": 0},
            {"picture": "key", "name": "iron key", "density": 7.8, "level": 0},
            {"picture": "candle", "name": "candle", "density": 0.95, "level": 1},
            {"picture": "sailboat", "name": "sailboat", "density": 0.90, "level": 1},
        ],
    }


def synthetic_colour_mix_data() -> dict[str, Any]:
    """Minimal 4-paint synthetic colour-mixing dataset matching `helpers.PAINT_SETS`."""
    red = {"id": "red", "label": "Red", "css": "#e03131"}
    yellow = {"id": "yellow", "label": "Yellow", "css": "#fcc419"}
    blue = {"id": "blue", "label": "Blue", "css": "#1971c2"}
    white = {"id": "white", "label": "White", "css": "#f8f9fa"}
    orange = {"id": "orange", "label": "Orange", "css": "#f76707"}
    green = {"id": "green", "label": "Green", "css": "#2f9e44"}
    purple = {"id": "purple", "label": "Purple", "css": "#7048e8"}
    pink = {"id": "pink", "label": "Pink", "css": "#f783ac"}
    cream = {"id": "cream", "label": "Cream", "css": "#fff3bf"}
    sky = {"id": "sky", "label": "Sky", "css": "#74c0fc"}
    return {
        "title": "Synthetic paint tray",
        "paints": [red, yellow, blue, white],
        "mixes": [
            {"a": "red", "b": "yellow", "result": orange},
            {"a": "blue", "b": "yellow", "result": green},
            {"a": "blue", "b": "red", "result": purple},
            {"a": "red", "b": "white", "result": pink},
            {"a": "white", "b": "yellow", "result": cream},
            {"a": "blue", "b": "white", "result": sky},
        ],
        "sets": {
            "0": ["red", "yellow", "blue"],
            "1": ["red", "yellow", "blue", "white"],
        },
    }


def synthetic_science_data() -> dict[str, Any]:
    """Minimal 6-item, 2-category synthetic science classification dataset."""
    return {
        "items": [
            {
                "id": "s1",
                "label": "leaf",
                "picture": "leaf",
                "category": "plant",
                "fact": "A leaf grows on a plant.",
                "trap": None,
            },
            {
                "id": "s2",
                "label": "sunflower",
                "picture": "sun",
                "category": "plant",
                "fact": "A sunflower turns toward light.",
                "trap": "wood",
            },
            {
                "id": "s3",
                "label": "flower",
                "picture": "sunflower",
                "category": "plant",
                "fact": "A flower is part of a plant.",
                "trap": None,
            },
            {
                "id": "s4",
                "label": "rock",
                "picture": "rock",
                "category": "material",
                "fact": "A rock is hard material.",
                "trap": "plant",
            },
            {
                "id": "s5",
                "label": "wood",
                "picture": "wood",
                "category": "material",
                "fact": "Wood comes from trees.",
                "trap": "plant",
            },
            {
                "id": "s6",
                "label": "pen",
                "picture": "pen",
                "category": "material",
                "fact": "A pen is made of plastic.",
                "trap": None,
            },
        ],
        "prompts": [
            {"category": "plant", "prompt": "Tap the plant.", "say": "Tap the plant."},
            {"category": "material", "prompt": "Tap the material.", "say": "Tap the material."},
        ],
    }


def _make_story_pond() -> sm.Story:
    """Tiny fictional story #1 crafted to cover all 22 story round affordances."""
    sents = (
        sm.Sentence(id="s1", text="Pip had 3 red boats by the pond.", paragraph="p1"),
        sm.Sentence(id="s2", text="Bram had 5 blue boats near the bridge.", paragraph="p1"),
        sm.Sentence(id="s3", text="Pip pushed a green boat into the water, and it got wet.", paragraph="p1"),
        sm.Sentence(id="s4", text="Pip felt happy when the little boat sailed past the hill.", paragraph="p1"),
    )
    entities = (
        sm.Entity(id="pip", kind="character", name="Pip", pronoun="she"),
        sm.Entity(id="bram", kind="character", name="Bram", pronoun="he"),
        sm.Entity(id="gus", kind="character", name="Gus", pronoun="he"),
        sm.Entity(id="boat", kind="object", name="boat", plural="boats"),
        sm.Entity(id="oar", kind="object", name="oar", plural="oars"),
        sm.Entity(id="shell", kind="object", name="shell", plural="shells"),
        sm.Entity(id="pond", kind="place", name="pond"),
        sm.Entity(id="bridge", kind="place", name="bridge"),
        sm.Entity(id="hill", kind="place", name="hill"),
    )
    events = (
        sm.Event(
            id="e1",
            action="spotted the pond",
            caption="Pip spotted the pond",
            sentence="s1",
            actor="pip",
            object="boat",
            place="pond",
        ),
        sm.Event(
            id="e2",
            action="crossed the bridge",
            caption="Bram crossed the bridge",
            sentence="s2",
            actor="bram",
            object="oar",
            place="bridge",
        ),
        sm.Event(
            id="e3",
            action="pushed the boat",
            caption="Pip pushed the boat",
            sentence="s3",
            actor="pip",
            object="boat",
            place="pond",
        ),
        sm.Event(
            id="e4",
            action="watched the hill",
            caption="Pip watched the hill",
            sentence="s4",
            actor="pip",
            object="boat",
            place="hill",
        ),
    )
    quantities = (
        sm.Quantity(id="q1", kind="count", entity="boat", value=3, of="pip", sentence="s1"),
        sm.Quantity(id="q2", kind="count", entity="oar", value=5, of="pip", sentence="s2"),
        sm.Quantity(id="q3", kind="count", entity="shell", value=2, of="bram", sentence="s3"),
        sm.Quantity(id="q4", kind="count", entity="shell", value=4, of="gus", sentence="s4"),
    )
    facts = (
        sm.Fact(id="f1", kind="count", text="Pip had three red boats.", must_say=("three", "red"), evidence=("s1",)),
        sm.Fact(
            id="f2", kind="where", text="The boat stayed on the water.", must_say=("boat", "water"), evidence=("s3",)
        ),
        sm.Fact(id="f3", kind="count", text="Bram had five blue oars.", must_say=("five", "blue"), evidence=("s2",)),
    )
    relations = (
        sm.Relation(id="r1", kind="cause", a="e1", b="e2"),
        sm.Relation(id="r2", kind="fix", a="e2", b="e3"),
        sm.Relation(id="r3", kind="change", a="boat", b="e3", detail="red>green"),
        sm.Relation(id="r4", kind="feeling", a="pip", b="e4", detail="happy"),
        sm.Relation(id="r5", kind="position", a="boat", b="pond", detail="by"),
        sm.Relation(id="r6", kind="cause", a="e3", b="e4"),
        sm.Relation(id="r7", kind="position", a="oar", b="bridge", detail="on"),
        sm.Relation(id="r8", kind="change", a="oar", b="e2", detail="blue>little"),
    )
    seeds = (
        sm.Seed(fact="f1", wrong=("Pip had ten green cars.",)),
        sm.Seed(fact="f2", wrong=("The boat flew to the moon.",)),
    )
    questions = (
        sm.Question(
            id="q-detail-1",
            kind="detail",
            skill="english.comprehension.literal",
            prompt="What was by the pond?",
            choices=(
                sm.Choice(id="c0", text="Three red boats"),
                sm.Choice(id="c1", text="One big drum"),
                sm.Choice(id="c2", text="Two warm hats"),
            ),
            key=("c0",),
            evidence=("s1",),
        ),
    )
    return sm.Story(
        id="synth-pond",
        title="Pip and the pond",
        level="early",
        sentences=sents,
        facts=facts,
        entities=entities,
        events=events,
        quantities=quantities,
        relations=relations,
        seeds=seeds,
        questions=questions,
    )


def _make_story_park() -> sm.Story:
    """Tiny fictional story #2 giving peer entities for `notin` and `heard`."""
    sents = (
        sm.Sentence(id="s1", text="Tessa walked to the sunny park with two kites.", paragraph="p1"),
        sm.Sentence(id="s2", text="Milo found a shiny cone beside the gate.", paragraph="p1"),
        sm.Sentence(id="s3", text="Tessa pulled the kite string, and the kite rose past the bench.", paragraph="p1"),
        sm.Sentence(id="s4", text="Milo felt proud at the end of the game.", paragraph="p1"),
    )
    entities = (
        sm.Entity(id="tessa", kind="character", name="Tessa", pronoun="she"),
        sm.Entity(id="milo", kind="character", name="Milo", pronoun="he"),
        sm.Entity(id="nina", kind="character", name="Nina", pronoun="she"),
        sm.Entity(id="kite", kind="object", name="kite", plural="kites"),
        sm.Entity(id="cone", kind="object", name="cone", plural="cones"),
        sm.Entity(id="park", kind="place", name="park"),
        sm.Entity(id="gate", kind="place", name="gate"),
        sm.Entity(id="bench", kind="place", name="bench"),
    )
    events = (
        sm.Event(
            id="e1",
            action="walked to the park",
            caption="Tessa walked to the park",
            sentence="s1",
            actor="tessa",
            object="kite",
            place="park",
        ),
        sm.Event(
            id="e2",
            action="found a cone",
            caption="Milo found a cone",
            sentence="s2",
            actor="milo",
            object="cone",
            place="gate",
        ),
        sm.Event(
            id="e3",
            action="pulled the string",
            caption="Tessa pulled the string",
            sentence="s3",
            actor="tessa",
            object="kite",
            place="bench",
        ),
        sm.Event(
            id="e4",
            action="cheered loudly",
            caption="Milo cheered loudly",
            sentence="s4",
            actor="milo",
            object="cone",
            place="bench",
        ),
    )
    quantities = (
        sm.Quantity(id="q1", kind="count", entity="kite", value=2, of="tessa", sentence="s1"),
        sm.Quantity(id="q2", kind="count", entity="cone", value=1, of="milo", sentence="s2"),
    )
    facts = (
        sm.Fact(id="f1", kind="count", text="Tessa carried two kites.", must_say=("two", "kites"), evidence=("s1",)),
        sm.Fact(id="f2", kind="where", text="Milo stood by the gate.", must_say=("Milo", "gate"), evidence=("s2",)),
        sm.Fact(id="f3", kind="what", text="Tessa pulled the string.", must_say=("string",), evidence=("s3",)),
    )
    relations = (
        sm.Relation(id="r1", kind="cause", a="e1", b="e2"),
        sm.Relation(id="r2", kind="fix", a="e2", b="e3"),
        sm.Relation(id="r3", kind="change", a="kite", b="e3", detail="sunny>shiny"),
        sm.Relation(id="r4", kind="feeling", a="milo", b="e4", detail="proud"),
        sm.Relation(id="r5", kind="position", a="cone", b="gate", detail="beside"),
        sm.Relation(id="r6", kind="cause", a="e3", b="e4"),
        sm.Relation(id="r7", kind="position", a="kite", b="bench", detail="near"),
        sm.Relation(id="r8", kind="change", a="cone", b="e2", detail="park>gate"),
    )
    seeds = (
        sm.Seed(fact="f1", wrong=("Tessa carried nine drums.",)),
        sm.Seed(fact="f2", wrong=("Milo swam in a tank.",)),
    )
    questions = (
        sm.Question(
            id="q-detail-2",
            kind="detail",
            skill="english.comprehension.literal",
            prompt="What did Milo find?",
            choices=(
                sm.Choice(id="c0", text="A shiny cone"),
                sm.Choice(id="c1", text="A heavy bell"),
                sm.Choice(id="c2", text="A wooden spoon"),
            ),
            key=("c0",),
            evidence=("s2",),
        ),
    )
    return sm.Story(
        id="synth-park",
        title="Tessa at the park",
        level="early",
        sentences=sents,
        facts=facts,
        entities=entities,
        events=events,
        quantities=quantities,
        relations=relations,
        seeds=seeds,
        questions=questions,
    )


def synthetic_story_overlays() -> tuple[TemplateOverlay, ...]:
    """Two tiny fictional story overlays covering all 22 story round affordances."""
    out: list[TemplateOverlay] = []
    for st, legacy_id in ((_make_story_pond(), "synth-Pond"), (_make_story_park(), "synth-park")):
        ov = overlay_from_story(
            st,
            status="draft",
            provenance=OverlayProvenance(source_pack="synthetic", source_version=1, author="migration"),
            extensions={"pack_id": legacy_id, "band": "early", "paragraphs": [" ".join(s.text for s in st.sentences)]},
        )
        canon_skills = tuple(SkillLink(skill=canonical_skill(sk.skill), role=sk.role) for sk in ov.skills)
        out.append(ov.model_copy(update={"skills": canon_skills}))
    return tuple(out)


def _make_lesson_seasons() -> sl.Lesson:
    return sl.Lesson(
        id="synth-lesson-seasons",
        title="Synthetic seasons lesson",
        level="early",
        skill="science.earth.seasonal_changes",
        sentences=(
            sm.Sentence(id="s1", text="Summer days are longer than winter days.", paragraph="p1"),
            sm.Sentence(id="s2", text="In winter, trees often drop their leaves.", paragraph="p1"),
        ),
        claims=(
            sl.Claim(
                id="c1",
                kind="property",
                text="Summer days are longer than winter days.",
                source="Synthetic textbook",
                must_say=("longer", "summer"),
                evidence=("s1",),
            ),
            sl.Claim(
                id="c2",
                kind="property",
                text="In winter, trees often drop their leaves.",
                source="Synthetic textbook",
                must_say=("winter", "leaves"),
                evidence=("s2",),
            ),
        ),
        contrasts=(
            sl.Contrast(
                claim="c1",
                wrong=("Winter days are longer than summer days.",),
            ),
            sl.Contrast(
                claim="c2",
                wrong=("Trees grow extra blossoms in deep winter.",),
            ),
        ),
        examples=(
            sl.Example(
                id="ex1",
                claim="c1",
                text="It is still bright outside after dinner in July.",
                shown=False,
            ),
            sl.Example(
                id="ex2",
                claim="c2",
                text="The park path is covered in dry leaves in November.",
                shown=False,
            ),
        ),
    )


def _make_lesson_materials() -> sl.Lesson:
    """Second fictional lesson with an empty/unchecked source to exercise draft warning vs publish error."""
    return sl.Lesson(
        id="synth-lesson-materials",
        title="Synthetic materials lesson",
        level="early",
        skill="science.materials.everyday_properties",
        sentences=(
            sm.Sentence(id="s1", text="Glass lets light pass right through it.", paragraph="p1"),
            sm.Sentence(id="s2", text="Wood is firm and keeps its shape.", paragraph="p1"),
        ),
        claims=(
            sl.Claim(
                id="c1",
                kind="property",
                text="Glass lets light pass right through it.",
                source="unchecked synthetic note",
                must_say=("glass", "light"),
                evidence=("s1",),
            ),
            sl.Claim(
                id="c2",
                kind="property",
                text="Wood is firm and keeps its shape.",
                source="unchecked synthetic note",
                must_say=("wood", "shape"),
                evidence=("s2",),
            ),
        ),
        contrasts=(
            sl.Contrast(
                claim="c1",
                wrong=("Glass blocks every bit of light.",),
            ),
            sl.Contrast(
                claim="c2",
                wrong=("Wood flows like water across a table.",),
            ),
        ),
        examples=(
            sl.Example(
                id="ex1",
                claim="c1",
                text="You can see the garden straight through a windowpane.",
                shown=False,
            ),
            sl.Example(
                id="ex2",
                claim="c2",
                text="A bench stays the same shape when you sit on it.",
                shown=False,
            ),
        ),
    )


def synthetic_lesson_overlays() -> tuple[TemplateOverlay, ...]:
    """Two fictional spoken-lesson overlays (second has an unchecked source)."""
    out: list[TemplateOverlay] = []
    for lesson in (_make_lesson_seasons(), _make_lesson_materials()):
        sources = tuple(dict.fromkeys(c.source.strip() for c in lesson.claims if c.source.strip()))
        out.append(
            overlay_from_lesson(
                lesson,
                status="draft",
                provenance=OverlayProvenance(
                    source_pack="synthetic",
                    source_version=1,
                    author="migration",
                    sources=sources,
                ),
            )
        )
    return tuple(out)


def synthetic_template(
    template_id: str,
    generator_ref: str,
    *,
    params: Mapping[str, Any] | None = None,
    data: Mapping[str, Any] | None = None,
    mechanic: str = "select_one",
    scoring: Scoring = "option_match",
    steps: Sequence[Step] | None = None,
    skills: Sequence[SkillLink] | None = None,
    wording: Wording | None = None,
    inputs: Mapping[str, InputBinding] | None = None,
    icon_picture: str = "star",
    title: str | None = None,
    description: str | None = None,
    role: Role = "practice",
    area: str = "maths",
    transfer_for: tuple[str, ...] = (),
    dynamic_skills: bool = False,
    generator_version: int = 1,
    requires_audio_clips: bool = False,
    band_override: str | None = None,
    extensions: Mapping[str, Any] | None = None,
) -> RoundTemplate:
    """Construct a valid minimal `RoundTemplate` for tests."""
    eff_steps = (
        tuple(steps)
        if steps is not None
        else (Step(label="Two", scaffolding="supported", choices=2, aids=StepAids(say_on_hover=True)),)
    )
    eff_skills = (
        ()
        if dynamic_skills
        else tuple(skills)
        if skills is not None
        else (SkillLink(skill="maths.number.cardinality.count_objects", role="primary"),)
    )
    eff_inputs = dict(inputs) if inputs is not None else {"items": InputBinding(source="procedural")}
    return RoundTemplate(
        id=template_id,
        role=role,
        title=title or template_id.replace("_", " ").title(),
        description=description or f"Synthetic test template for {template_id}.",
        icon=IconRef(picture=icon_picture, look="early"),
        area=area,
        curriculum=CurriculumSpec(
            skills=eff_skills,
            dynamic_skills=dynamic_skills,
            transfer_for=transfer_for,
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(),
            interaction=mechanic,
            scoring=scoring,
        ),
        inputs=eff_inputs,
        generator=GeneratorSpec(
            ref=generator_ref,
            version=generator_version,
            params=dict(params or {}),
            data=dict(data or {}),
        ),
        wording=wording
        # A generator that writes its own lines takes a template's wording over them, so filler would replace them.
        or (
            Wording()
            if generator_ref.rsplit(".", 1)[1] in _OWN_LINES
            else Wording(
                prompt="Try this round.",
                say="Try this round.",
                success="Yes!",
                wrong="Try again.",
            )
        ),
        steps=eff_steps,
        scheduling=SchedulingSpec(band_override=band_override, requires_audio_clips=requires_audio_clips),
        extensions=dict(extensions or {}),
    )


_OWN_LINES = frozenset(
    {"phonics_blend", "phonics_letters", "phonics_words", "phonics_group", "phonics_robot", "phase4", "digraph_pair",
     "spelling_build", "cycle_wheel", "timekeeping"}
)  # fmt: skip


def _step(choices: int | None = 3, *, params: Mapping[str, Any] | None = None, read_aloud: bool = False) -> Step:
    return Step(
        label="Step",
        scaffolding="supported",
        choices=choices,
        aids=StepAids(read_aloud=read_aloud, say_on_hover=not read_aloud),
        params=dict(params or {}),
    )


def synthetic_templates_for_all_generators() -> list[RoundTemplate]:
    """Return 1 minimal valid `RoundTemplate` for every one of the 101 registered generators."""
    exp_data = synthetic_experiment_data()
    mix_data = synthetic_colour_mix_data()
    sci_data = synthetic_science_data()
    story_ov_in = {"story": InputBinding(source="overlay:story")}
    lesson_ov_in = {"lesson": InputBinding(source="overlay:spoken_lesson")}

    entries: list[RoundTemplate] = [
        # 59 flashtap.* generators
        synthetic_template(
            "syn_arrangement_maths",
            "flashtap.arrangement_maths",
            params={"variant": "order", "choices": 3},
            mechanic="sequence",
            scoring="arrangement_match",
            steps=(_step(3),),
        ),
        synthetic_template("syn_array_count", "flashtap.array_count"),
        synthetic_template(
            "syn_food_web", "flashtap.food_web", params={"arrows": [["grass", "rabbit"], ["rabbit", "fox"]]}
        ),
        synthetic_template("syn_particle_state", "flashtap.particle_state"),
        synthetic_template("syn_daylight", "flashtap.daylight"),
        synthetic_template("syn_globe", "flashtap.globe"),
        synthetic_template("syn_tempo", "flashtap.tempo_compare", steps=(_step(2),), area="music"),
        synthetic_template("syn_circuit", "flashtap.circuit"),
        synthetic_template(
            "syn_sorting_key",
            "flashtap.sorting_key",
            params={
                "key": {
                    "ask": "Does it have legs?",
                    "yes_says": "It has legs.",
                    "no_says": "It has no legs.",
                    "yes": {"name": "bee"},
                    "no": {
                        "ask": "Does it have a shell?",
                        "yes_says": "It has a shell.",
                        "no_says": "It has no shell.",
                        "yes": {"name": "snail"},
                        "no": {"name": "worm"},
                    },
                }
            },
        ),
        synthetic_template(
            "syn_sentence_build",
            "flashtap.sentence_build",
            params={"words": ["the", "dog", "ran"]},
            mechanic="sequence",
            scoring="arrangement_match",
        ),
        synthetic_template(
            "syn_sound_reading",
            "flashtap.sound_reading",
            params={"group": "gpc_alt_oa"},
        ),
        synthetic_template(
            "syn_authored_sort",
            "flashtap.authored_sort",
            params={"groups": {"flat shapes": ["circle", "square"], "solid shapes": ["ball", "box"]}},
            mechanic="sort",
            scoring="arrangement_match",
        ),
        synthetic_template(
            "syn_robot_plan",
            "flashtap.robot_plan",
            params={"variant": "make", "width": 4, "height": 4, "cards": 4, "turns": 1},
            mechanic="sequence",
            scoring="verifier_check",
            steps=(_step(3),),
            area="computing",
        ),
        synthetic_template(
            "syn_authored_build",
            "flashtap.authored_build",
            params={
                "one_of": [
                    {"answer": word}
                    for word in ("catch", "match", "patch", "hatch", "latch", "fetch", "ditch", "notch")
                ]
            },
            mechanic="sequence",
            scoring="arrangement_match",
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_authored_choice",
            "flashtap.authored_choice",
            params={
                "one_of": [
                    {"question": f"Which is the word {word}?", "answer": word, "others": ["cup", "pen"]}
                    for word in ("cat", "dog", "hat", "sun", "bus", "pig", "net", "log")
                ]
            },
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template("syn_calculation", "flashtap.calculation", params={"variant": "add"}, steps=(_step(3),)),
        synthetic_template(
            "syn_chart_build",
            "flashtap.chart_build",
            params={"kind": "tally"},
            mechanic="build_chart",
            scoring="verifier_check",
            steps=(_step(3),),
        ),
        synthetic_template("syn_charts", "flashtap.charts", params={"mode": "tally_count"}, steps=(_step(3),)),
        synthetic_template("syn_choose", "flashtap.choose", params={"variant": "counting"}, steps=(_step(3),)),
        synthetic_template(
            "syn_clock_read",
            "flashtap.clock_read",
            params={"mode": "clock_hours", "time_set": "hours", "direction": "find"},
            steps=(_step(3),),
            wording=Wording(prompt="Find {time}.", say="Find {time}.", success="Yes!", wrong="No."),
        ),
        synthetic_template(
            "syn_clock_set",
            "flashtap.clock_set",
            params={"mode": "set_hours", "time_set": "hours"},
            mechanic="set_clock",
            scoring="verifier_check",
            steps=(_step(3),),
            wording=Wording(
                prompt="Set the clock to {time}.", say="Set the clock to {time}.", success="Yes!", wrong="No."
            ),
        ),
        synthetic_template(
            "syn_cluster_decode",
            "flashtap.cluster_decode",
            params={"position": "initial"},
            steps=(_step(3),),
            area="literacy",
            skills=(SkillLink(skill="english.word_reading.gpc_initial_clusters", role="primary"),),
        ),
        synthetic_template(
            "syn_colour_mix",
            "flashtap.colour_mix",
            params={"variant": "mix_colours"},
            data=mix_data,
            mechanic="mix_paints",
            scoring="verifier_check",
            steps=(_step(3),),
            area="art",
            wording=Wording(prompt="Make {colour}.", say="Make {colour}.", success="Yes!", wrong="No."),
        ),
        synthetic_template(
            "syn_counting_sequence",
            "flashtap.counting_sequence",
            params={"variant": "next_number"},
            steps=(_step(3),),
        ),
        synthetic_template(
            "syn_cycle_wheel",
            "flashtap.cycle_wheel",
            params={"variant": "ring", "cycle_id": "cycle.seasons"},
            mechanic="sequence",
            scoring="arrangement_match",
            steps=(_step(3),),
            area="science",
        ),
        synthetic_template("syn_dates", "flashtap.dates", params={"mode": "tomorrow"}, steps=(_step(3),)),
        synthetic_template(
            "syn_digraph_pair",
            "flashtap.digraph_pair",
            params={"digraph": "oo"},
            steps=(_step(2, read_aloud=True),),
            area="literacy",
        ),
        synthetic_template(
            "syn_early_quantity",
            "flashtap.early_quantity",
            params={"variant": "match_number"},
            steps=(_step(3),),
        ),
        synthetic_template("syn_equations", "flashtap.equations", params={"variant": "sign"}, steps=(_step(3),)),
        synthetic_template(
            "syn_er_words",
            "flashtap.er_words",
            params={"variant": "read_er"},
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_experiment",
            "flashtap.experiment",
            params={"variant": "predict_float"},
            data=exp_data,
            steps=(_step(2),),
            area="science",
            wording=Wording(prompt="Does {name} float?", say="Does {name} float?", success="Yes!", wrong="No."),
        ),
        synthetic_template("syn_fair_share", "flashtap.fair_share", params={"kind": "fair_share"}, steps=(_step(2),)),
        synthetic_template(
            "syn_fraction_give",
            "flashtap.fraction_give",
            params={"parts": 2},
            mechanic="give_n",
            scoring="arrangement_match",
            steps=(_step(2),),
        ),
        synthetic_template(
            "syn_fraction_shape",
            "flashtap.fraction_shape",
            params={"parts": 2, "variant": "find"},
            steps=(_step(2),),
        ),
        synthetic_template(
            "syn_grapheme_sound",
            "flashtap.grapheme_sound",
            steps=(_step(3),),
            area="literacy",
            skills=(SkillLink(skill="english.word_reading.sound_from_grapheme", role="primary"),),
        ),
        synthetic_template(
            "syn_letter_shapes",
            "flashtap.letter_shapes",
            steps=(_step(3),),
            area="literacy",
            skills=(SkillLink(skill="english.word_reading.letters_identify", role="primary"),),
        ),
        synthetic_template(
            "syn_letters_for_sound",
            "flashtap.letters_for_sound",
            params={"graphemes": ["j", "v", "w", "sh", "ee"]},
            steps=(_step(3),),
            area="literacy",
            skills=(SkillLink(skill="english.word_reading.gpc_phase3", role="primary"),),
        ),
        synthetic_template(
            "syn_hotspot_map",
            "flashtap.hotspot_map",
            params={"map_id": "uk", "variant": "find", "noun": "country"},
            mechanic="hotspot_tap",
            scoring="option_match",
            steps=(_step(4),),
            area="geography",
        ),
        synthetic_template(
            "syn_last_number_check",
            "flashtap.last_number_check",
            steps=(_step(3),),
            skills=(SkillLink(skill="maths.number.cardinality.last_number", role="primary"),),
        ),
        synthetic_template(
            "syn_lesson_overlay",
            "flashtap.lesson_overlay",
            params={"round_kind": "detail"},
            mechanic="audio_respond",
            scoring="option_match",
            steps=(_step(2),),
            inputs=lesson_ov_in,
            area="science",
            dynamic_skills=True,
            extensions={
                "overlay": {
                    "overlay_kind": "spoken_lesson",
                    "round_kind": "detail",
                    "required_affordances": ["detail"],
                    "skill_mode": "overlay_primary",
                }
            },
        ),
        synthetic_template("syn_measure_pick", "flashtap.measure_pick", params={"kind": "longer"}, steps=(_step(2),)),
        synthetic_template(
            "syn_mirror_letters",
            "flashtap.mirror_letters",
            steps=(_step(3),),
            area="literacy",
            skills=(SkillLink(skill="english.word_reading.letters_identify", role="primary"),),
        ),
        synthetic_template("syn_mirror_side", "flashtap.mirror_side", steps=(_step(2),)),
        synthetic_template("syn_money_pick", "flashtap.money_pick", params={"kind": "find_coin"}, steps=(_step(3),)),
        synthetic_template(
            "syn_one_to_one_check",
            "flashtap.one_to_one_check",
            steps=(_step(3),),
            skills=(SkillLink(skill="maths.number.cardinality.one_to_one", role="primary"),),
        ),
        synthetic_template(
            "syn_opposites",
            "flashtap.opposites",
            params={"variant": "opposite_of"},
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template("syn_pattern_next", "flashtap.pattern_next", steps=(_step(3),)),
        synthetic_template(
            "syn_phase4",
            "flashtap.phase4",
            params={"variant": "read_cluster"},
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_phonics_blend",
            "flashtap.phonics_blend",
            params={"variant": "which_word"},
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_phonics_group",
            "flashtap.phonics_group",
            params={"group": "consonant"},
            mechanic="audio_respond",
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_phonics_letters",
            "flashtap.phonics_letters",
            params={"variant": "letter_name"},
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_phonics_robot",
            "flashtap.phonics_robot",
            params={"variant": "robot_alphabet"},
            steps=(_step(2),),
            area="literacy",
        ),
        synthetic_template(
            "syn_phonics_words",
            "flashtap.phonics_words",
            params={"variant": "read_word"},
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_pool_pick",
            "flashtap.pool_pick",
            params={"pool": "same_picture", "distractor": "same_category"},
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_print_concepts",
            "flashtap.print_concepts",
            params={"variant": "book_parts"},
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template(
            "syn_robot_grid",
            "flashtap.robot_grid",
            params={"variant": "commands", "drawn": False},
            steps=(_step(2),),
            area="computing",
        ),
        synthetic_template("syn_row_position", "flashtap.row_position", params={"kind": "next_to"}, steps=(_step(3),)),
        synthetic_template(
            "syn_science_classify",
            "flashtap.science_classify",
            data=sci_data,
            steps=(_step(3),),
            area="science",
            skills=(SkillLink(skill="science.biology.plant_parts", role="primary"),),
        ),
        synthetic_template(
            "syn_sentence_read",
            "flashtap.sentence_read",
            steps=(_step(3),),
            area="literacy",
            skills=(SkillLink(skill="english.word_reading.read_sentences_fluently", role="primary"),),
        ),
        synthetic_template(
            "syn_size_arrange",
            "flashtap.size_arrange",
            params={"kind": "order_sizes"},
            mechanic="sequence",
            scoring="arrangement_match",
            steps=(_step(3),),
        ),
        synthetic_template("syn_solid_pick", "flashtap.solid_pick", steps=(_step(3),)),
        synthetic_template(
            "syn_spelling_build",
            "flashtap.spelling_build",
            mechanic="sequence",
            scoring="arrangement_match",
            steps=(_step(3),),
            area="literacy",
        ),
        synthetic_template("syn_spelling_choice", "flashtap.spelling_choice", steps=(_step(3),), area="literacy"),
        synthetic_template(
            "syn_spelling_pattern",
            "flashtap.spelling_pattern",
            params={"group": "gpc_alt_ai"},
            steps=(_step(2), _step(3)),
            area="literacy",
        ),
        synthetic_template(
            "syn_stamp_mirror",
            "flashtap.stamp_mirror",
            mechanic="stamp_grid",
            scoring="verifier_check",
            steps=(_step(3),),
        ),
        synthetic_template("syn_steady_beat", "flashtap.steady_beat", steps=(_step(2),), area="music"),
        synthetic_template(
            "syn_step_rhythm",
            "flashtap.step_rhythm",
            mechanic="step_pattern",
            scoring="verifier_check",
            steps=(_step(3),),
            area="music",
        ),
        synthetic_template(
            "syn_story_overlay",
            "flashtap.story_overlay",
            params={"round_kind": "answer"},
            mechanic="audio_respond",
            scoring="option_match",
            steps=(_step(3),),
            inputs=story_ov_in,
            area="literacy",
            skills=(SkillLink(skill="english.comprehension.literal", role="primary"),),
            extensions={
                "overlay": {
                    "overlay_kind": "story",
                    "round_kind": "answer",
                    "required_affordances": ["detail_questions"],
                    "skill_mode": "template_primary",
                }
            },
        ),
        synthetic_template(
            "syn_structured_maths",
            "flashtap.structured_maths",
            params={"variant": "ten_frame"},
            steps=(_step(3),),
        ),
        synthetic_template(
            "syn_timekeeping",
            "flashtap.timekeeping",
            params={"mode": "clock_digits"},
            steps=(_step(3),),
        ),
        synthetic_template(
            "syn_tone_compare", "flashtap.tone_compare", params={"kind": "high"}, steps=(_step(2),), area="music"
        ),
        synthetic_template(
            "syn_tone_words", "flashtap.tone_words", params={"kind": "high"}, steps=(_step(2),), area="music"
        ),
        synthetic_template("syn_turn_pick", "flashtap.turn_pick", steps=(_step(3),)),
        synthetic_template(
            "syn_verbal_direction",
            "flashtap.verbal_direction",
            steps=(_step(3),),
            skills=(SkillLink(skill="maths.number.verbal.forwards_backwards", role="primary"),),
        ),
        synthetic_template("syn_which_rhythm", "flashtap.which_rhythm", steps=(_step(2),), area="music"),
        # 41 strata.maths.*@1 generators
        synthetic_template(
            "syn_bar_model",
            "strata.maths.bar_model",
            params={"min_whole": 4, "max_whole": 10, "parts_count": 2},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_branching_arrows",
            "strata.maths.branching_arrows",
            params={"min_start": 2, "max_start": 10, "min_branches": 2, "max_branches": 2},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_classification",
            "strata.maths.classification",
            params={"count": 4, "min_value": 1, "max_value": 20},
            mechanic="place_sort",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_column_addition",
            "strata.maths.column_addition",
            params={"min_term": 10, "max_term": 40, "num_terms": 2},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_comparison_signs",
            "strata.maths.comparison_signs",
            params={"count": 2, "min_value": 1, "max_value": 20},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_fact_family",
            "strata.maths.fact_family",
            params={"min_part": 1, "max_part": 9},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_factor_list",
            "strata.maths.factor_list",
            params={"min_value": 6, "max_value": 18},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_fold_lines",
            "strata.maths.fold_lines",
            params={},
            mechanic="trace_draw",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_fraction_shading",
            "strata.maths.fraction_shading",
            params={"denominators": [2, 4]},
            mechanic="select_match",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_measurement_conversion",
            "strata.maths.measurement_conversion",
            params={"min_count": 1, "max_count": 2},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_missing_digit",
            "strata.maths.missing_digit",
            params={"width": 2, "min_hidden": 1, "max_hidden": 1},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_missing_equation",
            "strata.maths.missing_equation",
            params={"min_value": 1, "max_value": 10},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_number_grid",
            "strata.maths.number_grid",
            params={"rows": 3, "columns": 3, "min_start": 1, "max_start": 20},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_number_order",
            "strata.maths.number_order",
            params={"count": 4, "min_value": 1, "max_value": 20},
            mechanic="place_sequence",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_number_pyramid",
            "strata.maths.number_pyramid",
            params={"height": 3, "min_base": 1, "max_base": 5},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_number_sequence",
            "strata.maths.number_sequence",
            params={"length": 5, "min_start": 1, "max_start": 10},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_operation_chain",
            "strata.maths.operation_chain",
            params={"chain_length": 2, "min_start": 2, "max_start": 10},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_place_value",
            "strata.maths.place_value",
            params={"width": 2, "row_count": 1, "min_value": 10, "max_value": 99},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_prime_list",
            "strata.maths.prime_list",
            params={"min_first": 2, "max_first": 10, "min_width": 5, "max_width": 6},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_roman_numerals",
            "strata.maths.roman_numerals",
            params={"min_value": 1, "max_value": 12},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_shape_properties",
            "strata.maths.shape_properties",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_arrow_diagram",
            "strata.maths.arrow_diagram",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_calendar_days",
            "strata.maths.calendar_days",
            params={"op": "weekday_nth"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_coin_model",
            "strata.maths.coin_model",
            params={"task": "group"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_comparison_count",
            "strata.maths.comparison_count",
            params={"op": "count"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_equation_from_picture",
            "strata.maths.equation_from_picture",
            params={"mode": "fixed"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_game_engine",
            "strata.maths.game_engine",
            params={"rules": "dog"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_inequality_set",
            "strata.maths.inequality_set",
            params={"mode": "any"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_manipulatives",
            "strata.maths.manipulatives",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_measure_compare",
            "strata.maths.measure_compare",
            params={"task": "order"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_number_line_marking",
            "strata.maths.number_line_marking",
            params={"task": "mark"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_part_whole",
            "strata.maths.part_whole",
            params={"mode": "complement"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_path_count",
            "strata.maths.path_count",
            params={"task": "reach"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_pattern_continue",
            "strata.maths.pattern_continue",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_pen_canvas",
            "strata.maths.pen_canvas",
            params={"task": "colour"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_position_ordinal",
            "strata.maths.position_ordinal",
            params={"op": "nth"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_rubric_marker",
            "strata.maths.rubric_marker",
            params={"bank": "make_total"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_rule_rewrite",
            "strata.maths.rule_rewrite",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_sequence_rule",
            "strata.maths.sequence_rule",
            params={"mode": "terms"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_shape_attributes",
            "strata.maths.shape_attributes",
            params={"task": "count_sides"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_word_problem_story",
            "strata.maths.word_problem_story",
            params={"kind": "join"},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_grid_work",
            "strata.maths.grid_work",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_combinations",
            "strata.maths.combinations",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_growing_pattern",
            "strata.maths.growing_pattern",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_spoken_answer",
            "strata.maths.spoken_answer",
            params={
                "turns": [
                    {
                        "id": "t1",
                        "say": "How many legs has a cat?",
                        "rubric": {
                            "prompt": "How many legs?",
                            "mode": "accept",
                            "input": "speech",
                            "accept": [{"value": "4"}],
                        },
                    }
                ]
            },
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_mirror_fold",
            "strata.maths.mirror_fold",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_ruler",
            "strata.maths.ruler",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_value_entry",
            "strata.maths.value_entry",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_diagram_entry",
            "strata.maths.diagram_entry",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_draw_cut",
            "strata.maths.draw_cut",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_arrange_pieces",
            "strata.maths.arrange_pieces",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_chance_lists",
            "strata.maths.chance_lists",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_own_sort",
            "strata.maths.own_sort",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_heard_count",
            "strata.maths.heard_count",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_mark_correct",
            "strata.maths.mark_correct",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_basket_additions",
            "strata.maths.basket_additions",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_number_crossword",
            "strata.maths.number_crossword",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_round_route",
            "strata.maths.round_route",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
        synthetic_template(
            "syn_product_puzzles",
            "strata.maths.product_puzzles",
            params={},
            mechanic="encode_compose",
            scoring="verifier_check",
            steps=(_step(None),),
        ),
    ]
    return entries


def _steps_for_mode(mode: Mode, *, per_level_params: Sequence[Mapping[str, Any]] | None = None) -> tuple[Step, ...]:
    from flashtap import rounds

    tpl = rounds.TEMPLATES[mode]
    out: list[Step] = []
    for i, lv in enumerate(tpl.levels):
        p: dict[str, Any] = {}
        if lv.top is not None:
            p["top"] = lv.top
        if lv.cue is not None:
            p["cue"] = lv.cue
        if per_level_params is not None and i < len(per_level_params):
            p.update(per_level_params[i])
        out.append(
            Step(
                label=lv.says or f"Step {i + 1}",
                scaffolding="supported",
                choices=lv.choices,
                aids=StepAids(
                    read_aloud=(
                        mode in {Mode.CLUSTER_SOUNDS_PICTURE, Mode.ODD_START}
                        or (
                            mode in {Mode.DAYS, Mode.MISSING_DAY, Mode.TOMORROW, Mode.MONTHS, Mode.MISSING_MONTH}
                            and not lv.unaided
                        )
                        or (mode in {Mode.SAME_SOUND, Mode.SORT_SOUNDS} and lv.cue is not None and lv.cue >= 1)
                    ),
                    say_on_hover=not lv.unaided
                    and not lv.heard
                    and mode
                    not in {Mode.ORDER_SIZES, Mode.ODD_START, Mode.FIND_NUMBER, Mode.HEAR_NUMBER, Mode.COUNTING},
                    hide_cue=lv.heard or (mode in {Mode.FIND_NUMBER, Mode.SPELL_WORD} and i >= 2),
                ),
                params=p,
            )
        )
    return tuple(out)


def _skills_for_mode(mode: Mode) -> tuple[SkillLink, ...]:
    from flashtap import rounds

    tpl = rounds.TEMPLATES[mode]
    return tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)


def _band_override_for_mode(mode: Mode) -> str | None:
    from flashtap.content import bundle
    from flashtap.engine import pathway

    idx = pathway.band_of(61).get(mode)
    if idx is None:
        return None
    ordered = sorted(bundle.load().bands, key=lambda b: b.order)
    return ordered[idx].id if 0 <= idx < len(ordered) else None


def synthetic_mode_template(
    mode: Mode,
    generator_ref: str,
    *,
    params: Mapping[str, Any] | None = None,
    data: Mapping[str, Any] | None = None,
    scoring: Scoring | None = None,
    wording: Wording | None = None,
    inputs: Mapping[str, InputBinding] | None = None,
    per_level_params: Sequence[Mapping[str, Any]] | None = None,
    extensions: Mapping[str, Any] | None = None,
) -> RoundTemplate:
    """Build a minimal synthetic `RoundTemplate` aligned with `rounds.TEMPLATES[mode]` metadata."""
    from flashtap import rounds
    from flashtap.engine import policy

    rt = rounds.TEMPLATES[mode]
    mech = rt.mechanic.value
    eff_scoring: Scoring = scoring or (
        "arrangement_match"
        if rt.mechanic in {Mechanic.GIVE_N, Mechanic.MATCH_PAIRS, Mechanic.SEQUENCE, Mechanic.SORT}
        else "verifier_check"
        if rt.mechanic
        in {Mechanic.SET_CLOCK, Mechanic.BUILD_CHART, Mechanic.STAMP_GRID, Mechanic.MIX_PAINTS, Mechanic.STEP_PATTERN}
        else "option_match"
    )
    skills = _skills_for_mode(mode)
    transfer_for = (skills[0].skill,) if rt.held_out and skills else ()
    area = policy.area(rt.skills[0][0]) if rt.skills else "maths"
    return synthetic_template(
        mode.value,
        generator_ref,
        params=params,
        data=data,
        mechanic=mech,
        scoring=eff_scoring,
        steps=_steps_for_mode(mode, per_level_params=per_level_params),
        skills=skills,
        wording=wording,
        inputs=inputs,
        area=area,
        requires_audio_clips=mode in policy.SAYS_SOUNDS,
        band_override=_band_override_for_mode(mode),
        title=rt.name,
        description=rt.description,
        role="transfer" if rt.held_out else "practice",
        transfer_for=transfer_for,
        extensions=extensions,
    )


def synthetic_legacy_mode_templates() -> dict[str, RoundTemplate]:
    """Minimal synthetic templates keyed by `Mode.value` covering all 13 mechanics and core system-test modes."""
    exp_data = synthetic_experiment_data()
    mix_data = synthetic_colour_mix_data()
    items = [
        # First steps / journey placement + transfer
        synthetic_mode_template(
            Mode.SAME_PICTURE,
            "flashtap.pool_pick",
            params={"pool": "same_picture", "distractor": "same_category", "show": "{cue_picture}"},
        ),
        synthetic_mode_template(
            Mode.SAME_COLOUR,
            "flashtap.pool_pick",
            params={"pool": "same_colour", "distractor": "random", "show": "{cue_picture}"},
        ),
        synthetic_mode_template(
            Mode.SAME_SHAPE,
            "flashtap.pool_pick",
            params={"pool": "same_shape", "distractor": "random", "show": "{cue_picture}"},
        ),
        synthetic_mode_template(Mode.SAME_NUMBER, "flashtap.early_quantity", params={"variant": "same_number"}),
        synthetic_mode_template(
            Mode.NUMBER_TWINS,
            "flashtap.arrangement_maths",
            params={"variant": "number_twins", "choices": 3},
        ),
        # All remaining mechanics (13 total)
        synthetic_mode_template(
            Mode.COUNTING,
            "flashtap.choose",
            params={"variant": "counting"},
            wording=Wording(prompt="How many?", say="How many are there?", success="Yes!", wrong="No."),
        ),
        synthetic_mode_template(Mode.MISSING, "flashtap.choose", params={"variant": "missing"}),
        synthetic_mode_template(
            Mode.QUICK_LOOK,
            "flashtap.choose",
            params={"variant": "quick_look"},
            per_level_params=[
                {"exposure_ms": 3000, "peeks": 2},
                {"exposure_ms": 2000, "peeks": 1},
                {"exposure_ms": 2500, "peeks": 1},
                {"exposure_ms": 1500, "peeks": 1},
                {"exposure_ms": 1500, "peeks": 0},
                {"exposure_ms": 1000, "peeks": 0},
            ],
        ),
        synthetic_mode_template(Mode.LISTEN, "flashtap.choose", params={"variant": "listen"}),
        synthetic_mode_template(
            Mode.SOUNDS,
            "flashtap.choose",
            params={"variant": "sounds"},
            wording=Wording(prompt="Find the sound.", say="Find the sound.", success="Yes!", wrong="No."),
        ),
        synthetic_mode_template(Mode.GIVE, "flashtap.arrangement_maths", params={"variant": "give", "choices": 3}),
        synthetic_mode_template(Mode.ORDER, "flashtap.arrangement_maths", params={"variant": "order", "choices": 3}),
        synthetic_mode_template(
            Mode.CAPITALS,
            "flashtap.arrangement_maths",
            params={"variant": "capitals", "choices": 3},
        ),
        synthetic_mode_template(
            Mode.SORT_SOUNDS,
            "flashtap.arrangement_maths",
            params={"variant": "sort_sounds", "choices": 3},
        ),
        synthetic_mode_template(
            Mode.SET_HOURS,
            "flashtap.clock_set",
            params={"mode": "set_hours", "time_set": "hours"},
            wording=Wording(
                prompt="Set the clock to {time}.", say="Set the clock to {time}.", success="Yes!", wrong="No."
            ),
        ),
        synthetic_mode_template(Mode.MAKE_TALLY, "flashtap.chart_build", params={"kind": "tally"}),
        synthetic_mode_template(Mode.MAKE_MIRROR, "flashtap.stamp_mirror"),
        synthetic_mode_template(
            Mode.MIX_COLOURS,
            "flashtap.colour_mix",
            params={"variant": "mix_colours"},
            data=mix_data,
            wording=Wording(prompt="Make {colour}.", say="Make {colour}.", success="Yes!", wrong="No."),
        ),
        synthetic_mode_template(Mode.COPY_RHYTHM, "flashtap.step_rhythm"),
        # Extra modes used widely by unit/integration tests
        synthetic_mode_template(
            Mode.MATCHING,
            "flashtap.pool_pick",
            params={"pool": "one_category", "distractor": "same_category", "show": ""},
            wording=Wording(
                prompt="Find the {answer_word}.",
                say="Find the {answer_word}.",
                success="Yes!",
                wrong="No.",
            ),
        ),
        synthetic_mode_template(
            Mode.COLOURS,
            "flashtap.pool_pick",
            params={"pool": "one_of_a_colour", "distractor": "random", "show": "{colour}"},
            wording=Wording(
                prompt="Which one is {colour}?",
                say="Which one is {colour}?",
                success="Yes!",
                wrong="No.",
            ),
        ),
        synthetic_mode_template(
            Mode.SHAPES,
            "flashtap.pool_pick",
            params={"pool": "all_shapes", "distractor": "random", "show": "{picture}"},
            wording=Wording(
                prompt="Find the {answer_word}.",
                say="Find the {answer_word}.",
                success="Yes!",
                wrong="No.",
            ),
        ),
        synthetic_mode_template(
            Mode.LETTERS,
            "flashtap.pool_pick",
            params={"pool": "letters", "show": "{answer_letter}"},
            wording=Wording(
                prompt="Which picture starts with {letter}?",
                say="Which picture starts with {letter}?",
                success="Yes! {answer_word} starts with {letter}.",
                wrong="Not quite. {word} starts with {answer_letter} — try {letter}.",
            ),
        ),
        synthetic_mode_template(
            Mode.HEAR_FIND,
            "flashtap.pool_pick",
            params={"pool": "one_category_heard", "distractor": "same_category"},
            wording=Wording(
                prompt="Listen, then tap the picture.",
                say="{sentence}Find the {answer_word}.",
                success="Yes! {a}.",
                wrong="No.",
            ),
        ),
        synthetic_mode_template(
            Mode.PREDICT_FLOAT,
            "flashtap.experiment",
            params={"variant": "predict_float"},
            data=exp_data,
            wording=Wording(prompt="Does {name} float?", say="Does {name} float?", success="Yes!", wrong="No."),
        ),
        synthetic_mode_template(
            Mode.FIND_COUNTRY,
            "flashtap.hotspot_map",
            params={"map_id": "uk", "variant": "find", "noun": "country"},
        ),
        synthetic_mode_template(
            Mode.STORY_ANSWER,
            "flashtap.story_overlay",
            params={"round_kind": "answer"},
            inputs={"story": InputBinding(source="overlay:story")},
            extensions={
                "overlay": {
                    "overlay_kind": "story",
                    "round_kind": "answer",
                    "required_affordances": ["detail_questions"],
                    "skill_mode": "template_primary",
                }
            },
        ),
        synthetic_mode_template(
            Mode.STORY_HEARD,
            "flashtap.story_overlay",
            params={"round_kind": "heard"},
            inputs={"story": InputBinding(source="overlay:story")},
            extensions={
                "overlay": {
                    "overlay_kind": "story",
                    "round_kind": "heard",
                    "required_affordances": ["sentences"],
                    "skill_mode": "template_primary",
                    "requires_peer_pool": True,
                }
            },
        ),
        synthetic_mode_template(
            Mode.STORY_ORDER,
            "flashtap.story_overlay",
            params={"round_kind": "order"},
            inputs={"story": InputBinding(source="overlay:story")},
            extensions={
                "overlay": {
                    "overlay_kind": "story",
                    "round_kind": "order",
                    "required_affordances": ["sequence"],
                    "skill_mode": "template_primary",
                }
            },
        ),
        _synthetic_spec_for_mode(Mode.DAYS),
        _synthetic_spec_for_mode(Mode.MONTHS),
        synthetic_mode_template(
            Mode.STORY_SCENE,
            "flashtap.story_overlay",
            params={"round_kind": "scene"},
            inputs={"story": InputBinding(source="overlay:story")},
            extensions={
                "overlay": {
                    "overlay_kind": "story",
                    "round_kind": "scene",
                    "required_affordances": ["positions"],
                    "skill_mode": "template_primary",
                }
            },
        ),
    ]
    return {t.id: t for t in items}


def seed_synthetic_db(
    engine: Engine,
    *,
    templates: Iterable[RoundTemplate] | None = None,
    live_ids: Iterable[str] | None = None,
    include_overlays: bool = True,
) -> dict[str, int]:
    """Persist default snapshots, synthetic overlays, and synthetic templates into `engine`."""
    save_default_snapshots(engine)
    tpl_store = TemplateStore(engine, models.TEMPLATES)
    ov_store = OverlayStore(engine, models.OVERLAYS)

    overlay_count = 0
    if include_overlays:
        stories = synthetic_story_overlays()
        lessons = synthetic_lesson_overlays()
        for ov in (*stories, *lessons):
            ov_store.save_version(ov, author="migration", note="synthetic")
            overlay_count += 1
        for source, group in ((OVERLAY_SOURCE_STORY, stories), (OVERLAY_SOURCE_LESSON, lessons)):
            manifest = overlay_manifest(group)
            tpl_store.save_snapshot(
                source,
                overlay_manifest_hash(manifest),
                {"count": len(manifest)},
                manifest,
            )

    chosen = list(templates) if templates is not None else list(synthetic_legacy_mode_templates().values())
    live_set = set(live_ids or ())
    saved = 0
    published = 0
    for tpl in chosen:
        ver = tpl_store.save_version(tpl, author="migration", note="synthetic")
        saved += 1
        if tpl.id in live_set:
            tpl_store.publish(tpl.id, ver.version, note="synthetic live")
            published += 1
    return {"templates": saved, "published": published, "overlays": overlay_count}


def run_generator(
    ref: str,
    params: Mapping[str, Any] | None = None,
    *,
    data: Mapping[str, Any] | None = None,
    step: Step | None = None,
    wording: Wording | None = None,
    seed: int = 0,
    ctx: VerificationContext | None = None,
    version: int = 1,
    stories: Sequence[TemplateOverlay] | None = None,
    lessons: Sequence[TemplateOverlay] | None = None,
) -> Any:
    """Invoke a registered generator directly with synthetic defaults."""
    gen = default_registry().get(ref, version)
    eff_ctx = ctx or build_verification_context()
    eff_params = gen.ParamsModel.model_validate(dict(params or {}))
    eff_data = gen.DataModel.model_validate(dict(data or {}))
    eff_step = step or Step(label="s", scaffolding="supported", choices=3)
    eff_wording = wording or Wording(prompt="Try this.", say="Try this.", success="Yes!", wrong="No.")
    rng = random.Random(seed)
    if stories is not None or lessons is not None:
        with use_overlay_pool(stories=stories, lessons=lessons):
            return gen.generate(eff_ctx, eff_params, eff_data, eff_wording, eff_step, rng)
    return gen.generate(eff_ctx, eff_params, eff_data, eff_wording, eff_step, rng)


def synthetic_story_templates_all_kinds() -> dict[Mode, RoundTemplate]:
    """Build 22 synthetic story `RoundTemplate`s covering every `StoryRoundKind`."""
    modes = [
        (Mode.STORY_ANSWER, "answer"),
        (Mode.STORY_HEARD, "heard"),
        (Mode.STORY_FIRST, "first"),
        (Mode.STORY_WHO, "who"),
        (Mode.STORY_TRUEFALSE, "truefalse"),
        (Mode.STORY_GAP, "gap"),
        (Mode.STORY_FIX, "fix"),
        (Mode.STORY_CLUE, "clue"),
        (Mode.STORY_ORDINAL, "ordinal"),
        (Mode.STORY_SUM, "sum"),
        (Mode.STORY_DIFFERENCE, "difference"),
        (Mode.STORY_FEELINGS, "feelings"),
        (Mode.STORY_NOTIN, "notin"),
        (Mode.STORY_NEXT, "next"),
        (Mode.STORY_PROBLEM_FIX, "problem_fix"),
        (Mode.STORY_CHANGE, "change"),
        (Mode.STORY_COUNT, "count"),
        (Mode.STORY_COMPARE, "compare"),
        (Mode.STORY_ORDER, "order"),
        (Mode.STORY_ROUTE, "route"),
        (Mode.STORY_CAUSE, "cause"),
        (Mode.STORY_SCENE, "scene"),
    ]
    from flashtap.templates.families.overlays import _STORY_AFFORDANCES

    return {
        m: synthetic_mode_template(
            m,
            "flashtap.story_overlay",
            params={"round_kind": kind},
            inputs={"story": InputBinding(source="overlay:story")},
            extensions={
                "overlay": {
                    "overlay_kind": "story",
                    "round_kind": kind,
                    "required_affordances": list(_STORY_AFFORDANCES[cast("Any", kind)]),
                    "skill_mode": "template_primary",
                    "requires_peer_pool": kind in {"heard", "notin"},
                }
            },
        )
        for m, kind in modes
    }


def synthetic_lesson_templates_all_kinds() -> dict[str, RoundTemplate]:
    """Build 4 synthetic spoken-lesson `RoundTemplate`s covering all `LessonRoundKind`s."""
    return {
        f"lesson_{kind}": synthetic_template(
            f"lesson_{kind}",
            "flashtap.lesson_overlay",
            params={"round_kind": kind},
            mechanic="audio_respond",
            scoring="option_match",
            steps=(_step(2),) if kind in {"truefalse", "gap"} else (_step(2), _step(3)),
            inputs={"lesson": InputBinding(source="overlay:spoken_lesson")},
            area="science",
            role="transfer" if kind == "new" else "practice",
            dynamic_skills=True,
            extensions={
                "overlay": {
                    "overlay_kind": "spoken_lesson",
                    "round_kind": kind,
                    "required_affordances": ["transfer" if kind == "new" else kind],
                    "skill_mode": "overlay_primary",
                }
            },
        )
        for kind in ("detail", "truefalse", "gap", "new")
    }


def _synthetic_spec_for_mode(mode: Mode) -> RoundTemplate:
    """Build a minimal synthetic `RoundTemplate` for any non-lesson `Mode` (pure generator dispatch, zero real data)."""
    from typing import get_args

    val = mode.value
    if val.startswith("story_"):
        return synthetic_story_templates_all_kinds()[mode]

    # Explicit overrides for modes whose names differ from generator Literal variants.
    pool_map: dict[str, tuple[dict[str, Any], Wording | None]] = {
        "matching": (
            {"pool": "one_category", "distractor": "same_category", "show": ""},
            Wording(
                prompt="Find the {answer_word}.",
                say="Find the {answer_word}.",
                success="Yes!",
                wrong="No.",
            ),
        ),
        "colours": (
            {"pool": "one_of_a_colour", "distractor": "random", "show": "{colour}"},
            Wording(
                prompt="Which one is {colour}?",
                say="Which one is {colour}?",
                success="Yes!",
                wrong="No.",
            ),
        ),
        "shapes": (
            {"pool": "all_shapes", "distractor": "random", "show": "{picture}"},
            Wording(
                prompt="Find the {answer_word}.",
                say="Find the {answer_word}.",
                success="Yes!",
                wrong="No.",
            ),
        ),
        "letters": (
            {"pool": "letters", "show": "{answer_letter}"},
            Wording(
                prompt="Which picture starts with {letter}?",
                say="Which picture starts with {letter}?",
                success="Yes! {answer_word} starts with {letter}.",
                wrong="Not quite. {word} starts with {answer_letter} — try {letter}.",
            ),
        ),
        "hear_find": (
            {"pool": "one_category_heard", "distractor": "same_category"},
            Wording(
                prompt="Listen, then tap the picture.",
                say="{sentence}Find the {answer_word}.",
                success="Yes! {a}.",
                wrong="No.",
            ),
        ),
        "same_sound": (
            {"pool": "same_sound", "show": "{cue_picture}"},
            Wording(
                prompt="Which picture starts like {cue_word}?",
                say="Which picture starts like {cue_word}?",
                success="Yes!",
                wrong="No.",
            ),
        ),
        "same_picture": ({"pool": "same_picture", "distractor": "same_category", "show": "{cue_picture}"}, None),
        "same_colour": ({"pool": "same_colour", "distractor": "random", "show": "{cue_picture}"}, None),
        "same_shape": ({"pool": "same_shape", "distractor": "random", "show": "{cue_picture}"}, None),
        "odd_start": (
            {"pool": "odd_start"},
            Wording(
                prompt="Which does not start the same?",
                say="Which does not start the same?",
                success="Yes! {answer_word}.",
                wrong="No, {word} and {mate_word} start the same.",
            ),
        ),
        "same_start": ({"pool": "same_start"}, None),
    }
    if val in pool_map:
        params_p, wording_p = pool_map[val]
        return synthetic_mode_template(mode, "flashtap.pool_pick", params=params_p, wording=wording_p)

    if val.startswith(("clock_", "read_")) and val.endswith(("hours", "quarters", "fives")):
        ts = "hours" if val.endswith("hours") else "quarters" if val.endswith("quarters") else "fives"
        direction = "find" if val.startswith("clock_") else "read"
        return synthetic_mode_template(
            mode,
            "flashtap.clock_read",
            params={"mode": val, "time_set": ts, "direction": direction},
            wording=Wording(
                prompt="Find {time}." if direction == "find" else "What time?",
                say="Find {time}." if direction == "find" else "What time?",
                success="Yes {time}",
                wrong="No {option_time}",
                reveal="Was {time}",
            ),
        )
    if val.startswith(("set_", "station_")) and val.endswith(("hours", "quarters", "fives")):
        ts = "hours" if val.endswith("hours") else "quarters" if val.endswith("quarters") else "fives"
        face = "railway" if val.startswith("station_") else "teaching"
        return synthetic_mode_template(
            mode,
            "flashtap.clock_set",
            params={"mode": val, "time_set": ts, "face": face},
            wording=Wording(
                prompt="Set the clock to {time}.", say="Set the clock to {time}.", success="Yes!", wrong="No."
            ),
        )

    explicit: dict[str, tuple[str, dict[str, Any], Wording | None, dict[str, Any] | None]] = {
        "halves": ("flashtap.fraction_shape", {"parts": 2, "variant": "find"}, None, None),
        "quarters": ("flashtap.fraction_shape", {"parts": 4, "variant": "find"}, None, None),
        "half_of": ("flashtap.fraction_give", {"parts": 2}, None, None),
        "quarter_of": ("flashtap.fraction_give", {"parts": 4}, None, None),
        "spell_word": ("flashtap.spelling_build", {}, None, None),
        "spelled_right": ("flashtap.spelling_choice", {}, None, None),
        "digraph_sounds": ("flashtap.phonics_group", {"group": "consonant", "robot": False}, None, None),
        "long_vowel_sounds": ("flashtap.phonics_group", {"group": "long_vowel", "robot": False}, None, None),
        "r_vowel_sounds": ("flashtap.phonics_group", {"group": "r_vowel", "robot": False}, None, None),
        "diphthong_sounds": ("flashtap.phonics_group", {"group": "diphthong", "robot": False}, None, None),
        "centring_sounds": ("flashtap.phonics_group", {"group": "centring", "robot": False}, None, None),
        "robot_digraph": ("flashtap.phonics_group", {"group": "consonant", "robot": True}, None, None),
        "robot_vowel_letters": ("flashtap.phonics_group", {"group": "long_vowel", "robot": True}, None, None),
        "robot_r_letters": ("flashtap.phonics_group", {"group": "r_vowel", "robot": True}, None, None),
        "robot_diphthong": ("flashtap.phonics_group", {"group": "diphthong", "robot": True}, None, None),
        "robot_centring": ("flashtap.phonics_group", {"group": "centring", "robot": True}, None, None),
        "oo_sound": ("flashtap.digraph_pair", {"digraph": "oo", "same": False}, None, None),
        "same_oo": ("flashtap.digraph_pair", {"digraph": "oo", "same": True}, None, None),
        "th_sound": ("flashtap.digraph_pair", {"digraph": "th", "same": False}, None, None),
        "same_th": ("flashtap.digraph_pair", {"digraph": "th", "same": True}, None, None),
        "find_country": ("flashtap.hotspot_map", {"map_id": "uk", "variant": "find", "noun": "country"}, None, None),
        "find_continent": (
            "flashtap.hotspot_map",
            {"map_id": "world", "variant": "find", "noun": "continent"},
            None,
            None,
        ),
        "which_country": (
            "flashtap.hotspot_map",
            {"map_id": "uk", "variant": "which", "noun": "a country in the UK"},
            None,
            None,
        ),
        "which_continent": (
            "flashtap.hotspot_map",
            {"map_id": "world", "variant": "which", "noun": "a continent"},
            None,
            None,
        ),
        "seasons_ring": ("flashtap.cycle_wheel", {"variant": "ring", "cycle_id": "cycle.seasons"}, None, None),
        "life_ring": (
            "flashtap.cycle_wheel",
            {"variant": "ring", "skill": "science.biology.life_cycles"},
            None,
            None,
        ),
        "season_after": (
            "flashtap.cycle_wheel",
            {"variant": "after", "cycle_id": "cycle.seasons", "noun": "season"},
            None,
            None,
        ),
        "stage_after": (
            "flashtap.cycle_wheel",
            {"variant": "after", "skill": "science.biology.life_cycles", "noun": "stage", "named": True},
            None,
            None,
        ),
        "make_tally": (
            "flashtap.chart_build",
            {"kind": "tally"},
            Wording(prompt="Make a tally of {n}.", say="Make a tally of {word_n}.", success="Yes!", wrong="No."),
            None,
        ),
        "make_pictogram": (
            "flashtap.chart_build",
            {"kind": "pictogram"},
            Wording(
                prompt="Make a pictogram: {counts_said}.",
                say="Make the pictogram. Add one picture for each one.",
                success="Yes!",
                wrong="No.",
            ),
            None,
        ),
        "steer_robot": (
            "flashtap.robot_grid",
            {"variant": "commands", "drawn": True},
            Wording(prompt="{told} Pick the commands.", say="{told} Pick the commands.", success="Yes!", wrong="No."),
            None,
        ),
        "robot_commands": (
            "flashtap.robot_grid",
            {"variant": "commands", "drawn": False},
            Wording(prompt="{told} Pick the commands.", say="{told} Pick the commands.", success="Yes!", wrong="No."),
            None,
        ),
        "robot_ends": (
            "flashtap.robot_grid",
            {"variant": "ends", "drawn": True},
            Wording(
                prompt="{told} The robot follows {commands}. Which square?",
                say="Follow the commands. Which square does the robot stop on?",
                success="Yes!",
                wrong="No.",
            ),
            None,
        ),
        "robot_where": (
            "flashtap.robot_grid",
            {"variant": "ends", "drawn": False},
            Wording(
                prompt="{told} The robot follows {commands}. Which square?",
                say="Follow the commands. Which square does the robot stop on?",
                success="Yes!",
                wrong="No.",
            ),
            None,
        ),
        "make_mirror": (
            "flashtap.stamp_mirror",
            {},
            Wording(prompt="Mirror {where}.", say="Mirror {where}.", success="Yes!", wrong="No."),
            None,
        ),
        "mirror_side": (
            "flashtap.mirror_side",
            {},
            Wording(
                prompt="A grid is {width} squares across. A mark is in column {column}. Where is its mirror?",
                say="Where is its mirror?",
                success="Yes!",
                wrong="No.",
            ),
            None,
        ),
        "which_steady": ("flashtap.steady_beat", {}, None, None),
        "hear_higher": ("flashtap.tone_compare", {"kind": "high"}, None, None),
        "which_higher": ("flashtap.tone_words", {"kind": "high"}, None, None),
        "hear_louder": ("flashtap.tone_compare", {"kind": "loud"}, None, None),
        "which_louder": ("flashtap.tone_words", {"kind": "loud"}, None, None),
        "copy_rhythm": (
            "flashtap.step_rhythm",
            {},
            Wording(prompt="Copy {told}.", say="Copy {told}.", success="Yes!", wrong="No."),
            None,
        ),
        "which_rhythm": (
            "flashtap.which_rhythm",
            {},
            Wording(
                prompt="A beat is switched on at {listed}. Which pattern is that?",
                say="A beat is switched on at {listed}. Which pattern is that?",
                success="Yes!",
                wrong="No.",
            ),
            None,
        ),
    }
    if val in explicit:
        ref, params, wording, data = explicit[val]
        return synthetic_mode_template(
            mode,
            ref,
            params=params,
            data=data,
            wording=wording,
        )

    # Auto-match by Literal variant/mode/kind field across registered flashtap.* generators.
    for g in default_registry().list():
        if g.ref.startswith("strata."):
            continue
        for field in ("variant", "mode", "kind"):
            if field in g.ParamsModel.model_fields:
                ann = g.ParamsModel.model_fields[field].annotation
                if val in get_args(ann):
                    params_auto: dict[str, Any] = {field: val}
                    per_lv: list[dict[str, Any]] | None = None
                    if g.ref == "flashtap.arrangement_maths":
                        from flashtap import rounds

                        params_auto["choices"] = 3
                        per_lv = [{"choices": lv.choices} for lv in rounds.TEMPLATES[mode].levels]
                    elif val in ("quick_dots", "quick_look"):
                        per_lv = [
                            {"exposure_ms": 3000, "peeks": 2},
                            {"exposure_ms": 2000, "peeks": 1},
                            {"exposure_ms": 2500, "peeks": 1},
                            {"exposure_ms": 1500, "peeks": 1},
                            {"exposure_ms": 1500, "peeks": 0},
                            {"exposure_ms": 1000, "peeks": 0},
                        ]
                    data_auto: dict[str, Any] | None = None
                    wording_auto: Wording | None = None
                    if g.ref == "flashtap.experiment":
                        data_auto = synthetic_experiment_data()
                        wording_auto = Wording(
                            prompt="Does {name} float?",
                            say="Does {name} float?",
                            success="Yes! {answer_name}.",
                            wrong="No.",
                        )
                    elif g.ref == "flashtap.colour_mix":
                        data_auto = synthetic_colour_mix_data()
                        wording_auto = Wording(
                            prompt="Make {colour}." if val == "mix_colours" else "{first_cap} and {second} make?",
                            say="Make {colour}." if val == "mix_colours" else "{first_cap} and {second} make?",
                            success="Yes! {colour}.",
                            wrong="No.",
                        )
                    elif g.ref == "flashtap.fraction_shape":
                        params_auto["parts"] = 4 if "quarter" in val else 2
                    elif val == "sounds":
                        wording_auto = Wording(
                            prompt="Find the sound.", say="Find the sound.", success="Yes!", wrong="No."
                        )
                    elif val == "counting":
                        wording_auto = Wording(
                            prompt="How many?", say="How many are there?", success="Yes!", wrong="No."
                        )
                    return synthetic_mode_template(
                        mode,
                        g.ref,
                        params=params_auto,
                        data=data_auto,
                        wording=wording_auto,
                        per_level_params=per_lv,
                    )
    raise ValueError(f"No synthetic template mapping for mode {mode!r}")


def scoped_legacy_modes() -> list[Mode]:
    """Modes covered by synthetic unit fixtures (excludes `MIXED` and DB-overlay-derived `lesson_*` modes)."""
    return [m for m in Mode if m is not Mode.MIXED and not m.value.startswith("lesson_")]


def synthetic_templates_for_modes(modes: Iterable[Mode]) -> dict[str, RoundTemplate]:
    """Return synthetic `RoundTemplate`s keyed by `Mode.value` for the requested modes."""
    return {
        m.value: _synthetic_spec_for_mode(m) for m in modes if m is not Mode.MIXED and m is not Mode.TAP_BEAT
    }  # retired: no generator


__all__ = [
    "SYNTHETIC_LESSON_IDS",
    "SYNTHETIC_STORY_IDS",
    "run_generator",
    "seed_synthetic_db",
    "synthetic_colour_mix_data",
    "synthetic_experiment_data",
    "synthetic_legacy_mode_templates",
    "synthetic_lesson_overlays",
    "synthetic_lesson_templates_all_kinds",
    "synthetic_mode_template",
    "synthetic_science_data",
    "synthetic_story_overlays",
    "synthetic_story_templates_all_kinds",
    "synthetic_template",
    "synthetic_templates_for_all_generators",
    "synthetic_templates_for_modes",
]

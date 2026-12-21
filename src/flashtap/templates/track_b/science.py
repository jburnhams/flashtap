"""Track B reusable science classification generator and 9 native templates for zero-round early science skills.

Every picture name is a verified descriptive `strata-etch` asset present in both `catalogue_assets()` and Etch's live
manifest (zero `noto:`/`lucide:` leaks). For `science.biology.plant_parts`, verified concept illustrations are used
today; a future `diagram:plant-parts` Etch `PictureSpec` can drop in as an upgrade once authored in `strata-etch`.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltOption,
    BuiltRound,
    CurriculumSpec,
    EmptyModel,
    GeneratorSpec,
    IconRef,
    InputBinding,
    ManualChoices,
    MechanicsSpec,
    RoundTemplate,
    SchedulingSpec,
    SkillLink,
    Step,
    StimulusSpec,
    VerificationContext,
    Wording,
)


class ScienceItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    picture: str = Field(min_length=1)
    category: str = Field(min_length=1)
    fact: str = Field(min_length=1)
    trap: str | None = None


class ScienceCategoryPrompt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    category: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    say: str = ""


class ScienceClassifyData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: tuple[ScienceItem, ...] = Field(min_length=4, max_length=200)
    prompts: tuple[ScienceCategoryPrompt, ...] = Field(min_length=2, max_length=50)


class ScienceClassifyParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    categories: tuple[str, ...] = ()
    include_traps: bool = True
    mode: Literal["pick"] = "pick"


class ScienceClassifyGenerator:
    """Data-driven science classification generator (`flashtap.science_classify@1`)."""

    ref = "flashtap.science_classify"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return ScienceClassifyParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return ScienceClassifyData

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset({"category", "label"})

    def picture_refs(self, params: BaseModel, data: BaseModel) -> list[str]:
        del params
        d = cast("ScienceClassifyData", data)
        return [it.picture for it in d.items]

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del step
        p = cast("ScienceClassifyParams", params)
        d = cast("ScienceClassifyData", data)
        allowed = set(p.categories) if p.categories else {pr.category for pr in d.prompts}
        return sum(1 for it in d.items if it.category in allowed)

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, wording
        p = cast("ScienceClassifyParams", params)
        d = cast("ScienceClassifyData", data)
        allowed = set(p.categories) if p.categories else {pr.category for pr in d.prompts}
        eligible_prompts = [pr for pr in d.prompts if pr.category in allowed]
        chosen_prompt = rng.choice(eligible_prompts)
        targets: list[ScienceItem] = []
        trap_items: list[ScienceItem] = []
        plain_items: list[ScienceItem] = []
        for it in d.items:
            if it.category == chosen_prompt.category:
                targets.append(it)
            elif it.trap is not None:
                if p.include_traps:
                    trap_items.append(it)
            else:
                plain_items.append(it)
        answer = rng.choice(targets)
        n = step.choices or 3
        rng.shuffle(trap_items)
        rng.shuffle(plain_items)
        ordered_wrongs = trap_items + plain_items
        # Guarantee trap items surface regularly across sweeps while keeping distractors varied.
        if trap_items and rng.random() < 0.7:
            wrongs = [trap_items[0], *plain_items[: n - 2]]
            if len(wrongs) < n - 1:
                wrongs.extend(trap_items[1 : n - 1 - len(wrongs) + 1])
        else:
            pool = list(ordered_wrongs)
            rng.shuffle(pool)
            wrongs = pool[: n - 1]
        opts: list[BuiltOption] = [
            BuiltOption(
                id=answer.id,
                label=answer.label,
                word=answer.label,
                picture=answer.picture,
                correct=True,
                feedback=f"Yes! {answer.fact}",
            )
        ]
        distractors: dict[str, str] = {}
        for w in wrongs:
            reason = w.trap or f"wrong_{chosen_prompt.category}"
            distractors[w.id] = reason
            opts.append(
                BuiltOption(
                    id=w.id,
                    label=w.label,
                    word=w.label,
                    picture=w.picture,
                    correct=False,
                    feedback=f"Not quite. {w.fact}",
                    distractor=reason,
                )
            )
        rng.shuffle(opts)
        return BuiltRound(
            prompt=chosen_prompt.prompt,
            say=chosen_prompt.say or chosen_prompt.prompt,
            options=tuple(opts),
            answer=answer.id,
            stimulus={"kind": "science_cards", "category": chosen_prompt.category},
            key={"option": answer.id, "distractors": distractors},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        raw = response.get("option_id")
        if raw is None:
            raw = response.get("option")
        chosen = None if raw is None else str(raw)
        if chosen is not None and chosen == key.get("option"):
            return Verdict(True, 1.0)
        distractors = cast("Mapping[str, str]", key.get("distractors", {}))
        return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


def _science_template(
    tid: str,
    title: str,
    description: str,
    icon: str,
    skill: str,
    data: dict[str, Any],
    steps: tuple[Step, ...],
    *,
    misconceptions: tuple[str, ...] = (),
) -> RoundTemplate:
    return RoundTemplate(
        schema_version=1,
        id=tid,
        role="practice",
        title=title,
        description=description,
        icon=IconRef(picture=icon, look="early"),
        area="science",
        curriculum=CurriculumSpec(
            skills=(SkillLink(skill=skill, role="primary"),),
            misconceptions=misconceptions,
        ),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(stage="science_cards", prompt_modality="spoken_and_text"),
            interaction="select_one",
            scoring="option_match",
            option_renderer="picture_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.science_classify", version=1, params={}, data=data),
        wording=Wording(prompt="Tap the best match."),
        steps=steps,
        scheduling=SchedulingSpec(manual_choices=ManualChoices(min=2, max=4)),
    )


def build_science_templates() -> tuple[RoundTemplate, ...]:
    """Return all nine Track B early-science templates covering every zero-round science skill in `bundle.json`."""
    plant_parts = _science_template(
        "science_plant_parts",
        "Parts of a plant",
        "Identify roots, leaves, flowers, and trees (seedling/growth illustrations until diagram:plant-parts lands).",
        "potted-plant",
        "science.biology.plant_parts",
        {
            "items": [
                {
                    "id": "root_veg",
                    "label": "root",
                    "picture": "root-vegetable",
                    "category": "root",
                    "fact": "Roots grow underground and drink water.",
                },
                {
                    "id": "ginger_root",
                    "label": "ginger root",
                    "picture": "ginger-root",
                    "category": "root",
                    "fact": "A root anchors the plant in soil.",
                },
                {
                    "id": "white_flower",
                    "label": "white flower",
                    "picture": "white-flower",
                    "category": "flower",
                    "fact": "Flowers make seeds for new plants.",
                },
                {
                    "id": "sunflower",
                    "label": "sunflower",
                    "picture": "sunflower",
                    "category": "flower",
                    "fact": "A sunflower head is a bright flower.",
                },
                {
                    "id": "tulip",
                    "label": "tulip",
                    "picture": "tulip",
                    "category": "flower",
                    "fact": "A tulip has colourful petals.",
                },
                {
                    "id": "maple_leaf",
                    "label": "maple leaf",
                    "picture": "maple-leaf",
                    "category": "leaf",
                    "fact": "Leaves catch sunlight to make food.",
                },
                {
                    "id": "fallen_leaf",
                    "label": "fallen leaf",
                    "picture": "fallen-leaf",
                    "category": "leaf",
                    "fact": "A leaf grows out from the stem or branch.",
                },
                {
                    "id": "oak_tree",
                    "label": "tree",
                    "picture": "deciduous-tree",
                    "category": "tree",
                    "fact": "A tree is a tall plant with a trunk and leaves.",
                },
                {
                    "id": "evergreen",
                    "label": "evergreen tree",
                    "picture": "evergreen-tree",
                    "category": "tree",
                    "fact": "An evergreen tree keeps its leaves all year.",
                },
                {
                    "id": "seedling",
                    "label": "seedling",
                    "picture": "seedling",
                    "category": "shoot",
                    "fact": "A seedling is a tiny young plant starting to grow.",
                },
            ],
            "prompts": [
                {"category": "root", "prompt": "Which picture shows a root?"},
                {"category": "flower", "prompt": "Which picture shows a flower?"},
                {"category": "leaf", "prompt": "Which picture shows a leaf?"},
                {"category": "tree", "prompt": "Which picture shows a whole tree?"},
            ],
        },
        (
            Step(
                label="2 choices: root, flower, leaf",
                scaffolding="supported",
                choices=2,
                params={"categories": ["root", "flower", "leaf"]},
            ),
            Step(
                label="3 choices: root, flower, leaf, tree",
                scaffolding="independent",
                choices=3,
                params={"categories": ["root", "flower", "leaf", "tree"]},
            ),
            Step(
                label="4 choices: all plant parts",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["root", "flower", "leaf", "tree"]},
            ),
        ),
    )

    living_or_not = _science_template(
        "science_living_or_not",
        "Living, dead, or never alive",
        "Sort living things from things that were once alive and things that were never alive (including fire trap).",
        "frog",
        "science.biology.living_dead_never_alive",
        {
            "items": [
                {
                    "id": "dog",
                    "label": "dog",
                    "picture": "dog",
                    "category": "living",
                    "fact": "A dog grows, moves, breathes, and eats.",
                },
                {
                    "id": "cat",
                    "label": "cat",
                    "picture": "cat",
                    "category": "living",
                    "fact": "A cat is a living animal.",
                },
                {
                    "id": "plant",
                    "label": "potted plant",
                    "picture": "potted-plant",
                    "category": "living",
                    "fact": "A growing plant is alive.",
                },
                {
                    "id": "frog",
                    "label": "frog",
                    "picture": "frog",
                    "category": "living",
                    "fact": "A frog is a living amphibian.",
                },
                {
                    "id": "butterfly",
                    "label": "butterfly",
                    "picture": "butterfly",
                    "category": "living",
                    "fact": "A butterfly is alive.",
                },
                {
                    "id": "fallen_leaf",
                    "label": "fallen leaf",
                    "picture": "fallen-leaf",
                    "category": "dead",
                    "fact": "A fallen leaf was once part of a living tree.",
                },
                {
                    "id": "wood",
                    "label": "wood",
                    "picture": "wood",
                    "category": "dead",
                    "fact": "Wood came from a tree that was once alive.",
                },
                {
                    "id": "apple",
                    "label": "apple",
                    "picture": "red-apple",
                    "category": "dead",
                    "fact": "A picked apple grew on a living tree.",
                },
                {
                    "id": "rock",
                    "label": "rock",
                    "picture": "rock",
                    "category": "never",
                    "fact": "A rock has never been alive.",
                },
                {
                    "id": "brick",
                    "label": "brick",
                    "picture": "brick",
                    "category": "never",
                    "fact": "A brick has never been alive.",
                },
                {
                    "id": "glass",
                    "label": "glass",
                    "picture": "tumbler-glass",
                    "category": "never",
                    "fact": "Glass has never been alive.",
                },
                {
                    "id": "key",
                    "label": "key",
                    "picture": "key",
                    "category": "never",
                    "fact": "A metal key has never been alive.",
                },
                {
                    "id": "fire",
                    "label": "fire",
                    "picture": "fire",
                    "category": "never",
                    "fact": "Fire moves and feels hot, but fire is NOT alive.",
                    "trap": "misc.science.fire_is_alive",
                },
            ],
            "prompts": [
                {"category": "living", "prompt": "Which one is living?"},
                {"category": "dead", "prompt": "Which one was once alive?"},
                {"category": "never", "prompt": "Which one has never been alive?"},
            ],
        },
        (
            Step(
                label="2 choices: living vs never alive",
                scaffolding="supported",
                choices=2,
                params={"categories": ["living", "never"], "include_traps": False},
            ),
            Step(
                label="3 choices with fire trap",
                scaffolding="independent",
                choices=3,
                params={"categories": ["living", "dead", "never"], "include_traps": True},
                traps=("misc.science.fire_is_alive",),
            ),
            Step(
                label="4 choices with fire trap",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["living", "dead", "never"], "include_traps": True},
                traps=("misc.science.fire_is_alive",),
            ),
        ),
        misconceptions=("misc.science.fire_is_alive",),
    )

    animal_needs = _science_template(
        "science_animal_needs",
        "What animals need to survive",
        "Spot water and food that animals need versus everyday objects they do not need to stay alive.",
        "dog",
        "science.biology.animal_food_water",
        {
            "items": [
                {
                    "id": "water",
                    "label": "water",
                    "picture": "droplet",
                    "category": "need",
                    "fact": "Animals need clean water to survive.",
                },
                {
                    "id": "apple",
                    "label": "apple",
                    "picture": "red-apple",
                    "category": "need",
                    "fact": "Food like fruit gives animals energy.",
                },
                {
                    "id": "carrot",
                    "label": "carrot",
                    "picture": "carrot",
                    "category": "need",
                    "fact": "Rabbits and other animals need food to grow.",
                },
                {
                    "id": "milk",
                    "label": "milk",
                    "picture": "glass-of-milk",
                    "category": "need",
                    "fact": "Young mammals drink milk for food and water.",
                },
                {
                    "id": "bread",
                    "label": "bread",
                    "picture": "bread",
                    "category": "need",
                    "fact": "Food gives living things energy.",
                },
                {
                    "id": "brick",
                    "label": "brick",
                    "picture": "brick",
                    "category": "not_need",
                    "fact": "Animals cannot eat a brick.",
                },
                {
                    "id": "rock",
                    "label": "rock",
                    "picture": "rock",
                    "category": "not_need",
                    "fact": "A rock is not food or water.",
                },
                {
                    "id": "key",
                    "label": "key",
                    "picture": "key",
                    "category": "not_need",
                    "fact": "A key does not keep an animal alive.",
                },
                {
                    "id": "crown",
                    "label": "crown",
                    "picture": "crown",
                    "category": "not_need",
                    "fact": "A crown is not needed to stay alive.",
                },
                {
                    "id": "scissors",
                    "label": "scissors",
                    "picture": "scissors",
                    "category": "not_need",
                    "fact": "Animals do not need scissors to survive.",
                },
            ],
            "prompts": [
                {"category": "need", "prompt": "Which one does an animal need to stay alive?"},
                {"category": "not_need", "prompt": "Which one is NOT food or water for an animal?"},
            ],
        },
        (
            Step(label="2 choices: need", scaffolding="supported", choices=2, params={"categories": ["need"]}),
            Step(
                label="3 choices: need vs not need",
                scaffolding="independent",
                choices=3,
                params={"categories": ["need", "not_need"]},
            ),
            Step(
                label="4 choices: need vs not need",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["need", "not_need"]},
            ),
        ),
    )

    plant_needs = _science_template(
        "science_plant_needs",
        "What plants need to grow",
        "Recognise that plants need water and light to grow healthy and strong.",
        "sun",
        "science.biology.plants_need_water_light",
        {
            "items": [
                {
                    "id": "sun",
                    "label": "sunlight",
                    "picture": "sun",
                    "category": "need",
                    "fact": "Plants need light from the sun to make food.",
                },
                {
                    "id": "water",
                    "label": "water",
                    "picture": "droplet",
                    "category": "need",
                    "fact": "Plants drink water through their roots.",
                },
                {
                    "id": "rain",
                    "label": "rain",
                    "picture": "cloud-with-rain",
                    "category": "need",
                    "fact": "Rain gives outdoor plants the water they need.",
                },
                {
                    "id": "lamp",
                    "label": "light bulb",
                    "picture": "light-bulb",
                    "category": "need",
                    "fact": "Bright light helps indoor plants grow.",
                },
                {
                    "id": "brick",
                    "label": "brick",
                    "picture": "brick",
                    "category": "not_need",
                    "fact": "A plant does not need a brick to grow.",
                },
                {
                    "id": "drum",
                    "label": "drum",
                    "picture": "drum",
                    "category": "not_need",
                    "fact": "Music from a drum does not feed a plant.",
                },
                {
                    "id": "coin",
                    "label": "coin",
                    "picture": "coin",
                    "category": "not_need",
                    "fact": "A coin cannot replace water or light.",
                },
                {
                    "id": "key",
                    "label": "key",
                    "picture": "key",
                    "category": "not_need",
                    "fact": "A key does not help a plant grow.",
                },
                {
                    "id": "bell",
                    "label": "bell",
                    "picture": "bell",
                    "category": "not_need",
                    "fact": "A bell does not give water or light.",
                },
            ],
            "prompts": [
                {"category": "need", "prompt": "Which one does a plant need to grow?"},
                {"category": "not_need", "prompt": "Which one does a plant NOT need to grow?"},
            ],
        },
        (
            Step(label="2 choices: plant needs", scaffolding="supported", choices=2, params={"categories": ["need"]}),
            Step(
                label="3 choices: need vs not need",
                scaffolding="independent",
                choices=3,
                params={"categories": ["need", "not_need"]},
            ),
            Step(
                label="4 choices: need vs not need",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["need", "not_need"]},
            ),
        ),
    )

    body_senses = _science_template(
        "science_body_senses",
        "The five senses",
        "Match everyday objects to hearing, sight, smell, taste, and touch.",
        "bell",
        "science.biology.human_body_and_senses",
        {
            "items": [
                {
                    "id": "bell",
                    "label": "bell",
                    "picture": "bell",
                    "category": "hearing",
                    "fact": "You hear a bell ring with your ears.",
                },
                {
                    "id": "drum",
                    "label": "drum",
                    "picture": "drum",
                    "category": "hearing",
                    "fact": "You hear a drum beat with your ears.",
                },
                {
                    "id": "speaker",
                    "label": "speaker",
                    "picture": "speaker-high-volume",
                    "category": "hearing",
                    "fact": "Sound comes from a speaker to your ears.",
                },
                {
                    "id": "rainbow",
                    "label": "rainbow",
                    "picture": "rainbow",
                    "category": "sight",
                    "fact": "You see a rainbow's colours with your eyes.",
                },
                {
                    "id": "mag",
                    "label": "magnifying glass",
                    "picture": "magnifying-glass-tilted-left",
                    "category": "sight",
                    "fact": "A magnifying glass helps your eyes see tiny details.",
                },
                {
                    "id": "rose",
                    "label": "rose",
                    "picture": "rose",
                    "category": "smell",
                    "fact": "You smell a flower with your nose.",
                },
                {
                    "id": "flower",
                    "label": "flower",
                    "picture": "white-flower",
                    "category": "smell",
                    "fact": "Flowers have a scent you smell with your nose.",
                },
                {
                    "id": "apple",
                    "label": "apple",
                    "picture": "red-apple",
                    "category": "taste",
                    "fact": "You taste food with your tongue.",
                },
                {
                    "id": "cheese",
                    "label": "cheese",
                    "picture": "cheese-wedge",
                    "category": "taste",
                    "fact": "You taste cheese with your mouth and tongue.",
                },
                {
                    "id": "banana",
                    "label": "banana",
                    "picture": "banana",
                    "category": "taste",
                    "fact": "You taste a sweet banana with your tongue.",
                },
                {
                    "id": "ice",
                    "label": "ice",
                    "picture": "ice",
                    "category": "touch",
                    "fact": "You feel cold ice with your skin and hands.",
                },
                {
                    "id": "cactus",
                    "label": "cactus",
                    "picture": "cactus",
                    "category": "touch",
                    "fact": "You would feel prickly spines by touch — be careful!",
                },
            ],
            "prompts": [
                {"category": "hearing", "prompt": "Which one do you listen to with your ears?"},
                {"category": "sight", "prompt": "Which one goes with your sense of sight?"},
                {"category": "smell", "prompt": "Which one do you smell with your nose?"},
                {"category": "taste", "prompt": "Which one do you taste with your tongue?"},
                {"category": "touch", "prompt": "Which one feels cold or prickly when you touch it?"},
            ],
        },
        (
            Step(
                label="2 choices: hearing, sight, taste",
                scaffolding="supported",
                choices=2,
                params={"categories": ["hearing", "sight", "taste"]},
            ),
            Step(
                label="3 choices: all five senses",
                scaffolding="independent",
                choices=3,
                params={"categories": ["hearing", "sight", "smell", "taste", "touch"]},
            ),
            Step(
                label="4 choices: all five senses",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["hearing", "sight", "smell", "taste", "touch"]},
            ),
        ),
    )

    materials = _science_template(
        "science_everyday_materials",
        "Everyday materials",
        "Name wood, glass, metal, rock, brick, paper, and fabric from familiar objects.",
        "wood",
        "science.materials.name_everyday_materials",
        {
            "items": [
                {
                    "id": "wood",
                    "label": "wood",
                    "picture": "wood",
                    "category": "wood",
                    "fact": "Wood comes from trees.",
                },
                {
                    "id": "rock",
                    "label": "rock",
                    "picture": "rock",
                    "category": "rock",
                    "fact": "Rock is hard and natural.",
                },
                {
                    "id": "brick",
                    "label": "brick",
                    "picture": "brick",
                    "category": "rock",
                    "fact": "Bricks are hard blocks used for building walls.",
                },
                {
                    "id": "glass",
                    "label": "glass",
                    "picture": "tumbler-glass",
                    "category": "glass",
                    "fact": "Glass is clear and can break if dropped.",
                },
                {
                    "id": "paper",
                    "label": "paper",
                    "picture": "roll-of-paper",
                    "category": "paper",
                    "fact": "Paper is thin, light, and easy to fold.",
                },
                {
                    "id": "key",
                    "label": "key",
                    "picture": "key",
                    "category": "metal",
                    "fact": "Keys are made of strong metal.",
                },
                {
                    "id": "scissors",
                    "label": "scissors",
                    "picture": "scissors",
                    "category": "metal",
                    "fact": "The blades of scissors are metal.",
                },
                {
                    "id": "spoon",
                    "label": "spoon",
                    "picture": "spoon",
                    "category": "metal",
                    "fact": "Many spoons are made of metal.",
                },
                {
                    "id": "coin",
                    "label": "coin",
                    "picture": "coin",
                    "category": "metal",
                    "fact": "Coins are made of shiny metal.",
                },
                {
                    "id": "coat",
                    "label": "coat",
                    "picture": "coat",
                    "category": "fabric",
                    "fact": "A coat is made of soft fabric to keep you warm.",
                },
                {
                    "id": "scarf",
                    "label": "scarf",
                    "picture": "scarf",
                    "category": "fabric",
                    "fact": "A scarf is woven or knitted fabric.",
                },
                {
                    "id": "gloves",
                    "label": "gloves",
                    "picture": "gloves",
                    "category": "fabric",
                    "fact": "Warm gloves are made of fabric or wool.",
                },
            ],
            "prompts": [
                {"category": "wood", "prompt": "Which one is made of wood?"},
                {"category": "glass", "prompt": "Which one is made of glass?"},
                {"category": "metal", "prompt": "Which one is made of metal?"},
                {"category": "paper", "prompt": "Which one is made of paper?"},
                {"category": "fabric", "prompt": "Which one is made of fabric?"},
                {"category": "rock", "prompt": "Which one is rock or brick?"},
            ],
        },
        (
            Step(
                label="2 choices: wood, glass, metal",
                scaffolding="supported",
                choices=2,
                params={"categories": ["wood", "glass", "metal"]},
            ),
            Step(
                label="3 choices: add paper and fabric",
                scaffolding="independent",
                choices=3,
                params={"categories": ["wood", "glass", "metal", "paper", "fabric"]},
            ),
            Step(
                label="4 choices: all everyday materials",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["wood", "glass", "metal", "paper", "fabric", "rock"]},
            ),
        ),
    )

    push_pull = _science_template(
        "science_push_or_pull",
        "Push or pull",
        "Decide whether everyday objects are usually moved by a push or a pull.",
        "shopping-cart",
        "science.forces.early_push_pull",
        {
            "items": [
                {
                    "id": "cart",
                    "label": "shopping cart",
                    "picture": "shopping-cart",
                    "category": "push",
                    "fact": "You push a shopping cart ahead of you.",
                },
                {
                    "id": "ball",
                    "label": "football",
                    "picture": "soccer-ball",
                    "category": "push",
                    "fact": "A kick pushes a ball away from you.",
                },
                {
                    "id": "slide",
                    "label": "slide",
                    "picture": "playground-slide",
                    "category": "push",
                    "fact": "You push off at the top of a slide.",
                },
                {
                    "id": "bike",
                    "label": "bicycle",
                    "picture": "bicycle",
                    "category": "push",
                    "fact": "Your feet push down on bicycle pedals.",
                },
                {
                    "id": "sled",
                    "label": "sled",
                    "picture": "sled",
                    "category": "pull",
                    "fact": "You pull a sled along by its rope.",
                },
                {
                    "id": "kite",
                    "label": "kite",
                    "picture": "kite",
                    "category": "pull",
                    "fact": "You pull a kite string to hold it in the wind.",
                },
                {
                    "id": "magnet",
                    "label": "magnet",
                    "picture": "magnet",
                    "category": "pull",
                    "fact": "A magnet pulls iron and steel towards it.",
                },
                {
                    "id": "door",
                    "label": "door",
                    "picture": "door",
                    "category": "pull",
                    "fact": "You pull a door handle towards you to open it.",
                },
            ],
            "prompts": [
                {"category": "push", "prompt": "Which one do you usually push away from you?"},
                {"category": "pull", "prompt": "Which one do you usually pull towards you?"},
            ],
        },
        (
            Step(
                label="2 choices: push vs pull",
                scaffolding="supported",
                choices=2,
                params={"categories": ["push", "pull"]},
            ),
            Step(
                label="3 choices: push vs pull",
                scaffolding="independent",
                choices=3,
                params={"categories": ["push", "pull"]},
            ),
            Step(
                label="4 choices: push vs pull",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["push", "pull"]},
            ),
        ),
    )

    light_sound = _science_template(
        "science_light_or_sound",
        "Light sources and sound sources",
        "Tell things that give out light from things that make sound.",
        "light-bulb",
        "science.forces.light_and_sound_early",
        {
            "items": [
                {
                    "id": "sun",
                    "label": "sun",
                    "picture": "sun",
                    "category": "light",
                    "fact": "The sun is our biggest source of light.",
                },
                {
                    "id": "bulb",
                    "label": "light bulb",
                    "picture": "light-bulb",
                    "category": "light",
                    "fact": "A switched-on bulb gives out light.",
                },
                {
                    "id": "torch",
                    "label": "torch",
                    "picture": "flashlight",
                    "category": "light",
                    "fact": "A torch shines a beam of light in the dark.",
                },
                {
                    "id": "candle",
                    "label": "candle",
                    "picture": "candle",
                    "category": "light",
                    "fact": "A lit candle gives out light.",
                },
                {
                    "id": "lamp",
                    "label": "lamp",
                    "picture": "diya-lamp",
                    "category": "light",
                    "fact": "A lit lamp shines light.",
                },
                {
                    "id": "drum",
                    "label": "drum",
                    "picture": "drum",
                    "category": "sound",
                    "fact": "Beating a drum makes a loud sound.",
                },
                {
                    "id": "bell",
                    "label": "bell",
                    "picture": "bell",
                    "category": "sound",
                    "fact": "A bell rings to make sound.",
                },
                {
                    "id": "trumpet",
                    "label": "trumpet",
                    "picture": "trumpet",
                    "category": "sound",
                    "fact": "Blowing a trumpet makes musical sound.",
                },
                {
                    "id": "guitar",
                    "label": "guitar",
                    "picture": "guitar",
                    "category": "sound",
                    "fact": "Plucking guitar strings makes sound.",
                },
                {
                    "id": "chime",
                    "label": "wind chime",
                    "picture": "wind-chime",
                    "category": "sound",
                    "fact": "The wind makes a chime ring softly.",
                },
            ],
            "prompts": [
                {"category": "light", "prompt": "Which one gives out light?"},
                {"category": "sound", "prompt": "Which one makes sound?"},
            ],
        },
        (
            Step(
                label="2 choices: light vs sound",
                scaffolding="supported",
                choices=2,
                params={"categories": ["light", "sound"]},
            ),
            Step(
                label="3 choices: light vs sound",
                scaffolding="independent",
                choices=3,
                params={"categories": ["light", "sound"]},
            ),
            Step(
                label="4 choices: light vs sound",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["light", "sound"]},
            ),
        ),
    )

    weather = _science_template(
        "science_weather_observe",
        "Observe the weather",
        "Name sunny, rainy, snowy, windy, cloudy, stormy, and rainbow weather.",
        "sun-behind-cloud",
        "science.earth.weather_observation",
        {
            "items": [
                {
                    "id": "sunny",
                    "label": "sunny",
                    "picture": "sun",
                    "category": "sunny",
                    "fact": "Bright sunshine means sunny weather.",
                },
                {
                    "id": "rainy",
                    "label": "rainy",
                    "picture": "cloud-with-rain",
                    "category": "rainy",
                    "fact": "Water falling from clouds is rain.",
                },
                {
                    "id": "snowy",
                    "label": "snowy",
                    "picture": "cloud-with-snow",
                    "category": "snowy",
                    "fact": "When it is very cold, clouds drop snow.",
                },
                {
                    "id": "windy",
                    "label": "windy",
                    "picture": "wind-face",
                    "category": "windy",
                    "fact": "Moving air outside is called wind.",
                },
                {
                    "id": "stormy",
                    "label": "stormy",
                    "picture": "cloud-with-lightning",
                    "category": "stormy",
                    "fact": "Lightning and thunder mean a storm.",
                },
                {
                    "id": "cloudy",
                    "label": "cloudy",
                    "picture": "cloud",
                    "category": "cloudy",
                    "fact": "Clouds cover the sky on a cloudy day.",
                },
                {
                    "id": "partly",
                    "label": "partly cloudy",
                    "picture": "sun-behind-cloud",
                    "category": "cloudy",
                    "fact": "Some sun and some clouds means partly cloudy.",
                },
                {
                    "id": "rainbow",
                    "label": "rainbow",
                    "picture": "rainbow",
                    "category": "rainbow",
                    "fact": "A rainbow appears when sunlight shines through rain.",
                },
            ],
            "prompts": [
                {"category": "sunny", "prompt": "Which picture shows sunny weather?"},
                {"category": "rainy", "prompt": "Which picture shows rainy weather?"},
                {"category": "snowy", "prompt": "Which picture shows snowy weather?"},
                {"category": "windy", "prompt": "Which picture shows windy weather?"},
                {"category": "stormy", "prompt": "Which picture shows stormy weather?"},
                {"category": "cloudy", "prompt": "Which picture shows cloudy weather?"},
                {"category": "rainbow", "prompt": "Which picture shows a rainbow?"},
            ],
        },
        (
            Step(
                label="2 choices: sunny, rainy, snowy",
                scaffolding="supported",
                choices=2,
                params={"categories": ["sunny", "rainy", "snowy"]},
            ),
            Step(
                label="3 choices: add windy and cloudy",
                scaffolding="independent",
                choices=3,
                params={"categories": ["sunny", "rainy", "snowy", "windy", "cloudy"]},
            ),
            Step(
                label="4 choices: all weather types",
                scaffolding="stretch",
                choices=4,
                params={"categories": ["sunny", "rainy", "snowy", "windy", "stormy", "cloudy", "rainbow"]},
            ),
        ),
    )

    return (
        plant_parts,
        living_or_not,
        animal_needs,
        plant_needs,
        body_senses,
        materials,
        push_pull,
        light_sound,
        weather,
    )

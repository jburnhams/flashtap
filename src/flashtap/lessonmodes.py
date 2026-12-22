"""The frozen names of the legacy lesson kinds (0.106.0, docs/lessons.md): one kind of round per (round type, skill)
matching `policy.LESSON_SKILLS_AT[58]`, kept frozen so `Mode.LESSON_*` and historical `utility@58..61` replay stay
intact now that real lesson overlays live exclusively in the database / release bundles.

Standard library only, because `mechanics.Mode` (an enum, whose members must exist when the class is made) reads the
names from here before anything else of Flashtap can be imported.
"""

from functools import cache

#: The round types a lesson feeds, in the order they are offered: which did the lesson say, true or not, the missing word, and
#: a claim shown by a new example (the held-out one: the same skill asked of something the lesson never said).
KINDS: tuple[str, ...] = ("detail", "truefalse", "gap", "new")

#: Frozen legacy lesson skills matching `policy.LESSON_SKILLS_AT[58]` (no pack TOML read).
FROZEN_SKILLS: tuple[str, ...] = (
    "science.biology.animal_food_water",
    "science.biology.common_plants_and_structure",
    "science.biology.explore_senses",
    "science.biology.human_body_and_senses",
    "science.biology.living_dead_never_alive",
    "science.biology.plant_parts",
    "science.biology.plants_need_water_light",
    "science.earth.seasons",
    "science.earth.weather_observation",
    "science.eyfs.contrasting_environments_changes",
    "science.forces.early_push_pull",
    "science.forces.light_and_sound_early",
    "science.materials.name_everyday_materials",
    "science.materials.properties",
)


@cache
def skills() -> tuple[str, ...]:
    """The frozen legacy lesson skills, sorted."""
    return FROZEN_SKILLS


def value(kind: str, skill: str) -> str:
    """The kind's id in a round, a request and the log: `lesson_detail_science_biology_plant_parts`."""
    return f"lesson_{kind}_{skill.replace('.', '_')}"


def members() -> list[tuple[str, str]]:
    """(`Mode` member name, value) of every lesson kind, skill by skill."""
    return [(value(k, s).upper(), value(k, s)) for s in skills() for k in KINDS]


def add_members(namespace: dict[str, object]) -> None:
    """Put the lesson kinds into an enum's class body (`mechanics.Mode`), given its `locals()`; a function, so the loop's names do
    not become members."""
    for name, val in members():
        namespace[name] = val

"""Find it on the map (0.98.0, docs/maps.md): a map drawn from a pack's regions (`[[maps]]` in `packs/geography.toml`) and
a place to find; the learner taps the region. `geography.location.*` skills (band L1.2).

The regions are the picture and the answers at once, so a tap is the option chosen and nothing has to be kept in step
with a picture file: the web board draws them as strata-react's `Hotspots`, each region a button with its name for a
screen reader (the name is never drawn on the map, which would give the answer away). Every region is an option, in the
pack's order (the keyboard's Tab order); a wrong tap is told which place it was, and the right one is shown when the
round is missed. The place to find is the seed's pick, so a seed asks every region in turn over many rounds.
"""

import random

from flashtap import content
from flashtap.kinds import Body
from flashtap.mechanics import MapPicture, MapRegion, Mode, Option

# The kinds that read a map (the practice pair and their held-out forms): a round of one is made from its map's pack.
MODES = frozenset({Mode.FIND_COUNTRY, Mode.FIND_CONTINENT, Mode.WHICH_COUNTRY, Mode.WHICH_CONTINENT})


def find(map_id: str, rng: random.Random, choices: int) -> Body:
    m = content.load().maps[map_id]
    target = rng.choice(m.regions)
    return Body(
        prompt=f"Find {target.label} on the map.",
        say=f"Find {target.label} on the map.",
        map=MapPicture(
            title=m.title,
            aspect=m.aspect,
            regions=[MapRegion(id=g.id, label=g.label, points=[(x, y) for x, y in g.points]) for g in m.regions],
        ),
        options=[
            Option(
                id=g.id,
                picture=g.label,
                word=g.label,
                correct=g is target,
                feedback="Yes!" if g is target else f"No, that is {g.label}.",
                distractor="" if g is target else "other_place",
                reveal=target.label,
            )
            for g in m.regions
        ],
        answer=target.id,
    )


def country(rng: random.Random, choices: int) -> Body:
    return find("uk", rng, choices)


def continent(rng: random.Random, choices: int) -> Body:
    return find("world", rng, choices)


# The held-out second form (`Mode.WHICH_COUNTRY`, `Mode.WHICH_CONTINENT`): no map, the same knowledge asked as a word sort,
# so a learner who only learnt where the shapes sit is told apart from one who knows what the names are. Distractors are
# well-known places that are neither (Ireland is left out: it borders the UK and is a common muddle, not a fair wrong answer).
_ELSEWHERE = ("France", "Spain", "Canada", "Japan", "Brazil", "Egypt", "India", "Italy", "Mexico", "Kenya")


def _which(map_id: str, noun: str, others: tuple[str, ...], rng: random.Random, choices: int) -> Body:
    m = content.load().maps[map_id]
    target = rng.choice(m.regions)
    shown = [target.label, *rng.sample(others, max(1, min(choices, 4) - 1))]
    rng.shuffle(shown)
    return Body(
        prompt=f"Which of these is {noun}?",
        say=f"Which of these is {noun}?",
        options=[
            Option(
                id=target.id if w == target.label else w.lower().replace(" ", "_"),  # the answer keeps its region's id
                picture=w,
                word=w,
                correct=w == target.label,
                feedback="Yes!" if w == target.label else f"No, {w} is not {noun}.",
                distractor="" if w == target.label else "other_place",
                reveal=target.label,
            )
            for w in shown
        ],
        answer=target.id,
    )


def which_country(rng: random.Random, choices: int) -> Body:
    return _which("uk", "a country in the United Kingdom", _ELSEWHERE, rng, choices)


def which_continent(rng: random.Random, choices: int) -> Body:
    return _which("world", "a continent", _ELSEWHERE, rng, choices)

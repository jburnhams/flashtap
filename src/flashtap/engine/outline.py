"""The pathway laid out for a grown-up (`GET /api/v1/pathway`): every band in order, each practice kind in it with the
skill it assesses, what the engine waits on before offering it, the steps of difficulty a learner climbs and the kind
that checks the skill carries over. Nothing here is a second source of order: it reads `pathway.BANDS`, `policy.needs`
and the templates, so the page a teacher looks at can never disagree with what the engine does (the owner, 2026-12-01:
"the overall curriculum, how it all fits together with viewable example questions at every stage").

`learners_on` is the same pathway from one learner's side: the band `pathway.reached` opens for them and each skill's
reporting state, so a teacher can lay several learners over the one map.
"""

from collections.abc import Mapping

from strata_python.contracts import ApiModel

from flashtap import rounds
from flashtap.engine import pathway, policy
from flashtap.engine.model import SHAPE, Graph
from flashtap.mechanics import Mechanic, Mode

SHARE_PERCENT = round(pathway.SHARE * 100)  # the share of a band that opens the next, as the page says it


class Need(ApiModel):
    """A kind the engine waits on: its skill, and the kind that practises it."""

    mode: Mode
    name: str
    skill: str
    title: str


class Step(ApiModel):
    """One step of a kind's difficulty, in a grown-up's words."""

    level: int
    says: str


class Stop(ApiModel):
    """One practice kind on the pathway."""

    mode: Mode
    name: str
    description: str
    mechanic: Mechanic
    skill: str  # the skill it assesses (primary)
    title: str
    needs: list[Need]
    steps: list[Step]
    check: Mode | None  # the held-out kind that tests the skill carries over
    check_name: str | None


class Band(ApiModel):
    index: int
    title: str
    opens: str  # how the band opens, in words
    stops: list[Stop]


class Outline(ApiModel):
    bands: list[Band]


def _practice_of() -> dict[str, Mode]:
    """The practice kind each taught skill is assessed by (the first on the pathway, when two share one)."""
    out: dict[str, Mode] = {}
    for _, modes in pathway.BANDS:
        for m in modes:
            out.setdefault(SHAPE[m].primary, m)
    return out


def outline(g: Graph, titles: Mapping[str, str]) -> Outline:
    by_skill = _practice_of()
    bands: list[Band] = []
    for i, (title, modes) in enumerate(pathway.BANDS):
        stops: list[Stop] = []
        for m in modes:
            shape, t = SHAPE[m], rounds.TEMPLATES[m]
            check = rounds.TRANSFER.get(shape.primary)
            stops.append(
                Stop(
                    mode=m,
                    name=rounds.MODE_NAMES[m][0],
                    description=rounds.MODE_NAMES[m][1],
                    mechanic=shape.mechanic,
                    skill=shape.primary,
                    title=titles.get(shape.primary, shape.primary),
                    needs=[
                        Need(
                            mode=by_skill[s],
                            name=rounds.MODE_NAMES[by_skill[s]][0],
                            skill=s,
                            title=titles.get(s, s),
                        )
                        for s in sorted(policy.needs(shape, g))
                        if s in by_skill
                    ],
                    steps=[Step(level=n, says=lv.says) for n, lv in enumerate(t.levels)],
                    check=check,
                    check_name=rounds.MODE_NAMES[check][0] if check else None,
                )
            )
        opens = "From the start" if i == 0 else f"Opens once {SHARE_PERCENT}% of “{pathway.BANDS[i - 1][0]}” is shown"
        bands.append(Band(index=i, title=title, opens=opens, stops=stops))
    return Outline(bands=bands)

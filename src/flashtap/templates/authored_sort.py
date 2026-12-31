"""`flashtap.authored_sort`: the learner sorts a template's own things into its own named groups.

`fraction_measure_space`'s sort only knows colour, shape and length from the packs, so a skill that sorts by its own
property (flat and solid shapes, living and not, metal and wood) had no way to ask for it.
"""

from __future__ import annotations

import random
import re
from collections.abc import Mapping
from typing import Any, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Verdict
from strata_python.templates import (
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    EmptyModel,
    PooledParams,
    SampleResponses,
    Step,
    TrapResponse,
    VerificationContext,
    Wording,
    drawn,
)

from flashtap.english import plural_of
from flashtap.mechanics import Mechanic, Mode
from flashtap.templates.registry import picture_or_none
from flashtap.templates.worded import PLACEHOLDERS, worded

GROUPS = (2, 3)
MOST = 8  # things on one board
DEFAULT = 4


class AuthoredSortParams(PooledParams):
    """Things to put in named groups. Each round takes `choices` of them (4 when a step says none), some from every
    group, so give each group more than one round needs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    groups: dict[str, tuple[str, ...]] = Field(
        description="Each group's name, as said (`flat shapes`), and the things that belong in it: 2 or 3 groups."
    )
    pictures: dict[str, str] = Field(
        default_factory=dict,
        description="A picture drawn in place of a thing's words, by those words; every thing or none. Groups too, "
        "by name: all groups or none.",
    )
    question: str = Field(default="", max_length=200, description="The line printed and said.")
    why: str = Field(default="", max_length=200, description="Said after the sort is right.")
    hint: str = Field(default="", max_length=200, description="Said after a wrong sort: the property to look at.")

    @model_validator(mode="after")
    def _sorts(self) -> Self:
        if not GROUPS[0] <= len(self.groups) <= GROUPS[1] or not all(self.groups):
            raise ValueError(f"Give {GROUPS[0]} or {GROUPS[1]} named `groups`.")
        things = [t for items in self.groups.values() for t in items]
        if any(not items or "" in items for items in self.groups.values()) or len(set(things)) != len(things):
            raise ValueError("Every group needs things, and no thing may be empty or in two places.")
        for named, what in ((things, "thing"), (list(self.groups), "group")):
            given = [n for n in named if n in self.pictures]
            if given and len(given) != len(named):
                raise ValueError(f"`pictures` covers every {what} or none.")
        if stray := sorted(set(self.pictures) - set(things) - set(self.groups)):
            raise ValueError(f"`pictures` names nothing on the board: {', '.join(stray)}.")
        if bad := sorted(p for p in self.pictures.values() if picture_or_none(p) is None):
            raise ValueError(f"A picture is one name with its set, such as `noto:cat`: not {', '.join(bad)}.")
        return self


# Plurals no rule makes, matched at the end of a name so "snowman" and "snowmen" agree too.
_IRREGULAR = {
    "mouse": "mice", "goose": "geese", "foot": "feet", "tooth": "teeth", "man": "men", "child": "children",
    "person": "people", "leaf": "leaves", "loaf": "loaves", "knife": "knives", "wolf": "wolves", "scarf": "scarves",
    "shelf": "shelves", "half": "halves", "cactus": "cacti", "octopus": "octopi",
}  # fmt: skip


# Names that are everyday words too ("A solid can be picked up."): only "a can", "the cans" and the like mean the thing.
_ALSO_WORDS = frozenset({"can", "may", "will", "saw", "fly", "watch", "park", "left", "rose", "ring"})


def _names(line: str, thing: str) -> bool:
    """Whether `line` talks of `thing`, one or several."""
    forms = [thing, plural_of(thing), f"{thing}es"]
    forms += [thing[: -len(one)] + many for one, many in _IRREGULAR.items() if thing.lower().endswith(one)]
    lead = r"(?:a|an|the|this|that|one|each|every)\s+" if thing.lower() in _ALSO_WORDS else ""
    pattern = rf"(?<!\w){lead}(?:{'|'.join(map(re.escape, forms))})(?!\w)"
    if lead:  # its plural after a number or "and" is the thing as well
        pattern += rf"|(?<!\w){re.escape(plural_of(thing))}(?!\w)"
    return re.search(pattern, line, re.IGNORECASE) is not None


class AuthoredSortGenerator:
    ref = "flashtap.authored_sort"
    version = 1
    words_itself = True

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return AuthoredSortParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({Mechanic.SORT.value})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"arrangement_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return PLACEHOLDERS

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del ctx, data
        p = drawn(cast("AuthoredSortParams", params), rng)
        names = list(p.groups)
        held = sum(len(items) for items in p.groups.values())
        total = max(len(names), min(step.choices or DEFAULT, MOST, held))
        # One from every group, then the rest from whatever is left, so how many each holds is not the same each time.
        left = {n: rng.sample(p.groups[n], len(p.groups[n])) for n in names}
        taken = [(left[n].pop(), n) for n in names]
        spare = [(t, n) for n in names for t in left[n]]
        taken += rng.sample(spare, total - len(taken))
        # A line naming a thing not drawn is dropped. The draw itself must not lean towards named things: pieces are
        # `i0`, `i1`, ... by position, so a board already served would be marked against other things.
        drawn_things = {t for t, _ in taken}
        absent = [t for items in p.groups.values() for t in items if t not in drawn_things]
        why, hint = ("" if any(_names(line, t) for t in absent) else line for line in (p.why, p.hint))
        rng.shuffle(taken)
        pieces = {f"i{i}": (thing, f"g{names.index(n)}") for i, (thing, n) in enumerate(taken)}
        places = tuple(
            BuiltPlace(
                id=f"g{i}",
                label=n,
                word=n,
                picture=picture_or_none(p.pictures.get(n, "")),
                takes=tuple(k for k, (_, at) in pieces.items() if at == f"g{i}"),
                holds=sum(at == f"g{i}" for _, at in pieces.values()),
            )
            for i, n in enumerate(names)
        )
        expected = {k: at for k, (_, at) in pieces.items()}
        prompt = p.question or f"Sort them: {' or '.join(names)}."
        done = "Yes! They are all in the right groups." + (f" {why}" if why else "")
        stimulus: dict[str, Any] = {
            "mode": Mode.SORT_IN_TWO.value,
            "mechanic": Mechanic.SORT.value,
            "place_pictures": {plc.id: plc.picture or "" for plc in places},
        }
        if hint:
            stimulus["miss"] = hint
        built = BuiltRound(
            prompt=prompt,
            say=prompt,
            pieces=tuple(
                BuiltPiece(id=k, label=thing, word=thing, picture=picture_or_none(p.pictures.get(thing, "")))
                for k, (thing, _) in pieces.items()
            ),
            places=places,
            done_feedback=done,
            key={
                "kind": Mechanic.SORT.value,
                "expected_labels": expected,
                "texts": {k: thing for k, (thing, _) in pieces.items()},
                "place_ids": [plc.id for plc in places],
                "piece_ids": list(pieces),
            },
            stimulus=stimulus,
        )
        if "{prompt}" not in str(wording.prompt):
            wording = wording.model_copy(update={"prompt": "", "say": ""})
        return worded(built, wording)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        expected = cast("dict[str, str]", key["expected_labels"])
        placement = response.get("placement")
        if not isinstance(placement, Mapping):
            return Verdict(False, 0.0, reason="missing_placement")
        put = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", placement).items()}
        right = sum(put.get(k) == at for k, at in expected.items())
        ok = right == len(expected) and set(put) == set(expected)
        return Verdict(ok, right / len(expected), reason=None if ok else "wrong_group")

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        expected = cast("dict[str, str]", key["expected_labels"])
        ids = cast("list[str]", key["place_ids"])
        swapped = {k: ids[(ids.index(at) + 1) % len(ids)] for k, at in expected.items()}
        return SampleResponses(
            valid=({"placement": dict(expected)},),
            invalid=({"placement": {}},),
            traps=(TrapResponse(response={"placement": swapped}, misconception="wrong_group"),),
        )

    def expected_cardinality(self, params: BaseModel, data: BaseModel, step: Step) -> int | None:
        del params, data, step
        return None

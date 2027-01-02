"""Native template generators and builders for the Maps & Cycles family.

Migrates eight modes across two generators:
- `flashtap.hotspot_map@1`: `find_country`, `find_continent`, `which_country`, `which_continent`
- `flashtap.cycle_wheel@1`: `seasons_ring`, `life_ring`, `season_after`, `stage_after`
"""

from __future__ import annotations

import random
import re
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator
from strata_python.exercises import Polygon, Region, Verdict, check_cycle, check_hotspot
from strata_python.templates import (
    BuiltOption,
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    EmptyModel,
    Generator,
    SampleResponses,
    Step,
    VerificationContext,
    Wording,
)

from flashtap import content, etchmaps, rounds, snapshots
from flashtap.content.model import PackCycle, card_id
from flashtap.mechanics import MapPicture, MapPlace, MapRegion, MapSquares, Piece, Place, RingPicture, unsolved
from flashtap.templates.registry import picture_or_none
from flashtap.templates.seed import pack_skill
from flashtap.templates.worded import PLACEHOLDERS, worded

_ELSEWHERE: tuple[str, ...] = (
    "France",
    "Spain",
    "Canada",
    "Japan",
    "Brazil",
    "Egypt",
    "India",
    "Italy",
    "Mexico",
    "Kenya",
)
_ORDINALS: tuple[str, ...] = (
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
)


# The maps one place of can be coloured in to be named, and what each place is.
_NAMED = {"uk": "country", "oceans": "ocean", "uk-seas": "sea"}


# Where each place is, to finish "The North Sea is …": what a wrong tap is told, so the next one can be better.
_WHERE: dict[str, dict[str, str]] = {
    "uk": {
        "England": "the biggest part, in the south and east",
        "Scotland": "at the top",
        "Wales": "on the west side, next to England",
        "Northern Ireland": "across the sea, on the island of Ireland",
    },
    "uk-seas": {
        "Atlantic Ocean": "the big ocean out to the west",
        "English Channel": "between England and France",
        "Irish Sea": "between Ireland and Great Britain",
        "North Sea": "off the east coast",
    },
    "oceans": {
        "Arctic Ocean": "at the very top of the world",
        "Atlantic Ocean": "between America and Africa",
        "Indian Ocean": "below India",
        "Pacific Ocean": "the biggest, at both sides of this map",
        "Southern Ocean": "at the bottom, round Antarctica",
    },
    "world": {
        "Africa": "below Europe",
        "Antarctica": "along the very bottom",
        "Asia": "the biggest, to the right of Europe",
        "Europe": "above Africa",
        "North America": "at the top left",
        "Oceania": "at the bottom right",
        "South America": "below North America",
    },
}


def _hints(map_id: str, said: Mapping[str, str], labels: list[str]) -> dict[str, str]:
    """Each place's hint: the template's own (matched by name, however it is cased) over the ones held here."""
    by_name = {name.casefold(): label for label in labels for name in (label, _called(label))}
    if stray := sorted(k for k in said if k.casefold() not in by_name):
        raise ValueError(
            f"`hints` names places not on the {map_id!r} map: {', '.join(stray)}. It has {', '.join(labels)}."
        )
    own = {by_name[k.casefold()]: v.strip().rstrip(".") for k, v in said.items()}
    if blank := sorted(k for k, v in own.items() if not v):
        raise ValueError(f"`hints` is empty for {', '.join(blank)}: say where it is, or leave the name out.")
    return {**_WHERE.get(map_id, {}), **own}


def _is_at(label: str, hints: Mapping[str, str]) -> str:
    """ "The North Sea is off the east coast.", or "" where the place has no hint."""
    name = _named(label)
    return f"{name[0].upper()}{name[1:]} is {hints[label]}." if label in hints else ""


def _response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _join_with_and(labels: list[str]) -> str:
    return ", ".join(labels[:-1]) + f" and {labels[-1]}"


# A place Etch labels by one name that a young learner knows by another. The id and Etch's label stay as they are.
_CALLED = {"Oceania": "Australia"}
# What the places of a map are, for "Which of these is …?".
_WHICH = {"uk": "country", "world": "continent"}
_KINDS = ("country", "continent", "ocean", "sea", "island")


def _called(label: str) -> str:
    return _CALLED.get(label, label)


def _named(label: str) -> str:
    """A place as it is said in a sentence: seas and oceans take "the"."""
    return f"the {label}" if label.endswith(("Ocean", "Sea", "Channel")) else _called(label)


def _which_noun(map_id: str, asked: str) -> str:
    """The noun of a `which` round: the map says what its places are, so a template cannot ask which is "ocean" of
    the continents."""
    kind = _WHICH.get(map_id)
    if kind is None:
        return asked
    words = set(re.findall(r"[a-z]+", asked.lower()))
    if wrong := [k for k in _KINDS if k != kind and words & {k, f"{k}s"}]:
        raise ValueError(f"`noun` says {wrong[0]!r}, but each place on the {map_id!r} map is a {kind}.")
    # The UK map's countries need saying which: Spain is a country too.
    return asked or ("a country in the UK" if map_id == "uk" else f"a {kind}")


def _option_verdict(key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
    chosen = _response_option(response)
    if chosen is not None and chosen == key.get("option"):
        return Verdict(True, 1.0)
    distractors = cast("Mapping[str, str]", key.get("distractors", {}))
    return Verdict(False, 0.0, reason=distractors.get(chosen or "") or None)


def _parse_region_dicts(regions: Any) -> list[MapRegion] | None:
    """Return full polygon `MapRegion`s from `EtchAsset.regions`, or None for legacy ID-only entries."""
    items: list[Mapping[str, Any]] = []
    if isinstance(regions, Mapping):
        for rid, raw in cast("Mapping[Any, Any]", regions).items():
            if not isinstance(raw, Mapping) or "points" not in raw:
                return None
            entry = dict(cast("Mapping[str, Any]", raw))
            entry.setdefault("id", str(rid))
            items.append(entry)
    elif isinstance(regions, (list, tuple)):
        for raw in cast("list[Any] | tuple[Any, ...]", regions):
            if not isinstance(raw, Mapping) or "points" not in raw or "id" not in raw:
                return None
            items.append(cast("Mapping[str, Any]", raw))
    else:
        return None
    if not items:
        return None
    return [
        MapRegion(
            id=str(r["id"]),
            label=str(r.get("label", r["id"])),
            points=[(float(pt[0]), float(pt[1])) for pt in cast("list[list[float]]", r["points"])],
        )
        for r in items
    ]


def _resolve_map(ctx: VerificationContext, map_id: str) -> MapPicture:
    """Resolve map geometry from pinned `ctx.etch_assets` first, falling back to packaged Etch snapshots."""
    map_name = f"map:{map_id}"
    if live := etchmaps.load(map_id):
        return live
    packaged = snapshots.load_etch_map(map_name)
    asset = ctx.etch_assets.get(map_name) if ctx.etch_assets is not None else None
    regions = _parse_region_dicts(asset.regions) if asset is not None else None
    if regions is not None and asset is not None:
        return MapPicture(
            title=packaged.title if packaged is not None else asset.name,
            aspect=packaged.aspect if packaged is not None else 1.0,
            regions=regions,
        )
    if packaged is not None:
        packaged_regions = _parse_region_dicts(packaged.regions)
        if packaged_regions is not None:
            return MapPicture(
                title=packaged.title,
                aspect=packaged.aspect,
                regions=packaged_regions,
            )
    raise ValueError(f"Unknown map {map_id!r}, or strata-etch, which draws it, is not answering.")


# A north-up plan: one landmark in the middle and a place in each direction from it.
_PLACES = {
    "house": "noto:house",
    "church": "noto:church",
    "bank": "noto:bank",
    "hospital": "noto:hospital",
    "castle": "noto:castle",
    "fountain": "noto:fountain",
    "tree": "noto:deciduous-tree",
    "duck pond": "noto:duck",
}
_WAYS = {"north": (1, 0), "east": (2, 1), "south": (1, 2), "west": (0, 1)}  # column and row of a 3 by 3 plan


def _compass(ask: str, rng: random.Random) -> BuiltRound:
    named = rng.sample(sorted(_PLACES), 4)
    ways = dict(zip(_WAYS, named, strict=True))

    def place(name: str, picture: str, column: int, row: int) -> MapPlace:
        return MapPlace(label=name, picture=picture, x=(column + 0.5) / 3, y=(row + 0.5) / 3)

    drawn = [place("school", "noto:school", 1, 1), *(place(n, _PLACES[n], *_WAYS[w]) for w, n in ways.items())]
    way = rng.choice(list(ways))
    if ask == "place":
        prompt = f"Which place is {way} of the school?"
        regions: list[MapRegion] = []
        for w, name in ways.items():
            column, row = _WAYS[w]
            x0, y0, x1, y1 = column / 3, row / 3, (column + 1) / 3, (row + 1) / 3
            regions.append(MapRegion(id=w, label=name, points=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))
        labels = {w: ways[w] for w in ways}
        said = {w: f"No, the {ways[w]} is {w} of the school." for w in ways}
        right = f"It was the {ways[way]}."
    else:
        prompt = f"Which way is the {ways[way]} from the school?"
        regions = []
        labels = {w: w.title() for w in _WAYS}
        said = {w: f"No. Look at the compass: the {ways[way]} is not {w}." for w in _WAYS}
        right = f"It was {way}."
    wrong = {w: "other_place" for w in labels if w != way}
    picture = MapPicture(title="A plan of a village", aspect=1.0, regions=regions, places=drawn, compass=True)
    return BuiltRound(
        prompt=prompt,
        say=prompt,
        options=tuple(
            BuiltOption(
                id=w,
                label=label,
                word=label,
                correct=w == way,
                feedback="Yes!" if w == way else said[w],
                distractor=wrong.get(w),
                reveal=right,
            )
            for w, label in labels.items()
        ),
        answer=way,
        key={"variant": "compass", "option": way, "distractors": wrong},
        stimulus={"map": picture.model_dump(mode="json")},
    )


# The margins round a plan's squares, in squares: for the numbers on the left and the letters below, and a line's room on
# the other two sides. web/play/Board.tsx `MapRuling` has the same two.
SQUARES_LEFT = 0.5
SQUARES_EDGE = 0.1


def _squares(ask: str, side: int, choices: int | None, rng: random.Random) -> BuiltRound:
    """A plan ruled into `side` by `side` squares: tap the square with a letter and a number, or say which one a thing
    is in. The squares to tap are empty: a picture in one would be another way to name it."""
    names = sorted(_PLACES)
    cells = [(c, r) for r in range(side) for c in range(side)]
    step = 1 / (side + SQUARES_LEFT + SQUARES_EDGE)
    target = rng.choice(cells)

    def called(cell: tuple[int, int]) -> str:
        return f"{'ABCDEF'[cell[0]]}{cell[1] + 1}"

    def corner(cell: tuple[int, int]) -> tuple[float, float]:
        return (cell[0] + SQUARES_LEFT) * step, (side - 1 - cell[1] + SQUARES_EDGE) * step

    def place(name: str, cell: tuple[int, int]) -> MapPlace:
        x, y = corner(cell)
        return MapPlace(label=name, picture=_PLACES[name], x=x + step / 2, y=y + step / 2)

    regions: list[MapRegion] = []
    drawn: list[MapPlace] = []
    if ask == "place":
        prompt = f"Tap square {called(target)}."
        offered = cells
        for cell in cells:
            x, y = corner(cell)
            outline = [(x, y), (x + step, y), (x + step, y + step), (x, y + step)]
            regions.append(MapRegion(id=called(cell), label=f"Square {called(cell)}", points=outline))
        said = {
            cell: f"No, that is {called(cell)}. Find {called(target)[0]} along the bottom, then go up."
            for cell in cells
        }
        right = f"{called(target)} was this one."
    else:
        shown = rng.sample(names, min(len(names), side * side))
        at = dict(zip(rng.sample(cells, len(shown)), shown, strict=True))
        if target not in at:
            target = rng.choice(sorted(at))
        drawn = [place(name, cell) for cell, name in at.items()]
        prompt = f"Which square is the {at[target]} in?"
        # One with the same letter and one with the same number first, so neither half of the name is enough by itself.
        same_letter = [c for c in cells if c != target and c[0] == target[0]]
        same_number = [c for c in cells if c != target and c[1] == target[1]]
        first = [rng.choice(same_letter), rng.choice(same_number)]
        rng.shuffle(first)
        near = [c for c in (*same_letter, *same_number) if c not in first]
        far = [c for c in cells if c[0] != target[0] and c[1] != target[1]]
        wrong_cells = [*first, *rng.sample(near, len(near)), *rng.sample(far, len(far))]
        # The same count as the round is recorded with when a step gives none, or a rebuilt round would lose tiles.
        wrong_cells = wrong_cells[: (choices or rounds.MIN_CHOICES) - 1]
        offered = [target, *wrong_cells]
        rng.shuffle(offered)
        said = dict.fromkeys(cells, "No. Go down to find its letter, then across to find its number.")
        right = f"It was {called(target)}."
    wrong = {called(c): "other_place" for c in offered if c != target}
    picture = MapPicture(
        title="A plan in squares",
        aspect=1.0,
        regions=regions,
        places=drawn,
        squares=MapSquares(columns=side, rows=side),
    )
    return BuiltRound(
        prompt=prompt,
        say=prompt,
        options=tuple(
            BuiltOption(
                id=called(cell),
                label=called(cell),
                word=called(cell),
                correct=cell == target,
                feedback=f"Yes! {called(cell)}." if cell == target else said[cell],
                distractor=wrong.get(called(cell)),
                reveal=right,
            )
            for cell in offered
        ),
        answer=called(target),
        key={
            "variant": "squares",
            "option": called(target),
            "distractors": wrong,
            # A tap may come as a point on the plan, as on any map.
            **({"regions": {g.id: [list(pt) for pt in g.points] for g in regions}} if regions else {}),
        },
        stimulus={"map": picture.model_dump(mode="json")},
    )


class HotspotMapParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    map_id: str = Field(
        default="", description="`uk` (its four countries), `world` (continents), `oceans` or `uk-seas`."
    )
    ask: Literal["place", "direction"] = Field(
        default="place",
        description="`compass`: tap the place that is north (and so on) of the school, or say which way one is. "
        "`squares`: `place` taps the square named by its letter and number, `direction` says which square a thing is in.",
    )
    side: int = Field(
        default=2,
        ge=2,
        le=4,
        description="`squares` only: how many squares along and up. Every one can be tapped with "
        "`ask` `place`, so a step leaves its `choices` out.",
    )
    variant: Literal["find", "which", "name", "compass", "squares"] = Field(
        default="find",
        description="`find`: tap the named place. `name`: one place is coloured in, pick its name (`uk`, `oceans`, "
        "`uk-seas`; needs strata-etch). Its picture is Etch's map with that one place coloured in (for `uk-seas`, the "
        "map of the United Kingdom with the sea coloured: that is the sea map). Its tiles are printed names; "
        "`say_on_hover` reads each one and gives nothing away. `which`: which of these words is a country/continent. `compass`: a north-up plan with a school in the middle "
        "(takes no `map_id`). `squares`: a plan ruled into `side` by `side` squares, a letter under each column and a "
        "number beside each row (takes no `map_id`).",
    )
    noun: str = ""
    hints: dict[str, str] = Field(
        default_factory=dict[str, str],
        description='Where a place is, by its name, to finish "The North Sea is …" (`find` and `name`); '
        "each place has one already.",
    )

    @model_validator(mode="after")
    def _map_named(self) -> HotspotMapParams:
        if (self.variant in ("compass", "squares")) == bool(self.map_id):
            raise ValueError("`compass` and `squares` take no `map_id`; every other variant needs one.")
        if self.side != 2 and self.variant != "squares":  # 2 is what a saved template says when it says nothing
            raise ValueError("`side` is only for `squares`.")
        return self


class HotspotMapGenerator:
    """Native generator for map region tap rounds and their non-map held-out word picks."""

    ref = "flashtap.hotspot_map"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return HotspotMapParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"hotspot_tap", "select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return frozenset()

    def picture_refs(self, params: BaseModel, data: BaseModel) -> tuple[str, ...]:
        del data
        p = cast("HotspotMapParams", params)
        if p.variant in ("which", "compass", "squares"):
            return ()
        return (f"map:{p.map_id}",)

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        del data, wording
        p = cast("HotspotMapParams", params)
        if p.variant == "compass":
            return _compass(p.ask, rng)
        if p.variant == "squares":
            return _squares(p.ask, p.side, step.choices, rng)
        map_pic = _resolve_map(ctx, p.map_id)
        choices = step.choices or rounds.MIN_CHOICES
        hints = _hints(p.map_id, p.hints, [g.label for g in map_pic.regions]) if p.variant != "which" else {}
        if p.variant == "find":
            target = rng.choice(map_pic.regions)
            if step.choices and step.choices < len(map_pic.regions):  # an easier step taps fewer places
                others = [g for g in map_pic.regions if g is not target]
                kept = {target.id, *(g.id for g in rng.sample(others, max(1, step.choices - 1)))}
                map_pic = map_pic.model_copy(update={"regions": [g for g in map_pic.regions if g.id in kept]})
            say = f"Find {_named(target.label)} on the map."
            # Heard only: the printed name would be the word to match.
            prompt = "Listen, then find it on the map." if step.aids.hide_cue else say
            options = tuple(
                BuiltOption(
                    id=g.id,
                    label=_called(g.label),
                    word=_called(g.label),
                    picture=picture_or_none(g.label),
                    correct=g is target,
                    feedback="Yes!"
                    if g is target
                    else f"No, that is {_named(g.label)}. {_is_at(target.label, hints)}".rstrip(),
                    distractor=None if g is target else "other_place",
                    reveal=f"It was {_named(target.label)}.",
                )
                for g in map_pic.regions
            )
            regions_key: dict[str, list[list[float]]] = {
                g.id: [[float(x), float(y)] for x, y in g.points] for g in map_pic.regions
            }
            return BuiltRound(
                prompt=prompt,
                say=say,
                pictures=(f"map:{p.map_id}",),
                options=options,
                answer=target.id,
                key={
                    "variant": "find",
                    "option": target.id,
                    "regions": regions_key,
                    "distractors": {g.id: "other_place" for g in map_pic.regions if g is not target},
                },
                stimulus={"map": map_pic.model_dump(mode="json")},
            )
        if p.variant == "name":
            if p.map_id not in _NAMED:
                raise ValueError(f"variant='name' colours in one place of {', '.join(_NAMED)}, not {p.map_id!r}.")
            if not map_pic.image:
                raise ValueError("variant='name' needs strata-etch to colour the place in, and it is not answering.")
            # The sea map's ocean is no sea, and the question asks for one.
            places = [g for g in map_pic.regions if not (p.map_id == "uk-seas" and g.label.endswith("Ocean"))]
            target = rng.choice(places)
            others = [g for g in places if g is not target]
            shown_places = [target, *rng.sample(others, max(1, min(choices, len(places)) - 1))]
            rng.shuffle(shown_places)
            picture = etchmaps.coloured(map_pic, target.label)
            prompt = f"Which {p.noun.strip() or _NAMED[p.map_id]} is coloured in?"
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                pictures=(picture,),
                options=tuple(
                    BuiltOption(
                        id=g.id,
                        label=_called(g.label),
                        word=_called(g.label),
                        correct=g is target,
                        # Where the tapped place really is, so it can be told apart from the coloured one.
                        feedback="Yes!"
                        if g is target
                        else f"No. {_is_at(g.label, hints) or f'{_named(g.label)} is somewhere else.'}",
                        distractor=None if g is target else "other_place",
                        reveal=f"It was {_named(target.label)}.",
                    )
                    for g in shown_places
                ),
                answer=target.id,
                key={
                    "variant": "name",
                    "option": target.id,
                    "distractors": {g.id: "other_place" for g in shown_places if g is not target},
                },
                stimulus={"show": picture},
            )
        if any(_named(g.label) != _called(g.label) for g in map_pic.regions):
            raise ValueError("variant='which' is for maps of countries or continents: the wrong words are countries.")
        noun = _which_noun(p.map_id, p.noun.strip())
        if not noun:
            raise ValueError("variant='which' requires a non-empty noun.")
        target = rng.choice(map_pic.regions)
        shown = [target.label, *rng.sample(_ELSEWHERE, max(1, min(choices, 4) - 1))]
        rng.shuffle(shown)
        prompt = f"Which of these is {noun}?"
        built_opts: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for label in shown:
            is_right = label == target.label
            opt_id = target.id if is_right else label.lower().replace(" ", "_")
            if not is_right:
                distractors[opt_id] = "other_place"
            built_opts.append(
                BuiltOption(
                    id=opt_id,
                    label=_called(label),
                    word=_called(label),
                    picture=picture_or_none(label),
                    correct=is_right,
                    feedback="Yes!"
                    if is_right
                    # the wrong words are countries: say so where a continent was asked for
                    else f"No, {_called(label)} is a country, not a continent."
                    if noun.endswith("continent")
                    else f"No, {_called(label)} is not {noun}.",
                    distractor=None if is_right else "other_place",
                    reveal=_called(target.label),
                )
            )
        return BuiltRound(
            prompt=prompt,
            say=prompt,
            options=tuple(built_opts),
            answer=target.id,
            key={
                "variant": "which",
                "option": target.id,
                "distractors": distractors,
            },
            stimulus={},
        )

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        raw_point = response.get("point")
        raw_regions = key.get("regions")
        if isinstance(raw_point, (list, tuple)) and isinstance(raw_regions, Mapping):
            pt_seq = cast("list[Any] | tuple[Any, ...]", raw_point)
            if len(pt_seq) == 2:
                region_map: dict[str, Region] = {
                    str(rid): Polygon(
                        points=tuple((float(pt[0]), float(pt[1])) for pt in cast("list[list[float]]", pts))
                    )
                    for rid, pts in cast("Mapping[str, Any]", raw_regions).items()
                }
                return check_hotspot((float(pt_seq[0]), float(pt_seq[1])), region_map, str(key["option"]))
        return _option_verdict(key, response)


def _untitled(cycle: PackCycle, named: bool, starts: range) -> list[int]:
    """The stages to ask what follows: with the cycle's name in the heading ("the life of a frog"), not one whose answer
    is a word of it, which could be matched without knowing the cycle."""
    title = set(cycle.title.lower().split()) if named else set[str]()
    kept = [i for i in starts if cycle.items[(i + 1) % len(cycle.items)].lower() not in title]
    return kept or list(starts)


class CycleWheelParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: Literal["ring", "after"]
    cycle_id: str | None = Field(
        default=None,
        description="One of cycle.seasons, cycle.frog, cycle.butterfly, cycle.plant, cycle.chicken. A ring draws every "
        "stage of its cycle (chicken has three: two to place), whatever the step's `choices`.",
    )
    skill: str | None = Field(
        default=None,
        description="Instead of cycle_id, any cycle of a skill: science.earth.seasons or science.biology.life_cycles "
        "(their curriculum ids are accepted too).",
    )
    noun: str = ""
    named: bool = False
    same_cycle: bool = False  # wrong tiles only from the cycle asked about


class CycleWheelGenerator:
    """Native generator for cycle rings (`arrangement_match`) and follow-on word picks (`option_match`)."""

    words_itself = True  # `generate` applies the template's wording; `OwnWording` must not again

    ref = "flashtap.cycle_wheel"
    version = 1

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return CycleWheelParams

    @property
    def DataModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return EmptyModel

    @property
    def allowed_mechanics(self) -> frozenset[str]:
        return frozenset({"sequence", "select_one"})

    @property
    def allowed_scoring(self) -> frozenset[str]:
        return frozenset({"arrangement_match", "option_match"})

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        del params, data
        return PLACEHOLDERS

    def _pick_cycle(self, params: CycleWheelParams, rng: random.Random) -> tuple[PackCycle, list[str]]:
        cycles = content.load().cycles
        if params.cycle_id is not None:
            if params.cycle_id not in cycles:
                raise ValueError(f"Unknown cycle {params.cycle_id!r}; the cycles are {', '.join(sorted(cycles))}.")
            chosen = cycles[params.cycle_id]
            return chosen, [chosen.id]
        if params.skill is None:
            raise ValueError("Specify either cycle_id or skill.")
        # The packs keep their own names for these skills; an author reading the curriculum has the research's.
        skill = pack_skill(params.skill)
        pool = sorted(c.id for c in cycles.values() if c.skill == skill)
        if not pool:
            raise ValueError(f"No cycles found for skill {params.skill!r}.")
        return cycles[rng.choice(pool)], pool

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
        p = cast("CycleWheelParams", params)
        cycle, pool_ids = self._pick_cycle(p, rng)
        items = list(cycle.items)
        n = len(items)
        if p.variant == "ring":
            start = rng.randrange(n) if cycle.rotates else 0
            order = [items[(start + i) % n] for i in range(n)]
            raw_pieces = [Piece(id=card_id(w), picture=w, word=w) for w in order[1:]]
            rng.shuffle(raw_pieces)
            raw_places = [
                Place(id=_ORDINALS[i], picture="", word=_ORDINALS[i], takes=[card_id(w)], holds=1)
                for i, w in enumerate(order[1:])
            ]
            # Match `rounds.generate`: never lay out a pile that already reads as solved.
            ordered_pieces = unsolved(rng, raw_pieces, raw_places)
            ring = RingPicture(title=cycle.title, anchor=order[0], slots=n)
            anchor_id = card_id(order[0])
            expected_order = [anchor_id, *(card_id(w) for w in order[1:])]
            prompt = f"Put {cycle.title.lower()} in order round the ring, starting with {order[0]}."
            return BuiltRound(
                prompt=prompt,
                say=prompt,
                pieces=tuple(
                    BuiltPiece(
                        id=pc.id,
                        label=pc.word or pc.picture,
                        word=pc.word,
                        picture=picture_or_none(pc.picture),
                    )
                    for pc in ordered_pieces
                ),
                places=tuple(
                    BuiltPlace(
                        id=plc.id,
                        label=plc.word or plc.picture,
                        word=plc.word,
                        picture=picture_or_none(plc.picture),
                        takes=tuple(plc.takes),
                        holds=plc.holds,
                    )
                    for plc in raw_places
                ),
                done_feedback=f"Yes! {_join_with_and(order)}, and round again to {order[0]}.",
                key={
                    "kind": "ring",
                    "anchor_id": anchor_id,
                    "expected_order": expected_order,
                    "places": [{"id": plc.id, "takes": list(plc.takes), "holds": plc.holds} for plc in raw_places],
                    "piece_ids": [pc.id for pc in ordered_pieces],
                },
                stimulus={
                    "ring": ring.model_dump(mode="json"),
                    "place_pictures": {plc.id: plc.picture for plc in raw_places},
                },
            )

        noun = p.noun.strip()
        if not noun:
            raise ValueError("variant='after' requires a non-empty noun.")
        choices = step.choices or rounds.MIN_CHOICES
        cycles = content.load().cycles
        if cycle.rotates:
            idx = rng.choice(_untitled(cycle, p.named, range(n)))
            answer = items[(idx + 1) % n]
            before: str | None = items[(idx - 1) % n]
            others = [
                items[(idx + 2) % n],
                *[w for w in items if w not in (items[idx], answer, before, items[(idx + 2) % n])],
            ]
        else:
            idx = rng.choice(_untitled(cycle, p.named, range(n - 1)))
            answer = items[idx + 1]
            before = items[idx - 1] if idx > 0 else None
            here = [w for w in items if w not in (items[idx], answer)]
            elsewhere = sorted({w for cid in pool_ids if cid != cycle.id for w in cycles[cid].items})
            rng.shuffle(elsewhere)
            others = here if p.same_cycle else [*here, *elsewhere]

        label = items[idx]
        wrong_candidates = ([before] if before is not None else []) + [o for o in others if o != before]
        seen = {card_id(answer), card_id(label)}
        kept: list[str] = []
        for candidate in wrong_candidates:
            cid = card_id(candidate)
            if cid not in seen:
                seen.add(cid)
                kept.append(candidate)
        # "Just after": a later stage of the same cycle also "comes after" it.
        question = f"Which {noun} comes just after {label}?"
        if p.named:
            within = f"In {cycle.title[0].lower() + cycle.title[1:]}, "
            question = within + question[0].lower() + question[1:]
        shown = [answer, *kept[: max(1, min(choices, 4) - 1)]]
        rng.shuffle(shown)
        answer_id = card_id(answer)
        built_opts: list[BuiltOption] = []
        distractors: dict[str, str] = {}
        for word in shown:
            opt_id = card_id(word)
            is_right = word == answer
            reason = "" if is_right else ("backwards" if word == before else "not_next")
            if reason:
                distractors[opt_id] = reason
            feedback = (
                "Yes!"
                if is_right
                else (f"No, {word} comes before {label}." if word == before else f"No, that is not after {label}.")
            )
            built_opts.append(
                BuiltOption(
                    id=opt_id,
                    label=word,
                    word=word,
                    picture=picture_or_none(word),
                    correct=is_right,
                    feedback=feedback,
                    distractor=reason or None,
                    reveal=answer,
                )
            )
        built = BuiltRound(
            prompt=question,
            say=question,
            options=tuple(built_opts),
            answer=answer_id,
            key={
                "kind": "option",
                "option": answer_id,
                "distractors": distractors,
            },
            stimulus={},
        )
        return worded(built, wording)

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        if key.get("kind") != "ring":
            return _option_verdict(key, response)
        expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
        raw_order = response.get("order")
        if isinstance(raw_order, (list, tuple)):
            placed = [str(item) for item in cast("list[Any] | tuple[Any, ...]", raw_order)]
            return check_cycle(placed, expected, anchor=True)
        raw_placement = response.get("placement")
        if not isinstance(raw_placement, Mapping):
            return Verdict(False, 0.0, reason="missing_placement")
        placement = {str(k): str(v) for k, v in cast("Mapping[Any, Any]", raw_placement).items()}
        places_raw = cast("list[dict[str, Any]]", key["places"])
        place_ids = [str(plc["id"]) for plc in places_raw]
        piece_ids = set(cast("list[str]", key["piece_ids"]))
        if not set(placement) <= piece_ids or not set(placement.values()) <= set(place_ids):
            return Verdict(False, 0.0, reason="unknown_piece_or_place")
        by_place: dict[str, list[str]] = {pid: [] for pid in place_ids}
        for pc_id, plc_id in placement.items():
            by_place[plc_id].append(pc_id)
        if any(len(by_place[str(plc["id"])]) != int(plc["holds"]) for plc in places_raw):
            reason = "missing" if len(placement) < len(places_raw) else "wrong_place"
            return Verdict(False, 0.0, reason=reason)
        anchor_id = str(key["anchor_id"])
        placed = [anchor_id, *(by_place[pid][0] for pid in place_ids)]
        return check_cycle(placed, expected, anchor=True)

    def sample_responses(self, built: BuiltRound, key: Mapping[str, Any]) -> SampleResponses:
        del built
        if key.get("kind") != "ring":
            answer = str(key["option"])
            return SampleResponses(valid=({"option_id": answer},), invalid=({"option_id": "__invalid__"},))
        places_raw = cast("list[dict[str, Any]]", key["places"])
        placement = {str(plc["takes"][0]): str(plc["id"]) for plc in places_raw}
        expected = [str(item) for item in cast("list[Any]", key["expected_order"])]
        reversed_order = [expected[0], *reversed(expected[1:])]
        return SampleResponses(
            valid=({"placement": placement}, {"order": expected}),
            invalid=({"placement": {}}, {"order": reversed_order}),
        )


GENERATORS: tuple[Generator, ...] = (HotspotMapGenerator(), CycleWheelGenerator())

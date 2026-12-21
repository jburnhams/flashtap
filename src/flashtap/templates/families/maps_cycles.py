"""Native template generators and builders for the Maps & Cycles family.

Migrates eight modes across two generators:
- `flashtap.hotspot_map@1`: `find_country`, `find_continent`, `which_country`, `which_continent`
- `flashtap.cycle_wheel@1`: `seasons_ring`, `life_ring`, `season_after`, `stage_after`
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict
from strata_python.exercises import Polygon, Region, Verdict, check_cycle, check_hotspot
from strata_python.templates import (
    BuiltOption,
    BuiltPiece,
    BuiltPlace,
    BuiltRound,
    CurriculumSpec,
    EmptyModel,
    Generator,
    GeneratorSpec,
    IconRef,
    InputBinding,
    ManualChoices,
    MechanicsSpec,
    RoundTemplate,
    SampleResponses,
    SchedulingSpec,
    SkillLink,
    Step,
    StepAids,
    StimulusSpec,
    VerificationContext,
    Wording,
)

from flashtap import content, rounds, snapshots
from flashtap.content.model import PackCycle, card_id
from flashtap.mechanics import MapPicture, MapRegion, Mode, Piece, Place, QRole, RingPicture, unsolved
from flashtap.templates.registry import picture_or_none, strip_icon_prefix
from flashtap.templates.seed import canonical_skill, scaffolding

_SKILL_ROLES: Mapping[QRole, Literal["primary", "secondary", "confound"]] = {
    QRole.PRIMARY: "primary",
    QRole.SECONDARY: "secondary",
    QRole.CONFOUND: "confound",
}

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


def _response_option(response: Mapping[str, Any]) -> str | None:
    """Accept both `strata_python.templates.verify` (`option_id`) and Flashtap attempt (`option`) payloads."""
    raw = response.get("option_id")
    if raw is None:
        raw = response.get("option")
    return None if raw is None else str(raw)


def _icon_for(mode: Mode) -> IconRef:
    return IconRef(picture=strip_icon_prefix(rounds.PICTURES[mode]), look="early")


def _curriculum_for(mode: Mode) -> CurriculumSpec:
    tpl = rounds.TEMPLATES[mode]
    skills = tuple(SkillLink(skill=canonical_skill(s), role=_SKILL_ROLES[r]) for s, r in tpl.skills)
    primary = next(s for s, r in tpl.skills if r is QRole.PRIMARY)
    transfer_for = (canonical_skill(primary),) if tpl.held_out else ()
    return CurriculumSpec(
        skills=skills,
        dynamic_skills=False,
        scales=(),
        misconceptions=(),
        transfer_for=transfer_for,
    )


def _join_with_and(labels: list[str]) -> str:
    return ", ".join(labels[:-1]) + f" and {labels[-1]}"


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
        return MapPicture(
            title=packaged.title,
            aspect=packaged.aspect,
            regions=[
                MapRegion(
                    id=str(g["id"]),
                    label=str(g["label"]),
                    points=[(float(pt[0]), float(pt[1])) for pt in cast("list[list[float]]", g["points"])],
                )
                for g in packaged.regions
            ],
        )
    raise ValueError(f"Unknown map {map_id!r}.")


class HotspotMapParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    map_id: str
    variant: Literal["find", "which"] = "find"
    noun: str = ""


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
        if p.variant == "find":
            return (f"map:{p.map_id}",)
        return ()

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
        map_pic = _resolve_map(ctx, p.map_id)
        choices = step.choices or rounds.MIN_CHOICES
        if p.variant == "find":
            target = rng.choice(map_pic.regions)
            prompt = f"Find {target.label} on the map."
            options = tuple(
                BuiltOption(
                    id=g.id,
                    label=g.label,
                    word=g.label,
                    picture=picture_or_none(g.label),
                    correct=g is target,
                    feedback="Yes!" if g is target else f"No, that is {g.label}.",
                    distractor=None if g is target else "other_place",
                    reveal=target.label,
                )
                for g in map_pic.regions
            )
            regions_key: dict[str, list[list[float]]] = {
                g.id: [[float(x), float(y)] for x, y in g.points] for g in map_pic.regions
            }
            return BuiltRound(
                prompt=prompt,
                say=prompt,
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
        noun = p.noun.strip()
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
                    label=label,
                    word=label,
                    picture=picture_or_none(label),
                    correct=is_right,
                    feedback="Yes!" if is_right else f"No, {label} is not {noun}.",
                    distractor=None if is_right else "other_place",
                    reveal=target.label,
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


class CycleWheelParams(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    variant: Literal["ring", "after"]
    cycle_id: str | None = None
    skill: str | None = None
    noun: str = ""
    named: bool = False


class CycleWheelGenerator:
    """Native generator for cycle rings (`arrangement_match`) and follow-on word picks (`option_match`)."""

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
        return frozenset()

    def _pick_cycle(self, params: CycleWheelParams, rng: random.Random) -> tuple[PackCycle, list[str]]:
        cycles = content.load().cycles
        if params.cycle_id is not None:
            if params.cycle_id not in cycles:
                raise ValueError(f"Unknown cycle {params.cycle_id!r}.")
            chosen = cycles[params.cycle_id]
            return chosen, [chosen.id]
        if params.skill is None:
            raise ValueError("Specify either cycle_id or skill.")
        pool = sorted(c.id for c in cycles.values() if c.skill == params.skill)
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
        del ctx, data, wording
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
                stimulus={"ring": ring.model_dump(mode="json")},
            )

        noun = p.noun.strip()
        if not noun:
            raise ValueError("variant='after' requires a non-empty noun.")
        choices = step.choices or rounds.MIN_CHOICES
        cycles = content.load().cycles
        if cycle.rotates:
            idx = rng.randrange(n)
            answer = items[(idx + 1) % n]
            before: str | None = items[(idx - 1) % n]
            others = [
                items[(idx + 2) % n],
                *[w for w in items if w not in (items[idx], answer, before, items[(idx + 2) % n])],
            ]
        else:
            idx = rng.randrange(n - 1)
            answer = items[idx + 1]
            before = items[idx - 1] if idx > 0 else None
            here = [w for w in items if w not in (items[idx], answer)]
            elsewhere = sorted({w for cid in pool_ids if cid != cycle.id for w in cycles[cid].items})
            rng.shuffle(elsewhere)
            others = [*here, *elsewhere]

        label = items[idx]
        wrong_candidates = ([before] if before is not None else []) + [o for o in others if o != before]
        seen = {card_id(answer), card_id(label)}
        kept: list[str] = []
        for candidate in wrong_candidates:
            cid = card_id(candidate)
            if cid not in seen:
                seen.add(cid)
                kept.append(candidate)
        question = f"Which {noun} comes after {label}?"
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
        return BuiltRound(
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


_MAP_CONFIGS: Mapping[Mode, dict[str, Any]] = {
    Mode.FIND_COUNTRY: {"map_id": "uk", "variant": "find"},
    Mode.FIND_CONTINENT: {"map_id": "world", "variant": "find"},
    Mode.WHICH_COUNTRY: {"map_id": "uk", "variant": "which", "noun": "a country in the United Kingdom"},
    Mode.WHICH_CONTINENT: {"map_id": "world", "variant": "which", "noun": "a continent"},
}

_CYCLE_CONFIGS: Mapping[Mode, dict[str, Any]] = {
    Mode.SEASONS_RING: {"variant": "ring", "cycle_id": "cycle.seasons"},
    Mode.LIFE_RING: {"variant": "ring", "skill": "science.biology.life_cycles"},
    Mode.SEASON_AFTER: {"variant": "after", "cycle_id": "cycle.seasons", "noun": "season", "named": False},
    Mode.STAGE_AFTER: {"variant": "after", "skill": "science.biology.life_cycles", "noun": "stage", "named": True},
}


def build_map_template(mode: Mode) -> RoundTemplate:
    """Build a native `flashtap.hotspot_map@1` template for one of the four map modes."""
    tpl = rounds.TEMPLATES[mode]
    params = dict(_MAP_CONFIGS[mode])
    is_find = params["variant"] == "find"
    total = len(tpl.levels)
    steps = tuple(
        Step(
            label=lv.says,
            scaffolding=scaffolding(idx, total, heard=lv.heard),
            choices=lv.choices,
            aids=StepAids(read_aloud=tpl.read_aloud, say_on_hover=tpl.read_aloud),
            params={},
            traps=(),
        )
        for idx, lv in enumerate(tpl.levels)
    )
    inputs = (
        {"map": InputBinding(source="etch", picture=f"map:{params['map_id']}")}
        if is_find
        else {"items": InputBinding(source="procedural")}
    )
    return RoundTemplate(
        schema_version=1,
        id=mode.value,
        role="transfer" if tpl.held_out else "practice",
        title=tpl.name,
        description=tpl.description,
        icon=_icon_for(mode),
        area="geography",
        curriculum=_curriculum_for(mode),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(
                stage="hotspot_map" if is_find else "none",
                prompt_modality="spoken_and_text",
            ),
            interaction="hotspot_tap" if is_find else "select_one",
            scoring="option_match",
            option_renderer="hotspot_map" if is_find else "word_tile",
        ),
        inputs=inputs,
        generator=GeneratorSpec(ref="flashtap.hotspot_map", version=1, params=params, data={}),
        wording=Wording(),
        steps=steps,
        scheduling=SchedulingSpec(
            manual_choices=None if is_find else ManualChoices(min=rounds.MIN_CHOICES, max=tpl.most),
        ),
        extensions={},
    )


def build_cycle_template(mode: Mode) -> RoundTemplate:
    """Build a native `flashtap.cycle_wheel@1` template for one of the four cycle modes."""
    tpl = rounds.TEMPLATES[mode]
    params = dict(_CYCLE_CONFIGS[mode])
    is_ring = params["variant"] == "ring"
    total = len(tpl.levels)
    steps = tuple(
        Step(
            label=lv.says,
            scaffolding=scaffolding(idx, total, heard=lv.heard),
            choices=None if is_ring else lv.choices,
            aids=StepAids(read_aloud=tpl.read_aloud, say_on_hover=tpl.read_aloud),
            params={},
            traps=(),
        )
        for idx, lv in enumerate(tpl.levels)
    )
    return RoundTemplate(
        schema_version=1,
        id=mode.value,
        role="transfer" if tpl.held_out else "practice",
        title=tpl.name,
        description=tpl.description,
        icon=_icon_for(mode),
        area="science",
        curriculum=_curriculum_for(mode),
        mechanics=MechanicsSpec(
            stimulus=StimulusSpec(
                stage="cycle_wheel" if is_ring else "none",
                prompt_modality="spoken_and_text",
            ),
            interaction="sequence" if is_ring else "select_one",
            scoring="arrangement_match" if is_ring else "option_match",
            option_renderer=None if is_ring else "word_tile",
        ),
        inputs={"items": InputBinding(source="procedural")},
        generator=GeneratorSpec(ref="flashtap.cycle_wheel", version=1, params=params, data={}),
        wording=Wording(),
        steps=steps,
        scheduling=SchedulingSpec(
            manual_choices=None if is_ring else ManualChoices(min=rounds.MIN_CHOICES, max=tpl.most),
        ),
        extensions={},
    )


GENERATORS: tuple[Generator, ...] = (HotspotMapGenerator(), CycleWheelGenerator())

BUILDERS: dict[Mode, Callable[[Mode], RoundTemplate]] = {
    Mode.FIND_COUNTRY: build_map_template,
    Mode.FIND_CONTINENT: build_map_template,
    Mode.WHICH_COUNTRY: build_map_template,
    Mode.WHICH_CONTINENT: build_map_template,
    Mode.SEASONS_RING: build_cycle_template,
    Mode.LIFE_RING: build_cycle_template,
    Mode.SEASON_AFTER: build_cycle_template,
    Mode.STAGE_AFTER: build_cycle_template,
}

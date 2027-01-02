"""Unit tests for native Maps & Cycles templates (`flashtap.hotspot_map@1`, `flashtap.cycle_wheel@1`)."""

from __future__ import annotations

import random

import pytest
from strata_python.client import Unavailable
from strata_python.clients.etch import EtchClient, PictureMeta
from strata_python.templates import EmptyModel, GeneratorRegistry, Step, Wording, verify_template

from flashtap import content, etchmaps, snapshots
from flashtap.mechanics import MapPicture, MapRegion, Mode
from flashtap.templates.families.maps_cycles import (
    GENERATORS,
    CycleWheelGenerator,
    CycleWheelParams,
    HotspotMapGenerator,
    HotspotMapParams,
)
from flashtap.templates.runtime import build_template_round, built_round_to_api
from flashtap.templates.seed import build_verification_context
from flashtap.templates.worded import PLACEHOLDERS
from tests import _synthetic as syn

ALL_MODES: tuple[Mode, ...] = (
    Mode.FIND_COUNTRY,
    Mode.FIND_CONTINENT,
    Mode.WHICH_COUNTRY,
    Mode.WHICH_CONTINENT,
    Mode.SEASONS_RING,
    Mode.LIFE_RING,
    Mode.SEASON_AFTER,
    Mode.STAGE_AFTER,
)

BUILDERS = {
    Mode.FIND_COUNTRY: lambda m: syn.synthetic_mode_template(
        m, "flashtap.hotspot_map", params={"map_id": "uk", "variant": "find", "noun": "country"}
    ),
    Mode.FIND_CONTINENT: lambda m: syn.synthetic_mode_template(
        m, "flashtap.hotspot_map", params={"map_id": "world", "variant": "find", "noun": "continent"}
    ),
    Mode.WHICH_COUNTRY: lambda m: syn.synthetic_mode_template(
        m, "flashtap.hotspot_map", params={"map_id": "uk", "variant": "which", "noun": "a country in the UK"}
    ),
    Mode.WHICH_CONTINENT: lambda m: syn.synthetic_mode_template(
        m, "flashtap.hotspot_map", params={"map_id": "world", "variant": "which", "noun": "a continent"}
    ),
    Mode.SEASONS_RING: lambda m: syn.synthetic_mode_template(
        m, "flashtap.cycle_wheel", params={"variant": "ring", "cycle_id": "cycle.seasons"}
    ),
    Mode.LIFE_RING: lambda m: syn.synthetic_mode_template(
        m, "flashtap.cycle_wheel", params={"variant": "ring", "skill": "science.biology.life_cycles"}
    ),
    Mode.SEASON_AFTER: lambda m: syn.synthetic_mode_template(
        m, "flashtap.cycle_wheel", params={"variant": "after", "cycle_id": "cycle.seasons", "noun": "season"}
    ),
    Mode.STAGE_AFTER: lambda m: syn.synthetic_mode_template(
        m,
        "flashtap.cycle_wheel",
        params={"variant": "after", "skill": "science.biology.life_cycles", "noun": "stage"},
    ),
}


def _registry() -> GeneratorRegistry:
    reg = GeneratorRegistry()
    for gen in GENERATORS:
        reg.register(gen)
    return reg


def _interior_point(points: tuple[tuple[float, float], ...]) -> tuple[float, float]:
    """Return a point safely inside a map region polygon."""
    cx = sum(x for x, _ in points) / len(points)
    cy = sum(y for _, y in points) / len(points)
    return (cx, cy)


def test_exports_cover_all_eight_modes() -> None:
    assert tuple(f"{g.ref}@{g.version}" for g in GENERATORS) == (
        "flashtap.hotspot_map@1",
        "flashtap.cycle_wheel@1",
    )
    assert set(BUILDERS) == set(ALL_MODES)


@pytest.mark.parametrize("mode", ALL_MODES)
def test_verify_template_draft_200_seeds(mode: Mode) -> None:
    reg = _registry()
    ctx = build_verification_context()
    tpl = BUILDERS[mode](mode)
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, report.issues
    assert not [i for i in report.issues if i.severity == "error"]


@pytest.mark.parametrize("ask", ["place", "direction"])
@pytest.mark.parametrize("side", [2, 4])
def test_a_plan_in_squares_passes_the_verifier(ask: str, side: int) -> None:
    mode = Mode.FIND_COUNTRY
    tpl = syn.synthetic_mode_template(
        mode, "flashtap.hotspot_map", params={"variant": "squares", "ask": ask, "side": side}
    )
    steps = tuple(s.model_copy(update={"choices": None if ask == "place" else 3}) for s in tpl.steps[:1])
    tpl = tpl.model_copy(update={"steps": steps})
    report = verify_template(tpl, _registry(), build_verification_context(), mode="draft", seeds=50)
    assert report.ok, report.issues


def test_hotspot_map_generator_contract_and_checks() -> None:
    gen = HotspotMapGenerator()
    ctx = build_verification_context()
    assert gen.DataModel is EmptyModel
    assert gen.ExtensionsModel is EmptyModel
    assert gen.allowed_mechanics == frozenset({"hotspot_tap", "select_one"})
    assert gen.allowed_scoring == frozenset({"option_match"})
    assert gen.placeholders(HotspotMapParams(map_id="uk"), EmptyModel()) == frozenset()
    assert gen.picture_refs(HotspotMapParams(map_id="uk", variant="find"), EmptyModel()) == ("map:uk",)
    assert gen.picture_refs(HotspotMapParams(map_id="uk", variant="which", noun="a country"), EmptyModel()) == ()

    with pytest.raises(ValueError, match="Unknown map"):
        gen.generate(
            ctx,
            HotspotMapParams(map_id="missing"),
            EmptyModel(),
            Wording(),
            Step(label="x", scaffolding="supported"),
            random.Random(0),
        )
    built = gen.generate(
        ctx,
        HotspotMapParams(map_id="uk", variant="find"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported", choices=4),
        random.Random(0),
    )
    uk = snapshots.load_etch_maps()["map:uk"]
    target_region = next(r for r in uk.regions if r["id"] == built.answer)
    other_region = next(r for r in uk.regions if r["id"] != built.answer)
    t_pts = tuple((float(p[0]), float(p[1])) for p in target_region["points"])
    o_pts = tuple((float(p[0]), float(p[1])) for p in other_region["points"])

    assert gen.check(built.key, {"point": _interior_point(t_pts)}).correct is True
    other_verdict = gen.check(built.key, {"point": list(_interior_point(o_pts))})
    assert other_verdict.correct is False
    assert other_verdict.reason == f"other:{other_region['id']}"
    outside_verdict = gen.check(built.key, {"point": (0.01, 0.01)})
    assert outside_verdict.correct is False
    assert outside_verdict.reason == "outside"

    assert gen.check(built.key, {"option_id": built.answer}).correct is True
    assert gen.check(built.key, {"option": built.answer}).correct is True
    wrong_opt = gen.check(built.key, {"option_id": other_region["id"]})
    assert wrong_opt.correct is False
    assert wrong_opt.reason == "other_place"
    assert gen.check(built.key, {"option_id": "__unknown__"}).reason is None
    assert gen.check(built.key, {"point": (0.5,)}).correct is False
    assert gen.check(built.key, {}).correct is False

    which = gen.generate(
        ctx,
        HotspotMapParams(map_id="uk", variant="which", noun="a country in the United Kingdom"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported", choices=3),
        random.Random(1),
    )
    assert gen.check(which.key, {"point": (0.5, 0.5)}).correct is False
    assert gen.check(which.key, {"option": which.answer}).correct is True


def test_cycle_wheel_generator_contract_and_checks() -> None:
    gen = CycleWheelGenerator()
    ctx = build_verification_context()
    assert gen.DataModel is EmptyModel
    assert gen.ExtensionsModel is EmptyModel
    assert gen.allowed_mechanics == frozenset({"sequence", "select_one"})
    assert gen.allowed_scoring == frozenset({"arrangement_match", "option_match"})
    assert gen.placeholders(CycleWheelParams(variant="ring", cycle_id="cycle.seasons"), EmptyModel()) == PLACEHOLDERS

    step = Step(label="x", scaffolding="supported", choices=4)
    with pytest.raises(ValueError, match="Unknown cycle"):
        gen.generate(
            ctx,
            CycleWheelParams(variant="ring", cycle_id="cycle.none"),
            EmptyModel(),
            Wording(),
            step,
            random.Random(0),
        )
    with pytest.raises(ValueError, match="Specify either cycle_id or skill"):
        gen.generate(ctx, CycleWheelParams(variant="ring"), EmptyModel(), Wording(), step, random.Random(0))
    with pytest.raises(ValueError, match="No cycles found"):
        gen.generate(
            ctx, CycleWheelParams(variant="ring", skill="science.none"), EmptyModel(), Wording(), step, random.Random(0)
        )
    with pytest.raises(ValueError, match="non-empty noun"):
        gen.generate(
            ctx,
            CycleWheelParams(variant="after", cycle_id="cycle.seasons", noun=" "),
            EmptyModel(),
            Wording(),
            step,
            random.Random(0),
        )

    ring = gen.generate(
        ctx,
        CycleWheelParams(variant="ring", cycle_id="cycle.seasons"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported"),
        random.Random(0),
    )
    samples = gen.sample_responses(ring, ring.key)
    for valid_resp in samples.valid:
        assert gen.check(ring.key, valid_resp).correct is True
    for invalid_resp in samples.invalid:
        assert gen.check(ring.key, invalid_resp).correct is False

    expected = list(ring.key["expected_order"])
    rev_verdict = gen.check(ring.key, {"order": [expected[0], *reversed(expected[1:])]})
    assert rev_verdict.correct is False
    assert rev_verdict.reason == "reversed"

    assert gen.check(ring.key, {}).reason == "missing_placement"
    assert gen.check(ring.key, {"placement": {"unknown": "second"}}).reason == "unknown_piece_or_place"
    assert gen.check(ring.key, {"placement": {expected[1]: "unknown"}}).reason == "unknown_piece_or_place"
    assert gen.check(ring.key, {"placement": {expected[1]: "second"}}).reason == "missing"
    overcrowded = dict.fromkeys(expected[1:], "second")
    assert gen.check(ring.key, {"placement": overcrowded}).reason == "wrong_place"

    after = gen.generate(
        ctx,
        CycleWheelParams(variant="after", cycle_id="cycle.seasons", noun="season"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported", choices=3),
        random.Random(0),
    )
    after_samples = gen.sample_responses(after, after.key)
    assert gen.check(after.key, after_samples.valid[0]).correct is True
    assert gen.check(after.key, after_samples.invalid[0]).correct is False


def test_a_hotspot_kind_named_like_a_built_in_one_reaches_the_learner() -> None:
    tpl = BUILDERS[Mode.FIND_CONTINENT](Mode.FIND_CONTINENT).model_copy(
        update={
            "mechanics": BUILDERS[Mode.FIND_CONTINENT](Mode.FIND_CONTINENT).mechanics.model_copy(
                update={"interaction": "hotspot_tap"}
            )
        }
    )
    out = built_round_to_api(build_template_round(None, tpl.id, level=0, seed=3, spec_override=tpl))
    assert out.interaction == "hotspot_tap"


@pytest.mark.parametrize(("map_id", "sea"), [("oceans", "Pacific Ocean"), ("uk-seas", "North Sea")])
def test_a_map_of_seas_comes_from_etch_and_says_the_sea(monkeypatch: pytest.MonkeyPatch, map_id: str, sea: str) -> None:
    asked: list[str] = []

    def meta(client: EtchClient, name: str, *, look: str | None = None) -> PictureMeta:
        asked.append(name)
        square = [[0.1, 0.1], [0.4, 0.1], [0.4, 0.4]]
        region = {"id": "sea_a", "label": sea, "shape": "polygon", "points": square, "more": [square]}
        other = {"id": "sea_b", "label": "Irish Sea", "shape": "polygon", "points": square}
        return PictureMeta.from_json(
            {"picture_id": 0, "name": name, "look": "educational", "svg_sha256": "a", "width": 800, "height": 400}
            | {"regions": [region, other]}
        )

    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://etch.test")
    monkeypatch.setattr(EtchClient, "meta", meta)
    etchmaps.forget()
    gen = HotspotMapGenerator()
    ctx = build_verification_context()
    step = Step(label="x", scaffolding="supported")
    built = [
        gen.generate(ctx, HotspotMapParams(map_id=map_id), EmptyModel(), Wording(), step, random.Random(seed))
        for seed in range(20)
    ]
    assert f"Find the {sea} on the map." in {b.prompt for b in built}
    drawn = built[0].stimulus["map"]
    assert (drawn["aspect"], drawn["image"]) == (2.0, etchmaps.MAPS[map_id][0])
    assert len(drawn["regions"][0]["points"]) == 3 + 1 + 3 + 2  # the further part walked from the first corner and back
    assert len(asked) == len(set(asked))  # each map is asked for once, then held
    params = HotspotMapParams(map_id=map_id, variant="which", noun="a sea")
    with pytest.raises(ValueError, match="countries or continents"):
        gen.generate(ctx, params, EmptyModel(), Wording(), step, random.Random(1))
    etchmaps.forget()


def test_a_sea_map_needs_etch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FLASHTAP_ETCH_URL", raising=False)
    etchmaps.forget()
    with pytest.raises(ValueError, match="strata-etch"):
        HotspotMapGenerator().generate(
            build_verification_context(),
            HotspotMapParams(map_id="oceans"),
            EmptyModel(),
            Wording(),
            Step(label="x", scaffolding="supported"),
            random.Random(1),
        )


def test_a_silent_etch_is_not_asked_again_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def meta(client: EtchClient, name: str, *, look: str | None = None) -> PictureMeta:
        asked.append(name)
        raise Unavailable("down")

    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://etch.test")
    monkeypatch.setattr(EtchClient, "meta", meta)
    etchmaps.forget()
    assert etchmaps.load("uk") is None
    assert etchmaps.load("world") is None
    assert len(asked) == len(set(asked))  # each map is asked for once, then held
    etchmaps.forget()


def test_a_steps_choices_narrows_the_places_to_tap() -> None:
    gen = HotspotMapGenerator()
    ctx = build_verification_context()
    step = Step(label="x", scaffolding="supported", choices=3)
    for seed in range(20):
        built = gen.generate(ctx, HotspotMapParams(map_id="world"), EmptyModel(), Wording(), step, random.Random(seed))
        ids = [g["id"] for g in built.stimulus["map"]["regions"]]
        assert ids == [o.id for o in built.options]
        assert len(ids) == 3
        assert built.answer in ids


def test_a_map_etch_draws_is_a_known_picture(monkeypatch: pytest.MonkeyPatch) -> None:
    square = [(0.1, 0.1), (0.4, 0.1), (0.4, 0.4)]
    drawn = MapPicture(title="t", aspect=2.0, regions=[MapRegion(id="a", label="A", points=square)])
    monkeypatch.setattr(etchmaps, "load", lambda map_id: drawn)
    assert [r["id"] for r in build_verification_context().etch_assets["map:oceans"].regions] == ["a"]


@pytest.mark.parametrize(("map_id", "noun"), [("uk", "country"), ("oceans", "ocean"), ("uk-seas", "sea")])
def test_a_place_is_coloured_in_to_be_named(monkeypatch: pytest.MonkeyPatch, map_id: str, noun: str) -> None:
    labels = ["Irish Sea", "North Sea", "English Channel", "Atlantic Ocean"]
    square = [(0.0, 0.0), (0.1, 0.0), (0.1, 0.1)]
    etch = MapPicture(
        title="Map",
        aspect=1.0,
        regions=[MapRegion(id=n.lower().replace(" ", "_"), label=n, points=square) for n in labels],
        image="map:uk tap_seas=irish sea,north sea" if map_id == "uk-seas" else "map:uk",
    )
    monkeypatch.setattr(etchmaps, "load", lambda _: etch)
    built = HotspotMapGenerator().generate(
        build_verification_context(),
        HotspotMapParams(map_id=map_id, variant="name"),
        EmptyModel(),
        Wording(),
        Step(label="x", scaffolding="supported", choices=3),
        random.Random(1),
    )
    missed = next(o for o in built.options if not o.correct)
    assert missed.feedback.startswith("No. ")
    assert (missed.label in missed.feedback, " is " in missed.feedback) == (True, True)
    assert missed.reveal.startswith("It was the " if "Sea" in missed.reveal or "Ocean" in missed.reveal else "It was ")
    target = next(o for o in built.options if o.correct)
    assert built.prompt == f"Which {noun} is coloured in?"
    assert built.pictures == (f"map:uk+highlight={target.label.lower().replace(' ', '+')}",)
    assert built.stimulus == {"show": built.pictures[0]}
    assert len(built.options) == 3
    gen = HotspotMapGenerator()
    assert gen.check(built.key, {"option": built.answer}).correct
    assert not gen.check(built.key, {"option": next(o.id for o in built.options if not o.correct)}).correct


def test_naming_needs_etch_and_a_map_it_can_colour(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(etchmaps, "load", lambda _: None)
    for map_id, said in (("uk", "needs strata-etch"), ("world", "colours in one place")):
        with pytest.raises(ValueError, match=said):
            HotspotMapGenerator().generate(
                build_verification_context(),
                HotspotMapParams(map_id=map_id, variant="name"),
                EmptyModel(),
                Wording(),
                Step(label="x", scaffolding="supported"),
                random.Random(1),
            )


def test_the_checker_knows_each_map_with_a_place_coloured_in(monkeypatch: pytest.MonkeyPatch) -> None:
    square = [(0.0, 0.0), (0.1, 0.0), (0.1, 0.1)]
    etch = MapPicture(
        title="Map", aspect=1.0, regions=[MapRegion(id="a", label="Irish Sea", points=square)], image="map:uk"
    )
    monkeypatch.setattr(etchmaps, "load", lambda _: etch)
    assets = build_verification_context().etch_assets
    assert assets is not None
    assert "map:uk+highlight=irish+sea" in assets


def test_a_wrong_tap_on_a_map_says_where_the_place_is() -> None:
    gen = HotspotMapGenerator()
    step = Step(label="x", scaffolding="supported")
    ctx = build_verification_context()
    own = HotspotMapParams(map_id="uk", hints={"wales": "next to the Irish Sea."})
    # A seed whose target is the place overridden.
    find = next(
        r
        for seed in range(50)
        if (r := gen.generate(ctx, own, EmptyModel(), Wording(), step, random.Random(seed))).options
        and next(o.label for o in r.options if o.correct) == "Wales"
    )
    wrong = next(o for o in find.options if not o.correct)
    assert wrong.feedback.startswith(f"No, that is {wrong.label}. Wales is next to the Irish Sea.")
    assert wrong.reveal == "It was Wales."
    with pytest.raises(ValueError, match="empty for Wales"):
        gen.generate(
            ctx, HotspotMapParams(map_id="uk", hints={"Wales": " "}), EmptyModel(), Wording(), step, random.Random(0)
        )
    with pytest.raises(ValueError, match="not on the 'uk' map: France"):
        gen.generate(
            ctx,
            HotspotMapParams(map_id="uk", hints={"France": "over there"}),
            EmptyModel(),
            Wording(),
            step,
            random.Random(0),
        )


def test_cycle_wheel_takes_the_curriculum_skill_id_and_lists_its_cycles() -> None:
    gen = CycleWheelGenerator()
    params = CycleWheelParams(variant="ring", skill="science.biology.life_cycles_and_survival")
    _, pool = gen._pick_cycle(params, random.Random(0))  # pyright: ignore[reportPrivateUsage]
    assert "cycle.frog" in pool
    described = CycleWheelParams.model_json_schema()["properties"]["cycle_id"]["description"]
    assert all(cycle_id in described for cycle_id in content.load().cycles)

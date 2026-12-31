"""Unit tests for Track B native `Generator`s (literacy, early maths, science; zero templates in Git)."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest
from pydantic import ValidationError
from strata_python.templates import Step, Wording, verify_template

from flashtap.templates import build_verification_context, default_registry
from flashtap.templates.runtime import build_template_round, built_round_to_api
from flashtap.templates.track_b import TRACK_B_GENERATORS
from flashtap.templates.track_b.early_maths import LastNumberGenerator, OneToOneGenerator, VerbalDirectionGenerator
from flashtap.templates.track_b.literacy import (
    ClusterDecodeGenerator,
    GraphemeSoundGenerator,
    MirrorLettersGenerator,
    SentenceReadGenerator,
)
from flashtap.templates.track_b.science import ScienceClassifyGenerator
from tests import _synthetic as syn

TRACK_B_REFS = {g.ref for g in TRACK_B_GENERATORS}
TRACK_B_TPLS = [t for t in syn.synthetic_templates_for_all_generators() if t.generator.ref in TRACK_B_REFS]


def test_track_b_registry_covers_all_8_generators() -> None:
    refs = {g.ref for g in default_registry().list()}
    assert len(TRACK_B_GENERATORS) == 8
    assert refs >= TRACK_B_REFS
    assert {t.generator.ref for t in TRACK_B_TPLS} == TRACK_B_REFS


@pytest.mark.parametrize("tpl", TRACK_B_TPLS, ids=lambda t: t.id)
def test_every_track_b_synthetic_template_passes_verify_draft(tpl) -> None:
    ctx = build_verification_context()
    reg = default_registry()
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=50)
    assert report.ok, f"{tpl.id} failed verification: {report.issues}"
    assert [i for i in report.issues if i.severity == "error"] == []


def test_track_b_generators_check_and_trap_reasons() -> None:
    ctx = build_verification_context()
    step = Step(label="s", scaffolding="supported", choices=3)

    cluster_gen = ClusterDecodeGenerator()
    r = cluster_gen.generate(
        ctx, cluster_gen.ParamsModel(position="initial"), cluster_gen.DataModel(), Wording(), step, random.Random(1)
    )
    assert cluster_gen.check(r.key, {"option": r.answer}).correct is True
    assert cluster_gen.check(r.key, {"option_id": "__wrong__"}).correct is False
    rf = cluster_gen.generate(
        ctx, cluster_gen.ParamsModel(position="final"), cluster_gen.DataModel(), Wording(), step, random.Random(1)
    )
    assert cluster_gen.check(rf.key, {"option": rf.answer}).correct is True

    sent_gen = SentenceReadGenerator()
    rs = sent_gen.generate(ctx, sent_gen.ParamsModel(), sent_gen.DataModel(), Wording(), step, random.Random(2))
    assert sent_gen.check(rs.key, {"option": rs.answer}).correct is True
    assert sent_gen.check(rs.key, {"option_id": "__wrong__"}).correct is False

    mirror_gen = MirrorLettersGenerator()
    assert mirror_gen.expected_cardinality(mirror_gen.ParamsModel(letter_set="bdpq"), mirror_gen.DataModel(), step) == 4
    rm = mirror_gen.generate(
        ctx,
        mirror_gen.ParamsModel(),
        mirror_gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=4),
        random.Random(3),
    )
    wrong_opt = next(o.id for o in rm.options if not o.correct)
    assert mirror_gen.check(rm.key, {"option": wrong_opt}).reason == "misc.english.mirror_letters"

    gpc_gen = GraphemeSoundGenerator()
    assert gpc_gen.expected_cardinality(gpc_gen.ParamsModel(), gpc_gen.DataModel(), step) == 8
    rg = gpc_gen.generate(
        ctx,
        gpc_gen.ParamsModel(include_schwa_trap=True),
        gpc_gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=4),
        random.Random(4),
    )
    name = next(o.id for o in rg.options if o.distractor == "misc.english.letter_name_for_sound")
    assert gpc_gen.check(rg.key, {"option": name}).reason == "misc.english.letter_name_for_sound"
    schwa = next(o.id for o in rg.options if o.distractor == "misc.english.added_schwa")
    assert gpc_gen.check(rg.key, {"option": schwa}).reason == "misc.english.added_schwa"
    with pytest.raises(ValueError, match="exceeds available grapheme sound options"):
        gpc_gen.generate(
            ctx,
            gpc_gen.ParamsModel(include_schwa_trap=True),
            gpc_gen.DataModel(),
            Wording(),
            Step(label="s", scaffolding="supported", choices=11),
            random.Random(4),
        )

    ln_gen = LastNumberGenerator()
    rln = ln_gen.generate(
        ctx,
        ln_gen.ParamsModel(min_count=2, max_count=2),
        ln_gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=4),
        random.Random(5),
    )
    assert ln_gen.check(rln.key, {"option": rln.answer}).correct is True
    assert ln_gen.check(rln.key, {"option": "1"}).correct is False
    rln_hi = ln_gen.generate(
        ctx,
        ln_gen.ParamsModel(min_count=12, max_count=12),
        ln_gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=4),
        random.Random(5),
    )
    assert len(rln_hi.options) == 4
    rln_five = ln_gen.generate(
        ctx,
        ln_gen.ParamsModel(min_count=2, max_count=2),
        ln_gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=5),
        random.Random(5),
    )
    assert len(rln_five.options) == 4

    oo_gen = OneToOneGenerator()
    roo = oo_gen.generate(
        ctx, oo_gen.ParamsModel(min_items=4, max_items=4), oo_gen.DataModel(), Wording(), step, random.Random(6)
    )
    assert oo_gen.check(roo.key, {"option": "skipped"}).reason == "skipped_item"
    assert oo_gen.check(roo.key, {"option": "double"}).reason == "double_counted"
    double_opt = next(o for o in roo.options if o.id == "double")
    double_nums = double_opt.label.split()
    assert len(double_nums) == 5
    assert set(double_nums) == {"1", "2", "3", "4"}
    with pytest.raises(ValidationError):
        ln_gen.ParamsModel(min_count=6, max_count=3)
    with pytest.raises(ValidationError):
        oo_gen.ParamsModel(min_items=6, max_items=3)
    with pytest.raises(ValidationError):
        VerbalDirectionGenerator().ParamsModel(min_start=10, max_start=5)

    vd_gen = VerbalDirectionGenerator()
    rvd = vd_gen.generate(
        ctx,
        vd_gen.ParamsModel(direction="backwards", min_start=3, max_start=5),
        vd_gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=4),
        random.Random(7),
    )
    assert vd_gen.check(rvd.key, {"option": rvd.answer}).correct is True
    rvd2 = vd_gen.generate(
        ctx,
        vd_gen.ParamsModel(direction="forwards"),
        vd_gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=2),
        random.Random(8),
    )
    assert len(rvd2.options) == 2

    sci_gen = ScienceClassifyGenerator()
    extra_data = sci_gen.DataModel.model_validate(
        {
            "items": [
                {"id": "a", "label": "dog", "picture": "dog", "category": "living", "fact": "Living."},
                {"id": "b", "label": "rock", "picture": "rock", "category": "never", "fact": "Never."},
                {"id": "t1", "label": "sun", "picture": "sun", "category": "never", "fact": "Trap 1.", "trap": "t1"},
                {"id": "t2", "label": "star", "picture": "star", "category": "never", "fact": "Trap 2.", "trap": "t2"},
            ],
            "prompts": [
                {"category": "living", "prompt": "Living?"},
                {"category": "never", "prompt": "Never?"},
            ],
        }
    )
    extra_params = sci_gen.ParamsModel.model_validate({"categories": ["living"], "include_traps": True})
    assert sci_gen.expected_cardinality(extra_params, extra_data, step) == 1
    assert "sun" in sci_gen.picture_refs(extra_params, extra_data)
    saw_trap = False
    for seed in range(40):
        rx = sci_gen.generate(
            ctx,
            extra_params,
            extra_data,
            Wording(),
            Step(label="s", scaffolding="supported", choices=4),
            random.Random(seed),
        )
        assert len(rx.options) == 4
        for opt in rx.options:
            if not opt.correct and opt.id == "t1":
                assert sci_gen.check(rx.key, {"option": "t1"}).reason == "t1"
                saw_trap = True
    assert saw_trap


def test_a_step_about_some_categories_draws_wrong_answers_from_them() -> None:
    gen = ScienceClassifyGenerator()
    data = gen.DataModel.model_validate(syn.synthetic_science_data())
    categories = [p.category for p in data.prompts][:2]
    params = gen.ParamsModel(categories=tuple(categories))
    step = Step(label="s", scaffolding="supported", choices=2)
    of = {item.id: item.category for item in data.items}
    for seed in range(40):
        built = gen.generate(build_verification_context(), params, data, Wording(), step, random.Random(seed))
        assert {of[o.id] for o in built.options} <= set(categories)


def test_a_step_without_traps_never_shows_one() -> None:
    gen = ScienceClassifyGenerator()
    data = gen.DataModel.model_validate(syn.synthetic_science_data())
    items = list(data.model_dump()["items"])
    trap = {**items[0], "id": "trapped", "label": "trapped", "trap": "misc.science.fire_is_alive"}
    data = gen.DataModel.model_validate({**data.model_dump(), "items": [*items, trap]})
    params = gen.ParamsModel(include_traps=False)
    step = Step(label="s", scaffolding="supported", choices=2)
    for seed in range(80):
        built = gen.generate(build_verification_context(), params, data, Wording(), step, random.Random(seed))
        assert "trapped" not in {o.id for o in built.options}


def test_how_many_shows_the_counted_group_as_pictures() -> None:
    tpl = next(t for t in TRACK_B_TPLS if t.generator.ref.startswith("flashtap.last_number_check"))
    out = built_round_to_api(build_template_round(None, tpl.id, level=0, seed=11, spec_override=tpl))
    display = out.stimulus["display"]
    assert display["groups"] == [[out.pictures[0]] * int(out.answer or 0)]
    assert out.pictures[0].startswith("noto:")


@pytest.mark.parametrize(("name", "drawn"), [("dog", "noto:dog"), ("no-such-art", "")])
def test_a_picture_asked_for_by_name_is_drawn_or_left_out(name: str, drawn: str) -> None:
    tpl = next(t for t in TRACK_B_TPLS if t.generator.ref.startswith("flashtap.last_number_check"))
    b = build_template_round(None, tpl.id, level=0, seed=11, spec_override=tpl)
    stimulus = {**b.built.stimulus, "show": f"picture:{name}"}
    b = replace(b, built=replace(b.built, stimulus=stimulus))
    assert built_round_to_api(b).stimulus["show"] == drawn

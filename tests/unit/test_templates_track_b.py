"""Unit tests for Track B native `Generator`s and DB-backed `RoundTemplate`s (literacy, early maths, science)."""

from __future__ import annotations

import json
import random

import pytest
from pydantic import ValidationError
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.templates import Step, Wording, verify_template
from strata_python.templates.store import TemplateStore

from flashtap import cli
from flashtap.learners import db as learner_db
from flashtap.learners import models
from flashtap.templates import build_verification_context, default_registry
from flashtap.templates.seed import catalogue_assets, seed_database
from flashtap.templates.track_b import TRACK_B_GENERATORS, build_track_b_templates, seed_track_b
from flashtap.templates.track_b.early_maths import LastNumberGenerator, OneToOneGenerator, VerbalDirectionGenerator
from flashtap.templates.track_b.literacy import (
    ClusterDecodeGenerator,
    GraphemeSoundGenerator,
    MirrorLettersGenerator,
    SentenceReadGenerator,
)
from flashtap.templates.track_b.science import ScienceClassifyGenerator


def test_track_b_registry_and_template_count() -> None:
    reg = default_registry()
    refs = {g.ref for g in reg.list()}
    for gen in TRACK_B_GENERATORS:
        assert gen.ref in refs
    templates = build_track_b_templates()
    assert len(templates) == 17
    ids = [t.id for t in templates]
    assert len(ids) == len(set(ids))
    # Ensure every template uses a descriptive Etch asset name (zero raw noto:/lucide: leaks).
    assets = catalogue_assets()
    for tpl in templates:
        assert not tpl.icon.picture.lower().startswith(("noto:", "lucide:"))
        assert tpl.icon.picture in assets


@pytest.mark.parametrize("tpl", build_track_b_templates(), ids=lambda t: t.id)
def test_every_track_b_template_passes_verify_draft_200_seeds(tpl) -> None:
    ctx = build_verification_context()
    reg = default_registry()
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, f"{tpl.id} failed verification: {report.issues}"
    errors = [i for i in report.issues if i.severity == "error"]
    assert errors == []


def test_track_b_covers_all_required_scope_skills() -> None:
    covered = {
        link.skill for tpl in build_track_b_templates() for link in tpl.curriculum.skills if link.role == "primary"
    }
    required = {
        "english.word_reading.gpc_initial_clusters",
        "english.word_reading.gpc_final_clusters",
        "english.word_reading.read_sentences_fluently",
        "english.word_reading.letters_identify",
        "english.word_reading.sound_from_grapheme",
        "maths.number.cardinality.last_number",
        "maths.number.cardinality.one_to_one",
        "maths.number.verbal.forwards_backwards",
        "science.biology.plant_parts",
        "science.biology.living_dead_never_alive",
        "science.biology.animal_food_water",
        "science.biology.plants_need_water_light",
        "science.biology.human_body_and_senses",
        "science.materials.name_everyday_materials",
        "science.forces.early_push_pull",
        "science.forces.light_and_sound_early",
        "science.earth.weather_observation",
    }
    assert required <= covered


def test_track_b_generators_check_and_trap_reasons() -> None:
    ctx = build_verification_context()
    step = Step(label="s", scaffolding="supported", choices=3)

    cluster_gen = ClusterDecodeGenerator()
    r = cluster_gen.generate(
        ctx, cluster_gen.ParamsModel(position="initial"), cluster_gen.DataModel(), Wording(), step, random.Random(1)
    )
    assert cluster_gen.check(r.key, {"option": r.answer}).correct is True
    assert cluster_gen.check(r.key, {"option_id": "__wrong__"}).correct is False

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
    assert gpc_gen.check(rg.key, {"option": "name"}).reason == "misc.english.letter_name_for_sound"
    assert gpc_gen.check(rg.key, {"option": "schwa"}).reason == "misc.english.added_schwa"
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
    # Double-counting distractor keeps every 1..count number present while repeating one count.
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
    vd_edge = vd_gen.generate(
        ctx,
        vd_gen.ParamsModel(direction="backwards", min_start=3, max_start=5),
        vd_gen.DataModel(),
        Wording(),
        Step(label="s", scaffolding="supported", choices=4),
        random.Random(0),
    )
    assert len(vd_edge.options) >= 2

    sci_gen_extra = ScienceClassifyGenerator()
    extra_data = sci_gen_extra.DataModel.model_validate(
        {
            "items": [
                {"id": "a", "label": "dog", "picture": "dog", "category": "living", "fact": "Living."},
                {"id": "b", "label": "rock", "picture": "rock", "category": "never", "fact": "Never."},
                {"id": "t1", "label": "fire", "picture": "fire", "category": "never", "fact": "Trap 1.", "trap": "t1"},
                {"id": "t2", "label": "sun", "picture": "sun", "category": "never", "fact": "Trap 2.", "trap": "t2"},
            ],
            "prompts": [
                {"category": "living", "prompt": "Living?"},
                {"category": "never", "prompt": "Never?"},
            ],
        }
    )
    extra_params = sci_gen_extra.ParamsModel.model_validate({"categories": ["living"], "include_traps": True})
    for seed in range(20):
        rx = sci_gen_extra.generate(
            ctx,
            extra_params,
            extra_data,
            Wording(),
            Step(label="s", scaffolding="supported", choices=4),
            random.Random(seed),
        )
        assert len(rx.options) == 4

    sci_tpl = next(t for t in build_track_b_templates() if t.id == "science_living_or_not")
    sci_gen = ScienceClassifyGenerator()
    data = sci_gen.DataModel.model_validate(sci_tpl.generator.data)
    params = sci_gen.ParamsModel.model_validate({"categories": ["living", "dead", "never"], "include_traps": True})
    assert sci_gen.expected_cardinality(params, data, step) == 13
    assert "fire" in sci_gen.picture_refs(params, data)
    saw_fire_trap = False
    for seed in range(40):
        rsci = sci_gen.generate(
            ctx, params, data, Wording(), Step(label="s", scaffolding="supported", choices=4), random.Random(seed)
        )
        for opt in rsci.options:
            if not opt.correct and opt.id == "fire":
                assert sci_gen.check(rsci.key, {"option": "fire"}).reason == "misc.science.fire_is_alive"
                saw_fire_trap = True
    assert saw_fire_trap


def test_seed_track_b_idempotent() -> None:
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            seed_database(eng, include_legacy=False)
            first = seed_track_b(eng)
            assert first == {"seeded": 17, "skipped": 0}
            second = seed_track_b(eng)
            assert second == {"seeded": 0, "skipped": 17}
            store = TemplateStore(eng, models.TEMPLATES)
            row = store.get_template("science_living_or_not")
            assert row is not None
            assert row.status == "draft"
            ver = store.get_version("science_living_or_not", 1)
            assert ver is not None
            assert json.loads(ver.spec.model_dump_json())["id"] == "science_living_or_not"
        finally:
            eng.dispose()


def test_cli_templates_seed_track_b(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["templates", "seed", "--native-only", "--track-b", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["track_b_seeded"] == 17
    assert payload["track_b_skipped"] == 0
    assert cli.main(["templates", "seed", "--native-only", "--track-b"]) == 0
    assert "track_b seeded 0 skipped 17" in capsys.readouterr().out

"""Unit tests for Track B Part 2 MEP maths templates wired to `strata_python.maths` (`v1.0.18`)."""

from __future__ import annotations

import json

import pytest
from strata_python.db.scratch import scratch_database
from strata_python.db.testing import scratch_engine
from strata_python.templates import verify_template
from strata_python.templates.store import TemplateStore

from flashtap import cli
from flashtap.learners import db as learner_db
from flashtap.learners import models
from flashtap.templates import build_verification_context, default_registry
from flashtap.templates.seed import catalogue_assets, seed_database
from flashtap.templates.track_b_mep import (
    MATHS_GENERATORS,
    build_mep_maths_templates,
    seed_mep_maths,
)


def test_mep_maths_generators_registered_and_unique() -> None:
    refs = {g.ref for g in default_registry().list()}
    for gen in MATHS_GENERATORS:
        assert gen.ref in refs
    templates = build_mep_maths_templates()
    assert len(templates) == 21
    assert len({t.id for t in templates}) == 21
    assert {t.generator.ref for t in templates} == {g.ref for g in MATHS_GENERATORS}
    assets = catalogue_assets()
    for tpl in templates:
        assert tpl.icon.picture in assets
        assert not tpl.icon.picture.lower().startswith(("noto:", "lucide:"))


@pytest.mark.parametrize("tpl", build_mep_maths_templates(), ids=lambda t: t.id)
def test_every_mep_maths_template_passes_verify_draft_200_seeds(tpl) -> None:
    ctx = build_verification_context()
    reg = default_registry()
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, f"{tpl.id} failed verification: {report.issues}"
    errors = [i for i in report.issues if i.severity == "error"]
    assert errors == []


def test_seed_mep_maths_idempotent() -> None:
    with scratch_database(False) as db_url:
        eng = scratch_engine(db_url)
        try:
            learner_db.PROJECT.upgrade(eng)
            seed_database(eng)
            assert seed_mep_maths(eng) == {"seeded": 21, "skipped": 0}
            assert seed_mep_maths(eng) == {"seeded": 0, "skipped": 21}
            store = TemplateStore(eng, models.TEMPLATES)
            row = store.get_template("number_pyramid")
            assert row is not None
            assert row.status == "draft"
            ver = store.get_version("number_pyramid", 1)
            assert ver is not None
            assert json.loads(ver.spec.model_dump_json())["generator"]["ref"] == "strata.maths.number_pyramid"
        finally:
            eng.dispose()


def test_cli_templates_seed_mep_maths(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["templates", "seed", "--native-only", "--mep-maths", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["mep_seeded"] == 21
    assert payload["mep_skipped"] == 0
    assert cli.main(["templates", "seed", "--native-only", "--mep-maths"]) == 0
    assert "mep seeded 0 skipped 21" in capsys.readouterr().out

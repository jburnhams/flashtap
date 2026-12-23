"""Unit tests for Track B Part 2 MEP maths generator registration (`strata.maths.*@1`, zero templates in Git)."""

from __future__ import annotations

import pytest
from strata_python.templates import verify_template

from flashtap.templates import build_verification_context, default_registry
from flashtap.templates.track_b_mep import MATHS_GENERATORS
from tests import _synthetic as syn

MEP_TEMPLATES = [t for t in syn.synthetic_templates_for_all_generators() if t.generator.ref.startswith("strata.maths.")]


def test_mep_maths_generators_registered_and_unique() -> None:
    refs = {g.ref for g in default_registry().list()}
    for gen in MATHS_GENERATORS:
        assert gen.ref in refs
    assert len(MEP_TEMPLATES) == 45
    assert len({t.id for t in MEP_TEMPLATES}) == len(MEP_TEMPLATES)
    assert {t.generator.ref for t in MEP_TEMPLATES} == {g.ref for g in MATHS_GENERATORS}


@pytest.mark.parametrize("tpl", MEP_TEMPLATES, ids=lambda t: t.id)
def test_every_mep_maths_synthetic_template_passes_verify_draft(tpl) -> None:
    ctx = build_verification_context()
    reg = default_registry()
    report = verify_template(tpl, reg, ctx, mode="draft", seeds=200)
    assert report.ok, f"{tpl.id} failed verification: {report.issues}"
    assert [i for i in report.issues if i.severity == "error"] == []

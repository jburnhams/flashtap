"""The runtime catalog is built once and again only when the template tables change."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import update
from strata_python.templates import runtime as shared_runtime
from strata_python.templates.store import TemplateStore

from flashtap.learners import db, models
from flashtap.templates import runtime
from tests import _synthetic as syn


def test_catalog_is_reused_until_a_template_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine = db.open_engine(f"sqlite:///{tmp_path / 'cache.db'}")
    store = TemplateStore(engine, models.TEMPLATES)
    spec = next(iter(syn.synthetic_templates_for_modes([runtime.rounds.Mode.COUNTING]).values()))
    store.save_version(spec, author="human")
    built: list[int] = []
    load = shared_runtime.load_runtime_templates

    def counted(*args: object, **kwargs: object):
        built.append(1)
        return load(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(shared_runtime, "load_runtime_templates", counted)
    first = runtime.load_runtime_templates(engine)
    again = runtime.load_runtime_templates(engine)
    assert len(built) == 1
    assert again == first
    assert again is not first
    again.clear()  # a caller's copy, not the cache
    assert runtime.load_runtime_templates(engine) == first

    store.publish(spec.id, 1)
    assert runtime.load_runtime_templates(engine)[spec.id].status == "live"
    assert len(built) == 2

    t = models.TEMPLATES.templates
    with engine.begin() as c:  # a trial's counts, written as each attempt is observed
        c.execute(update(t).where(t.c.id == spec.id).values(trial_version=1, trial_meta='{"seen": 1}'))
    assert runtime.load_runtime_templates(engine)[spec.id].trial_meta == {"seen": 1}
    assert len(built) == 3

    assert runtime.load_runtime_templates(engine, include_drafts=False)  # kept apart from the default's
    assert len(built) == 4
    runtime.load_runtime_templates(engine)
    assert len(built) == 4
    engine.dispose()

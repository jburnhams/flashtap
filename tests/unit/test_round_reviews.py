"""A round review kept on the version it saw (`templates/reviews.py`), which is what makes a draft ready for watch."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from strata_python.templates.store import TemplateStore

from flashtap import cli
from flashtap.engine import marks
from flashtap.learners import db as learner_db
from flashtap.learners import models
from flashtap.templates import reviews
from tests.unit.test_trial_replay import _engine, _plant_spec


def test_a_clean_round_review_is_saved_on_the_version_it_saw(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    eng = _engine(tmp_path)

    def checked(ok: bool) -> None:
        (tmp_path / "kind").mkdir(exist_ok=True)
        report = {"ok": ok, "rounds": [{"id": "kind-L0-s1", "ok": ok, "issues": []}]}
        (tmp_path / "kind" / "render-report.json").write_text(json.dumps(report), encoding="utf-8")

    try:
        store = TemplateStore(eng, models.TEMPLATES)
        store.save_version(_plant_spec("kind"), author="human", review_summary=None)
        run = {
            "id": 7,
            "status": "done",
            "outcome": {"status": "done"},
            "created": "2999-01-01T00:00:00Z",
            "resolved_model": "reviewer",
        }
        clean = {"kind": "kind", "run": run, "findings": [], "solver_disagreed": [], "notes": []}
        text = json.dumps(clean, indent=1) + "\n" + json.dumps({**clean, "kind": "absent"})
        assert [r["kind"] for r in reviews.parse_reviews(text)] == ["kind", "absent"]

        def record(review: dict[str, Any], solver: str = "solver") -> str:
            return reviews.record_review(eng, review, solver_model=solver, kits=tmp_path)

        assert record({**clean, "kind": "absent"}) == "skipped: no saved template"
        assert record({**clean, "run": {**run, "status": "failed"}}) == "skipped: the review did not finish"
        early = {**run, "created": "2000-01-01T00:00:00"}
        assert record({**clean, "run": early}) == "skipped: changed since the review"
        assert record(clean) == "skipped: the screenshot checks did not run"
        checked(False)
        assert record(clean) == "findings"
        checked(True)
        assert record({**clean, "findings": [{"severity": "minor"}]}) == "findings"
        busy = "The second model could not look at kind-L0-s1: 503"
        assert record({**clean, "notes": [busy]}) == "clean"  # says nothing about the round
        assert record({**clean, "not_looked": ["kind-L0-s1"]}) == "clean"
        assert record({**clean, "notes": [busy, busy.replace("s1", "s2")]}) == "findings"  # no second look to speak of
        assert record({**clean, "notes": ["A round was not tried."]}) == "findings"
        assert record(clean, solver="reviewer") == "findings"  # one model family is not two
        assert record({**clean, "findings": [{"severity": "nit"}]}) == "clean"  # a nit holds nothing back
        assert record(clean) == "clean"
        version = store.get_version("kind", 1)
        assert version is not None
        assert version.review_summary is not None
        assert marks.ready("draft", None, version.review_summary)  # so the night job may make it, on watch
        assert "negative_steps" not in version.review_summary  # that reviewer did not say
        assert record({**clean, "negative_steps": [2, 1]}) == record(clean) == "clean"
        version = store.get_version("kind", 1)
        assert version is not None
        assert version.review_summary is not None
        assert version.review_summary["negative_steps"] == [1, 2]

        opened = learner_db.open_engine
        monkeypatch.setattr(learner_db, "open_engine", lambda *a, **k: opened(f"sqlite:///{tmp_path / 'trials.db'}"))
        # Unrevised, a minor and a solver's disagreement hold it back.
        minor = {**clean, "findings": [{"severity": "minor"}]}
        disputed = {**clean, "solver_disagreed": ["kind-L0-s1"]}
        assert record(minor) == "findings"
        assert record(disputed) == "findings"

        # Revised after a review that found something: minors and disagreements no longer hold it, worse still does.
        assert record(minor) == "findings"
        store.save_version(_plant_spec("kind"), author="human", review_summary=None)
        later = {**run, "id": 8}
        assert record({**minor, "run": later}) == "clean"
        assert record({**disputed, "run": later}) == "clean"
        for worse in ({"severity": "major"}, {"severity": "minor", "category": "wrong_answer"}):
            assert record({**clean, "run": later, "findings": [worse]}) == "findings"
        assert record({**disputed, "run": later, "findings": [{"severity": "blocker"}]}) == "findings"

        out = tmp_path / "review.json"
        out.write_text(json.dumps({**clean, "kind": "absent"}), encoding="utf-8")
        args = ["templates", "record-review", str(out), "--solver-model", "solver", "--kits", str(tmp_path)]
        capsys.readouterr()
        assert cli.main(args) == 0
        assert capsys.readouterr().out == "absent: skipped: no saved template\n"
        out.write_text("not json", encoding="utf-8")
        assert cli.main(args) == 2
    finally:
        eng.dispose()

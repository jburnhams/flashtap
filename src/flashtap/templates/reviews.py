"""Keep what a round review found on the version it reviewed, so a clean one can start its own trial.

`strata-agent round-review --json` writes one object per kind. A version is credited only if it is the one the run saw
(saved before the run began) and it verifies again. A review is clean when it finished, found nothing but nits, the solver agreed
with every key and two model families took part (`strata_python.templates.trial.is_perfect_review`).
"""

from __future__ import annotations

import datetime
import json
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, cast

from sqlalchemy import update
from sqlalchemy.engine import Engine
from strata_python.templates.api import verification_summary
from strata_python.templates.store import TemplateStore
from strata_python.templates.trial import is_perfect_review

from flashtap.learners import models
from flashtap.templates import api as templates_api


def parse_reviews(text: str) -> Iterator[dict[str, Any]]:
    """The review objects in `text`, which holds them one after another."""
    decoder, at = json.JSONDecoder(), 0
    text = text.strip()
    while at < len(text):
        value, at = decoder.raw_decode(text, at)
        yield cast("dict[str, Any]", value)
        while at < len(text) and text[at].isspace():
            at += 1


def _when(value: str) -> datetime.datetime:
    at = datetime.datetime.fromisoformat(value)
    return at if at.tzinfo else at.replace(tzinfo=datetime.UTC)


def _render_defects(kits: Path, kind: str) -> list[str] | None:
    """What the screenshot checks found in the kit that was reviewed; None when they did not run."""
    path = kits / kind / "render-report.json"
    if not path.is_file():
        return None
    report = json.loads(path.read_text(encoding="utf-8"))
    bad = [str(r["id"]) for r in report["rounds"] if not r["ok"]]
    return bad if bad or report["ok"] else ["render report not ok"]


def record_review(engine: Engine, review: Mapping[str, Any], *, solver_model: str, kits: Path) -> str:
    """Save `review` on its kind's latest version and say what happened: `clean`, `findings` or why it was skipped."""
    kind = str(review["kind"])
    run = cast("Mapping[str, Any]", review["run"])
    outcome = cast("Mapping[str, Any]", run.get("outcome") or {})
    if run.get("status") != "done" or outcome.get("status") != "done":
        return "skipped: the review did not finish"
    store = TemplateStore(engine, models.TEMPLATES)
    row = store.get_template(kind)
    if row is None:
        return "skipped: no saved template"
    version = store.get_version(kind, row.latest_version)
    if version is None or _when(str(version.created_at)) > _when(str(run["created"])):
        return "skipped: changed since the review"
    report = templates_api.verify_version(engine, kind, row.latest_version, mode="draft")
    if report is None or not report.ok:
        return "skipped: does not verify"
    checked = verification_summary(report)
    # A nit is polish a learner is not harmed by: kept to be read, and it holds nothing back.
    nits = [f for f in review.get("findings", []) if f.get("severity") == "nit"]
    findings = [*(f for f in review.get("findings", []) if f.get("severity") != "nit"), *review.get("notes", [])]
    defects = _render_defects(kits, kind)
    if defects is None:
        return "skipped: the screenshot checks did not run"
    summary = {
        **(version.review_summary or {}),
        **checked,
        "verify_errors": checked["errors"],
        "verify_warnings": checked["warnings"],
        "review_findings": findings,
        "review_nits": nits,
        "render_defects": defects,
        "sanity_ok": not review.get("solver_disagreed"),
        "model_families": sorted({str(run["resolved_model"]), solver_model}),
        "review_run_id": run["id"],
    }
    table = models.TEMPLATES.versions
    with engine.begin() as conn:
        conn.execute(
            update(table)
            .where(table.c.template_id == kind, table.c.version == row.latest_version)
            .values(review_summary=json.dumps(summary, sort_keys=True))
        )
    return "clean" if is_perfect_review(summary) else "findings"

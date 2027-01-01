"""Keep what a round review found on the version it reviewed, so a clean one can start its own trial.

`strata-agent round-review --json` writes one object per kind. A version is credited only if it is the one the run saw
(saved before the run began) and it verifies again. A review is clean when it finished, found nothing but nits, the solver agreed
with every key and two model families took part (`strata_python.templates.trial.is_perfect_review`).

Once a kind has been revised after a review that found something, a later review's minor findings are kept
(`review_minors`) without holding it back, and so is a solver's disagreement where the reviewer found nothing worse:
each run finds other small points, so waiting for none would never end. A blocker, a major, a doubt about the keyed
answer or a run note still holds it.
"""

from __future__ import annotations

import datetime
import json
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, cast

from sqlalchemy import update
from sqlalchemy.engine import Engine
from strata_python.templates.store import TemplateStore
from strata_python.templates.trial import is_perfect_review

from flashtap.engine import marks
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


def _holds_back(finding: Mapping[str, Any]) -> bool:
    """Whether a finding is one no amount of earlier fixing excuses."""
    return finding.get("severity") not in ("nit", "minor") or finding.get("category") == "wrong_answer"


def _fixed_once(store: TemplateStore, kind: str, latest: int, run_id: object) -> bool:
    """Whether this version is a revision and some earlier review of the kind found something.

    A fix can be to the generator or the board, so the earlier review may be of this same version.
    """
    if latest <= 1:
        return False
    for version in store.list_versions(kind):
        summary = version.review_summary or {}
        if summary.get("review_run_id") != run_id and (summary.get("review_findings") or summary.get("review_minors")):
            return True
    return False


def _unchecked(review: Mapping[str, Any]) -> list[object]:
    """What only says the second model could not be asked about a screenshot (its provider was busy), which is
    nothing about the round. One is excused, as the reviewer saw every screenshot itself; more, and the second look did
    not really happen, so they hold the kind back until it is reviewed again. A newer
    reviewer lists them in `not_looked`, an older one among its notes."""
    older = [n for n in review.get("notes", []) if "could not look at" in str(n)]
    missed = [*older, *review.get("not_looked", [])]
    return missed if len(missed) <= 1 else []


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
    checked = templates_api.summary_of(report)
    found = list(review.get("findings", []))
    notes = [*review.get("notes", []), *review.get("not_looked", [])]
    unchecked = _unchecked(review)
    fixed = _fixed_once(store, kind, row.latest_version, run["id"])
    # A nit is polish a learner is not harmed by: kept to be read, and it holds nothing back. A minor joins it once the
    # kind has had a fix.
    nits = [f for f in found if f.get("severity") == "nit"]
    minors = [f for f in found if fixed and f.get("severity") == "minor" and not _holds_back(f)]
    findings = [*(f for f in found if f not in nits and f not in minors), *(n for n in notes if n not in unchecked)]
    disagreed = list(review.get("solver_disagreed") or [])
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
        "review_minors": minors,
        "review_unchecked": unchecked,
        "solver_disagreed": disagreed,
        "render_defects": defects,
        "sanity_ok": not disagreed or (fixed and not any(_holds_back(f) for f in found)),
        "model_families": sorted({str(run["resolved_model"]), solver_model}),
        "review_run_id": run["id"],
    }
    if "negative_steps" in review:  # an older reviewer did not say; then what an earlier one said stays
        summary[marks.FOUND] = sorted(marks.found_negative({marks.FOUND: review["negative_steps"]}))
    table = models.TEMPLATES.versions
    with engine.begin() as conn:
        conn.execute(
            update(table)
            .where(table.c.template_id == kind, table.c.version == row.latest_version)
            .values(review_summary=json.dumps(summary, sort_keys=True))
        )
    return "clean" if is_perfect_review(summary) else "findings"

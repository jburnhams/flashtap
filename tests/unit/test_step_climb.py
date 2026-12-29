"""A kind whose steps only add tiles is warned about on save."""

import random
from typing import cast

from strata_python.templates import Step, VerificationContext, VerificationIssue, VerificationReport, Wording

from flashtap.templates.api import CLIMB_WARNING, only_adds_tiles, summary_of
from flashtap.templates.domains import timekeeping as tk
from flashtap.templates.families.charts_dates_timekeeping import TimekeepingGenerator, TimekeepingParams
from flashtap.templates.families.spelling_patterns import (
    SpellingPatternGenerator,
    SpellingPatternParams,
    _of_length,
    _pool,
)


def _spec(*steps):
    return {"steps": [{"choices": c, "params": p, "aids": a} for c, p, a in steps]}


def test_more_tiles_alone_is_warned():
    issue = only_adds_tiles(_spec((2, {}, {}), (3, {}, {}), (4, {}, {})))
    assert issue is not None
    assert issue.severity == "warning"


def test_a_new_ask_or_a_help_taken_away_is_not():
    assert only_adds_tiles(_spec((2, {}, {}), (3, {"top": 20}, {}))) is None
    assert only_adds_tiles(_spec((2, {}, {"read_aloud": True}), (3, {}, {}))) is None
    assert only_adds_tiles(_spec((2, {}, {}))) is None


def test_spelling_steps_can_ask_shorter_then_longer_words():
    pool = _pool("gpc_alt_oa", 2)
    shorter, longer = _of_length(pool, "shorter"), _of_length(pool, "longer")
    assert shorter
    assert longer
    assert max(len(w.word) for w in shorter) <= min(len(w.word) for w in longer)


def test_a_time_ladder_narrows_its_first_step():
    for seed in range(100):
        easy = tk.facts_back(random.Random(seed), 2, 0)
        assert easy.prompt.split()[2] in {"7", "12", "60"}
        assert tk.digits_for_clock(random.Random(seed), 2, 0).answer.endswith(("00", "30"))


def _built(generator, params, seed):
    step = Step(label="step", scaffolding="supported", choices=2)
    ctx = cast("VerificationContext", None)
    return generator.generate(ctx, params, params, Wording(), step, random.Random(seed))


def test_the_generators_use_the_step_params():
    short = max(len(w.word) for w in _of_length(_pool("gpc_alt_oa", 2), "shorter"))
    for seed in range(60):
        spelt = _built(SpellingPatternGenerator(), SpellingPatternParams(group="gpc_alt_oa", length="shorter"), seed)
        assert len(str(spelt.target_word)) <= short
        for mode in ("facts_back", "earlier", "how_long_digits", "digits_for_clock"):
            _built(TimekeepingGenerator(), TimekeepingParams(mode=mode, top=1), seed)
        facts = _built(TimekeepingGenerator(), TimekeepingParams(mode="facts_back", top=0), seed)
        assert facts.prompt.split()[2] in {"7", "12", "60"}


def test_malformed_steps_are_left_to_the_schema_check():
    for steps in (5, "abc", [1, 2], None):
        assert only_adds_tiles({"steps": steps}) is None


def test_the_ladder_warning_does_not_hold_back_a_clean_review():
    issue = VerificationIssue(code=CLIMB_WARNING, severity="warning", stage="distribution", path="/steps", message="m")
    report = VerificationReport(ok=True, mode="draft", issues=[issue])
    assert summary_of(report)["warnings"] == 0
    assert summary_of(report)["issue_codes"] == [CLIMB_WARNING]
    other = VerificationIssue(code="OTHER", severity="warning", stage="distribution", path="/steps", message="m")
    assert summary_of(report.model_copy(update={"issues": [issue, other]}))["warnings"] == 1

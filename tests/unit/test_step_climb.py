"""A kind whose steps only add tiles is warned about on save."""

import random

from flashtap.templates.api import only_adds_tiles
from flashtap.templates.domains import timekeeping as tk
from flashtap.templates.families.spelling_patterns import _of_length, _pool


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

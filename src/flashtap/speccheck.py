"""A sweep over a spec's rounds: does every step make well-formed, answerable, varied rounds for many seeds?

`flashtap kinds check --spec FILE` runs it on a spec file that is not (yet) in the repository, so a spec an author is
writing can be checked before anyone merges it. The structure checks are the kind-neutral ones; whether a round is
*good* (the picture matches the word, the wrong tiles are wrong) is the review's job (docs/round-review.md)."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

from flashtap import rounds, specs
from flashtap.mechanics import Mode


def sweep(path: Path, seeds: int = 1000) -> dict[str, Any]:
    """Load the spec at `path`, make `seeds` rounds at every step and list what is wrong with them."""
    problems: list[str] = []
    try:
        mode = Mode(specs.use_file(path))
    except (ValueError, OSError) as e:
        return {"mode": None, "ok": False, "problems": [f"the spec does not load: {e}"], "steps": []}
    steps: list[dict[str, Any]] = []
    template = rounds.TEMPLATES[mode]
    for level in range(len(template.levels)):
        answers: Counter[str] = Counter()
        bad: Counter[str] = Counter()
        for seed in range(seeds):
            first = rounds.at_level(mode, level, seed)
            if first.model_dump_json() != rounds.at_level(mode, level, seed).model_dump_json():
                bad["the same seed makes two different rounds"] += 1
            options = first.options
            ids = [o.id for o in options]
            right = [o for o in options if o.correct]
            if len(options) < 2:
                bad["fewer than two tiles"] += 1
            if len(set(ids)) != len(ids):
                bad["two tiles share an id"] += 1
            if len(right) != 1:
                bad[f"{len(right)} tiles are right (there must be exactly one)"] += 1
            elif first.answer != right[0].id:
                bad["the answer is not the right tile"] += 1
            if len({o.word for o in options if o.word}) != len([o for o in options if o.word]):
                bad["two tiles print the same word"] += 1
            if any(not o.feedback.strip() for o in options):
                bad["a tile has no feedback line"] += 1
            if not first.prompt.strip():
                bad["the prompt is empty"] += 1
            if right:
                answers[right[0].id] += 1
        for what, n in sorted(bad.items()):
            problems.append(f"step {level}: {what} in {n} of {seeds} rounds")
        steps.append({"step": level, "distinct_answers": len(answers), "most_common_share": _share(answers, seeds)})
        if seeds >= 100 and len(answers) < 3:
            problems.append(f"step {level}: only {len(answers)} different answers in {seeds} rounds")
    return {"mode": mode.value, "ok": not problems, "problems": problems, "steps": steps}


def _share(counts: Counter[str], total: int) -> float:
    return round(max(counts.values()) / total, 3) if counts else 0.0


def report(path: Path, seeds: int) -> str:
    return json.dumps(sweep(path, seeds), indent=1)

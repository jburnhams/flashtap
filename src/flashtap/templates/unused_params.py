"""Advice for a template that sets a param which changes nothing: a `top` on a variant that takes none, or a number
where `top` is a step code, was dropped without a word, and authoring agents only found out from reviews (2026-12-30).

Found by building rounds with and without it rather than from a table, so it cannot fall behind the generators."""

from __future__ import annotations

import random
from collections.abc import Mapping
from typing import Any, cast

from strata_python.templates import RoundTemplate, VerificationContext, VerificationIssue

from flashtap.templates.own_wording import CONTROLS
from flashtap.templates.registry import default_registry

WARNING = "PARAM_CHANGES_NOTHING"
# Twenty missed `top: 6` beside a default of 5, which shows only in a round that asks for the 6.
_SEEDS = 60
# `choices` follows the step's own, and the controls change a round only when it holds what they name.
_SKIPPED = CONTROLS | {"choices"}


def unused_params(spec: Mapping[str, Any], ctx: VerificationContext) -> list[VerificationIssue]:
    """One warning for each step's param whose rounds are those of leaving it out. A spec or a param that does not
    build says nothing here: the verifier's own layers report it."""
    try:
        template = RoundTemplate.model_validate(spec)
        gen = default_registry().get(template.generator.ref, template.generator.version)
        data = gen.DataModel.model_validate(template.generator.data)
    except (KeyError, ValueError):
        return []
    issues: list[VerificationIssue] = []
    for index, step in enumerate(template.steps):
        params = {**template.generator.params, **step.params}

        def built(values: dict[str, Any], step: Any = step) -> list[str]:
            model = gen.ParamsModel.model_validate(values)
            return [
                repr(gen.generate(ctx, model, data, template.wording, step, random.Random(seed)))
                for seed in range(_SEEDS)
            ]

        names = sorted(params.keys() - _SKIPPED)
        if not names:
            continue
        try:
            baseline = built(params)
        except Exception:  # noqa: S112  # a round that fails to build is the sweep's to report
            continue
        for name in names:
            try:
                same = baseline == built({k: v for k, v in params.items() if k != name})
            except Exception:  # noqa: S112  # a round that fails to build is the sweep's to report
                continue
            if same:
                where = "steps" if name in step.params else "generator"
                path = f"/steps/{index}/params/{name}" if name in step.params else f"/generator/params/{name}"
                issues.append(
                    VerificationIssue(
                        code=WARNING,
                        severity="warning",
                        stage="distribution",
                        path=path,
                        message=f"`{name}` = {cast('object', params[name])!r} gives the same rounds as leaving it out "
                        f"(step {index + 1}, set on the {where}).",
                        hint="This generator or variant does not use it, or that is its default. `top` is often a step "
                        "code (0, 1, 2...), not the largest number (docs/template-controls.md).",
                    )
                )
    return issues

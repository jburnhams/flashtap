"""`params.use_wording`: a template's wording over any generator that would write its lines itself.

Most generators ignored `wording` without saying so (37 of them, 2026-12-25), and stored templates hold lines that have
never been shown, some with placeholders nothing fills. So it is asked for, not switched on: false leaves a round as it
was. The placeholders are `worded`'s: `{answer}`, `{tapped}`, `{prompt}` and `{say}`.
"""

from __future__ import annotations

import random
from collections.abc import Collection, Mapping
from typing import Any

from pydantic import BaseModel, Field, create_model
from strata_python.exercises import Verdict
from strata_python.templates import BuiltRound, Generator, Step, VerificationContext, Wording

from flashtap.templates.worded import PLACEHOLDERS, worded

FIELD = "use_wording"


class OwnWording:
    """`inner` with `use_wording` among its params; everything else is the inner generator's."""

    def __init__(self, inner: Generator) -> None:
        self._inner = inner
        self.ref = inner.ref
        self.version = inner.version
        base = inner.ParamsModel
        self._params = create_model(base.__name__, __base__=base, use_wording=(bool, Field(default=False)))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    @property
    def ParamsModel(self) -> type[BaseModel]:
        return self._params

    @property
    def DataModel(self) -> type[BaseModel]:
        return self._inner.DataModel

    @property
    def ExtensionsModel(self) -> type[BaseModel]:
        return self._inner.ExtensionsModel

    @property
    def allowed_mechanics(self) -> Collection[str]:
        return self._inner.allowed_mechanics

    @property
    def allowed_scoring(self) -> Collection[str]:
        return self._inner.allowed_scoring

    def check(self, key: Mapping[str, Any], response: Mapping[str, Any]) -> Verdict:
        return self._inner.check(key, response)

    def _rewords(self, params: BaseModel) -> bool:
        # A second pass would repeat `{prompt}` and `{say}` in a line the generator has already filled.
        return getattr(params, FIELD, False) and not getattr(self._inner, "words_itself", False)

    def placeholders(self, params: BaseModel, data: BaseModel) -> frozenset[str]:
        own = self._inner.placeholders(params, data)
        return own | PLACEHOLDERS if self._rewords(params) else own

    def generate(
        self,
        ctx: VerificationContext,
        params: BaseModel,
        data: BaseModel,
        wording: Wording,
        step: Step,
        rng: random.Random,
    ) -> BuiltRound:
        built = self._inner.generate(ctx, params, data, wording, step, rng)
        return worded(built, wording) if self._rewords(params) else built

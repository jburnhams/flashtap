"""The judge of `explain` rubric questions: strata-models' `judge-text` role, asked once per answer.

An answer is checked twice (the board's check, then the logged attempt), so a reply is kept and both checks read the
same one. Only replies are kept: a failed call is asked again next time, and strata-python marks it "answered", never
wrong.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from strata_python.rubric import Judge, strata_models_judge

__all__ = ["flashtap_judge", "remembering"]


def remembering(judge: Judge, size: int = 512) -> Judge:
    """`judge`, keeping its last `size` replies by prompt. An exception or an empty reply is not kept."""
    schemas: dict[str, dict[str, Any]] = {}

    @lru_cache(maxsize=size)
    def reply(prompt: str) -> object:
        out = judge(prompt, schemas[prompt])
        if out is None:
            raise LookupError("no reply")
        return out

    def ask(prompt: str, schema: dict[str, Any]) -> object:
        schemas[prompt] = schema
        try:
            return reply(prompt)
        finally:
            schemas.pop(prompt, None)

    return ask


def flashtap_judge() -> Judge:
    return remembering(strata_models_judge("flashtap", timeout=20.0))

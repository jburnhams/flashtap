"""The judge of `explain` rubric questions: strata-models' `judge-text` role, asked once per answer.

An answer is checked twice (the board's check, then the logged attempt, which may wait on the device through a restart),
so a reply is kept in a file and both checks read the same one. Only replies are kept: a failed or empty one is asked
again next time, and strata-python marks it "answered", never wrong. A reply quotes the answer, so files are pruned.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from strata_python.rubric import Judge, strata_models_judge

from flashtap import settings

__all__ = ["KEEP_DAYS", "flashtap_judge", "remembering"]

KEEP_DAYS = 30  # longer than a device is likely to hold an unsent attempt


def home() -> Path:
    return Path(settings.SETTINGS.home()) / "judge"


def remembering(judge: Judge, root: Callable[[], Path] = home) -> Judge:
    """`judge`, keeping its replies by prompt under `root` for `KEEP_DAYS`."""

    def ask(prompt: str, schema: dict[str, Any]) -> object:
        path = root() / f"{hashlib.sha256(prompt.encode()).hexdigest()}.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        except ValueError:
            path.unlink(missing_ok=True)  # a damaged file is a miss, not thirty days of errors
        out = judge(prompt, schema)
        if out is None or (isinstance(out, str) and not out.strip()):
            raise LookupError("no reply")
        path.parent.mkdir(parents=True, exist_ok=True)
        old = time.time() - KEEP_DAYS * 86400
        for stale in path.parent.glob("*.json"):
            if stale.stat().st_mtime < old:
                stale.unlink(missing_ok=True)
        # Renamed into place, so a reader never sees half a reply.
        part = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        part.write_text(json.dumps(out), encoding="utf-8")
        os.replace(part, path)
        return out

    return ask


def flashtap_judge() -> Judge:
    return remembering(strata_models_judge("flashtap", timeout=20.0))

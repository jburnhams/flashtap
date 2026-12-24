"""Pen recordings: what a learner drew on a `pen_canvas` sheet, kept beside the attempt it belongs to.

strata-react records it (`strata.ink`: every sample, undo and rubbing out), strata-python's `CaptureStore` checks and
keeps it. A child's handwriting is personal data: the file stays in the data folder, is never exported or scored, and
goes when its learner does.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from strata_python.captures.store import CaptureStore

from flashtap import settings
from flashtap.learners import models

__all__ = ["MAX_BYTES", "TooLarge", "keep", "store"]

# Well above the browser's own limit (web/src/api.ts `MAX_INK_CHARS`), so it only stops a client that skips that one.
MAX_BYTES = 2_000_000


class TooLarge(Exception):
    """A recording over `MAX_BYTES`."""


def store(engine: Engine) -> CaptureStore:
    return CaptureStore(engine, models.CAPTURES, Path(settings.SETTINGS.home()) / "captures")


def keep(db: Session, engine: Engine, event_id: str, recording: dict[str, Any]) -> None:
    """Keep the recording of an attempt already logged. `KeyError` for no such attempt, `ValueError` for bytes that
    are not a recording, `TooLarge` over the limit, `Conflict` for another recording under the same attempt (the same one again is fine)."""
    attempt = db.get(models.Attempt, event_id)
    if attempt is None:
        raise KeyError(f"no attempt {event_id}")
    if recording.get("format") != "strata.ink":
        raise ValueError("an attempt's ink is a strata.ink recording")
    data = json.dumps(recording, sort_keys=True, separators=(",", ":")).encode()
    if len(data) > MAX_BYTES:
        raise TooLarge(f"a pen recording is at most {MAX_BYTES} bytes")
    store(engine).put(event_id, learner=attempt.learner_id, task=attempt.mode, kind="ink", data=data)

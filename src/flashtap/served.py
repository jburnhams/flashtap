"""The rounds as they were served, kept while the words are read live: a seed gives another round once the words
change, so an answer is judged, and later described, against the words the learner saw rather than today's.

One JSON file a round in the app's home. Off (live words off) nothing is written and every round rebuilds from its
seed, as the packaged words never change under a running app."""

import hashlib
from collections.abc import Mapping
from pathlib import Path

from strata_python.files import write_bytes_atomic

from flashtap import rounds, settings, wordsource
from flashtap.mechanics import Mode, Round


def _path(mode: str, version: int, choices: int, seed: int, level: int | None) -> Path:
    key = f"{mode}:{version}:{choices}:{seed}:{level}"
    return Path(settings.SETTINGS.home()) / "served" / f"{hashlib.sha256(key.encode()).hexdigest()}.json"


def keep(r: Round) -> Round:
    """Keep `r` as served (the last serving of a seed is the one kept), and give it back."""
    if wordsource.enabled():
        path = _path(r.mode, r.version, r.choices, r.seed, r.level)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_bytes_atomic(path, r.model_dump_json().encode("utf-8"))
    return r


def recall(
    mode: Mode,
    choices: int,
    seed: int | None,
    version: int | None,
    content: Mapping[str, int] | None,
    level: int | None = None,
) -> Round:
    """The round as it was served, or rebuilt from its seed where none was kept (`rounds.generate`)."""
    if wordsource.enabled() and seed is not None and version is not None:
        path = _path(mode, version, choices, seed, level)
        if path.is_file():
            return Round.model_validate_json(path.read_bytes())
    return rounds.generate(mode, choices, seed, version, content, level)

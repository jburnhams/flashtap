"""Live concept-level world facts from `strata-taxonomy` and groundwork helpers for `strata_python.scene_questions`.

Mirrors `wordsource.py`: disabled unless `FLASHTAP_LIVE_WORDS == "1"`, cached under `<home>/wordlists/world-facts.json`,
and cleared automatically by `wordsource.forget()`. Preserves unknowns: a concept without a recorded dimension, mass,
or unique typical material is left out rather than guessed. No production round or scene-question caller consumes
these helpers yet; `wordsource.refresh()` keeps the cache warm using the single concept book already fetched.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, cast

from strata_python.client import Rejected, Unavailable
from strata_python.clients.taxonomy import Concept, ConceptName, TaxonomyClient, WorldFacts
from strata_python.files import write_bytes_atomic
from strata_python.scene_questions import Moment, Telling, Told

from flashtap import wordsource

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ComparisonPair:
    """Two concepts whose recorded size or movable mass differs by at least `min_ratio`."""

    larger: str
    smaller: str
    ratio: float
    measure: str


def _path() -> Path:
    from flashtap import settings

    return Path(settings.SETTINGS.home()) / "wordlists" / "world-facts.json"


def _concept_to_json(c: Concept) -> dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "heading": c.heading,
        "plural": c.plural,
        "kind": c.kind,
        "category": c.category,
        "subject_group": c.subject_group,
        "meaning": c.meaning,
        "description": c.description,
        "variants": c.variants,
        "names": [{"text": n.text, "tags": n.tags, "source": n.source} for n in c.names],
        "merged": {str(k): v for k, v in c.merged.items()},
        "world": None if c.world is None else c.world.to_json(),
        "world_variants": {k: v.to_json() for k, v in c.world_variants.items()},
    }


def _concept_from_json(raw: Mapping[str, Any]) -> Concept:
    raw_world = raw.get("world")
    raw_variants = raw.get("world_variants")
    if raw_variants is None:
        raw_variants = {}
    if not isinstance(raw_variants, Mapping):
        raise TypeError("world_variants must be a mapping")
    raw_names = cast("Sequence[Mapping[str, Any]]", raw.get("names") or ())
    raw_merged = cast("Mapping[str, str]", raw.get("merged") or {})
    return Concept(
        id=int(raw["id"]),
        name=str(raw["name"]),
        heading=str(raw.get("heading") or ""),
        plural=str(raw.get("plural") or ""),
        kind=str(raw.get("kind") or "illustration"),
        category=str(raw.get("category") or ""),
        subject_group=str(raw.get("subject_group") or ""),
        meaning=str(raw.get("meaning") or ""),
        description=str(raw.get("description") or ""),
        variants=str(raw.get("variants") or ""),
        names=tuple(
            ConceptName(str(n["text"]), str(n.get("tags") or ""), str(n.get("source") or "added")) for n in raw_names
        ),
        merged={int(k): str(v) for k, v in raw_merged.items()},
        world=None
        if not isinstance(raw_world, Mapping)
        else WorldFacts.from_json(dict(cast("Mapping[str, Any]", raw_world))),
        world_variants={
            str(k): WorldFacts.from_json(dict(cast("Mapping[str, Any]", v)))
            for k, v in cast("Mapping[Any, Any]", raw_variants).items()
        },
    )


@cache
def kept() -> dict[str, Concept]:
    """The concepts with meaning or world facts last fetched from strata-taxonomy."""
    if not wordsource.enabled() or not _path().is_file():
        return {}
    try:
        payload: Any = json.loads(_path().read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping):
            raise TypeError("world facts payload must be an object")
        out: dict[str, Concept] = {}
        for k, v in cast("Mapping[Any, Any]", payload).items():
            if not isinstance(v, Mapping):
                raise TypeError("world facts entry must be an object")
            out[str(k)] = _concept_from_json(cast("Mapping[str, Any]", v))
        return out
    except (ValueError, KeyError, TypeError, AttributeError):
        log.warning("The kept world facts at %s cannot be read; ignoring them.", _path())
        return {}


def fetch(client: TaxonomyClient, *, concepts: Iterable[Concept] | None = None) -> dict[str, Concept]:
    """Fetch concepts carrying a WordNet meaning or world facts from `strata-taxonomy`."""
    items = client.concepts().concepts if concepts is None else concepts
    return {c.name: c for c in items if c.meaning or c.world is not None or c.world_variants}


def refresh(client: TaxonomyClient | None = None, *, concepts: Iterable[Concept] | None = None) -> bool:
    """Refresh the cached world facts when live words are enabled; True if the cache changed."""
    if not wordsource.enabled():
        return False
    try:
        found = fetch(client or TaxonomyClient(app="flashtap"), concepts=concepts)
    except (Rejected, Unavailable) as e:
        log.warning("strata-taxonomy did not give world facts, so the ones held are kept: %s", e)
        return False
    if not found:
        return False
    encoded = {name: _concept_to_json(c) for name, c in sorted(found.items())}
    if found == kept():
        return False
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes_atomic(path, json.dumps(encoded, ensure_ascii=False).encode("utf-8"))
    kept.cache_clear()
    return True


def telling_for_moments(
    moments: Sequence[Moment],
    concepts: Mapping[str, Concept],
    *,
    extra_meanings: Mapping[str, str] | None = None,
) -> Telling:
    """Build a `scene_questions.Telling` using WordNet meanings from live Taxonomy concepts."""
    meanings = {name: c.meaning for name, c in concepts.items() if c.meaning}
    if extra_meanings:
        meanings |= extra_meanings
    return Telling(moments=tuple(moments), meanings=meanings)


def told_material(thing: str, concept: Concept) -> Told | None:
    """Return a `Told` material fact only when the concept records exactly one typical material."""
    if concept.world is None or len(concept.world.typical_materials) != 1:
        return None
    return Told(thing=thing, about="material", value=concept.world.typical_materials[0])


def size_comparisons(concepts: Iterable[Concept], *, min_ratio: float = 2.0) -> list[ComparisonPair]:
    """Deterministic pairs where both concepts have known `size_m > 0` and differ by at least `min_ratio`."""
    sized = [
        (c.name, c.world.size_m, c.world.measure or "size")
        for c in concepts
        if c.world is not None and c.world.size_m is not None and c.world.size_m > 0
    ]
    pairs: list[ComparisonPair] = []
    for i, (name_a, size_a, measure_a) in enumerate(sized):
        for name_b, size_b, measure_b in sized[i + 1 :]:
            if measure_a != measure_b:
                continue
            if size_a >= size_b:
                ratio = size_a / size_b
                if ratio >= min_ratio:
                    pairs.append(ComparisonPair(larger=name_a, smaller=name_b, ratio=ratio, measure=measure_a))
            else:
                ratio = size_b / size_a
                if ratio >= min_ratio:
                    pairs.append(ComparisonPair(larger=name_b, smaller=name_a, ratio=ratio, measure=measure_b))
    return sorted(pairs, key=lambda p: (-p.ratio, p.larger, p.smaller))


def mass_comparisons(concepts: Iterable[Concept], *, min_ratio: float = 2.0) -> list[ComparisonPair]:
    """Deterministic pairs where both concepts have known movable `mass_kg > 0` and differ by at least `min_ratio`."""
    weighed = [
        (c.name, c.world.mass_kg)
        for c in concepts
        if c.world is not None and c.world.mass_kg is not None and c.world.mass_kg > 0
    ]
    pairs: list[ComparisonPair] = []
    for i, (name_a, mass_a) in enumerate(weighed):
        for name_b, mass_b in weighed[i + 1 :]:
            if mass_a >= mass_b:
                ratio = mass_a / mass_b
                if ratio >= min_ratio:
                    pairs.append(ComparisonPair(larger=name_a, smaller=name_b, ratio=ratio, measure="mass"))
            else:
                ratio = mass_b / mass_a
                if ratio >= min_ratio:
                    pairs.append(ComparisonPair(larger=name_b, smaller=name_a, ratio=ratio, measure="mass"))
    return sorted(pairs, key=lambda p: (-p.ratio, p.larger, p.smaller))

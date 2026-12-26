"""Packaged read-only snapshots of canonical upstream Etch maps and taxonomy/research wordlists.

Files in this directory are verbatim copies pinned in ``manifest.json`` so Flashtap works offline during bootstrap
and tests while consuming canonical upstream schemas rather than ``packs/geography.toml`` or ``packs/words.toml``.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, cast

from strata_python.templates import EtchAsset, WordEntry

from flashtap import wordsource

SNAPSHOTS_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = SNAPSHOTS_DIR / "manifest.json"
ETCH_MAPS_PATH = SNAPSHOTS_DIR / "etch-maps.json"
PICTURE_WORDS_CSV_PATH = SNAPSHOTS_DIR / "picture-words.csv"
PICTURE_WORDS_PROVENANCE_PATH = SNAPSHOTS_DIR / "picture-words-provenance.json"
CATALOGUE_PATH = SNAPSHOTS_DIR.parent / "pictures" / "catalogue.json"

# Etch's `maps.json` uses `map:uk` / `map:world` as `heading`; keep Flashtap's learner-facing map headings stable.
_MAP_TITLES: Mapping[str, str] = {
    "map:uk": "Map of the United Kingdom",
    "map:world": "Map of the world",
    "map:oceans": "Map of the world",
    "map:uk-seas": "Map of the seas round the United Kingdom",
}

# A live word's picture that only strata-etch has: its concept's id follows.
LIBRARY_PICTURE = "noto:concept-"


def library_picture(concept: str, tags: str = "") -> str:
    """The picture id of a concept strata-etch draws, or of one variant of it."""
    return LIBRARY_PICTURE + "-".join([concept, *tags.split()])


_DISAMBIGUATOR_RE = re.compile(r"\s+\([^)]+\)$")


@dataclass(frozen=True)
class SnapshotMap:
    """One canonical `strata-etch` schematic map snapshot."""

    id: str
    name: str
    aliases: tuple[str, ...]
    title: str
    aspect: float
    svg_sha256: str
    regions: tuple[dict[str, Any], ...]
    backdrop: tuple[list[list[float]], ...] = ()  # land drawn behind the tap regions of a map of seas

    def to_etch_asset(self, *, look: str = "early") -> EtchAsset:
        return EtchAsset(
            name=self.name,
            look=look,
            svg_sha256=self.svg_sha256,
            regions=tuple(self.regions),
        )


@dataclass(frozen=True)
class SnapshotWord:
    """One canonical `taxonomies` picture word joined with `learning-research` provenance by immutable `id`."""

    id: str
    word: str
    aliases: tuple[str, ...]
    category: str
    related_confusables: tuple[str, ...]
    differs: str
    plural: str
    article: str
    colour: str
    shape: str
    ipa: str
    syllables: int | None
    tier: int
    picture_ref: str
    status: str
    segments: tuple[str, ...]
    onset: str
    decodable: bool
    sources: tuple[dict[str, Any], ...]
    skills: tuple[str, ...]


@cache
def load_manifest() -> dict[str, Any]:
    return cast("dict[str, Any]", json.loads(MANIFEST_PATH.read_text(encoding="utf-8")))


@cache
def load_etch_maps() -> dict[str, SnapshotMap]:
    """Load canonical `strata-etch` map snapshots keyed by `map:<slug>`."""
    raw = cast("dict[str, Any]", json.loads(ETCH_MAPS_PATH.read_text(encoding="utf-8")))
    manifest = load_manifest()
    digests = cast("dict[str, str]", manifest.get("etch_maps_svg_sha256", {}))
    out: dict[str, SnapshotMap] = {}
    for entry in cast("list[dict[str, Any]]", raw["maps"]):
        name = str(entry["name"])
        map_id = name.removeprefix("map:")
        spec = cast("dict[str, Any]", entry.get("spec", {}))
        title = _MAP_TITLES.get(name) or str(spec.get("alt") or entry.get("heading") or name)
        regions = tuple(
            {
                "id": str(r["id"]),
                "label": str(r["label"]),
                "shape": str(r.get("shape", "polygon")),
                "points": [[float(pt[0]), float(pt[1])] for pt in cast("list[list[float]]", r["points"])],
            }
            for r in cast("list[dict[str, Any]]", entry["regions"])
        )
        out[name] = SnapshotMap(
            id=map_id,
            name=name,
            aliases=tuple(str(a) for a in cast("list[Any]", entry.get("aliases", ()))),
            title=title,
            aspect=float(entry["aspect"]),
            svg_sha256=digests.get(name, ""),
            regions=regions,
            backdrop=tuple(cast("list[list[list[float]]]", entry.get("backdrop", []))),
        )
    return out


def load_etch_map(name_or_id: str) -> SnapshotMap | None:
    """Resolve a canonical Etch map snapshot by `map:<slug>`, bare `<slug>`, or upstream alias."""
    maps = load_etch_maps()
    if name_or_id in maps:
        return maps[name_or_id]
    prefixed = f"map:{name_or_id}"
    if prefixed in maps:
        return maps[prefixed]
    for smap in maps.values():
        if name_or_id in smap.aliases or prefixed in smap.aliases:
            return smap
    return None


def _split_pipe(raw: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in raw.split("|") if part.strip())


@cache
def load_picture_words() -> tuple[SnapshotWord, ...]:
    """Load `picture-words.csv` joined strictly by canonical `id` with `picture-words-provenance.json`."""
    raw_csv = PICTURE_WORDS_CSV_PATH.read_text(encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(raw_csv)))
    raw_prov = cast("dict[str, Any]", json.loads(PICTURE_WORDS_PROVENANCE_PATH.read_text(encoding="utf-8")))
    prov_by_id = {str(w["id"]): w for w in cast("list[dict[str, Any]]", raw_prov["words"])}
    csv_ids = [row["id"] for row in rows]
    packaged = set(csv_ids)
    if set(csv_ids) != set(prov_by_id):
        missing_in_prov = sorted(set(csv_ids) - set(prov_by_id))
        extra_in_prov = sorted(set(prov_by_id) - set(csv_ids))
        raise ValueError(
            f"picture-words snapshot IDs diverge: missing_in_provenance={missing_in_prov}, "
            f"extra_in_provenance={extra_in_prov}"
        )
    live = wordsource.kept()
    if live:
        by_id = {row["id"]: row for row in rows}
        blank = dict.fromkeys(rows[0], "")
        for wid, given in live.items():
            row = {**blank, **given}
            concept, tags = row.pop("concept", ""), row.pop("tags", "")
            if concept.isdigit() and wordsource.drawn_by_etch():
                row["picture_ref"] = library_picture(concept, tags)
            if not _usable(row):
                continue
            # The snapshot's sounds are those of its spelling: another word (British for American) has none yet.
            if wid in by_id and by_id[wid]["word"] != row["word"]:
                prov_by_id.pop(wid, None)
            by_id[wid] = row
        rows = list(by_id.values())
    out: list[SnapshotWord] = []
    for row in rows:
        wid = row["id"]
        prov = prov_by_id.get(wid, {})
        phonics = cast("dict[str, Any]", prov.get("phonics", {}))
        syll_raw = row["syllables"].strip()
        out.append(
            SnapshotWord(
                id=wid,
                word=row["word"],
                # An alias the app has no first sound for would stop every word being read (lexicon._alias_onset).
                aliases=_split_pipe(row["aliases"]) if wid in packaged else (),
                category=row["category"],
                related_confusables=_split_pipe(row["related_confusables"]),
                differs=row["differs"],
                plural=row["plural"],
                article=row["article"],
                colour=row["colour"],
                shape=row["shape"],
                ipa=row["ipa"],
                syllables=int(syll_raw) if syll_raw else None,
                tier=int(row["tier"]),
                picture_ref=row["picture_ref"],
                status=row["status"],
                segments=tuple(str(s) for s in cast("list[Any]", phonics.get("segments", ()))),
                onset=str(phonics.get("onset", "") or ""),
                decodable=bool(phonics.get("decodable", False)),
                sources=tuple(cast("list[dict[str, Any]]", prov.get("sources", ()))),
                skills=tuple(str(s) for s in cast("list[Any]", prov.get("skills", ()))),
            )
        )
    return tuple(out)


@cache
def packaged_words() -> dict[str, str]:
    """The snapshot's own words by id, whatever is read live: what the packs' sentences were written for."""
    text = PICTURE_WORDS_CSV_PATH.read_text(encoding="utf-8")
    return {row["id"]: row["word"] for row in csv.DictReader(io.StringIO(text))}


def _usable(row: Mapping[str, str]) -> bool:
    """Whether a live row can be played: a kind of word the app knows, with a picture it can draw."""
    if not (row["word"] and row["picture_ref"] and row["tier"].isdigit()):
        return False
    try:
        legacy_category(row["category"], int(row["tier"]))
        resolve_picture_id(row["picture_ref"])
    except ValueError:
        return False
    return True


@cache
def load_wordlist_entries() -> dict[str, WordEntry]:
    """Build canonical `WordEntry` records keyed by taxonomy ID with descriptive Etch `picture_ref` values."""
    return {
        w.id: WordEntry(
            id=w.id,
            word=w.word,
            aliases=w.aliases,
            related_confusables=w.related_confusables,
            category=w.category,
            picture_ref=w.picture_ref,
            tier=w.tier,
        )
        for w in load_picture_words()
    }


@cache
def _picture_lookup() -> tuple[dict[str, str], dict[str, str]]:
    from flashtap.etch_pilot import MISSING_CONCEPT_NAMES

    raw = cast("dict[str, Any]", json.loads(CATALOGUE_PATH.read_text(encoding="utf-8")))
    by_name = {str(p["name"]): str(p["id"]) for p in cast("list[dict[str, Any]]", raw.get("pictures", []))}
    by_seed_name = {name: ref for ref, name in MISSING_CONCEPT_NAMES.items()}
    return by_name, by_seed_name


def resolve_picture_id(picture_ref: str) -> str:
    """Resolve a descriptive `strata-etch` concept name to Flashtap's legacy `noto:*` icon ID."""
    if picture_ref.startswith(LIBRARY_PICTURE):
        return picture_ref  # drawn by strata-etch alone (wordsource, pictures.library)
    by_name, by_seed_name = _picture_lookup()
    if picture_ref in by_name:
        return by_name[picture_ref]
    if picture_ref in by_seed_name:
        return by_seed_name[picture_ref]
    bare = _DISAMBIGUATOR_RE.sub("", picture_ref)
    if bare in by_name:
        return by_name[bare]
    if bare in by_seed_name:
        return by_seed_name[bare]
    raise ValueError(f"Cannot resolve descriptive picture_ref {picture_ref!r} to a catalogue or seed picture ID.")


def legacy_word_id(word: SnapshotWord) -> str:
    """Keep legacy underscore IDs for the 11 shapes so historical fixtures and journeys stay replayable."""
    return word.id.replace("-", "_") if word.category == "shape" else word.id


def legacy_category(category: str, tier: int) -> str:
    """Map canonical singular taxonomy category slugs onto Flashtap's legacy `Lexicon` pool categories."""
    if category == "animal":
        return "animals"
    if category == "food":
        return "food"
    if category == "vehicle":
        return "vehicles"
    if category == "shape":
        return "shapes"
    if category == "place":
        return "places"
    if category == "play-item":
        return "play"
    if category in ("body-part", "person"):
        return "home"
    if category == "clothing-item":
        return "things" if tier == 0 else "clothes"
    if category == "home-item":
        return "things" if tier == 0 else "home"
    if category == "nature-item":
        return "things" if tier == 0 else "nature"
    if category == "everyday-thing":
        return "things"
    raise ValueError(f"Unknown taxonomy picture-word category {category!r}.")

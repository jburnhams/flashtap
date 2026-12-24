"""Flashtap's initial Etch pilot: exact references and byte/metadata verification, not a template exporter.

The learner-facing word and Etch's descriptive name are deliberately separate: ``apple`` currently resolves to
``red apple`` and ``sheep`` to ``ewe``. Raw Iconify references stay only as provenance. The 17 references absent from
Flashtap's catalogue use the exact names in Etch's ``seeds/missing-word-concepts.json`` at the pinned development
revision, never a prefix-stripping or similarity rule.

``validate_pilot`` uses the shared :class:`strata_python.clients.etch.EtchClient` sequentially over real HTTP. It
attempts metadata, SVG and PNG for every reference, collects every failure, and raises :class:`PilotValidationError`
with the complete report. SVG SHA-256 is checked against Etch metadata. PNG has its own digest and its IHDR dimensions
must equal the requested size: Etch's ``X-Etch-Sha256`` identifies the SVG master, not the rendered PNG.

Snapshots, replay/export and the template writer bridge are intentionally left for the shared EtchAssetSnapshots work.
"""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, TypeVar, cast

from strata_python.client import Rejected, Unavailable
from strata_python.clients.etch import EtchClient, PictureMeta

from flashtap import lexicon, pictures
from flashtap.lexicon import Lexicon
from flashtap.pictures import Picture

PILOT_LOOK: Final = "noto"
PNG_SIZE: Final = 128
EXPECTED_LEVEL0: Final = 71
EXPECTED_LATER: Final = 121
EXPECTED_TOTAL: Final = EXPECTED_LEVEL0 + EXPECTED_LATER
CATALOGUE_SOURCE: Final = "src/flashtap/pictures/catalogue.json"
SEED_SOURCE: Final = "src/etch/seeds/missing-word-concepts.json"
ETCH_SEED_REVISION: Final = "66bd57c1e3c734606c31655ec0bb1afba7503152"

# Exact `ref` -> `name` entries from Etch's seed at ETCH_SEED_REVISION. In particular, the large-square and diamond
# sources have teacher-facing names in the seed; deriving those names from their raw ids would be wrong.
MISSING_CONCEPT_NAMES: Final[Mapping[str, str]] = {
    "noto:black-large-square": "black square",
    "noto:blue-circle": "blue circle",
    "noto:blue-square": "blue square",
    "noto:boy": "boy",
    "noto:green-circle": "green circle",
    "noto:green-square": "green square",
    "noto:keycap-10": "keycap 10",
    "noto:large-orange-diamond": "orange diamond",
    "noto:man": "man",
    "noto:orange-square": "orange square",
    "noto:red-circle": "red circle",
    "noto:red-square": "red square",
    "noto:thumbs-up": "thumbs up",
    "noto:tooth": "tooth",
    "noto:white-large-square": "white square",
    "noto:woman": "woman",
    "noto:yellow-circle": "yellow circle",
}

_REMOTE_ERRORS = (Rejected, Unavailable, KeyError, TypeError, ValueError)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_IHDR = b"\x00\x00\x00\rIHDR"
T = TypeVar("T")


class InventoryError(ValueError):
    """The source inventory changed or cannot be resolved exactly; no request is made in that case."""


@dataclass(frozen=True)
class PilotReference:
    """One learner word and its exact public Etch name, with the old Iconify id retained only as provenance."""

    word: str
    name: str
    raw_ref: str
    source_file: str
    sounds: tuple[str, ...] = ()
    level: int = 0
    kind: str = "illustration"
    spec_version: int | None = None

    def __post_init__(self) -> None:
        if not self.word.strip() or not self.source_file.strip():
            raise InventoryError("Every pilot reference needs a learner word and a source file.")
        if not self.name.strip() or "noto:" in self.name or "lucide:" in self.name:
            raise InventoryError(f"Public Etch name must be descriptive, not a raw picture id: {self.name!r}.")
        picture_set, separator, icon = self.raw_ref.partition(":")
        if picture_set not in {"noto", "lucide"} or not separator or not icon:
            raise InventoryError(f"Raw picture reference must be noto: or lucide: provenance: {self.raw_ref!r}.")


@dataclass(frozen=True)
class AssetResult:
    """The returned metadata and byte-derived results for one reference; source bytes are not retained in memory."""

    reference: PilotReference
    look: str
    meta: PictureMeta | None
    svg_sha256: str | None
    svg_length: int | None
    png_sha256: str | None
    png_length: int | None
    png_dimensions: tuple[int, int] | None
    errors: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass(frozen=True)
class PilotReport:
    """Every attempted asset, with counts and exact failed words for a CLI or a later snapshot bridge to report."""

    look: str
    requested_png_size: int
    assets: tuple[AssetResult, ...]

    @property
    def total(self) -> int:
        return len(self.assets)

    @property
    def passed(self) -> int:
        return sum(asset.ok for asset in self.assets)

    @property
    def failed(self) -> int:
        return self.total - self.passed

    @property
    def failed_words(self) -> tuple[str, ...]:
        return tuple(asset.reference.word for asset in self.assets if not asset.ok)

    @property
    def svg_results(self) -> int:
        return sum(asset.svg_sha256 is not None for asset in self.assets)

    @property
    def png_results(self) -> int:
        return sum(asset.png_sha256 is not None for asset in self.assets)

    @property
    def summary(self) -> str:
        head = (
            f"Etch pilot: {self.passed}/{self.total} assets passed; {self.failed} failed; "
            f"SVG results {self.svg_results}/{self.total}; PNG results {self.png_results}/{self.total}; "
            f"look {self.look!r}; requested PNG {self.requested_png_size}x{self.requested_png_size}"
        )
        if not self.failed:
            return f"{head}."
        failures = "; ".join(
            f"{asset.reference.word} [{asset.reference.raw_ref}]: {'; '.join(asset.errors)}"
            for asset in self.assets
            if not asset.ok
        )
        return f"{head}. {failures}"


class PilotValidationError(RuntimeError):
    """Raised only after every reference was attempted; ``report`` retains all provenance and partial results."""

    def __init__(self, report: PilotReport) -> None:
        self.report = report
        super().__init__(report.summary)


def build_inventory(
    word_lexicon: Lexicon,
    catalogue: Sequence[Picture],
    seed_names: Mapping[str, str] = MISSING_CONCEPT_NAMES,
) -> tuple[PilotReference, ...]:
    """Resolve the current 192 words by exact source id, refusing additions, omissions, aliases or duplicate names."""

    if len(word_lexicon.everything) != EXPECTED_LEVEL0 or len(word_lexicon.later) != EXPECTED_LATER:
        raise InventoryError(
            f"Expected exactly {EXPECTED_LEVEL0} level-0 and {EXPECTED_LATER} later picture words; "
            f"found {len(word_lexicon.everything)} and {len(word_lexicon.later)}. Review the pilot inventory explicitly."
        )
    things = word_lexicon.all
    raw_refs = [thing.picture for thing in things]
    if len(set(raw_refs)) != EXPECTED_TOTAL:
        raise InventoryError("Every one of the 192 picture words needs a unique raw picture reference.")
    by_ref = {picture.id: picture for picture in catalogue}
    unknown = sorted(set(raw_refs) - by_ref.keys() - seed_names.keys())
    if unknown:
        raise InventoryError(f"Picture references with no exact catalogue or Etch seed entry: {', '.join(unknown)}")
    stale_seeds = sorted(seed_names.keys() - set(raw_refs))
    if stale_seeds:
        raise InventoryError(f"Etch seed entries no longer used by the picture words: {', '.join(stale_seeds)}")

    references = tuple(
        PilotReference(
            word=thing.word,
            name=by_ref[thing.picture].name if thing.picture in by_ref else seed_names[thing.picture],
            raw_ref=thing.picture,
            source_file=CATALOGUE_SOURCE if thing.picture in by_ref else SEED_SOURCE,
            sounds=tuple(gpc.phoneme for gpc in thing.sounds),
            level=thing.level,
        )
        for thing in things
    )
    names = [reference.name for reference in references]
    if len(set(names)) != EXPECTED_TOTAL:
        raise InventoryError("Every raw picture reference must resolve to a unique descriptive Etch name.")
    return references


def pilot_inventory() -> tuple[PilotReference, ...]:
    """The exact inventory from Flashtap's real lexicon/catalogue and the pinned Etch seed-name mapping."""

    return build_inventory(lexicon.words(), pictures.catalogue())


def _remote[T](label: str, call: Callable[[], T]) -> tuple[T | None, str | None]:
    try:
        value = call()
        if value is None:
            raise ValueError("an empty response is not a verified picture")
        return value, None
    except _REMOTE_ERRORS as exc:
        # HTTP and malformed-response failures belong to this asset; continue so the report names every failed word.
        return None, f"{label}: {exc}"


def _metadata_errors(reference: PilotReference, meta: PictureMeta, look: str) -> list[str]:
    errors: list[str] = []
    if meta.picture_id <= 0:
        errors.append(f"metadata picture_id is {meta.picture_id}, expected a positive id")
    if meta.name != reference.name:
        errors.append(f"metadata name is {meta.name!r}, expected {reference.name!r}")
    if meta.look != look:
        errors.append(f"metadata look is {meta.look!r}, expected {look!r}")
    if meta.kind != reference.kind:
        errors.append(f"metadata kind is {meta.kind!r}, expected {reference.kind!r}")
    if meta.spec_version != reference.spec_version:
        errors.append(f"metadata spec_version is {meta.spec_version}, expected {reference.spec_version}")
    if reference.spec_version is None and meta.regions is not None:
        errors.append("metadata has spec regions for an imported illustration with no spec")
    # The current Etch contract has no sounds field. Its raw extension mapping is checked if a newer service adds one:
    # only the word pack's ordered phonemes are acceptable, never an inferred or closest pronunciation.
    if "sounds" in meta.raw and meta.raw["sounds"] != list(reference.sounds):
        errors.append(f"metadata sounds are {meta.raw['sounds']!r}, expected {list(reference.sounds)!r}")
    return errors


def _png_dimensions(data: bytes) -> tuple[tuple[int, int] | None, str | None]:
    if len(data) < 24 or not data.startswith(_PNG_SIGNATURE):
        return None, "PNG signature/IHDR is missing or truncated"
    if data[8:16] != _PNG_IHDR:
        return None, "PNG does not start with a 13-byte IHDR chunk"
    return struct.unpack(">II", data[16:24]), None


def _validate_one(client: EtchClient, reference: PilotReference, look: str, png_size: int) -> AssetResult:
    errors: list[str] = []
    meta, error = _remote("metadata request failed", lambda: client.meta(reference.name, look=look))
    if error:
        errors.append(error)
    else:
        # Empty values become errors in _remote; only the error branch carries None here.
        errors.extend(_metadata_errors(reference, cast("PictureMeta", meta), look))

    svg, error = _remote("SVG request failed", lambda: client.svg(reference.name, look=look))
    svg_sha256: str | None = None
    svg_length: int | None = None
    if error:
        errors.append(error)
    else:
        # Empty byte responses cannot become successful digests or provenance counts.
        svg_value = cast("bytes", svg)
        svg_length = len(svg_value)
        svg_sha256 = hashlib.sha256(svg_value).hexdigest()
        if not svg_value.lstrip().startswith(b"<svg"):
            errors.append("SVG bytes do not start with <svg")
        if meta is not None and svg_sha256 != meta.svg_sha256:
            errors.append(f"SVG SHA-256 is {svg_sha256}, metadata declares {meta.svg_sha256}")

    png, error = _remote("PNG request failed", lambda: client.png(reference.name, look=look, size=png_size))
    png_sha256: str | None = None
    png_length: int | None = None
    dimensions: tuple[int, int] | None = None
    if error:
        errors.append(error)
    else:
        # PNG provenance is independent of the SVG master digest.
        png_value = cast("bytes", png)
        png_length = len(png_value)
        # Deliberately independent of the SVG digest and X-Etch-Sha256: this identifies the actual PNG encoding.
        png_sha256 = hashlib.sha256(png_value).hexdigest()
        dimensions, png_error = _png_dimensions(png_value)
        if png_error:
            errors.append(png_error)
        elif dimensions != (png_size, png_size):
            errors.append(f"PNG dimensions are {dimensions}, expected {(png_size, png_size)}")

    return AssetResult(
        reference=reference,
        look=look,
        meta=meta,
        svg_sha256=svg_sha256,
        svg_length=svg_length,
        png_sha256=png_sha256,
        png_length=png_length,
        png_dimensions=dimensions,
        errors=tuple(errors),
    )


def validate_assets(
    client: EtchClient,
    references: Sequence[PilotReference],
    *,
    look: str = PILOT_LOOK,
    png_size: int = PNG_SIZE,
) -> PilotReport:
    """Validate references over real HTTP, in order, with no similarity fallback, skipping or silent substitution."""

    if not look.strip():
        raise ValueError("An explicit Etch look is required (the pilot currently uses 'noto').")
    if not 1 <= png_size <= 4096:
        raise ValueError("PNG size must be between 1 and 4096 pixels.")
    assets = tuple(references)
    if not assets:
        raise ValueError("At least one pilot reference is required.")
    if len({asset.raw_ref for asset in assets}) != len(assets) or len({asset.name for asset in assets}) != len(assets):
        raise InventoryError("Validation references need unique raw ids and unique descriptive names.")

    report = PilotReport(
        look=look,
        requested_png_size=png_size,
        assets=tuple(_validate_one(client, reference, look, png_size) for reference in assets),
    )
    if report.failed:
        raise PilotValidationError(report)
    return report


def validate_pilot(client: EtchClient, *, look: str = PILOT_LOOK, png_size: int = PNG_SIZE) -> PilotReport:
    """Validate all 71 level-0 plus 121 later picture references against one explicitly supplied shared client."""

    return validate_assets(client, pilot_inventory(), look=look, png_size=png_size)


def validate_pilot_url(base_url: str, *, look: str = PILOT_LOOK, png_size: int = PNG_SIZE) -> PilotReport:
    """CLI-ready entry point: the caller must give the Etch base URL explicitly, so tests cannot hit a configured site."""

    if not base_url.strip():
        raise ValueError("An explicit Etch base URL is required.")
    return validate_pilot(EtchClient(base_url=base_url), look=look, png_size=png_size)

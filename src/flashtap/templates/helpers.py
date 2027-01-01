"""Shared pure helpers and board-shape constants used by native template generators and `engine/model.py`."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from functools import cache
from pathlib import Path
from typing import Any, cast

from flashtap import artwork
from flashtap.mechanics import Mode, Option, SequencerRow

_ICON_SLUG_RE = re.compile(r"^(?:[a-z][a-z0-9]*-[a-z0-9-]+|\d+(?:st|nd|rd|th)-[a-z0-9-]+)$")
# Single-word Noto emoji used by rounds (`taxonomies#206`) that are not yet listed in `pictures/catalogue.json`.
_EXTRA_NOTO = frozenset({"boy", "man", "tooth", "woman"})

# Tally and pictogram chart builder shapes (`flashtap.chart_build@1`, `engine/model.py`).
TALLY_TO_10, TALLY_TO_20, TALLY_TO_30 = 10, 20, 30
TWO_TO_5, TWO_TO_8, THREE_TO_4 = 0, 1, 2
BUILD_SHAPES: dict[int, tuple[int, int]] = {TWO_TO_5: (2, 5), TWO_TO_8: (2, 8), THREE_TO_4: (3, 4)}


def counts_id(counts: tuple[int, ...]) -> str:
    """Option id for a chart's row counts in order, e.g. ``'3,2'``."""
    return ",".join(str(n) for n in counts)


def builds_answer_set(mode: Mode, top: int | None) -> int:
    """Number of reachable count sets for a ``make_tally`` or ``make_pictogram`` round at step ``top``."""
    if mode is Mode.MAKE_TALLY:
        return (TALLY_TO_30 if top is None else top) + 1
    rows, most = BUILD_SHAPES[TWO_TO_5 if top is None else top]
    return (most + 1) ** rows


# Mirror stamp grid shapes (`flashtap.stamp_mirror@1`, `flashtap.mirror_side@1`, `engine/model.py`).
MIRROR_HELPS, FINISH_SMALL, FINISH_LARGE = 0, 1, 2
WIDE_4, WIDE_6, WIDE_8 = 0, 1, 2
MIRROR_WIDTHS: dict[int, int] = {WIDE_4: 4, WIDE_6: 6, WIDE_8: 8}
MIRROR_STAMPS: tuple[tuple[str, str], ...] = (
    ("noto:star", "star"),
    ("noto:balloon", "balloon"),
    ("noto:sailboat", "boat"),
    ("noto:duck", "duck"),
    ("noto:red-apple", "apple"),
)


def grid_id(rows: list[str]) -> str:
    return "/".join(rows)


def mirror_answer_set(top: int | None) -> int:
    """Number of reachable grids for a ``make_mirror`` round at step ``top``."""
    return 2 ** (6 if top == FINISH_LARGE else 4)


# Step-sequencer rhythm shapes (`flashtap.step_rhythm@1`, `flashtap.which_rhythm@1`, `engine/model.py`).
RHYTHM_FOUR, RHYTHM_SIX, RHYTHM_TWO_ROWS = 0, 1, 2
RHYTHM_SHAPES: dict[int, tuple[int, int]] = {RHYTHM_FOUR: (1, 4), RHYTHM_SIX: (1, 6), RHYTHM_TWO_ROWS: (2, 3)}
RHYTHM_ROWS: tuple[SequencerRow, ...] = (
    SequencerRow(label="Drum", frequency=130.0),
    SequencerRow(label="Bell", frequency=523.0),
)
RHYTHM_STEPS: dict[int, int] = {RHYTHM_FOUR: 4, RHYTHM_SIX: 6, RHYTHM_TWO_ROWS: 8}


def rhythm_answer_set(top: int | None) -> int:
    """Number of reachable patterns for a ``copy_rhythm`` round at step ``top``."""
    rows, steps = RHYTHM_SHAPES[RHYTHM_FOUR if top is None else top]
    return 2 ** (rows * steps)


# Paint mixer sets (`flashtap.colour_mix@1`, `engine/model.py`).
PAINT_PRIMARIES, PAINT_WITH_WHITE = 0, 1
PAINT_SETS: dict[int, tuple[str, ...]] = {
    PAINT_PRIMARIES: ("red", "yellow", "blue"),
    PAINT_WITH_WHITE: ("red", "yellow", "blue", "white"),
}


def paints_answer_set(top: int | None) -> int:
    """Number of paint pairs reachable in a ``mix_colours`` round at step ``top``."""
    n = len(PAINT_SETS[PAINT_PRIMARIES if top is None else top])
    return n * (n - 1) // 2


# Floating experiment steps (`rounds.TEMPLATES[predict_float / which_floats]`).
FLOAT_PLAIN, FLOAT_TRICKY = 0, 1

# Steps of the retired Tap the beat (`rounds.DISABLED`), kept so a logged level still reads.
BEAT_SLOW_4, BEAT_SLOW_6, BEAT_QUICK_8 = 0, 1, 2

# Tone comparison steps (`flashtap.tone_compare@1`).
TONE_TWO_FAR, TONE_TWO_NEAR, TONE_THREE_NEAR = 0, 1, 2

# Robot grid sizes (`flashtap.robot_grid@1`).
ROBOT_SMALL, ROBOT_MIDDLE, ROBOT_LARGE = 0, 1, 2

# Modes whose content depends on the pack's maps / cycles (a seeded round changes when those packs do).
MAP_MODES = frozenset({Mode.FIND_COUNTRY, Mode.FIND_CONTINENT, Mode.WHICH_COUNTRY, Mode.WHICH_CONTINENT})
CYCLE_MODES = frozenset({Mode.SEASONS_RING, Mode.LIFE_RING, Mode.SEASON_AFTER, Mode.STAGE_AFTER})

_CATALOGUE_PATH = Path(__file__).resolve().parent.parent / "pictures" / "catalogue.json"


@cache
def catalogue_prefix_map() -> dict[str, str]:
    """Map bare Etch concept names (e.g. ``'cow'``) back to raw catalogue IDs (``'noto:cow'`` / ``'lucide:...'``)."""
    raw = json.loads(_CATALOGUE_PATH.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for row in raw["pictures"]:
        pic_id = str(row["id"])
        if ":" in pic_id:
            _, bare = pic_id.split(":", 1)
            out[bare] = pic_id
    return out


def restore_icon_prefix(ref: str | None) -> str:
    """Restore ``noto:`` / ``lucide:`` prefix on a normalized single asset name (defaulting to ``noto:`` for icon slugs)."""
    if not ref:
        return ""
    mapped = catalogue_prefix_map().get(ref.removeprefix("picture:"))
    if not (mapped and not ref.startswith(("diagram:", "scene:"))) and (art := artwork.shown(ref)):
        return art
    if ref.startswith(("noto:", "lucide:", "map:", "diagram:", "scene:")):
        return ref
    if mapped is not None:
        return mapped
    return f"noto:{ref}" if ref in _EXTRA_NOTO or _ICON_SLUG_RE.match(ref) else ref


def strip_display_prefixes(raw: dict[str, Any]) -> dict[str, Any]:
    """Strip ``noto:`` / ``lucide:`` prefixes from picture tokens inside a serialized typed ``Display`` dict."""
    kind = raw.get("kind")

    def _strip(token: Any) -> Any:
        if isinstance(token, str) and token.lower().startswith(("noto:", "lucide:")):
            return token.split(":", 1)[1]
        return token

    out: dict[str, Any] = dict(raw)
    if kind in ("picture_row", "arranged", "plate") and isinstance(out.get("items"), list):
        out["items"] = [_strip(x) for x in cast("list[Any]", out["items"])]
    elif kind == "rows" and isinstance(out.get("rows"), list):
        out["rows"] = [[_strip(x) for x in cast("list[Any]", r)] for r in cast("list[Any]", out["rows"])]
    elif kind == "groups" and isinstance(out.get("groups"), list):
        out["groups"] = [[_strip(x) for x in cast("list[Any]", g)] for g in cast("list[Any]", out["groups"])]
    elif kind == "take_away" and isinstance(out.get("items"), list):
        out["items"] = [
            {**cast("dict[str, Any]", it), "picture": _strip(cast("dict[str, Any]", it)["picture"])}
            if isinstance(it, dict) and "picture" in it
            else it
            for it in cast("list[Any]", out["items"])
        ]
    return out


def restore_display_prefixes(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    """Restore ``noto:`` / ``lucide:`` prefixes inside a serialized typed ``Display`` dict."""
    # A board's stimulus may hold its own `display` word (sequence_rule's "list"), which is no Display to restore.
    if not isinstance(raw, dict):
        return None
    kind = raw.get("kind")
    out: dict[str, Any] = dict(raw)
    if kind in ("picture_row", "arranged", "plate") and isinstance(out.get("items"), list):
        out["items"] = [restore_icon_prefix(str(x)) for x in cast("list[Any]", out["items"])]
    elif kind == "rows" and isinstance(out.get("rows"), list):
        out["rows"] = [
            [restore_icon_prefix(str(x)) for x in cast("list[Any]", r)] for r in cast("list[Any]", out["rows"])
        ]
    elif kind == "groups" and isinstance(out.get("groups"), list):
        out["groups"] = [
            [restore_icon_prefix(str(x)) for x in cast("list[Any]", g)] for g in cast("list[Any]", out["groups"])
        ]
    elif kind == "take_away" and isinstance(out.get("items"), list):
        out["items"] = [
            {**cast("dict[str, Any]", it), "picture": restore_icon_prefix(str(cast("dict[str, Any]", it)["picture"]))}
            if isinstance(it, dict) and "picture" in it
            else it
            for it in cast("list[Any]", out["items"])
        ]
    return out


def populate_option_media(
    stimulus: dict[str, Any],
    options: Sequence[Option],
    picture_or_none: Callable[[str], str | None],
    *,
    include_pictures: bool = True,
    exclude_id: bool = True,
    exclude_fraction: bool = False,
    exclude_drawing: bool = False,
    exclude_clock: bool = False,
    include_drawing_pics: bool = False,
) -> None:
    """Populate `option_groups` and non-asset `option_pictures` on a generator stimulus dict."""
    option_groups = {o.id: o.group.model_dump(mode="json") for o in options if o.group is not None}
    if option_groups:
        stimulus["option_groups"] = option_groups
    if not include_pictures:
        return
    non_asset_pics = {
        o.id: o.picture
        for o in options
        if (not exclude_fraction or o.fraction is None)
        and (not exclude_drawing or o.drawing is None)
        and (not exclude_clock or o.clock is None)
        and picture_or_none(o.picture) is None
        and o.picture != o.word
        and (not exclude_id or o.picture != o.id)
    }
    if non_asset_pics:
        stimulus["option_pictures"] = non_asset_pics
    if include_drawing_pics:
        drawing_pics = {o.id: o.picture for o in options if o.drawing is not None and o.picture != o.id}
        if drawing_pics:
            stimulus.setdefault("option_pictures", {}).update(drawing_pics)

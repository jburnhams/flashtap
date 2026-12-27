"""Maps straight from strata-etch (0.124): Etch draws each from real geography when it is named, and says its size and
tap regions, so Flashtap keeps no outlines of its own. The board shows Etch's picture with the regions over it.

Only where `FLASHTAP_ETCH_URL` says Etch is; without it, or when it does not answer, the packaged countries and
continents maps (`snapshots/etch-maps.json`) are drawn from their outlines."""

import logging
import os
import time
from typing import Any

from strata_python.client import Rejected, Unavailable
from strata_python.clients.etch import EtchClient, PictureMeta

from flashtap.mechanics import MapPicture, MapRegion

log = logging.getLogger("flashtap.etchmaps")
TIMEOUT = 5.0
QUIET = 30.0  # after a failure, so a round does not wait out the timeout each time Etch is down
# The maps a template may name: what to ask Etch for, and what a screen reader calls it (never what it shows).
MAPS: dict[str, tuple[str, str]] = {
    "uk": ("map:uk", "Map of the United Kingdom"),
    "world": ("map:world by=continents", "Map of the world"),
    "oceans": (
        "map:world by=continents tap_seas=arctic ocean,atlantic ocean,indian ocean,pacific ocean,southern ocean",
        "Map of the world",
    ),
    "uk-seas": (
        "map:uk tap_seas=atlantic ocean,english channel,irish sea,north sea",
        "Map of the seas round the United Kingdom",
    ),
}
_held: dict[tuple[str, str], MapPicture] = {}
_down_until = 0.0


def _outline(points: Any, more: Any) -> list[tuple[float, float]]:
    """One outline for a region in parts: each further part is walked from the first corner and back."""
    out = [(float(x), float(y)) for x, y in points]
    first = out[0]
    for part in more or ():
        ring = [(float(x), float(y)) for x, y in part]
        out += [first, *ring, ring[0], first]
    return out


def from_meta(meta: PictureMeta, name: str, title: str) -> MapPicture:
    width, height = meta.raw.get("width"), meta.raw.get("height")
    if not (meta.regions and width and height):
        raise ValueError(f"strata-etch gave no size or regions for {name!r}.")
    regions = [
        MapRegion(id=r.id, label=r.label, points=_outline(r.points, r.raw.get("more")))
        for r in meta.regions
        if r.points
    ]
    return MapPicture(title=title, aspect=float(width) / float(height), regions=regions, image=name)


def coloured(picture: MapPicture, label: str) -> str:
    """The name of that map with one place coloured in, as one word (strata-etch reads "+" as a space)."""
    return f"{picture.image.split(' tap_seas=')[0]} highlight={label.lower()}".replace(" ", "+")


def load(map_id: str) -> MapPicture | None:
    """The map as Etch has it now, or None where there is no Etch to ask."""
    global _down_until
    url = os.environ.get("FLASHTAP_ETCH_URL", "").rstrip("/")
    if not url or map_id not in MAPS:
        return None
    if held := _held.get((url, map_id)):
        return held
    if time.monotonic() < _down_until:
        return None
    name, title = MAPS[map_id]
    try:
        meta = EtchClient(url, app="flashtap", timeout=TIMEOUT, retries=0).meta(name, look="educational")
        found = from_meta(meta, name, title)
    except (Rejected, Unavailable, ValueError) as e:
        _down_until = time.monotonic() + QUIET
        log.warning("strata-etch did not give the map %r: %s", name, e)
        return None
    _held[(url, map_id)] = found
    return found


def forget() -> None:
    """Drop what strata-etch last said (for a test)."""
    global _down_until
    _held.clear()
    _down_until = 0.0

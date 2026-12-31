"""Whether strata-etch has every picture a round shows, asked before the round is given out.

Only where the browser draws from Etch (`pictures.library`) and the server can ask it (`FLASHTAP_ETCH_URL`). Where Etch
does not answer, nothing counts as missing: the board draws the bundled files, and play must not stop with the
library."""

import json
import logging
import os
import re
import time
import urllib.request
from typing import Any, cast

from pydantic import BaseModel

from flashtap import artwork
from flashtap.pictures import library

ART = re.compile(r"\bart:(picture|diagram|scene)-([a-z0-9-]+)")
ICON = re.compile(r"\b(noto|lucide):[a-z0-9-]+")
STORY = re.compile(r"^story:(\S+)$")
TIMEOUT = 2.0
QUIET = 30.0  # seconds not to ask again after Etch did not answer, so a hung one does not slow every round
log = logging.getLogger(__name__)
_down_until = 0.0


def ask_again() -> None:
    """Forget that Etch did not answer (for a test)."""
    global _down_until
    _down_until = 0.0


def wanted(shown: object) -> list[dict[str, Any]]:
    """What to ask Etch about for everything `shown` (a round as JSON data) draws: every picture name in any field."""
    found: set[str] = set()
    stories: set[str] = set()
    art: set[str] = set()

    def walk(x: object) -> None:
        if isinstance(x, str):
            found.update(m.group(0) for m in ICON.finditer(x))
            art.update(artwork.name(f"{m[1]}:{m[2]}") for m in ART.finditer(x))
            if story := STORY.match(x):
                stories.add(story[1])
        elif isinstance(x, dict):
            for v in cast("dict[object, object]", x).values():
                walk(v)
        elif isinstance(x, list):
            for v in cast("list[object]", x):
                walk(v)

    walk(shown)
    pictures = library.library().pictures
    items: list[dict[str, Any]] = [
        {"concept_id": held.concept_id, "look": ref.partition(":")[0], "tags": held.tags}
        for ref in sorted(found)
        if (held := pictures.get(ref))
    ]
    return items + [{"name": n} for n in [f"story {story}" for story in sorted(stories)] + sorted(art)]


def complete(shown: BaseModel) -> bool:
    """False only when Etch says a picture `shown` draws is not there."""
    return answer(shown) is not False


def answer(shown: BaseModel) -> bool | None:
    """Whether every picture `shown` draws is there: Etch's word, True where no Etch is set (the bundled files are
    drawn) or nothing is drawn, and None when Etch is set and did not say. Play takes None as yes (`complete`: the
    board can still draw); the night job, which keeps what it makes and has the time, does not (`engine/made.py`)."""
    global _down_until
    url = os.environ.get("FLASHTAP_ETCH_URL", "").rstrip("/")
    if not url.startswith(("http://", "https://")):
        return True
    if not (items := wanted(shown.model_dump(mode="json"))):
        return True  # before the quiet spell: a round that draws nothing of Etch's needs no word from it
    if time.monotonic() < _down_until:
        return None
    request = urllib.request.Request(  # noqa: S310 - the scheme is checked above
        f"{url}/api/v1/status", data=json.dumps({"items": items}).encode(), headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as resp:  # noqa: S310
            available = json.load(resp)["available"]
        if not isinstance(available, list) or len(cast("list[object]", available)) != len(items):
            raise ValueError(f"{len(items)} pictures asked, not as many answered")
    except (OSError, ValueError, KeyError, TypeError) as e:
        _down_until = time.monotonic() + QUIET
        log.warning("strata-etch did not say which pictures it has: %s", e)
        return None
    missing = [item for item, there in zip(items, cast("list[object]", available), strict=True) if not there]
    if missing:
        log.error("a round is set aside, strata-etch has no picture for: %s", missing)
    return not missing

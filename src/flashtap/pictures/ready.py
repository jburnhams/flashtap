"""Whether strata-etch has every picture a round shows, asked before the round is given out.

Only where the browser draws from Etch (`pictures.library`) and the server can ask it (`FLASHTAP_ETCH_URL`). Where Etch
does not answer, nothing counts as missing: the board draws the bundled files, and play must not stop with the
library."""

import json
import logging
import os
import re
import urllib.request
from typing import Any, cast

from pydantic import BaseModel

from flashtap.pictures import library

ICON = re.compile(r"\b(noto|lucide):[a-z0-9-]+")
STORY = re.compile(r"^story:(\S+)$")
TIMEOUT = 2.0
log = logging.getLogger(__name__)


def wanted(shown: object) -> list[dict[str, Any]]:
    """What to ask Etch about for everything `shown` (a round as JSON data) draws: every picture name in any field."""
    found: set[str] = set()
    stories: set[str] = set()

    def walk(x: object) -> None:
        if isinstance(x, str):
            found.update(m.group(0) for m in ICON.finditer(x))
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
    return items + [{"name": f"story {story}"} for story in sorted(stories)]


def complete(shown: BaseModel) -> bool:
    """False only when Etch says a picture `shown` draws is not there."""
    url = os.environ.get("FLASHTAP_ETCH_URL", "").rstrip("/")
    if not url.startswith(("http://", "https://")) or not (items := wanted(shown.model_dump(mode="json"))):
        return True
    request = urllib.request.Request(  # noqa: S310 - the scheme is checked above
        f"{url}/api/v1/status", data=json.dumps({"items": items}).encode(), headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as resp:  # noqa: S310
            available = json.load(resp)["available"]
    except (OSError, ValueError, KeyError) as e:
        log.warning("strata-etch did not say which pictures it has: %s", e)
        return True
    missing = [item for item, there in zip(items, available, strict=False) if not there]
    if missing:
        log.error("a round is set aside, strata-etch has no picture for: %s", missing)
    return not missing

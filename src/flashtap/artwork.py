"""The strata-etch artwork that templates name by kind: `picture:tadpole`, `diagram:water-cycle`, `scene:farm-yard`
(`flashtap.templates.wanted`).

Nothing is copied here: strata-etch is asked whether it has an approved one, and the browser fetches it from strata-etch
by the same name (`web/src/pictures.tsx`), so a newer approval shows by itself. A board is told to draw it as
`art:<kind>-<name>`, a picture name like any other. With strata-etch not set, or not answering, there is none."""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.request

from flashtap.pictures import library

PREFIX = "art:"
REF = re.compile(r"(picture|diagram|scene):([a-z0-9]+(?:-[a-z0-9]+)*)")
HELD = 60.0  # seconds an answer is kept, so an approval shows within a minute and a round does not ask twice
QUIET = 30.0  # seconds not to ask again after strata-etch did not answer
TIMEOUT = 2.0
log = logging.getLogger(__name__)
_known: dict[str, tuple[float, bool]] = {}
_down_until = 0.0


def name(ref: str) -> str:
    """What strata-etch calls `ref`: "scene:farm-yard" is "farm yard scene", a `picture:` just its words."""
    kind, _, slug = ref.partition(":")
    words = slug.replace("-", " ")
    return words if kind == "picture" else f"{words} {kind}"


def there(ref: str) -> bool:
    """Whether strata-etch has approved artwork for `ref`."""
    global _down_until
    url = os.environ.get("FLASHTAP_ETCH_URL", "").rstrip("/")
    if not (REF.fullmatch(ref) and library.library().url and url.startswith(("http://", "https://"))):
        return False
    now = time.monotonic()
    if (kept := _known.get(ref)) and now - kept[0] < HELD:
        return kept[1]
    if now >= _down_until:
        request = urllib.request.Request(  # noqa: S310 - the scheme is checked above
            f"{url}/api/v1/status",
            data=json.dumps({"items": [{"name": name(ref)}]}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as resp:  # noqa: S310
                answer = bool(json.load(resp)["available"][0])
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
            _down_until = now + QUIET
            log.warning("strata-etch did not say whether it has %s: %s", ref, e)
        else:
            _known[ref] = (now, answer)
            return answer
    return kept[1] if kept else False


def forget() -> None:
    """Drop what strata-etch last said (for a test)."""
    global _down_until
    _known.clear()
    _down_until = 0.0


def shown(ref: str) -> str:
    """What a board draws for `ref` (a template's `kind:name`, or a picture's bare name), or "" when there is none."""
    if ":" not in ref:
        ref = f"picture:{ref}"
    return f"{PREFIX}{ref.replace(':', '-', 1)}" if there(ref) else ""

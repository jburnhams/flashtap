"""Where the browser fetches pictures from: strata-etch, asked by concept, with the files bundled in strata-react when
it is not set or does not answer. `FLASHTAP_ETCH_BROWSER_URL` is strata-etch's address as a browser reaches it
("/etch/" behind the same proxy); `concepts.json` says which concept and tags each catalogue picture id shows."""

import json
import os
from functools import cache
from pathlib import Path

from strata_python.contracts import ApiModel

from flashtap import wordsource
from flashtap.snapshots import library_picture

CONCEPTS = Path(__file__).with_name("concepts.json")
ENV = "FLASHTAP_ETCH_BROWSER_URL"


class PictureConcept(ApiModel):
    concept_id: int  # strata-taxonomy's
    tags: list[str]  # what sets this drawing apart from the concept's others ("green")


class PictureLibrary(ApiModel):
    url: str  # ends in "/"; "" to draw the bundled files
    pictures: dict[str, PictureConcept]


@cache
def _concepts() -> dict[str, PictureConcept]:
    rows = json.loads(CONCEPTS.read_text(encoding="utf-8"))
    return {ref: PictureConcept(concept_id=row[0], tags=row[1:]) for ref, row in rows.items()}


def pictures() -> dict[str, PictureConcept]:
    """Every catalogue picture strata-etch can be asked for, with its concept."""
    return _concepts()


def library() -> PictureLibrary:
    url = os.environ.get(ENV, "").strip()
    if not url:
        return PictureLibrary(url="", pictures={})
    live = {
        library_picture(row["concept"], row.get("tags", "")): PictureConcept(
            concept_id=int(row["concept"]), tags=row.get("tags", "").split()
        )
        # Sound words too: theirs have no bundled file either, so one left out here is asked for where it is not.
        for row in (
            [*wordsource.kept().values(), *wordsource.kept_sounds().values()] if wordsource.drawn_by_etch() else ()
        )
        if row.get("concept", "").isdigit()
    }
    return PictureLibrary(url=url.rstrip("/") + "/", pictures=_concepts() | live)

"""The picture words read live from strata-taxonomy, so that Flashtap does not drift from the list it is written in.

On by default at runtime (set `FLASHTAP_LIVE_WORDS=0` to stay strictly on the packaged snapshot, as offline tests do).
On, the words are the snapshot with the service's rows laid over it by id (a word is deprecated there, never deleted),
American words shown as their British ones (the `american-words` list). The service also gives each word's sources,
skills and phonics, which win over the pinned provenance. The last answer is kept in the app's home, so
a start with the service down, and the job processes, use the same words as the server.

A change of words changes what a seed gives, so each round is kept as it was served (served.py) and judged against
that, rather than rebuilt from today's words."""

import http.client
import json
import logging
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from functools import cache
from pathlib import Path
from typing import Any, cast

from strata_python.client import Rejected, Unavailable
from strata_python.clients.taxonomy import Concept, ListItem, TaxonomyClient
from strata_python.files import write_bytes_atomic

LIST = "picture-words"
AMERICAN = "american-words"
SPELLING = "spelling-words"
OLDEST = 8.0  # years: a word usually learnt later than this is not offered
# Looked at picture by picture: these cannot be told apart from a picture of something else ("big", "silver", "son").
UNCLEAR_GROUPS = frozenset({"describing", "materials"})
UNCLEAR = frozenset({"cooking", "gear", "son", "wedding"})
MANY = frozenset({"feet", "geese", "men", "mice", "teeth", "women"})  # plurals with no final s
TIMEOUT = 2.0  # seconds to wait for strata-etch
log = logging.getLogger(__name__)
# What strata-etch last said of each drawing, as the cells a row keeps: `things`, what it shows besides its word
# (`shows.things`, a JSON list), and `drawing`, its hash, since two words may share one drawing (child, children). The
# answer to `_etch_has` holds both, so they are not asked for twice. Read by `pictured`.
_shown: dict[tuple[int, str], dict[str, str]] = {}

Rows = dict[str, dict[str, str]]
Has = Callable[[int, str], bool | None]  # does strata-etch draw this concept with these tags?


def enabled() -> bool:
    return os.environ.get("FLASHTAP_LIVE_WORDS", "1") != "0"


def _path(name: str = LIST) -> Path:
    from flashtap import settings  # here: settings imports the rounds, which read the words

    return Path(settings.SETTINGS.home()) / "wordlists" / f"{name}.json"


@cache
def kept() -> Rows:
    """The rows the service last gave, by id: none when live words are off or it has never answered."""
    if not enabled() or not _path().is_file():
        return {}
    try:
        return cast("Rows", json.loads(_path().read_text(encoding="utf-8")))
    except ValueError:
        log.warning("The kept word list at %s is not JSON; using the packaged words.", _path())
        return {}


@cache
def kept_sounds() -> Rows:
    """The sound words the service last gave, by word."""
    path = _path("sound-words")
    if not enabled() or not path.is_file():
        return {}
    try:
        return cast("Rows", json.loads(path.read_text(encoding="utf-8")))
    except ValueError:
        log.warning("The kept word list at %s is not JSON; using the packaged words.", path)
        return {}


@cache
def kept_spelling() -> Rows:
    """The spelling words the service last gave, by id."""
    path = _path(SPELLING)
    if not enabled() or not path.is_file():
        return {}
    try:
        return cast("Rows", json.loads(path.read_text(encoding="utf-8")))
    except ValueError:
        log.warning("The kept word list at %s is not JSON; using the packaged words.", path)
        return {}


def _texts(value: object) -> list[str]:
    return [v for v in cast("list[object]", value) if isinstance(v, str)] if isinstance(value, list) else []


def _phonics(value: object) -> dict[str, Any]:
    """The service takes any object by hand, so only the shape the words are read with gets through."""
    if not isinstance(value, dict):
        return {}
    held = cast("dict[str, object]", value)
    # A word whose sounds are not all worked out has its first alone: 98 had lost theirs (ball, mouse) for want of the rest.
    segments, onset = held.get("segments", []), held.get("onset")
    if not (segments or onset):
        return {}
    if (
        not isinstance(segments, list)
        or _texts(cast("object", segments)) != segments
        or not isinstance(onset, str | None)
    ):
        return {}
    return {"segments": segments, "onset": onset or "", "decodable": held.get("decodable") is True}


def _with_provenance(row: dict[str, str], item: ListItem, *, phonics: bool = True) -> dict[str, str]:
    """The row with what the service holds of the word's provenance, as one JSON cell, so that it is kept and compared
    with the rest of the row. A service holding nothing of the word leaves the row as it was, and the pinned provenance
    stands; one holding anything is right about all of it, so what was cleared there is cleared here."""
    row.pop("provenance", None)  # ours alone, never a column of the list
    sources = item.raw.get("sources")
    held: dict[str, object] = {
        "sources": [x for x in cast("list[object]", sources) if isinstance(x, dict)]
        if isinstance(sources, list)
        else [],
        "skills": _texts(item.raw.get("skills")),
        "phonics": _phonics(item.raw.get("phonics")),
    }
    # judged on what can be read of it: a lone value of the wrong shape must not clear the pinned provenance
    if any(held.values()):
        if not phonics:
            held["phonics"] = {}
        row["provenance"] = json.dumps(held, ensure_ascii=False, sort_keys=True)
    return row


def _refresh_spelling(client: TaxonomyClient) -> bool:
    """Keep the spelling list; True when it changed. A service without it leaves the words held."""
    try:
        if not any(x.name == SPELLING for x in client.lists()):
            return False
        rows = {
            item.id: _with_provenance({**item.fields, "id": item.id}, item) for item in client.word_list(SPELLING).items
        }
    except (Rejected, Unavailable) as e:
        log.warning("strata-taxonomy did not give the spelling words, so the ones held are kept: %s", e)
        return False
    if not rows or rows == kept_spelling():
        return False
    path = _path(SPELLING)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes_atomic(path, json.dumps(rows, ensure_ascii=False).encode("utf-8"))
    return True


def fetch_sounds(
    client: TaxonomyClient,
    has: Has,
    page: Callable[[str], dict[str, Any]] | None = None,
    *,
    concepts: Sequence[Concept] | None = None,
) -> Rows:
    """Single words with sounds, an age and a picture that can be shown: a bundled one, or one strata-etch draws."""
    items = client.concepts().concepts if concepts is None else concepts
    ids = {c.name: c.id for c in items}
    if not ids:
        return {}
    before = kept_sounds()
    etch, silent = drawn_by_etch(), False
    rows: Rows = {}
    after: str | None = ""
    while after is not None:
        got: dict[str, Any]
        if page is not None:
            got = page(after)
        else:
            fetched_page = client.words(max_age=OLDEST, limit=500, after=after or "0")
            got = {"items": [asdict(w) for w in fetched_page.items], "next": fetched_page.next}
        after = got.get("next")
        for w in got["items"]:
            word = str(w["word"])
            ages = [float(x["fields"]["aoa_years"]) for x in w["lists"] if x["fields"].get("aoa_years")]
            unclear = word in UNCLEAR or any(x["fields"].get("group") in UNCLEAR_GROUPS for x in w["lists"])
            if unclear or not (word.isalpha() and word.islower() and w["sounds"] and ages):
                continue
            concept, tags = ids.get(word), ""
            row = {"word": word, "sounds": " ".join(w["sounds"]), "age": str(min(ages))}
            if not _bundled(word):
                many = word in MANY or (word.endswith("s") and not word.endswith(("ss", "us")))
                if etch and not concept and not many:  # a concept may go by another name (another name will do)
                    meant = client.understand(word, meaning=False)
                    if meant.how == "name" or meant.tags:
                        concept, tags = meant.concept_id, meant.tags
                if not (etch and concept):
                    continue
                there = None if silent else has(concept, tags)
                silent = silent or there is None
                if not (there or (there is None and before.get(word, {}).get("concept") == str(concept))):
                    continue
                row = _with_shown(row | {"concept": str(concept), "tags": tags}, concept, tags, before.get(word, {}))
            rows[word] = row
    _with_bundled(
        rows, {w: w for w, r in rows.items() if "concept" not in r}, before, lambda c, t: None if silent else has(c, t)
    )
    return rows


def drawn_by_etch() -> bool:
    """Whether a picture only strata-etch has can be shown: the browser asks Etch for pictures, and there is no player
    to sync, which has the bundled files alone."""
    from flashtap.player import sync

    return bool(os.environ.get("FLASHTAP_ETCH_BROWSER_URL", "").strip()) and not sync.is_configured()


def _cells(body: bytes) -> dict[str, str]:
    """What a row keeps of a drawing's record. An answer that cannot be read keeps nothing: whether there is a drawing
    is the question asked, and this must not fail it."""
    try:
        meta: object = json.loads(body)
    except ValueError:
        return {}
    if not isinstance(meta, dict):
        return {}
    held = cast("dict[str, object]", meta)
    shows, drawing = held.get("shows"), held.get("svg_sha256")
    things = _texts(cast("dict[str, object]", shows).get("things")) if isinstance(shows, dict) else []
    out = {"things": json.dumps(sorted({t.casefold() for t in things}), ensure_ascii=False)} if things else {}
    return out | ({"drawing": drawing[:16]} if isinstance(drawing, str) and drawing else {})


def _with_shown(row: dict[str, str], concept: int, tags: str, before: Mapping[str, str]) -> dict[str, str]:
    """The row with what its drawing shows; what was known before stands while strata-etch does not answer."""
    same = before.get("concept") == str(concept) and before.get("tags", "") == tags
    kept_cells = {k: before[k] for k in ("things", "drawing") if k in before} if same else {}
    return row | _shown.get((concept, tags), kept_cells)


def _etch_has(concept_id: int, tags: str) -> bool | None:
    """Whether strata-etch (`FLASHTAP_ETCH_URL`) has an approved drawing of the concept to send a browser, asked for as
    `web/src/pictures.tsx` asks, so that what is kept of it (`_shown`) is of the drawing seen; None when it could not
    say."""
    base = os.environ.get("FLASHTAP_ETCH_URL", "").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        return False
    url = f"{base}/api/v1/concepts/{concept_id}/meta?{urllib.parse.urlencode([('look', 'child-vivid'), ('fallback', 'noto'), *(('tag', t) for t in tags.split())])}"
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as r:  # noqa: S310 - the scheme is checked above
            _shown[concept_id, tags] = _cells(r.read())
            return r.status == 200
    except urllib.error.HTTPError as e:
        if e.code == 404:
            _shown[concept_id, tags] = {}  # withdrawn: what it showed is no longer what a learner sees
            return False
        log.warning("strata-etch could not say whether it draws concept %s: %s", concept_id, e)
    except (OSError, http.client.HTTPException) as e:  # the second: an answer cut short
        log.warning("strata-etch could not say whether it draws concept %s: %s", concept_id, e)
    return None


def _bundled(picture_ref: str) -> bool:
    from flashtap.snapshots import resolve_picture_id

    try:
        resolve_picture_id(picture_ref)
    except ValueError:
        return False
    return True


def _with_bundled(rows: Rows, refs: Mapping[str, str], before: Rows, has: Has) -> None:
    """Give a word whose picture is bundled what its drawing shows too: a browser is sent strata-etch's drawing of it
    where there is one. Its row names no `concept`, which would make it a picture only strata-etch has."""
    from flashtap.pictures import library
    from flashtap.snapshots import resolve_picture_id

    if not drawn_by_etch():
        return
    silent = False
    for key, ref in refs.items():
        if (held := library.pictures().get(resolve_picture_id(ref))) is None:
            continue
        tags = " ".join(held.tags)
        silent = silent or has(held.concept_id, tags) is None  # not answering: the rest keep what they had, unasked
        was = before.get(key, {})
        rows[key] |= _shown.get((held.concept_id, tags), {k: was[k] for k in ("things", "drawing") if k in was})


def _from_library(client: TaxonomyClient, rows: Rows, has: Has) -> None:
    """Give a word whose picture Flashtap does not bundle the concept and variant strata-etch draws it from (`concept`,
    `tags`), as strata-taxonomy reads the picture's name (another name or a plural will do; "sliced apple" is the sliced
    one). A word Etch cannot answer for keeps what it had, and Etch is not asked again this time."""
    if not drawn_by_etch():
        return
    wanted = {k: r for k, r in rows.items() if r.get("picture_ref") and not _bundled(r["picture_ref"])}
    before = kept()
    silent = False
    for key, row in wanted.items():
        meant = client.understand(row["picture_ref"], meaning=False)  # names only: a near meaning is another picture
        if meant.concept_id is None or (meant.how != "name" and not meant.tags):
            continue  # words round a name that are no known variant ("toy car") are not that thing
        there = None if silent else has(meant.concept_id, meant.tags)
        silent = silent or there is None
        was = before.get(key, {})
        found = {"concept": str(meant.concept_id), "tags": meant.tags}
        if there or (there is None and was.get("concept") == found["concept"] and was.get("tags", "") == meant.tags):
            row |= _with_shown(found, meant.concept_id, meant.tags, was)
    bundled = {k: r["picture_ref"] for k, r in rows.items() if r.get("picture_ref") and k not in wanted}
    _with_bundled(rows, bundled, before, lambda c, t: None if silent else has(c, t))


def fetch(client: TaxonomyClient, has: Has = _etch_has) -> Rows:
    american: Mapping[str, str] = {}
    if any(x.name == AMERICAN for x in client.lists()):
        american = {i.label: i.fields["british"] for i in client.word_list(AMERICAN).items if "british" in i.fields}
    rows: Rows = {}
    for item in client.word_list(LIST).items:
        row = {**item.fields, "id": item.id}
        row.pop("concept", None)  # these are ours alone, from what strata-taxonomy and Etch say
        row.pop("tags", None)
        row.pop("things", None)
        row.pop("drawing", None)
        british = american.get(row.get("word", ""))
        if british:
            row["word"] = british
        # The phonics held are those of the American spelling, so they are not the British word's.
        rows[item.id] = _with_provenance(row, item, phonics=not british)
    _from_library(client, rows, has)
    return rows


def forget() -> None:
    """Drop everything worked out from the words, in every module, so the next use reads them again."""
    for name, module in list(sys.modules.items()):
        if name == "flashtap" or name.startswith("flashtap."):
            for value in list(vars(module).values()):
                clear = getattr(value, "cache_clear", None)
                if callable(clear):
                    clear()


def _refresh_sounds(client: TaxonomyClient, has: Has, *, concepts: Sequence[Concept] | None = None) -> bool:
    """Keep the sound words; True when they changed. An older service without word search leaves the ones held."""
    try:
        rows = fetch_sounds(client, has, concepts=concepts)
    except (Rejected, Unavailable, OSError, ValueError, KeyError) as e:
        log.warning("strata-taxonomy did not give the sound words, so the ones held are kept: %s", e)
        return False
    if not rows or rows == kept_sounds():
        return False
    path = _path("sound-words")
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes_atomic(path, json.dumps(rows, ensure_ascii=False).encode("utf-8"))
    return True


def refresh(client: TaxonomyClient | None = None, has: Has = _etch_has) -> bool:
    """Ask the service again; True when the words changed. A service that is down, or a list the app cannot use, keeps
    the words it had."""
    if not enabled():
        return False
    try:
        rows = fetch(client or TaxonomyClient(app="flashtap"), has)
    except (Rejected, Unavailable) as e:
        log.warning("strata-taxonomy did not give the words, so the ones held are kept: %s", e)
        return False
    before = kept()
    tx = client or TaxonomyClient(app="flashtap")
    try:
        concepts: Sequence[Concept] | None = tx.concepts().concepts
    except (Rejected, Unavailable) as e:
        log.warning("strata-taxonomy did not give the concepts, so sounds and world facts are kept: %s", e)
        concepts = None
    sounding = _refresh_sounds(tx, has, concepts=concepts) if concepts is not None else False
    from flashtap import picturecolours, worldfacts

    world_changed = worldfacts.refresh(tx, concepts=concepts) if concepts is not None else False
    picturecolours.refresh_canonical(tx)
    spelled = _refresh_spelling(tx)
    if not rows or rows == before:
        if sounding or world_changed or spelled:
            forget()
        return sounding or spelled
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes_atomic(path, json.dumps(rows, ensure_ascii=False).encode("utf-8"))
    forget()
    try:
        from flashtap import lexicon

        lexicon.words()
    except ValueError:
        log.exception("The new word list cannot be used; keeping the one before.")
        if before:
            write_bytes_atomic(path, json.dumps(before, ensure_ascii=False).encode("utf-8"))
        else:
            path.unlink()
        forget()
        return sounding or spelled  # those were kept, whatever became of the picture words
    return True

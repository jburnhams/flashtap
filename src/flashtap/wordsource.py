"""The picture words read live from strata-taxonomy, so that Flashtap does not drift from the list it is written in.

Off unless FLASHTAP_LIVE_WORDS is 1: a test, CI and a fresh clone use the packaged snapshot alone. On, the words are
the snapshot with the service's rows laid over it by id (a word is deprecated there, never deleted), American words
shown as their British ones (the `american-words` list). The last answer is kept in the app's home, so a start with the
service down, and the job processes, use the same words as the server.

A change of words changes what a seed gives, so each round is kept as it was served (served.py) and judged against
that, rather than rebuilt from today's words."""

import json
import logging
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from functools import cache
from pathlib import Path
from typing import cast

from strata_python.client import Rejected, Unavailable
from strata_python.clients.taxonomy import TaxonomyClient
from strata_python.files import write_bytes_atomic

LIST = "picture-words"
AMERICAN = "american-words"
log = logging.getLogger(__name__)

Rows = dict[str, dict[str, str]]


def enabled() -> bool:
    return os.environ.get("FLASHTAP_LIVE_WORDS") == "1"


def _path() -> Path:
    from flashtap import settings  # here: settings imports the rounds, which read the words

    return Path(settings.SETTINGS.home()) / "wordlists" / f"{LIST}.json"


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


def _etch_has(concept_id: int) -> bool:
    """Whether strata-etch (`FLASHTAP_ETCH_URL`) has an approved drawing of the concept."""
    base = os.environ.get("FLASHTAP_ETCH_URL", "").rstrip("/")
    if not base:
        return False
    try:
        with urllib.request.urlopen(f"{base}/api/v1/concepts/{concept_id}/meta", timeout=10) as r:  # noqa: S310 - our own service
            return r.status == 200
    except (urllib.error.URLError, TimeoutError):
        return False


def _from_library(client: TaxonomyClient, rows: Rows, has: Callable[[int], bool]) -> None:
    """Give a word whose picture Flashtap does not bundle the concept strata-etch draws it from (`concept`). Only where
    the browser asks Etch for pictures, and never with a player to sync, which has the bundled files alone."""
    from flashtap import pictures
    from flashtap.player import sync

    if not os.environ.get("FLASHTAP_ETCH_BROWSER_URL") or sync.is_configured():
        return
    bundled = {p.name for p in pictures.catalogue()}
    wanted = {k: r for k, r in rows.items() if r.get("picture_ref") and r["picture_ref"] not in bundled}
    if not wanted:
        return
    ids = {c.name: c.id for c in client.concepts().concepts}
    for row in wanted.values():
        concept = ids.get(row["picture_ref"])
        if concept is not None and has(concept):
            row["concept"] = str(concept)


def fetch(client: TaxonomyClient, has: Callable[[int], bool] = _etch_has) -> Rows:
    american: Mapping[str, str] = {}
    if any(x.name == AMERICAN for x in client.lists()):
        american = {i.label: i.fields["british"] for i in client.word_list(AMERICAN).items if "british" in i.fields}
    rows: Rows = {}
    for item in client.word_list(LIST).items:
        row = {**item.fields, "id": item.id}
        if british := american.get(row.get("word", "")):
            row["word"] = british
        rows[item.id] = row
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


def refresh(client: TaxonomyClient | None = None, has: Callable[[int], bool] = _etch_has) -> bool:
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
    if not rows or rows == before:
        return False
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
        return False
    return True

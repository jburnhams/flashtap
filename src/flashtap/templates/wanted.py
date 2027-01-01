"""Pictures a template asks for before they exist: `picture:tadpole`, `diagram:water-cycle`, `scene:farm-yard`.

A template is written first (its spec), the artwork is made later, and it goes to trial or live only once everything it
names is there. In a draft a name that is not there stands in for itself, so the draft saves, previews and reviews; in
publish mode it is an unknown picture, as any other, which is the gate. A diagram or a scene says what it must show in
`extensions.assets`, since its name alone does not say enough to draw it from."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Any, cast

from strata_python.templates import EtchAsset, VerificationContext, VerificationIssue, VerificationReport

from flashtap import artwork, cues
from flashtap.engine import marks

KINDS = ("picture", "diagram", "scene")
_REF = re.compile(r"(picture|diagram|scene):([a-z0-9]+(?:-[a-z0-9]+)*)")


@dataclass(frozen=True)
class Wanted:
    ref: str  # as the template writes it
    kind: str
    name: str  # in words: "water cycle"
    description: str = ""
    requirements: tuple[str, ...] = ()

    @property
    def keys(self) -> tuple[str, ...]:
        """What the pictures may call it: a `picture:` is also its bare name, which a drawn round carries."""
        return (self.ref, self.ref.split(":", 1)[1]) if self.kind == "picture" else (self.ref,)


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for k, v in cast("Mapping[object, object]", value).items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in cast("list[object]", value):
            yield from _strings(v)


def wanted(spec: Mapping[str, Any]) -> list[Wanted]:
    """Every picture, diagram and scene `spec` names by kind, with what `extensions.assets` says of it."""
    extensions = cast("Mapping[str, Any]", spec.get("extensions") or {})
    said = cast("Mapping[str, Any]", extensions.get("assets") or {})
    found: dict[str, Wanted] = {}
    for text in _strings(spec):
        match = _REF.fullmatch(text)
        if match and text not in found:
            entry = cast("Mapping[str, Any]", said.get(text) or {})
            found[text] = Wanted(
                ref=text,
                kind=match[1],
                name=match[2].replace("-", " "),
                description=str(entry.get("description") or "").strip(),
                requirements=tuple(str(r).strip() for r in entry.get("requirements") or () if str(r).strip()),
            )
    return [found[ref] for ref in sorted(found)]


def missing(spec: Mapping[str, Any], assets: Mapping[str, EtchAsset]) -> list[Wanted]:
    return [w for w in wanted(spec) if not (any(k in assets for k in w.keys) or artwork.there(w.ref))]


def underspecified(spec: Mapping[str, Any]) -> list[VerificationIssue]:
    """A diagram or a scene that does not say enough to be drawn from."""
    out: list[VerificationIssue] = []
    try:
        marks.negative_steps(cast("Mapping[str, Any]", spec.get("extensions") or {}))
    except ValueError as e:
        out.append(
            VerificationIssue(
                code="NEGATIVE_MARK_INVALID",
                severity="error",
                stage="references",
                path=f"/extensions/{marks.MARK}",
                message=str(e),
            )
        )
    try:
        marks.follows(str(spec.get("id") or ""), cast("Mapping[str, Any]", spec.get("extensions") or {}))
    except ValueError as e:
        out.append(
            VerificationIssue(
                code="FOLLOWS_INVALID",
                severity="error",
                stage="references",
                path=f"/extensions/{marks.AFTER}",
                message=str(e),
            )
        )
    try:
        cues.declared(cast("Mapping[str, Any]", spec.get("extensions") or {}))
    except ValueError as e:
        out.append(
            VerificationIssue(
                code="CUE_INVALID",
                severity="error",
                stage="references",
                path=f"/extensions/{cues.MARK}",
                message=str(e),
            )
        )
    return out + [
        VerificationIssue(
            code="ASSET_UNDESCRIBED",
            severity="error",
            stage="references",
            path=f"/extensions/assets/{w.ref}",
            message=f"{w.ref!r} needs a description and at least one requirement in extensions.assets.",
        )
        for w in wanted(spec)
        if w.kind != "picture" and not (w.description and w.requirements)
    ]


def held_to(report: VerificationReport, spec: Mapping[str, Any]) -> VerificationReport:
    """`report` failed by what `underspecified` finds: the verifier never sees the app's own extensions."""
    if undescribed := underspecified(spec):
        return report.model_copy(update={"ok": False, "issues": [*report.issues, *undescribed]})
    return report


OURS = frozenset({"assets", marks.MARK, marks.AFTER, cues.MARK})


def for_verifier(spec: dict[str, Any]) -> dict[str, Any]:
    """`spec` without `extensions.assets`, which is this module's, and the `negative` and
    `follows` marks (`engine/marks.py`), which
    the night job and the picker read, and the `cue` (`cues.py`), which Play reads:
    none is a generator's, and a generator refuses a key it does not know."""
    extensions = cast("dict[str, Any]", spec.get("extensions") or {})
    if not OURS & extensions.keys():
        return spec
    return {**spec, "extensions": {k: v for k, v in extensions.items() if k not in OURS}}


def with_stand_ins(spec: Mapping[str, Any], ctx: VerificationContext, *, stand_in: bool) -> VerificationContext:
    """`ctx` knowing what `spec` names: a `picture:` that is there under its bare name, and, with `stand_in` (a draft),
    every one that is not there yet."""
    assets = dict(ctx.etch_assets or {})
    for w in wanted(spec):
        there = next((assets[k] for k in w.keys if k in assets), None)
        if there is None and artwork.there(w.ref):
            there = EtchAsset(name=w.ref)
        if there is None and not stand_in:
            continue
        for key in w.keys:
            assets.setdefault(key, there or EtchAsset(name=key))
    # A numbered tile (`grapheme_sound`'s sounds to hear) is the board's own text. Last, so that it never stands in for
    # a `picture:1` that is not drawn yet.
    for n in map(str, range(1, 7)):
        assets.setdefault(n, EtchAsset(name=n))
    return replace(ctx, etch_assets=assets)


NOTE_LIMIT = 300  # strata-etch refuses a longer note


def request(etch_url: str, template_id: str, items: list[Wanted]) -> list[str]:
    """Ask strata-etch for each of `items` it has not been asked for and has no picture of yet, and return the names
    asked. A diagram's or a scene's whole brief goes in the request's spec, since a long one does not fit the note."""
    base = etch_url.rstrip("/")
    if urllib.parse.urlsplit(base).scheme not in ("http", "https"):
        raise ValueError("The etch URL must be http or https.")

    def call(path: str, body: dict[str, Any] | None = None) -> Any:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})  # noqa: S310
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - the scheme is checked above
            return json.load(resp)

    def drawn(name: str) -> bool:
        """Whether a picture of this name is already there, waiting for a person to approve it."""
        try:
            call("/api/v1/picture/meta?" + urllib.parse.urlencode({"name": name}))
        except urllib.error.HTTPError as e:
            # strata-etch's own words for "drawn, not yet approved"; any other 404 leaves the name to be asked for
            try:
                said = json.load(e)["detail"]
            except (ValueError, KeyError, TypeError):
                return False
            return e.code == 404 and str(said).startswith("There is no approved picture of ")
        return True

    asked: set[str] = set()
    after = ""
    while True:
        page = call("/api/requests?limit=200" + after)
        asked.update(str(r["name"]).lower() for r in page["items"])
        if not page.get("next"):
            break
        after = "&" + urllib.parse.urlencode({"after": page["next"]})

    sent: list[str] = []
    for w in items:
        name = w.name if w.kind == "picture" else f"{w.name} {w.kind}"
        if name in asked or drawn(name):
            continue
        lines = [f"For the Flashtap template {template_id}, as {w.ref}.", w.description]
        lines += [f"- {r}" for r in w.requirements]
        note = "\n".join(x for x in lines if x)
        body: dict[str, Any] = {"name": name, "note": note if len(note) <= NOTE_LIMIT else note[: NOTE_LIMIT - 1] + "…"}
        if w.description or w.requirements:
            body["spec"] = {
                "kind": "diagram" if w.kind == "diagram" else "illustration",
                "alt": w.description,
                "relations": list(w.requirements),
            }
        call("/api/v1/requests", body)
        asked.add(name)
        sent.append(name)
    return sent

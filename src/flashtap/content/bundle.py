"""The curriculum bundle: the neutral skill graph the research repo exports, and the part of it Flashtap plays.

Why a committed copy: the export is what `learning-research` (a private repo) writes with
`curriculum/tools/export_bundle.py`, the whole graph and the same for every app, and Flashtap must build, test and
deploy without reaching it. `flashtap content sync <export>` keeps only what Flashtap plays (the skills in
`curriculum/ids.toml`, which also holds Flashtap's own ids for them and its titles for the curriculum frameworks), joins prerequisite chains across the skills it
drops, and commits the result with the export's hash in `meta`, so a change to the curriculum is a visible diff here.
The research holds no id of Flashtap's and Flashtap holds no skill the research lacks: a skill in the packs with no
entry in `ids.toml`, or an entry the export lacks, is an error.

Why drift is checked and not yet merged: the packs still hold the skills the engine reads (parameters, steps, policy),
so two descriptions of the same graph exist until the packs lose their copy (docs/implementation-plan.md). `drift`
lists where they disagree (a pack skill with no research node, an edge whose relation differs) and `content check` fails on it, so neither can move alone.

Objectives are not in the packs at all: `imported_objectives` reads them from the bundle (their wording, framework, stage
label and skills are the research's). The stored bundle names its skills in the research repo's ids and gives Flashtap's id as the `flashtap` alias (from
`ids.toml`); every pair is compared through that alias.
"""

import json
import os
import tempfile
import tomllib
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field

from flashtap.content.model import Confidence, Edge, Objective, Relation
from flashtap.content.registry import PACKS as PACKS_DIR
from flashtap.content.registry import Problem, Registry
from flashtap.content.registry import build as content_build

BUNDLE = Path(__file__).resolve().parent.parent / "curriculum" / "bundle.json"
IDS = BUNDLE.with_name("ids.toml")  # Flashtap's ids for the research graph: what it plays and what it calls it
SCHEMA_MAJOR = 2  # a bundle whose schema major version differs is refused: its shape may have changed

# The research graph's relation words, in Flashtap's. `spirals-into` and the other soft ones have no ordering, so they
# are Flashtap's `related_to`: the engine only gates on `prerequisite_strong` (engine/model.py).
RELATIONS: Mapping[str, Relation] = {
    "prerequisite-strong": Relation.PREREQUISITE_STRONG,
    "facilitates": Relation.FACILITATES,
    "part-of": Relation.PART_OF,
    "confounded-by": Relation.CONFOUNDED_BY,
    "cross-link": Relation.RELATED_TO,
    "spirals-into": Relation.RELATED_TO,
}


class _Lenient(BaseModel):
    """Keys this code does not read are kept out, not refused: the bundle may grow within a major version."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class Meta(_Lenient):
    schema_version: str
    implementation: str
    source_commit: str = ""
    content_hash: str


class BundleSkill(_Lenient):
    id: str
    title: str
    band: str
    aliases: dict[str, str] = Field(default_factory=dict[str, str])


class BundleEdge(_Lenient):
    from_: str = Field(alias="from")
    to: str
    relation: str
    confidence: str = ""


class BundleObjective(_Lenient):
    id: str
    framework: str
    stage: str
    area: str
    text: str
    skills: tuple[str, ...] = ()


class Band(_Lenient):
    id: str
    order: int
    title: str


class Bundle(_Lenient):
    meta: Meta
    bands: tuple[Band, ...]
    skills: tuple[BundleSkill, ...]
    edges: tuple[BundleEdge, ...]
    objectives: tuple[BundleObjective, ...] = ()

    def flashtap_ids(self) -> dict[str, str]:
        """Flashtap's skill id for each bundle skill that has one."""
        return {s.id: s.aliases["flashtap"] for s in self.skills if "flashtap" in s.aliases}


class BundleError(ValueError):
    """The file is not a bundle this Flashtap can read."""


def parse(text: str) -> Bundle:
    try:
        b = Bundle.model_validate(json.loads(text))
    except (json.JSONDecodeError, ValueError) as e:
        raise BundleError(f"not a curriculum bundle: {e}") from e
    major = b.meta.schema_version.split(".")[0]
    if major != str(SCHEMA_MAJOR):
        raise BundleError(f"bundle schema {b.meta.schema_version}: this Flashtap reads {SCHEMA_MAJOR}.x")
    if b.meta.implementation != "flashtap":
        raise BundleError(f"bundle is for {b.meta.implementation!r}, not flashtap")
    return b


@cache
def load(path: Path = BUNDLE) -> Bundle:
    return parse(decode(path.read_bytes()))


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise BundleError(f"not a curriculum bundle: not UTF-8 ({e})") from e


@dataclass(frozen=True)
class Ids:
    """What Flashtap plays and what it calls it: research skill id -> pack skill id, and framework id -> its title."""

    skills: Mapping[str, str]
    frameworks: Mapping[str, str]


@cache
def load_ids(path: Path = IDS) -> Ids:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    skills = {str(k): str(v) for k, v in raw.get("skills", {}).items()}
    frameworks = {str(k): str(v) for k, v in raw.get("frameworks", {}).items()}
    return Ids(skills, frameworks)


_WEAKEST = {"low": 0, "medium": 1, "high": 2}
Row = dict[str, Any]


def _rows(v: Any) -> list[Row]:
    items = cast(list[Any], v) if isinstance(v, list) else []
    return [cast(Row, x) for x in items if isinstance(x, dict)]


def _collapse(edges: list[Row], kept: set[str]) -> list[Row]:
    """The export's edges restricted to `kept`, with each `prerequisite-strong` chain through a dropped skill joined.

    A chain takes its weakest link's confidence, so nothing trusts it more than its least certain step; a joined edge
    has no rationale (it is not any one statement). Traversal stops at a kept skill, so no shortcut is added past one."""
    strong: dict[str, list[Row]] = {}
    for e in edges:
        if e["relation"] == "prerequisite-strong":
            strong.setdefault(str(e["from"]), []).append(e)

    def weaker(a: Any, b: Any) -> Any:
        if not a or not b:
            return a or b
        return a if _WEAKEST.get(str(a), 1) <= _WEAKEST.get(str(b), 1) else b

    out: dict[tuple[str, str, str], Row] = {}
    for u in sorted(kept):
        direct = {str(e["to"]): e for e in strong.get(u, [])}
        queue: deque[tuple[str, Any, bool]] = deque(
            (str(e["to"]), e.get("confidence"), True) for e in strong.get(u, [])
        )
        seen: set[str] = set()
        while queue:
            nxt, conf, is_direct = queue.popleft()
            if nxt == u or nxt in seen:
                continue
            seen.add(nxt)
            if nxt in kept:
                entry: Row = {"from": u, "to": nxt, "relation": "prerequisite-strong"}
                if conf:
                    entry["confidence"] = conf
                if is_direct and direct[nxt].get("rationale"):
                    entry["rationale"] = direct[nxt]["rationale"]
                out[(u, nxt, "prerequisite-strong")] = entry
            else:
                for e in strong.get(nxt, []):
                    if str(e["to"]) not in seen:
                        queue.append((str(e["to"]), weaker(conf, e.get("confidence")), False))
    for (
        e
    ) in edges:  # every other relation describes the graph and orders nothing: kept as written when both ends are kept
        rel, a, b = str(e["relation"]), str(e["from"]), str(e["to"])
        if rel not in RELATIONS:
            raise BundleError(f"edge {a} -> {b} has the unknown relation {rel!r}")
        if rel != "prerequisite-strong" and a in kept and b in kept:
            out[(a, b, rel)] = {
                k: v for k, v in e.items() if k in ("from", "to", "relation", "confidence", "rationale")
            }
    return [out[k] for k in sorted(out)]


def filtered(export: Mapping[str, Any], ids: Ids) -> Row:
    """The part of a research export that Flashtap plays, as the committed bundle (the same shape plus Flashtap's ids).

    Skills outside `ids` are dropped with the edges, misconceptions, objectives and scales that only touch them; a
    skill in `ids` the export lacks is an error, so a research change that removes one cannot pass quietly."""
    meta: Any = export.get("meta")
    if not isinstance(meta, dict):
        raise BundleError("not a curriculum bundle: no meta")
    meta_row = cast(Row, meta)
    version = str(meta_row.get("schema_version", ""))
    if version.split(".")[0] != str(SCHEMA_MAJOR):
        raise BundleError(f"bundle schema {version}: this Flashtap reads {SCHEMA_MAJOR}.x")
    skills = {str(s["id"]): s for s in _rows(export.get("skills"))}
    gone = sorted(k for k in ids.skills if k not in skills)
    if gone:
        raise BundleError(f"ids.toml names skills the export does not have: {', '.join(gone)}")
    kept = set(ids.skills)
    out_skills = [{**s, "aliases": {"flashtap": ids.skills[k]}} for k, s in skills.items() if k in kept]
    out_skills.sort(key=lambda s: (str(s["band"]), str(s["subject"]), str(s["id"])))
    bands_used = {str(s["band"]) for s in out_skills}
    subjects_used = {str(s["subject"]) for s in out_skills}
    strands_used = {str(s["strand"]) for s in out_skills}

    misconceptions: list[Row] = []
    for m in _rows(export.get("misconceptions")):
        mine = sorted({str(x) for x in m.get("skills", [])} & kept)
        if mine:
            misconceptions.append({**m, "skills": mine})
    objectives: list[Row] = []
    for o in _rows(export.get("objectives")):
        mine = sorted({str(x) for x in o.get("skills", [])} & kept)
        if mine:
            if str(o["framework"]) not in ids.frameworks:
                raise BundleError(
                    f"objective {o['id']} is from the framework {o['framework']!r}: give it a title in ids.toml [frameworks]"
                )
            objectives.append({**o, "skills": mine})
    scales: list[Row] = []
    for sc in _rows(export.get("scales")):
        applies = [str(n) for n in sc.get("applies_to", []) if str(n) in kept]
        applies += [
            str(st["sub_skill"])
            for st in _rows(sc.get("steps"))
            if st.get("sub_skill") in kept and str(st["sub_skill"]) not in applies
        ]
        if applies:
            scales.append({**sc, "applies_to": applies})
    dims_used = {str(d) for sc in scales for d in sc.get("dimensions", [])}
    return {
        "meta": {**meta_row, "implementation": "flashtap"},
        "bands": [b for b in _rows(export.get("bands")) if str(b["id"]) in bands_used],
        "subjects": [x for x in _rows(export.get("subjects")) if str(x["id"]) in subjects_used],
        "strands": [x for x in _rows(export.get("strands")) if str(x["id"]) in strands_used],
        "skills": out_skills,
        "edges": _collapse(_rows(export.get("edges")), kept),
        "misconceptions": misconceptions,
        "objectives": objectives,
        "dimensions": [d for d in _rows(export.get("dimensions")) if str(d["id"]) in dims_used],
        "scales": scales,
    }


def sync(source: Path, dest: Path = BUNDLE, ids_path: Path = IDS) -> Bundle:
    """Check a research export, keep what Flashtap plays and write it over the committed bundle.

    The bytes are read once and the one buffer is checked and filtered, so a file replaced meanwhile cannot slip past
    the check; the result goes to a temporary file beside the destination and replaces it only once written, so a full
    disk leaves the committed bundle as it was."""
    try:
        export: Any = json.loads(decode(source.read_bytes()))
    except json.JSONDecodeError as e:
        raise BundleError(f"not a curriculum bundle: {e}") from e
    if not isinstance(export, dict):
        raise BundleError("not a curriculum bundle: not an object")
    ids = load_ids(ids_path)  # outside the try: a bad ids.toml is not a bad export
    try:
        kept = filtered(cast(Row, export), ids)
    except (KeyError, TypeError, AttributeError) as e:  # a skill or edge missing a field the filter reads
        raise BundleError(f"not a curriculum export: {type(e).__name__} {e}") from e
    text = json.dumps(kept, indent=2, ensure_ascii=False) + "\n"
    b = parse(text)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
        Path(tmp).chmod(0o644)  # mkstemp makes it 0600; the committed file is read by whoever runs from the checkout
        Path(tmp).replace(dest)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    load.cache_clear()
    return b


# Differences that are decided and kept, with the reason: the packs hold an edge the bundle shows as softer. A pair here
# is not drift; an entry whose two sides now agree is an error, so this list cannot go stale.
DELIBERATE: Mapping[tuple[str, str], str] = {}


_COMPARED = frozenset({Relation.PREREQUISITE_STRONG, Relation.FACILITATES, Relation.CONFOUNDED_BY})
SOURCE = "src.curriculum_bundle"  # the pack source every imported edge cites (core.toml)


def imported_edges(registry: Registry, bundle: Bundle) -> list[Edge]:
    """The bundle's edges between skills the packs have, in Flashtap's ids and words.

    These are the edges that order and explain learning (`_COMPARED`); the others stay in the packs. A pair listed in
    `DELIBERATE` is left to the pack, which holds the edge kept on purpose. An edge whose relation this code has no word
    for is skipped here and named by `drift`.
    """
    ids = bundle.flashtap_ids()
    out: list[Edge] = []
    for e in bundle.edges:
        a, b = ids.get(e.from_), ids.get(e.to)
        rel = RELATIONS.get(e.relation)
        if a not in registry.skills or b not in registry.skills or (a, b) in DELIBERATE:
            continue
        if rel is None or rel not in _COMPARED:
            continue
        out.append(
            Edge(
                source=a,
                target=b,
                relation=rel,
                confidence=_CONFIDENCE.get(e.confidence, Confidence.MEDIUM),
                provenance=SOURCE,
            )
        )
    return out


def imported_objectives(registry: Registry, bundle: Bundle) -> tuple[dict[str, str], list[Objective]]:
    """The bundle's objectives (those that touch a skill Flashtap has) in Flashtap's skill ids, and each framework's title.

    The wording, framework, stage label and skills are the research's; the only thing Flashtap adds is the framework's
    title (`ids.toml [frameworks]`) and its own skill ids. A framework with no title there is named by `check`."""
    ids = load_ids()
    to_flashtap = bundle.flashtap_ids()
    found = [
        Objective(
            id=o.id,
            framework=o.framework,
            stage=o.stage,
            area=o.area,
            text=o.text,
            skills=tuple(sorted(to_flashtap[s] for s in o.skills if s in to_flashtap)),
        )
        for o in bundle.objectives
    ]
    return dict(ids.frameworks), [o for o in found if o.skills]


def build(folder: Path = PACKS_DIR, b: Bundle | None = None) -> tuple[Registry, list[Problem]]:
    """`content.build` with the bundle's edges and objectives added, as `load` does for the packaged packs."""
    b = b or load()
    return content_build(folder, lambda r: imported_edges(r, b), lambda r: imported_objectives(r, b))


_CONFIDENCE: Mapping[str, Confidence] = {c.value: c for c in Confidence}


@dataclass(frozen=True)
class Drift:
    problems: list[Problem]  # the two disagree: `content check` fails on these
    notes: list[Problem]  # one side states an edge the other does not: worth a look, not a failure


def drift(registry: Registry, bundle: Bundle) -> Drift:
    """Where the packs and the bundle disagree about the graph."""
    problems: list[Problem] = []
    notes: list[Problem] = []
    to_flashtap = bundle.flashtap_ids()
    for bid, fid in sorted(to_flashtap.items()):
        if fid not in registry.skills:
            problems.append(Problem(fid, f"the bundle's {bid} names this skill and no pack has it"))
    known = {fid for fid in to_flashtap.values() if fid in registry.skills}
    # The research holds every skill Flashtap plays (Flashtap is a subset of it), so a pack skill with no entry in
    # `ids.toml` is a skill the research does not know: it would be lost from the shared graph, so it fails.
    for fid in sorted(set(registry.skills) - set(to_flashtap.values())):
        problems.append(Problem(fid, "a pack has this skill and ids.toml maps no research skill to it"))

    # Edges between two skills both sides know. The bundle's edges are the registry's (`imported_edges`), so a pack must
    # not state one of its pairs again: the same relation is a duplicate and a different one a conflict, unless the
    # pair is in `DELIBERATE`, which keeps the pack's edge. The bundle has only the three relations that order or
    # explain learning (it has no `part_of` or `related_to`), so the packs' others are not compared. A pack edge on a
    # pair the bundle has no edge for is a note: the bundle collapses chains through skills it does not carry, and the
    # packs hold edges of their own that the research has not met.
    pack_edges: dict[tuple[str, str], set[Relation]] = {}
    for e in registry.pack_edges:
        if e.source in known and e.target in known and e.relation in _COMPARED:
            pack_edges.setdefault((e.source, e.target), set()).add(e.relation)
    # Every relation the bundle states on a pair is kept (a pair may carry more than one), and one this code has no word
    # for is a problem rather than a dropped edge: a misspelt relation must not read as "the bundle has no edge".
    bundle_edges: dict[tuple[str, str], set[Relation]] = {}
    for e in bundle.edges:
        a, b = to_flashtap.get(e.from_), to_flashtap.get(e.to)
        if a not in known or b not in known:
            continue
        rel = RELATIONS.get(e.relation)
        if rel is None:
            problems.append(
                Problem(f"{a} -> {b}", f"the bundle's relation `{e.relation}` is not one this Flashtap knows")
            )
        else:
            bundle_edges.setdefault((a, b), set()).add(rel)

    def words(rels: set[Relation]) -> str:
        return ", ".join(f"`{r}`" for r in sorted(rels))

    for pair in sorted(pack_edges.keys() | bundle_edges.keys()):
        mine, theirs = pack_edges.get(pair, set()), bundle_edges.get(pair, set())
        what = f"{pair[0]} -> {pair[1]}"
        if pair in DELIBERATE:
            if mine == theirs:
                problems.append(Problem(what, "listed as a deliberate difference but the two now agree: remove it"))
            elif not mine:
                problems.append(
                    Problem(
                        what,
                        "listed as a deliberate difference but no pack states an edge here, so the bundle's is dropped for nothing: remove it",
                    )
                )
            continue
        if mine and theirs:
            if mine == theirs:
                problems.append(Problem(what, f"the bundle states {words(theirs)} here: remove it from the pack"))
            else:
                problems.append(
                    Problem(
                        what,
                        f"the packs have {words(mine)} and the bundle has {words(theirs)}: remove the pack's, or list the pair in DELIBERATE",
                    )
                )
        elif mine:
            notes.append(Problem(what, f"the packs have {words(mine)} and the bundle has no edge"))

    return Drift(problems, notes)

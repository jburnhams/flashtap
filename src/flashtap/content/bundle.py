"""The curriculum bundle: the neutral skill graph the research repo exports for Flashtap, and how Flashtap checks its own
packs against it.

Why a committed copy: the bundle is what `learning-research` (a private repo) exports with
`curriculum/tools/export_bundle.py --implementation flashtap`, and Flashtap must build, test and deploy without reaching
it. `flashtap content sync` copies a fresh export in, refusing one whose schema major version this code does not know,
and the copy is committed with its hash in `meta`, so a change to the curriculum is a visible diff here.

Why drift is checked and not yet merged: the packs still hold the skills the engine reads (parameters, steps, policy),
so two descriptions of the same graph exist until the packs lose their copy (docs/implementation-plan.md). `drift`
lists where they disagree (a skill the bundle names that no pack has, an edge whose relation differs, an objective the
bundle maps that no pack lists) and `content check` fails on it, so neither can move alone. Skills the bundle does not
carry (no round practises them yet) are not drift: the bundle is the part of the curriculum Flashtap plays.

The bundle names its skills in the research repo's ids and gives Flashtap's id as the `flashtap` alias; every pair is
compared through that alias.
"""

import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from flashtap.content.model import Confidence, Edge, Relation
from flashtap.content.registry import PACKS as PACKS_DIR
from flashtap.content.registry import Problem, Registry
from flashtap.content.registry import build as content_build

BUNDLE = Path(__file__).resolve().parent.parent / "curriculum" / "bundle.json"
SCHEMA_MAJOR = 1  # a bundle whose schema major version differs is refused: its shape may have changed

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
    skills: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()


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


def sync(source: Path, dest: Path = BUNDLE) -> Bundle:
    """Check an exported bundle and copy it over the committed one, byte for byte (so its hash and diff stay true).

    The bytes are read once and the same buffer is checked and written, so a file replaced meanwhile cannot slip past
    the check; they go to a temporary file beside the destination and replace it only once written, so a full disk
    leaves the committed bundle as it was.
    """
    raw = source.read_bytes()
    b = parse(decode(raw))
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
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


def build(folder: Path = PACKS_DIR, b: Bundle | None = None) -> tuple[Registry, list[Problem]]:
    """`content.build` with the bundle's edges added, as `load` does for the packaged packs."""
    b = b or load()
    return content_build(folder, lambda r: imported_edges(r, b))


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

    # Objectives: every Flashtap objective that points at skills is in the bundle, under its own code or as an alias.
    mapped: set[str] = set()
    for o in bundle.objectives:
        mapped.add(o.id)
        mapped.update(o.aliases)
    for oid, o in sorted(registry.objectives.items()):
        # An objective whose skills the bundle does not carry (no round plays them yet) is not expected in it.
        if known.intersection(o.skills) and oid not in mapped:
            problems.append(Problem(oid, "a pack lists this objective and the bundle does not map it"))
    # And the skills agree. The bundle's objectives name skills in the research ids, so each is turned into Flashtap's
    # through its alias; only skills both sides know are compared (the packs list some the bundle does not carry).
    by_code: dict[str, BundleObjective] = {}
    for o in bundle.objectives:
        by_code[o.id] = o
        by_code.update(dict.fromkeys(o.aliases, o))
    for oid, mine in sorted(registry.objectives.items()):
        o = by_code.get(oid)
        if o is None:
            continue
        theirs = {to_flashtap[s] for s in o.skills if s in to_flashtap} & known
        ours = set(mine.skills) & known
        if ours != theirs:
            extra, missing = sorted(ours - theirs), sorted(theirs - ours)
            problems.append(
                Problem(
                    oid,
                    f"the packs list skills the bundle does not ({', '.join(extra) or 'none'}) and lack ones it does ({', '.join(missing) or 'none'})",
                )
            )
    # And the other way: a code the bundle gives as an alias is one of Flashtap's (aliases come from its packs), so a pack
    # that drops that objective leaves the bundle mapping something Flashtap no longer teaches.
    for o in bundle.objectives:
        for alias in o.aliases:
            if alias not in registry.objectives:
                problems.append(Problem(alias, f"the bundle maps this objective code ({o.id}) and no pack lists it"))
    return Drift(problems, notes)

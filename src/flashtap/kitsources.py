"""The supporting material an author of a kind's spec may check against (docs/specs.md "What an author may read").

Precise on purpose: what a spec author needs to judge the wording and the words, and no more.

- **The kind's dossier**: what it is, the skills it is credited with and what the programmes say of each, its step ladder.
  The same text the round review reads; not the whole curriculum.
- **The word table**, for a kind whose spec draws words by category (`one_category`, `one_category_heard`): each word the
  kind can draw, with its category, level and where it turns up (`words.toml`), up to the highest level the kind's steps
  open. A word outside that table is one the kind never draws, so a reader can check "household objects at step 3" against it.
  A kind that draws no such words gets the dossier alone.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from flashtap import content, reviewkit, rounds, snapshots
from flashtap.engine import model
from flashtap.mechanics import Mode
from flashtap.templates import native_body

if TYPE_CHECKING:
    from collections.abc import Sequence

    from strata_python.templates import RoundTemplate

WORD_POOLS = ("one_category", "one_category_heard")

LEVELS_NOTE = (
    "A word's level is the earliest of its sources (docs/words.md). Level 0 words belong to every kind. A kind's step opens "
    "later words up to its `top` level; a round stays in one category, and a category is offered once it has as many words "
    "as the step has tiles."
)


def dossier(mode: Mode) -> dict[str, Any]:
    summary = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    return reviewkit.kind_dossier(mode, summary, model.graph())


def word_table(top: int, *, things: bool = False) -> str:
    """Every word up to level `top`, by category (`things` keeps the words of no category, which the sound kinds draw), as a markdown table (the aliases are other names a picture goes by)."""
    raw_words = snapshots.load_picture_words()
    by_id = {w.id: w for w in raw_words}
    confusables: dict[str, set[str]] = {w.id: set(w.related_confusables) for w in raw_words}
    for w in raw_words:
        for cid in w.related_confusables:
            confusables.setdefault(cid, set()).add(w.id)
    rows = sorted(
        (
            (w, snapshots.legacy_category(w.category, w.tier))
            for w in raw_words
            if w.picture_ref
            and snapshots.legacy_category(w.category, w.tier) not in ("shapes", *(() if things else ("things",)))
            and w.tier <= top
        ),
        key=lambda pair: (pair[1], pair[0].tier, pair[0].word),
    )
    out = [
        LEVELS_NOTE,
        "",
        "| word | picture | category | level | where it turns up | other names | confusable with | how it differs |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for w, cat in rows:
        names = ", ".join(w.aliases)
        mixed = ", ".join(by_id[c].word for c in sorted(confusables[w.id] - {w.id}) if c in by_id)
        source = ", ".join(str(s.get("id") or s.get("label") or "") for s in w.sources if s)
        out.append(
            f"| {w.word} | {snapshots.resolve_picture_id(w.picture_ref)} | {cat} | {w.tier} | {source or 'a starting word'} | {names} | {mixed} | {w.differs} |"
        )
    return "\n".join(out)


def sources(mode: Mode) -> list[dict[str, Any]]:
    """The sources for a kind: name, why it is relevant, media type and text."""
    d = dossier(mode)
    out: list[dict[str, Any]] = [
        {
            "name": "kind-dossier",
            "why": "What the kind is, the skills it is credited with and what the programmes say of each, and its step ladder: judge the lines against these, not against taste.",
            "media_type": "application/json",
            "text": json.dumps(d, ensure_ascii=False, indent=1),
        }
    ]
    spec = native_body.native_template(mode)
    if (
        spec is not None
        and spec.generator.ref == "flashtap.pool_pick"
        and spec.generator.params.get("pool") in WORD_POOLS
    ):
        top = max([int(lv["top"] or 0) for lv in d["levels"]] or [0])
        out.append(
            {
                "name": "word-table",
                "why": f"Every word this kind can draw, up to level {top}, with its category, level and source: check a round's words and pictures against it.",
                "media_type": "text/markdown",
                "text": word_table(top),
            }
        )
    return out


def sources_for_skills(skill_ids: Sequence[str]) -> list[dict[str, Any]]:
    """Sources for a template that does not exist yet: what the curriculum says of the skills it is for."""
    return [
        {
            "name": "kind-dossier",
            "why": "The skills the new template is for: their description, band, curriculum text and the misconception ids a step's `traps` may name.",
            "media_type": "application/json",
            "text": json.dumps(reviewkit.skills_dossier(skill_ids), ensure_ascii=False, indent=1),
        }
    ]


def sources_for_template(
    spec: RoundTemplate,
    *,
    version: int = 1,
    status: str = "draft",
) -> list[dict[str, Any]]:
    """Build authoring sources directly from a `RoundTemplate`'s curriculum skills and inputs."""
    summary = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    d = reviewkit.template_dossier(spec, version, summary, status=status)
    out: list[dict[str, Any]] = [
        {
            "name": "kind-dossier",
            "why": "What the kind is, the skills it is credited with and what the programmes say of each, and its step ladder: judge the lines against these, not against taste.",
            "media_type": "application/json",
            "text": json.dumps(d, ensure_ascii=False, indent=1),
        }
    ]
    uses_words = any(inp.source == "taxonomy:learning/picture-words" for inp in spec.inputs.values())
    pool = spec.generator.params.get("pool")
    if uses_words or (isinstance(pool, str) and pool in WORD_POOLS):
        top = max([int(lv["top"] or 0) for lv in d["levels"]] or [0])
        out.append(
            {
                "name": "word-table",
                "why": f"Every word this kind can draw, up to level {top}, with its category, level and source: check a round's words and pictures against it.",
                "media_type": "text/markdown",
                "text": word_table(top, things=True),
            }
        )
    return out

"""The review kit of a kind of round: everything a reviewer needs to judge the kind, on disk, for an agent or a person
(the owner, 2026-12-16: "a round review agent similar to code review but for rounds / kinds").

A kit is a folder:

    kit.json          the kind (what it is, its skills and what the programmes say of them, where it sits on the
                      pathway, its steps of difficulty and their aids), a guide to how Flashtap rounds work, and every
                      sampled round: a `blind` view (what the learner meets, with nothing that gives the answer), a
                      `key` (what is right, and what each wrong tap says), the lines said with their clips, and the
                      screenshot's file name
    audio/<hash>.wav  the voice clips of the sampled rounds' lines, copied from the voice store (only lines already built)
    shots/<id>.png    the board as drawn, one per round: made by `web/scripts/review-shots.mjs` against a running server

The kit holds no learner data and nothing personal: rounds are made from the packs and a seed. The reviewer is
strata-agent's `round-review` task, which reads this folder and nothing else of Flashtap (it never imports Flashtap), so
this file is the whole contract between the two (`docs/round-review.md`).
"""

import json
import shutil
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from flashtap import content, rounds, voice
from flashtap.content import bundle
from flashtap.engine import marks, model, outline, pathway
from flashtap.mechanics import CHOOSE, Mechanic, Mode, Round
from flashtap.templates.quiet import QUIET_TILES

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from strata_python.templates import RoundTemplate

    from flashtap.templates.runtime import BuiltTemplateRound

KIT_VERSION = 1
SAMPLE_SEEDS = (11, 207, 3113, 40009, 512311, 6061, 77777, 8081)  # fixed, so a kit is the same every time it is made

GUIDE = """\
Flashtap is a game of short rounds for learners of every ability, from the very first skills up, progressing by
ability and never by age. A round is one question; a KIND of round is a template that makes many such rounds from the
content packs and a seed. A kind has STEPS of difficulty (easiest first): a step changes how many options there are, the
range of numbers, how long a picture shows, and which aids it takes away.

How a learner meets a round: the heading (`prompt`) is shown; `say` is read aloud (it may differ from the prompt where
printing it would give the answer to a reader); a `lead` is a premise set out in steps before the choices appear; `show`
is the big picture or word above the answer (`noto:cow` is a picture of a cow; several are drawn side by side); a `run`
is read a part at a time with `?` for the gap. The learner then taps an option (a choose round), or arranges pieces into
places (sequence, sort, match pairs, give n), or sets a clock, builds a chart, stamps a grid, mixes paints, or switches
beats on (the options of those are every state the board can reach). A tap says its option's `feedback`. Tiles are
pictures: a tile's `word` is for a screen reader and for saying, and is never printed on it, because that would give the
answer away.

On every board a small lamp with a word, red "Wait" and then green "Go", says when a tap counts. It is a sign, not a
button: nothing is pressed there, and it competes with no answer. A quick look counts 3, 2, 1 in large numbers before its
pictures come: that number is never the answer shown.

Aids: `heard` means the target is only said, never shown, so a right tap is the word understood and not a picture copied;
`unaided` means no tile is read out, so a tile read is a tile the learner can read. Every tile still says its name when a
mouse comes over it, on every step, unless the name is the answer: that is how the game works and no fault of a step. A kind is credited
with the skill that is LEFT once its aids are taken away: every round's aids must match the skill level it is credited to. Where only the spoken word says which spelling is meant, the wrong tiles are deliberately respellings that are not
words, since a real word sounding the same would also be right; a tile no child would ever write is still a fault. A round with a `hear` sound (the big speaker plays it again on every tap) asks for a sound, which is only ever
heard: `heard` is false there because there is no picture to take away, not because the target is shown. Where `heard` is
true, the target is a word or number and its picture was swapped for a speaker.
`names` (in a spec kind): `told` the word is said, so only that word is the answer and no wrong tile may go by its name; `inferred` the learner names the pictures, so any name a picture goes by is fair (an alias is not a fault); `unnamed` matched by look.
A kind need not cover every part of its skill, which several kinds share: a part it never asks (only halves of
'half and quarter') is minor at most. It is major when what a right answer shows is some OTHER skill.
Roles: the PRIMARY skill is what a right answer is credited to; a SECONDARY skill is also used; a CONFOUND is a skill the
round leans on that a miss may be caused by instead of the primary one.

A kind may have `follows`: an easier kind the learner has answered right several times before meeting this one. Judge its
first step as what comes next after that kind, not as a first meeting: where the kind before is tiles to choose from, a
first step with one box to fill in is the next small step, and no fault by itself.

A kind's `band` is how far up the whole game it sits, across every subject; a band's title is only a label for what most
of it holds, so an English or science kind in a band titled after numbers is not misplaced.

Building a word from tiles to spell it is a dictation when the heading does not give a meaning to work from: the word
is said, on every step and whatever the aids, because it is the question. Saying it is not a giveaway.

A good round: has exactly one right answer a learner who has the skill reaches, and that no learner without it reaches by
a trick (the picture or the speech gives the answer away, the same option is always right or always first, the wrong
options are silly, or one wrong option is also arguably right); asks what its skill asks and nothing else; is at the level
of its step (not harder because of an unfamiliar word, an unclear picture, a too-long sentence or too much to hold); is
said clearly (every said line reads naturally aloud, with numbers, letters, sounds and punctuation spoken as a person would,
a sound shown as /IPA/ said as the sound; `/ɑ.t@60/` is a blend played from recorded sounds, and the
number after @ sets the overlap and is never spoken); looks right (nothing cut off, overlapping or unreadable, the picture the right
picture for the word, enough contrast, tiles big enough, no text that gives the answer away); and is kind (no feedback that
blames, no unsafe content, nothing that names or ages a learner).

Report every blocker and major problem you can find in this one reading: the author gets few readings, and a problem
that was there all along and is raised only on a later one costs a whole run. An empty skill description or curriculum
text is a gap in the curriculum data, not a fault of the kind. Artwork a kind asks for by name (`diagram:`, `scene:`,
or a picture not drawn yet) shows as a stand-in until it is drawn: judge the round as if the art met its requirements.

Never name a person, a learner or an age in anything you write: say "a learner".
"""


def _strip_answer(r: Round) -> dict[str, Any]:
    """The round as the learner meets it: everything the board draws and says, none of what tells the answer."""
    d = r.model_dump(mode="json", exclude_none=True)
    d.pop("answer", None)
    d.pop("done_feedback", None)
    d.pop("content", None)  # which pack versions it was made from: nothing to see, and it holds no answer
    d["options"] = [
        {k: v for k, v in o.items() if k not in ("correct", "feedback", "distractor", "reveal")}
        for o in d.get("options", [])
    ]
    d["places"] = [{k: v for k, v in p.items() if k not in ("takes", "holds")} for p in d.get("places", [])]
    if "mixer" in d:  # every pair's result colour: the board shows it only once done (Board.tsx), else it is the answer
        d["mixer"] = {k: v for k, v in d["mixer"].items() if k != "mixes"}
    return d


def _asked(r: Round) -> frozenset[str]:
    """Lines said before any tap: the question, a run's parts read after it, and each tile's word when Play reads the
    tiles in turn or on hover (the same sources as `voice.round_lines`)."""
    said = set(voice.segments(r.say))
    if r.hear:  # replayed by the big picture before any answer
        said.update(voice.segments(r.hear))
    if r.run:
        said.update(voice.RUN_GAP_SAID if p == "?" else p for p in r.run)
    if r.read_aloud or r.say_on_hover:
        said.update(t.word for t in (*voice.shown_tiles(r.mechanic, r.options), *r.pieces, *r.places))
    return frozenset(said)


def _key(r: Round) -> dict[str, Any]:
    """What is right, and what each wrong tap says (the agent tries a round, then is told)."""
    if r.mechanic in CHOOSE and r.options:
        return {
            "kind": "choose",
            "answer": r.answer,
            "options": [
                {
                    "id": o.id,
                    "correct": o.correct,
                    "feedback": o.feedback,
                    "distractor": o.distractor,
                    "reveal": o.reveal,
                }
                for o in r.options
            ],
            "done_feedback": r.done_feedback,
        }
    return {
        "kind": "place",
        "places": [{"id": p.id, "word": p.word, "takes": list(p.takes), "holds": p.holds} for p in r.places],
        "done_feedback": r.done_feedback,
        "miss": r.miss,
    }


def _as_said(question: Sequence[str], rest: Iterable[str]) -> list[str]:
    """A round's lines for the kit: the question as the player says it, a rhyme's repeated line each time it comes
    (a reviewer read the list without it as audio that left the line out), then every other line once."""
    return [*question, *(line for line in dict.fromkeys(rest) if line not in question)]


def _clips(
    lines: Iterable[str], store: voice.Store, out: Path, asked: frozenset[str] = frozenset()
) -> list[dict[str, Any]]:
    """Each line a round says, with the clip(s) the player says it with, copied beside the kit; a line with none is said
    by the browser's own voice (no file). `asked` are the lines said before any answer (the question); the rest is said
    after a tap and would give the answer away."""
    manifest = store.read()
    result: list[dict[str, Any]] = []
    for line in lines:
        names = voice.parts(line, manifest.clips)
        files: list[str] = []
        sources: set[str] = set()
        seconds = 0.0
        for n in names or []:
            c = manifest.clips[n]
            src = store.root / c.file
            if src.is_file():
                dst = out / "audio" / Path(c.file).name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                files.append(f"audio/{dst.name}")
                sources.add(c.source)
                seconds += c.seconds
        result.append(
            {
                "line": line,
                "before_answer": line in asked,
                "clips": files,
                # "recorded" when every clip is a person's recording of the sound (known correct: the reviewer is told
                # not to listen to it), "generated" otherwise, None when there is no clip
                "source": None if not files else "recorded" if sources == {"recorded"} else "generated",
                "seconds": round(seconds, 2) if files else None,
            }
        )
    return result


def round_id(mode: Mode, level: int | None, seed: int) -> str:
    return f"{mode.value}-{'x' if level is None else f'L{level}'}-s{seed}"


# Answers that are one of a fixed pair: a sample that happens to draw only one of them reads as "the answer is always no".
TWO_ANSWERS = ({"yes", "no"}, {"true", "false"})


def both_answers(seeds: Sequence[int], told: Callable[[int], str | None]) -> list[int]:
    """`seeds` for one step, with the last swapped for another of `SAMPLE_SEEDS` when they all give the same answer of a
    yes/no or true/false kind and some other seed gives the other. `told` is a seed's right answer in words, or None for a
    kind that is not of such a pair (its seeds are kept)."""
    chosen = list(seeds)
    said = {told(s) for s in chosen}
    if len(chosen) < 2 or len(said) != 1 or None in said:
        return chosen
    other = next((s for s in SAMPLE_SEEDS if s not in chosen and told(s) not in (None, *said)), None)
    return chosen if other is None else [*chosen[:-1], other]


def two_way(options: Iterable[tuple[str, bool]]) -> str | None:
    """The right word of a round whose tiles are exactly one of `TWO_ANSWERS`, from each tile's (word, is right)."""
    tiles = [(word.strip().lower(), right) for word, right in options]
    if {word for word, _ in tiles} not in TWO_ANSWERS:
        return None
    return next((word for word, right in tiles if right), None)


def sample(mode: Mode, seeds: Sequence[int] | int, levels: Sequence[int] | None = None) -> list[Round]:
    """Rounds of `mode`: each step of difficulty at each seed (a kind with no steps, at its default number of choices).
    A count of seeds, not a list, gives every step its own seeds out of `SAMPLE_SEEDS` (each step starts three further along, 3 being coprime with the eight, so no two steps share a start at any count) (a kind that draws its target from
    the seed then shows more than two targets in a kit; the same seeds at every step showed /z/ and /t/ only)."""
    t = rounds.TEMPLATES[mode]
    out: list[Round] = []
    steps: list[int | None] = list(levels if levels is not None else range(len(t.levels))) or [None]
    for n, lv in enumerate(steps):

        def draw(seed: int, lv: int | None = lv) -> Round:
            return rounds.at_level(mode, lv, seed) if lv is not None else rounds.generate(mode, 4, seed)

        def told(seed: int, draw: Callable[[int], Round] = draw) -> str | None:
            r = draw(seed)
            return two_way((o.word or "", o.id == r.answer) for o in r.options)

        step_seeds = (
            seeds
            if not isinstance(seeds, int)
            else both_answers([SAMPLE_SEEDS[(n * 3 + i) % len(SAMPLE_SEEDS)] for i in range(seeds)], told)
        )
        out.extend(draw(seed) for seed in step_seeds)
    return out


def _skills(mode: Mode, summary: content.ContentSummary) -> list[dict[str, Any]]:
    by_id = {s.id: s for s in summary.skills}
    objectives = list(summary.objectives)
    t = rounds.TEMPLATES[mode]
    out: list[dict[str, Any]] = []
    for sid, role in t.skills:
        s = by_id.get(sid)
        if s is None:
            out.append({"id": sid, "role": role.value})
            continue
        out.append(
            {
                "id": s.id,
                "role": role.value,
                "title": s.title,
                "description": s.description,
                "domain": s.domain,
                "strand": s.strand,
                "stages": s.stages,
                "needs": [e.model_dump() for e in s.needs],
                "leads_to": [e.model_dump() for e in s.leads_to],
                "misconceptions": s.misconceptions,
                "curriculum": [
                    {"curriculum": o.curriculum, "stage": o.stage, "area": o.area, "text": o.text}
                    for o in objectives
                    if s.title in o.skills
                ][:12],
            }
        )
    return out


def _levels(mode: Mode) -> list[dict[str, Any]]:
    t = rounds.TEMPLATES[mode]
    return [
        {
            "level": n,
            "choices": lv.choices,
            "says": lv.says,
            "top": lv.top,
            "exposure_ms": lv.exposure_ms,
            "peeks": lv.peeks,
            "heard": lv.heard,
            "unaided": lv.unaided,
        }
        for n, lv in enumerate(t.levels)
    ]


def _band(mode: Mode) -> dict[str, Any]:
    for i, (title, modes) in enumerate(pathway.BANDS):
        if mode in modes:
            return {"index": i, "title": title, "of": len(pathway.BANDS)}
    return {"index": None, "title": "off the pathway (a held-out transfer kind or one not yet offered)"}


WORDS_HOW = (
    "The picture words this kind can draw (packs/words.toml). A reviewer may propose a change to a word: another picture, "
    "an alias (another name the picture goes by, with how it starts), a different category or level, or taking the word out "
    "(docs/words.md). Propose it as a finding in the category `words` with a `word_change`; a person adopts it."
)


def _names(mode: Mode) -> str | None:
    """How the kind meets the pictures' names, for a `pool_pick` kind: told, inferred, unnamed."""
    from flashtap.templates import native_body

    spec = native_body.native_template(mode)
    if spec is not None and spec.generator.ref == "flashtap.pool_pick":
        names = spec.generator.params.get("names_mode")
        if isinstance(names, str):
            return names
    return None


def _follows(tid: str, extensions: Mapping[str, Any] | None = None) -> dict[str, Any] | None:
    """The easier kind a learner gets right before this one is met (`marks.follows`), so a reviewer does not ask a first
    step for what has been done already: tiles to choose from before a box to type in."""
    first = marks.follows(tid, extensions)
    if first is None:
        return None
    native = next((m for m in rounds.TEMPLATES if m.value == first), None)
    return {
        "id": first,
        "name": rounds.TEMPLATES[native].name if native else first,
        "description": rounds.TEMPLATES[native].description if native else "",
        "right_answers_first": marks.FOLLOWS_RIGHT,
    }


def kind_dossier(mode: Mode, summary: content.ContentSummary, g: model.Graph) -> dict[str, Any]:
    t = rounds.TEMPLATES[mode]
    titles = {s.id: s.title for s in summary.skills}
    stops = {s.mode: s for b in outline.outline(g, titles).bands for s in b.stops}
    stop = stops.get(mode)
    return {
        "mode": mode.value,
        "name": t.name,
        "description": t.description,
        "version": t.version,
        "mechanic": t.mechanic.value,
        "held_out": t.held_out,
        "names": _names(mode),
        "disabled": mode in rounds.DISABLED,
        "read_aloud": t.read_aloud,
        "hover": t.hover,
        "band": _band(mode),
        "skills": _skills(mode, summary),
        "levels": _levels(mode),
        "follows": _follows(mode.value),
        "needs": [{"mode": n.mode.value, "name": n.name, "skill": n.title} for n in stop.needs] if stop else [],
        "transfer_check": {"mode": stop.check.value, "name": stop.check_name} if stop and stop.check else None,
    }


def make(
    modes: Sequence[Mode],
    out: Path,
    *,
    seeds: Sequence[int] | int = 3,
    levels: Sequence[int] | None = None,
    store: voice.Store | None = None,
) -> list[Path]:
    """Write a kit for each kind into `out/<mode>/`; the paths of the kit folders."""
    summary = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    g = model.graph()
    store = store or voice.Store(voice.home())
    made: list[Path] = []
    for mode in modes:
        folder = out / mode.value
        folder.mkdir(parents=True, exist_ok=True)
        rs: list[dict[str, Any]] = []
        rounds_made = list(sample(mode, seeds, levels))
        for r in rounds_made:
            rid = round_id(r.mode, r.level, r.seed)
            question = voice.segments(r.say)
            lines = list(voice.round_lines(r))[len(question) :]  # the question leads `round_lines`
            rs.append(
                {
                    "id": rid,
                    "level": r.level,
                    "seed": r.seed,
                    "mechanic": r.mechanic.value,
                    "blind": _strip_answer(r),
                    "key": _key(r),
                    "said": _clips(_as_said(question, lines), store, folder, _asked(r)),
                    "shot": f"shots/{rid}.png",
                    "url": f"review/round?mode={r.mode.value}&seed={r.seed}"
                    + ("" if r.level is None else f"&level={r.level}"),
                }
            )
        doc: dict[str, Any] = {
            "kit_version": KIT_VERSION,
            "guide": GUIDE,
            "kind": kind_dossier(mode, summary, g),
            "rounds": rs,
        }
        if any(str(o.picture).startswith("noto:") for r in rounds_made for o in [*r.options, *r.pieces, *r.places]):
            from flashtap import kitsources  # here: kitsources imports this module

            tops = [int(lv["top"] or 0) for lv in doc["kind"]["levels"]]
            doc["words"] = {"how": WORDS_HOW, "table": kitsources.word_table(max(tops or [0]), things=True)}
        (folder / "kit.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
        made.append(folder)
    return made


def parse_modes(names: Sequence[str]) -> list[Mode]:
    """Kinds by value; `all` is every kind that can be built (not Mixed, not a disabled kind)."""
    if list(names) == ["all"]:
        return [m for m in rounds.TEMPLATES if m not in rounds.DISABLED]
    modes = [Mode(n) for n in names]
    if Mode.MIXED in modes:
        raise ValueError("mixed has no kind of its own: it draws on the others")
    return modes


def describe(kit: Mapping[str, Any]) -> str:
    """A line for the CLI: how many rounds, levels and said lines with and without a clip."""
    rs = kit["rounds"]
    lines = [s for r in rs for s in r["said"]]
    voiced = sum(1 for s in lines if s["clips"])
    return f"{len(rs)} rounds, {len(kit['kind']['levels'])} steps, {voiced}/{len(lines)} said lines with a clip"


def parse_template_ref(ref: str) -> tuple[str, int | None]:
    """Parse `<template_id>@<version>` (or bare `<template_id>`)."""
    raw = ref.strip()
    if not raw:
        raise ValueError("template reference cannot be empty")
    if "@" not in raw:
        return raw, None
    tid, ver_str = raw.rsplit("@", 1)
    if not tid:
        raise ValueError(f"invalid template reference {ref!r}: missing template id")
    try:
        version = int(ver_str)
    except ValueError as exc:
        raise ValueError(f"invalid template version in {ref!r}: expected positive integer") from exc
    if version < 1:
        raise ValueError(f"invalid template version in {ref!r}: must be at least 1")
    return tid, version


def _template_skills(spec: "RoundTemplate", summary: content.ContentSummary) -> list[dict[str, Any]]:
    from flashtap.templates.seed import pack_skill

    by_id = {s.id: s for s in summary.skills}
    objectives = list(summary.objectives)
    b = bundle.load()
    out: list[dict[str, Any]] = []
    for link in spec.curriculum.skills:
        packed = pack_skill(link.skill)
        s = by_id.get(packed) or by_id.get(link.skill)
        bs = b.skill(link.skill)
        card = _bundle_card(b, bs) if bs is not None else None
        if s is not None:
            out.append(
                {
                    "id": link.skill,
                    "role": link.role,
                    "title": s.title,
                    "description": s.description or (card or {}).get("description", ""),
                    "domain": s.domain,
                    "strand": s.strand,
                    "stages": s.stages,
                    "needs": [e.model_dump() for e in s.needs],
                    "leads_to": [e.model_dump() for e in s.leads_to],
                    # The graph's records carry the ids `traps` accepts; a pack's are titles only.
                    "misconceptions": _with_pack_titles((card or {}).get("misconceptions", []), s.misconceptions),
                    "curriculum": [
                        {"curriculum": o.curriculum, "stage": o.stage, "area": o.area, "text": o.text}
                        for o in objectives
                        if s.title in o.skills
                    ][:12],
                }
            )
            continue
        if card is not None:
            known = {m["id"] for m in card["misconceptions"]}
            named = [{"id": m} for m in spec.curriculum.misconceptions if m not in known]
            out.append({**card, "role": link.role, "misconceptions": [*card["misconceptions"], *named]})
        else:
            out.append({"id": link.skill, "role": link.role})
    return out


def _with_pack_titles(graph: Sequence[dict[str, Any]], packed: Sequence[str]) -> list[Any]:
    """The graph's records, then what only the pack names, so neither source hides the other."""
    if not graph:
        return list(packed)
    known = {m["title"] for m in graph}
    return [*graph, *({"title": t} for t in packed if t not in known)]


def _bundle_card(b: bundle.Bundle, s: bundle.BundleSkill) -> dict[str, Any]:
    """What the research graph says of a skill: enough to check a line or choose a trap without any other source."""
    domain = s.subject or s.id.split(".")[0]
    return {
        "id": s.id,
        "title": s.title,
        "description": s.description,
        "domain": domain,
        "strand": s.strand or ".".join(s.id.split(".")[:2]),
        "stages": [s.band],
        "needs": _before(b, s.id),
        "leads_to": [],
        "misconceptions": [
            {"id": m.id, "title": m.title, "description": m.description} for m in b.misconceptions if s.id in m.skills
        ],
        "curriculum": [
            {"curriculum": o.framework, "stage": o.stage, "area": o.area, "text": o.text}
            for o in b.objectives
            if s.id in o.skills
        ][:12],
    }


def _before(b: bundle.Bundle, skill_id: str) -> list[dict[str, Any]]:
    """The skills a learner has before this one. With none named, a reviewer had nothing to measure a step against, and a
    choice between two spellings of one sound passed as a small first step (the owner, 2027-01-01). A `part-of` edge is
    taxonomy, not order (`docs/content.md`), so it is left out."""
    titles = {s.id: s.title for s in b.skills}
    return [
        {"skill": titles.get(e.from_, e.from_), "relation": e.relation}
        for e in b.edges
        if e.to == skill_id and e.relation == "prerequisite-strong"
    ]


def skills_dossier(skill_ids: "Sequence[str]") -> dict[str, Any]:
    """The dossier of skills alone, for a template that does not exist yet."""
    b = bundle.load()
    bands = {x.id: x for x in b.bands}
    out: list[dict[str, Any]] = []
    for skill_id in skill_ids:
        s = b.skill(skill_id)
        if s is None:
            raise ValueError(f"{skill_id!r} is not a skill of the curriculum bundle")
        band = bands.get(s.band)
        out.append({**_bundle_card(b, s), "band": {"id": s.band, "title": band.title if band else s.band}})
    return {"skills": out}


def template_dossier(
    spec: "RoundTemplate",
    version: int,
    summary: content.ContentSummary,
    *,
    status: str = "draft",
) -> dict[str, Any]:
    """Build a review-kit dossier directly from a `RoundTemplate` without requiring a `Mode` enum entry."""
    from flashtap.engine.template_policy import band_of_template
    from flashtap.templates.runtime import RuntimeTemplate

    b = bundle.load()
    ordered_bands = sorted(b.bands, key=lambda x: x.order)
    rt = RuntimeTemplate(id=spec.id, version=version, status="draft", spec=spec, content_hash="", snapshots={})
    band_idx = band_of_template(rt)
    band_id = ordered_bands[band_idx].id if 0 <= band_idx < len(ordered_bands) else ""
    band_title = pathway.TITLES.get(band_id, band_id or "unbanded")
    # The pathway's titles describe the maths of each band, so another subject is told the graph's own title.
    primary = b.skill(rt.primary_skill) if rt.primary_skill else None
    if primary is not None and primary.subject not in ("", "maths"):
        # An explicit override is where the scheduler puts it (clamped to its last band), so only the title changes.
        overridden = any(x.id == rt.band_override for x in ordered_bands) and bool(band_id)
        own = band_idx if overridden else next((i for i, x in enumerate(ordered_bands) if x.id == primary.band), None)
        if own is not None:
            band_idx, band_id, band_title = own, ordered_bands[own].id, ordered_bands[own].title
    names_mode = spec.generator.params.get("names_mode")
    return {
        "mode": spec.id,
        "template_id": spec.id,
        "template_version": version,
        "status": status,
        "name": spec.title,
        "description": spec.description,
        "version": version,
        "area": spec.area,
        "mechanic": spec.mechanics.interaction,
        "scoring": spec.mechanics.scoring,
        "option_renderer": spec.mechanics.option_renderer,
        "stimulus": spec.mechanics.stimulus.model_dump(mode="json"),
        "held_out": spec.role == "transfer",
        "transfer_for": list(spec.curriculum.transfer_for),
        "names": str(names_mode) if isinstance(names_mode, str) else None,
        "disabled": status == "retired",
        "read_aloud": any(s.aids.read_aloud for s in spec.steps),
        "hover": any(s.aids.say_on_hover for s in spec.steps),
        "band": {"index": band_idx, "id": band_id, "title": band_title, "of": len(ordered_bands)},
        "skills": _template_skills(spec, summary),
        "levels": [
            {
                "level": n,
                "choices": lv.choices,
                "says": lv.label,
                "scaffolding": lv.scaffolding,
                "top": eff["top"] if eff.get("top") is not None else eff.get("max_tier"),
                "exposure_ms": spec.mechanics.stimulus.exposure,
                "peeks": 0,
                "heard": lv.aids.hide_cue,
                "unaided": not lv.aids.read_aloud and not lv.aids.say_on_hover,
                "params": eff,
                "traps": list(lv.traps),
            }
            for n, lv in enumerate(spec.steps)
            for eff in ({**spec.generator.params, **lv.params},)
        ],
        "needs": [{"skill": s} for s in spec.scheduling.wait_on_skills],
        # A kind that waits for another which asks its skill by multiple choice may start with an entry (`AGENTS.md`).
        "follows": _follows(spec.id, spec.extensions),
        "transfer_check": None,
    }


def _blank(value: Any) -> Any:
    """A sample response with every value taken out: what an answer is shaped like, not what it is. A mapping keyed by
    ids or cells (any key with a digit) is shown as one `<id>` entry, as which keys are there can be the answer."""
    if isinstance(value, Mapping):
        items = cast("Mapping[str, Any]", value)
        if items.get("kind") == "canvas" and isinstance(items.get("events"), list):
            return _canvas_shape(cast("Sequence[Mapping[str, Any]]", items["events"]))
        if items and all(any(c.isdigit() for c in str(k)) for k in items):
            return {"<id>": _blank(next(iter(items.values())))}
        return {k: _blank(v) for k, v in items.items()}
    if isinstance(value, list | tuple):
        seq = cast("Sequence[Any]", value)
        if not seq:
            return []
        # A short mixed list is a pair such as a sign and its number: one entry would hide the number.
        mixed = len(seq) <= 4 and len({isinstance(x, str) for x in seq}) > 1
        return [_blank(x) for x in seq] if mixed else [_blank(seq[0])]
    if isinstance(value, bool):
        return "<true or false>"
    if isinstance(value, int | float):
        return "<number>"
    if value in ("+", "\u2212"):
        return "<+ or \u2212>"
    return None if value is None else "<text>"


def _canvas_shape(events: "Sequence[Mapping[str, Any]]") -> dict[str, Any]:
    """A drawing is a log of events only the board writes, so the words the marker reads are shown as they are, one
    event of each type. A stroke needs no times or pressure: its corners are enough."""
    shown: dict[str, Any] = {}
    for event in events:
        kind = str(event.get("type"))
        if kind in shown:
            continue
        out = {k: _blank(v) for k, v in event.items() if k not in ("t", "points", "at")}
        out |= {"seq": "<1, 2, 3...>", "type": kind}
        if "pointer" in out:
            out["pointer"] = "pen"
        if "ink" in out:
            out["ink"] = "<an ink on the board>"
        point = ["<x, 0 to 1000>", "<y, 0 to 700>"]
        if "points" in event:
            out["points"] = [point, point]
        if "at" in event:
            out["at"] = point
        shown[kind] = out
    return {"kind": "canvas", "version": 1, "events": list(shown.values())}


def _marking(spec: "RoundTemplate", built: Any) -> tuple[dict[str, Any], Any]:
    """For a round its generator marks: what `mark` needs to mark an answer, and a right answer if the generator gives one."""
    from flashtap.templates.registry import default_registry

    gen = default_registry().get(spec.generator.ref, spec.generator.version)
    sample = getattr(gen, "sample_responses", None)
    valid = cast("Any", sample)(built, built.key).valid if callable(sample) else ()
    return {"ref": spec.generator.ref, "version": spec.generator.version}, (dict(valid[0]) if valid else None)


def mark(folder: Path, round_id: str, response: Mapping[str, Any]) -> dict[str, Any]:
    """Mark `response` to a round of a template kit with the generator's own `check`, as Play would."""
    from flashtap.templates.feedback import board_feedback
    from flashtap.templates.registry import default_registry

    doc = cast("dict[str, Any]", json.loads((folder / "kit.json").read_text(encoding="utf-8")))
    r = next((r for r in doc["rounds"] if r["id"] == round_id), None)
    if r is None:
        raise ValueError(f"no round {round_id!r} in the kit")
    key = r["key"]
    if "generator" not in key:
        raise ValueError(f"round {round_id!r} is not one its generator marks")
    gen = default_registry().get(key["generator"]["ref"], key["generator"]["version"])
    verdict = gen.check(key["key"], response)
    blind = cast("dict[str, Any]", r.get("blind") or {})
    stimulus = cast("dict[str, Any]", blind.get("stimulus") or {})
    shown = board_feedback(gen, key["key"], stimulus, response, verdict)  # what the board says after a first answer
    return {"correct": verdict.correct, "score": verdict.score, "reason": verdict.reason, "feedback": shown}


def _as_drawn(blind: dict[str, Any], b: "BuiltTemplateRound") -> None:
    """Name a template round's pictures as the board draws them (`noto:dog`), as a built-in kind's kit does.

    A generator names a picture without its set (`dog`), which a reviewer reads as that word printed: it then never asks
    what the picture shows, and passes two pictures of a dog in one round. A tile with no picture keeps none, and one whose artwork is not made yet
    loses its name, since the board draws nothing there."""
    from flashtap.templates.runtime import built_round_to_api

    board = built_round_to_api(b)
    for part, tiles in (("options", board.options), ("pieces", board.pieces), ("places", board.places)):
        for mine, drawn in zip(cast("list[dict[str, Any]]", blind.get(part) or []), tiles, strict=True):
            if mine.get("picture"):
                mine["picture"] = drawn.picture
    stimulus = cast("dict[str, Any]", blind.get("stimulus") or {})
    if stimulus.get("show"):
        stimulus["show"] = board.stimulus.get("show") or ""


def make_template(
    spec: "RoundTemplate",
    out: Path,
    *,
    version: int = 1,
    status: str = "draft",
    seeds: Sequence[int] | int = 3,
    levels: Sequence[int] | None = None,
    store: voice.Store | None = None,
    engine: "Engine | None" = None,
    exact: Sequence[tuple[int, int]] | None = None,
) -> Path:
    """Write a review kit for a DB-backed or file-backed `RoundTemplate` into `out/<template_id>/kit.json`.

    `exact` names the very rounds to put in it, as (step, seed), in place of a sample: the rounds a night made for
    play (`engine/madereview.py`), so the reviewer sees what a learner will. A step sets its own number of tiles."""
    from flashtap.templates.runtime import blind_built_round, build_template_round, built_round_to_key, says_names

    summary = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    store = store or voice.Store(voice.home())
    folder = out / spec.id
    folder.mkdir(parents=True, exist_ok=True)
    steps: list[int] = list(levels if levels is not None else range(len(spec.steps)))
    asked: dict[int, list[int]] = {}
    if exact is not None:
        for lv, seed in exact:
            if not 0 <= lv < len(spec.steps):
                raise ValueError(f"{spec.id} has no step {lv}")
            if seed not in asked.setdefault(lv, []):
                asked[lv].append(seed)
        steps = sorted(asked)
    rs: list[dict[str, Any]] = []
    uses_words = any(inp.source == "taxonomy:learning/picture-words" for inp in spec.inputs.values())
    for n, lv in enumerate(steps):

        def told(seed: int, lv: int = lv) -> str | None:
            b = build_template_round(
                engine, spec.id, version=version, level=lv, seed=seed, spec_override=spec, voice_store=store
            )
            return two_way((o.word or "", o.correct) for o in b.built.options)

        step_seeds = (
            asked[lv]
            if exact is not None
            else seeds
            if not isinstance(seeds, int)
            else both_answers([SAMPLE_SEEDS[(n * 3 + i) % len(SAMPLE_SEEDS)] for i in range(seeds)], told)
        )
        step = spec.steps[lv]
        for seed in step_seeds:
            b = build_template_round(
                engine,
                spec.id,
                version=version,
                level=lv,
                seed=seed,
                spec_override=spec,
                voice_store=store,
            )
            built = b.built
            rid = f"{spec.id}-L{lv}-s{seed}"
            question = voice.segments(built.say)
            heard = voice.segments(built.hear)
            asked_lines = {*question, *heard}
            if (step.aids.read_aloud and not built.stimulus.get(QUIET_TILES)) or says_names(b, step.aids.say_on_hover):
                asked_lines.update(t.word for t in (*built.options, *built.pieces, *built.places) if t.word)
            lines = [
                *(line for line in built.lead if line),
                *heard,
                *(t.word for t in (*built.options, *built.pieces, *built.places) if t.word),
                *(o.feedback for o in built.options if o.feedback),
                *([built.done_feedback] if built.done_feedback else []),
                *([str(built.stimulus["miss"])] if built.stimulus.get("miss") else []),
            ]
            blind, key = blind_built_round(built), built_round_to_key(b)
            _as_drawn(blind, b)
            # Said only after a wrong arrangement, so it belongs to the key: in the blind view it would be a clue.
            if miss := blind.get("stimulus", {}).pop("miss", ""):
                key["miss"] = miss
            if spec.mechanics.scoring == "verifier_check":
                key["generator"], example = _marking(spec, built)
                if example is not None:
                    key["example"] = example
                    blind["response_shape"] = _blank(example)
            rs.append(
                {
                    "id": rid,
                    "level": lv,
                    "seed": seed,
                    "mechanic": spec.mechanics.interaction,
                    "scoring": spec.mechanics.scoring,
                    "blind": blind,
                    "key": key,
                    "said": _clips(_as_said(question, lines), store, folder, frozenset(asked_lines)),
                    "shot": f"shots/{rid}.png",
                    "url": f"review/round?template={spec.id}&version={version}&seed={seed}&level={lv}",
                }
            )
    doc: dict[str, Any] = {
        "kit_version": KIT_VERSION,
        "guide": GUIDE,
        "kind": template_dossier(spec, version, summary, status=status),
        "rounds": rs,
    }
    if uses_words:
        from flashtap import kitsources

        tops = [int(lv["top"] or 0) for lv in doc["kind"]["levels"]]
        doc["words"] = {"how": WORDS_HOW, "table": kitsources.word_table(max(tops or [0]), things=True)}
    (folder / "kit.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding="utf-8")
    return folder


__all__ = [
    "Mechanic",
    "describe",
    "kind_dossier",
    "make",
    "make_template",
    "mark",
    "parse_modes",
    "parse_template_ref",
    "round_id",
    "sample",
    "template_dossier",
]

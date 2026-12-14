"""Stories (docs/stories.md): the store over strata-python's tables, and the run that writes one.

The writing, judging, editing, scoring and choosing are strata-python's (`strata_python.stories`,
`strata_python.clients.models.run_story`, over strata-models' `write-story`, `judge-story` and `edit-story` roles);
this module only says which database, which app name and which words count as known. The word list is a score, never
given to the model (the owner, 2026-12-08): a story that strays from it loses points, it is not refused.
"""

import json
import time
import tomllib
from collections.abc import Mapping, Sequence
from functools import cache
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from strata_python.clients import models as models_client
from strata_python.stories import (
    BestOfN,
    Json,
    StoryError,
    apply_patch,
    structure_checks,
    structure_score,
    structure_story,
    structure_supports,
)
from strata_python.stories.store import StoredCandidate, StoredStory, StoryStore

from flashtap import lexicon
from flashtap.content.model import Pack, PackStory, StoryQuestion
from flashtap.content.registry import PACKS, Registry, build, check_stories
from flashtap.learners.models import STORY_TABLES, StoryStructure

APP = "flashtap"
WEIGHTS = "v1"  # the name scores are kept under, so a later rescore under other weights is told apart
JUDGE_ROLE = "judge-story"
DESCRIBE_ROLE = "describe-story/story-structure-v2"  # who read the structure, kept with each reading


def store(engine: Engine) -> StoryStore:
    """The story store over the learner records' database; candidates are immutable and scores append-only."""
    return StoryStore(engine, STORY_TABLES)


@cache
def known_words() -> frozenset[str]:
    """Every word the packs teach, in the forms a sentence uses (the word and its plural): what a story's wording is
    scored against. Later bands know more words; a band-aware list is a follow-up once stories have bands."""
    out: set[str] = set()
    for t in lexicon.words().all:
        out.update(t.word.split())
        out.update(t.many.split())
    return frozenset(out)


def write(
    st: StoryStore, story_id: str, spec: Mapping[str, Any], *, band: str = "", n: int = 3, **options: Any
) -> BestOfN | None:
    """Make the story if it is new (a changed brief or band is a `Conflict`, before any model call), write it and up to `n` judged edits (every candidate kept), and record the run.
    None when the writer gave no draft (the story stays a draft with no run)."""
    if n < 0:
        raise ValueError("n is the number of edit rounds, 0 or more")
    st.create(story_id, dict(spec), band=band)  # idempotent: same brief and band return the row, another is a Conflict
    result = models_client.run_story(spec, APP, n=n, known=known_words(), **options)
    if result is None:
        return None
    st.save_run(story_id, result, n=n, weights=WEIGHTS, judge_role=JUDGE_ROLE)
    return result


def describe(
    engine: Engine, st: StoryStore, story_id: str, candidate_id: int | None = None, *, timeout: float | None = None
) -> StoryStructure | None:
    """Ask strata-models to read the structure of a candidate (the one in use unless one is named), hold the reading to
    the text and keep it. Append-only: a re-reading is a new row, the newest is the one in use (`structure`).
    None when the story has no candidate yet or the model gave no reading (strata-models away or failed); a candidate
    that is named and not there is a KeyError. `timeout` bounds the wait on the model (None: as long as it takes)."""
    if candidate_id is not None:
        cand = next((c for c in st.candidates(story_id) if c.id == candidate_id), None)
        if cand is None:
            raise KeyError(f"story {story_id!r} has no candidate {candidate_id}")
    else:
        cand = best(st, story_id)
    if cand is None:
        return None
    reading = models_client.describe_story(cand.story, APP, timeout=timeout)
    if reading is None:
        return None
    _, problems = structure_checks(cand.story, reading)
    row = StoryStructure(
        story=story_id,
        candidate=cand.id,
        reading=dict(reading),
        score=structure_score(cand.story, reading),
        supports=structure_supports(reading),
        problems=list(problems),
        role=DESCRIBE_ROLE,
        at=time.time(),
    )
    with Session(engine) as s:
        s.add(row)
        s.commit()
        s.refresh(row)
        s.expunge(row)
    return row


SUGGESTED = "owner_request"  # the issue type a person's suggestion goes to the editor under


def suggest(
    st: StoryStore, story_id: str, prompt: str, *, timeout: float | None = None
) -> tuple[int | None, list[str]]:
    """Have the editor change the candidate in use as a person asked (`prompt`, a few words of what to change), keep the
    result as a new candidate that remembers its parent, and judge it. The request goes to `edit-story` as one more issue
    on the story, so the same checks hold the edit as hold a model's own (exact replacements, key facts kept, few new
    words). Returns the new candidate's id and no problems; or None and what went wrong (no answer, the patch refused, or no judge reading),
    nothing kept. A person's pick is not moved: the new attempt is read on the Stories screen like any other."""
    cand = best(st, story_id)
    if cand is None:
        return None, ["the story has no attempt to edit yet"]
    spec = st.get(story_id).spec
    issues: list[Json] = [{"where": "story", "severity": "blocker", "type": SUGGESTED, "note": prompt}]
    patch = models_client.edit_story(spec, cand.story, issues, [], APP, timeout=timeout)
    if patch is None:
        return None, ["the editor gave no answer"]
    new, errors = apply_patch(spec, cand.story, patch, issues)
    if errors:
        return None, errors
    reading = models_client.judge_story(spec, new, APP, timeout=timeout)
    if reading is None:  # keep nothing rather than an edit nobody has read: the person can ask again
        return None, ["the judge gave no reading of the edit"]
    cid = st.add_manual(
        story_id,
        new,
        judge_reading=reading,
        parent=cand.id,
        known=known_words(),
        weights=WEIGHTS,
        judge_role=JUDGE_ROLE,
    )
    return cid, []


def structure(engine: Engine, story_id: str, candidate_id: int | None = None) -> StoryStructure | None:
    """The newest reading of a story's candidate (the one in use unless one is named), None when it has none yet."""
    st = store(engine)
    if candidate_id is None:
        used = best(st, story_id)
        if used is None:
            return None
        candidate_id = used.id
    with Session(engine) as s:
        row = s.scalars(
            select(StoryStructure)
            .where(StoryStructure.story == story_id, StoryStructure.candidate == candidate_id)
            .order_by(StoryStructure.id.desc())
            .limit(1)
        ).first()
        if row is not None:
            s.expunge(row)
        return row


def summary(s: StoredStory, st: StoryStore) -> Json:
    """One line's worth for lists: the story, its status, the chosen candidate's id and the best eligible candidate's id."""
    best = st.eligible_best(s.id)
    return {"id": s.id, "band": s.band, "status": s.status, "chosen": s.chosen, "best": best}


def best(st: StoryStore, story_id: str) -> StoredCandidate | None:
    """The candidate to use: the person's choice, else the machine's pick, else nothing."""
    s = st.get(story_id)
    pick = s.chosen if s.chosen is not None else s.auto
    return next((c for c in st.candidates(story_id) if c.id == pick), None)


def spoken(st: StoryStore) -> list[str]:
    """What a story's rounds say aloud, for the voice build: every sentence of the story to listen to, each question and
    each answer to it, of the candidate in use (`best`) in every story not retired. A story with no candidate in use
    yet, or whose rounds are retired, adds nothing, so only stories somebody will hear are voiced (docs/stories.md:
    the voice build did not sweep story sentences before this)."""
    out: dict[str, None] = {}
    for s in st.find():
        if s.status == "retired":
            continue
        c = best(st, s.id)
        if c is None:
            continue
        for p in c.story.get("paragraphs", []):
            out[str(p)] = None
        for q in c.story.get("questions", []):
            out[str(q.get("prompt", ""))] = None
            for choice in q.get("choices", []):
                out[str(choice)] = None
    return [t for t in out if t.strip()]


def from_pack(pack: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(spec, story) from a research story pack (learning-research `exercises/stories/packs/*.json`): the brief the checks
    score against, and the text as the store keeps it. Sentences are joined into their paragraphs, each question's choice
    ids become the wording the store compares, and a sequence's key (a list of choice ids) becomes the order `a > b > c`."""
    paras: dict[int, list[str]] = {}
    for sent in pack["sentences"]:
        paras.setdefault(int(sent["paragraph"]), []).append(str(sent["text"]))
    questions: list[dict[str, Any]] = []
    for q in pack["questions"]:
        words = {c["id"]: str(c["text"]) for c in q["choices"]}
        keys = [words[k] for k in q["key"]]
        questions.append(
            {
                "id": q["id"],
                "kind": q["kind"],
                "skill": q["skill"],
                "prompt": q["prompt"],
                "choices": list(words.values()),
                "key": " > ".join(keys) if q["kind"] == "sequence" else keys[0],
                "evidence": [int(str(e).lstrip("s")) for e in q.get("evidence", [])],
            }
        )
    spec = {
        "id": pack["id"],
        "title": pack["title"],
        "level": pack["level"],
        "language": pack.get("language", "en-GB"),
        "key_facts": [{"id": f["id"], "text": f["text"], "must_say": f["must_say"]} for f in pack["key_facts"]],
    }
    story = {"title": pack["title"], "paragraphs": [" ".join(paras[n]) for n in sorted(paras)], "questions": questions}
    return spec, story


def import_pack(st: StoryStore, pack: Mapping[str, Any], *, band: str = "") -> int | None:
    """Keep a research pack as a story with one `manual` attempt, scored by the code checks only (no model call, so never the
    automatic best until the judge has read it). The id of the new attempt, or None when the story already has attempts: running
    it twice adds nothing. The band is a pathway band and is given, never read from the pack: a pack's reading level is a school
    year's label, which the pathway does not use, so without one the story is kept unbanded."""
    spec, story = from_pack(pack)
    st.create(spec["id"], spec, band=band)
    if st.candidates(spec["id"]):
        return None
    return st.add_manual(spec["id"], story, known=known_words(), weights=WEIGHTS)


PACK_ID = "stories.heard"
PACK_FILE = "stories-heard.toml"


STRUCTURE_AT_LEAST = 0.9  # the share of a reading's checks that must pass for the pack to keep it


def _structure_text(engine: Engine, story_id: str, candidate: int, story: Mapping[str, Any]) -> str:
    """The newest reading of the candidate in use as compact JSON, when it passes the checks well enough to feed rounds
    and loads as a `Story`; empty otherwise (the story keeps its question rounds, and `flashtap stories describe` can
    read it again)."""
    row = structure(engine, story_id, candidate)
    if row is None or row.score < STRUCTURE_AT_LEAST:
        return ""
    try:
        structure_story(story, row.reading, id=story_id)
    except StoryError:
        return ""
    return json.dumps(row.reading, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def export_stories(st: StoryStore, *, status: str = "approved", ids: Sequence[str] = ()) -> list[PackStory]:
    """The stories to keep in the pack: those with the given status (or exactly `ids`, whatever their status), each as
    the candidate in use (`best`) has it. A story with no candidate in use, or text a pack cannot hold, is an error naming
    it, never skipped: an export that quietly drops a story would leave a round without it."""
    stories = [s for s in st.find() if (s.id in ids if ids else s.status == status)]
    missing = sorted(set(ids) - {s.id for s in stories})
    if missing:
        raise ValueError(f"no such story: {', '.join(missing)}")
    out: list[PackStory] = []
    for s in stories:
        c = best(st, s.id)
        if c is None:
            raise ValueError(f"{s.id} has no candidate in use to export")
        try:
            out.append(
                PackStory(
                    id=s.id,
                    title=str(c.story.get("title") or s.id),
                    band=s.band or "",
                    paragraphs=tuple(str(p) for p in c.story.get("paragraphs", [])),
                    questions=tuple(StoryQuestion.model_validate(q) for q in c.story.get("questions", [])),
                    structure=_structure_text(st.engine, s.id, c.id, c.story),
                )
            )
        except ValidationError as e:
            raise ValueError(f"{s.id} cannot be kept in a pack: {e.errors()[0]['msg']}") from e
    return sorted(out, key=lambda x: x.id)


def _q(text: str) -> str:
    """A TOML basic string: JSON's escapes are TOML's, except that TOML also refuses U+007F unescaped."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def render_pack(stories: Sequence[PackStory], version: int) -> str:
    """`packs/stories-heard.toml`: one `[[stories]]` table per story, its questions as `[[stories.questions]]`. Ordered by id
    so a later export differs only where a story did."""
    out = [
        "# Stories kept from the Stories screen (docs/stories.md), the text a person approved; `flashtap stories export`",
        "# writes it. Rounds read their stories from here, never from the live database, so a round replays.",
        "# Raise `version` with every change: a round records it. Fictional stories only: this repository is public.",
        "",
        f"pack = {_q(PACK_ID)}",
        f"version = {version}",
        'title = "Stories to hear"',
        'status = "draft"',
    ]
    for s in stories:
        out += ["", "[[stories]]", f"id = {_q(s.id)}", f"title = {_q(s.title)}", f"band = {_q(s.band)}"]
        out.append("paragraphs = [" + ", ".join(_q(p) for p in s.paragraphs) + "]")
        if s.structure:
            out.append(f"structure = {_q(s.structure)}")
        for q in s.questions:
            out += ["", "[[stories.questions]]", f"id = {_q(q.id)}", f"kind = {_q(q.kind)}", f"skill = {_q(q.skill)}"]
            out += [f"prompt = {_q(q.prompt)}", "choices = [" + ", ".join(_q(c) for c in q.choices) + "]"]
            out += [f"key = {_q(q.key)}", "evidence = [" + ", ".join(str(e) for e in q.evidence) + "]"]
    return "\n".join(out) + "\n"


def check_pack(text: str) -> list[str]:
    """What is wrong with a rendered pack, read back as the server will read it (the pack model, then the story checks), so an
    export that would stop the server starting is refused before it replaces the file. Empty when it is sound."""
    try:
        pack = Pack.model_validate(tomllib.loads(text))
    except (tomllib.TOMLDecodeError, ValidationError) as e:
        return [f"the pack cannot be read back: {e}"]
    registry = Registry([pack])
    # A hook's skill ids are checked against the packs' skills, not this pack's alone. `build` reports the packaged story
    # file's own problems instead of raising, so an export can still replace a packaged file that fails to load.
    registry.skills = dict(build(PACKS)[0].skills)
    problems = [f"{p.where}: {p.message}" for p in check_stories(registry)]
    # What the two round kinds need to make a round at all (CodeRabbit on #168): a detail question to ask, and sentences from a
    # second story to offer as the ones that were not in the first.
    if not any(q.kind == "detail" for s in pack.stories for q in s.questions):
        problems.append("the rounds need at least one story with a detail question")
    if len(pack.stories) < 2:
        problems.append("the rounds need at least two stories (Heard in the story offers sentences from another)")
    return problems

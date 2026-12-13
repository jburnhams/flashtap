"""The stories API's shapes and the functions behind its routes (docs/stories.md "API"; the routes are in server/app.py).

Typed models so the web app's types come from the schema, not by hand. Everything reads and writes the store in
`flashtap.stories`; a run is a job (minutes of model calls), so a route that starts one answers with the job's id.
"""

from collections.abc import Mapping, Sequence
from typing import Annotated, Any

from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import update
from sqlalchemy.orm import Session
from strata_python.client import Unavailable
from strata_python.clients import models as models_client
from strata_python.stories.store import STATUSES, StoredCandidate, StoredRun, StoredScore, StoredStory, StoryStore
from strata_python.tasks.queue import Queue

from flashtap import jobs, stories
from flashtap.learners.models import StoryStructure

Json = dict[str, Any]


class ScoreOut(BaseModel):
    id: int
    weights: str
    judge_role: str
    judged_ok: bool  # a judge's reading was scored, so the judged half of the total is real
    total: float
    parts: dict[str, float]  # each category's weighted share, for the small bars on a card
    computed: dict[str, float | None]
    judged: dict[str, float | None]
    issues: list[Json]
    at: float


class CandidateOut(BaseModel):
    id: int
    run: int | None
    round: int
    parent: int | None
    source: str  # draft | edit | manual | rejected
    story: Json
    patch: Json | None
    patch_errors: list[str]
    at: float
    score: ScoreOut | None  # the latest


class RunOut(BaseModel):
    id: int
    n: int
    status: str
    cost: float
    at: float


class StoryRow(BaseModel):
    id: str
    title: str  # the spec's title, so a list says what each story is about
    band: str  # a pathway band, never an age
    status: str
    chosen: int | None  # a person's pick
    auto: int | None  # the machine's pick
    best: int | None  # the best eligible candidate now (what `auto` would be)
    candidates: int
    needs_review: bool  # no pick yet, or the pick is not the best
    at: float
    updated: float


class StoryDetail(StoryRow):
    spec: Json
    candidate_list: list[CandidateOut]
    runs: list[RunOut]


class StructureOut(BaseModel):
    """A reading of one candidate's structure: how much of it the text bears out and which round kinds it can feed."""

    candidate: int
    score: float  # the share of checks passed, 0..1
    supports: dict[str, bool]  # order, scene, feelings, cause, maths, retell
    problems: list[str]
    role: str
    at: float


class StoryIn(BaseModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    spec: Json
    band: str = ""
    n: int = Field(default=3, ge=0, le=6)  # edit rounds; every candidate is kept


class RunIn(BaseModel):
    n: int = Field(default=3, ge=0, le=6)


class EditIn(BaseModel):
    # a few words of what to change, sent to the editor with the story; trimmed first, so spaces do not count as words
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class Started(BaseModel):
    story: str
    job: int


class ChosenIn(BaseModel):
    candidate_id: int | None  # None clears the person's pick


class StatusIn(BaseModel):
    status: str


JUDGE_WAIT_S = 180.0  # one judge reading; the request gives up (503) rather than hold a worker for a queued model job


class ManualIn(BaseModel):
    story: Json  # the edited story, in the shape a draft has
    parent: int | None = None

    @field_validator("story")
    @classmethod
    def _shape(cls, v: Json) -> Json:
        """Only the shape the checks read: bad wording is a scored issue, a wrong type would be an unhandled error (422 here)."""
        paragraphs, questions = v.get("paragraphs"), v.get("questions")
        if not isinstance(paragraphs, list) or not all(isinstance(p, str) for p in paragraphs):  # pyright: ignore[reportUnknownVariableType]
            raise ValueError("paragraphs is a list of strings")
        if not isinstance(questions, list) or not all(isinstance(q, dict) and "id" in q for q in questions):  # pyright: ignore[reportUnknownVariableType]
            raise ValueError("questions is a list of objects, each with an id")
        return v


def score_out(sc: StoredScore) -> ScoreOut:
    return ScoreOut(
        id=sc.id,
        weights=sc.weights,
        judge_role=sc.judge_role,
        judged_ok=sc.judged_ok,
        total=sc.total,
        parts=sc.parts,
        computed=sc.computed,
        judged=sc.judged,
        issues=sc.issues,
        at=sc.at,
    )


def candidate_out(c: StoredCandidate) -> CandidateOut:
    return CandidateOut(
        id=c.id,
        run=c.run,
        round=c.round,
        parent=c.parent,
        source=c.source,
        story=c.story,
        patch=c.patch,
        patch_errors=c.patch_errors,
        at=c.at,
        score=None if c.score is None else score_out(c.score),
    )


def run_out(r: StoredRun) -> RunOut:
    return RunOut(id=r.id, n=r.n, status=r.status, cost=r.cost, at=r.at)


def title_of(s: StoredStory, cands: Sequence[StoredCandidate]) -> str:
    """The spec's title; a story kept without one (a pack imported before its brief carried a title) says what its newest
    attempt says, and only then its id."""
    spec_title = s.spec.get("title")
    if spec_title:
        return str(spec_title)
    for c in reversed(cands):
        if c.story.get("title"):
            return str(c.story["title"])
    return s.id


def row(st: StoryStore, s: StoredStory, cands: Sequence[StoredCandidate]) -> StoryRow:
    count = len(cands)
    best = st.eligible_best(s.id)
    return StoryRow(
        id=s.id,
        title=title_of(s, cands),
        band=s.band,
        status=s.status,
        chosen=s.chosen,
        auto=s.auto,
        best=best,
        candidates=count,
        needs_review=count > 0 and (s.chosen is None or (best is not None and s.chosen != best)),
        at=s.at,
        updated=s.updated,
    )


def store_of(s: Session) -> StoryStore:
    return stories.store(s.get_bind().engine)  # the session may be on a connection (tests): its engine either way


def listing(s: Session, *, status: str | None, band: str | None) -> list[StoryRow]:
    st = store_of(s)
    return [row(st, x, st.candidates(x.id)) for x in st.find(status=status, band=band)]


def detail(s: Session, story_id: str) -> StoryDetail:
    st = store_of(s)
    x = st.get(story_id)
    cands = st.candidates(story_id)
    return StoryDetail(
        **row(st, x, cands).model_dump(),
        spec=x.spec,
        candidate_list=[candidate_out(c) for c in cands],
        runs=[run_out(r) for r in st.runs(story_id)],
    )


def start(s: Session, q: Queue, story_id: str, spec: Mapping[str, Any], band: str, n: int) -> Started:
    """Make the story (a changed brief or band is a `Conflict`, 409) and queue its run: draft, judge, edits."""
    st = store_of(s)
    st.create(story_id, dict(spec), band=band)
    return queue_run(q, story_id, spec, band, n)


def queue_run(q: Queue, story_id: str, spec: Mapping[str, Any], band: str, n: int) -> Started:
    # one run of a story at a time (dedupe on its options); the models service is the shared resource it waits on
    job = q.enqueue(
        jobs.STORY_RUN, {"id": story_id, "spec": dict(spec), "band": band, "n": n}, dedupe=True, resources=["models"]
    )
    return Started(story=story_id, job=job)


def more(s: Session, q: Queue, story_id: str, n: int) -> Started:
    x = store_of(s).get(story_id)
    return queue_run(q, story_id, x.spec, x.band, n)


def _edit_waiting(q: Queue, story_id: str) -> bool:
    """Whether a `story_edit` job for the story is still queued or running (a cancelled or lost one is not)."""
    return bool(q.page(state=["queued", "running"], kind=jobs.STORY_EDIT, domain=story_id, limit=1).items)


def suggest(s: Session, q: Queue, story_id: str, prompt: str) -> Started:
    """Queue the edit a person asked for and mark the story `review` (an edit requested) so the Review queue skips it
    until the edit has been made; the job puts it back to `draft`. The story is claimed first, in one conditional update
    (`draft` to `review`), so two requests cannot both queue and the job can never finish before the story is marked;
    a story left in `review` with no job queued or running (one cancelled from the jobs page) is not waiting for
    anything, so it is claimed again. The claim is given back if the job cannot be queued."""
    st = store_of(s)
    x = st.get(story_id)
    if x.status in ("approved", "retired"):
        raise ValueError(f"a {x.status} story is not edited: set it to draft first")
    if x.status == "review" and _edit_waiting(q, story_id):
        raise ValueError("an edit is already waiting for this story")
    t = st.t.stories

    def move(frm: str, to: str) -> bool:
        # One conditional update: of two requests at once, only one changes the row.
        with st.engine.begin() as c:
            return c.execute(update(t).where(t.c.id == story_id, t.c.status == frm).values(status=to)).rowcount == 1

    if x.status == "review":
        # A reclaim is review to draft first (a review to review update would match for both requests), then the claim
        # below; the check is made again once the story is ours, in case a request that got in first has queued its job.
        if not move("review", "draft"):
            raise ValueError("an edit is already waiting for this story")
        if _edit_waiting(q, story_id):
            move("draft", "review")  # it was waiting after all: put it back as it was
            raise ValueError("an edit is already waiting for this story")
    if not move("draft", "review"):
        raise ValueError("an edit is already waiting for this story")
    try:
        job = q.enqueue(jobs.STORY_EDIT, {"id": story_id, "prompt": prompt}, domain=story_id, resources=["models"])
    except Exception:
        st.set_status(story_id, "draft")
        raise
    return Started(story=story_id, job=job)


def choose(s: Session, story_id: str, candidate_id: int | None) -> StoryDetail:
    store_of(s).choose(story_id, candidate_id)
    return detail(s, story_id)


def set_status(s: Session, story_id: str, status: str) -> StoryDetail:
    if status not in STATUSES:
        raise ValueError(f"status is one of {', '.join(STATUSES)}")
    if status == "review":  # "edit requested" is set by asking for an edit (`suggest`): nothing would end it by hand
        raise ValueError("a story is set to review by asking for an edit, not by hand")
    store_of(s).set_status(story_id, status)
    return detail(s, story_id)


def add_manual(s: Session, story_id: str, body: ManualIn) -> CandidateOut:
    """A person's edit, kept as a `manual` candidate: the code checks score at once; the judge reads it on demand."""
    st = store_of(s)
    cid = st.add_manual(story_id, body.story, parent=body.parent, known=stories.known_words(), weights=stories.WEIGHTS)
    return candidate_out(next(c for c in st.candidates(story_id) if c.id == cid))


def judge(s: Session, story_id: str, candidate_id: int) -> CandidateOut:
    """Ask the judge to read one candidate again and add that as its newest score (earlier scores stay)."""
    st = store_of(s)
    spec = st.get(story_id).spec
    cand = next((c for c in st.candidates(story_id) if c.id == candidate_id), None)
    if cand is None:
        raise KeyError(f"story {story_id!r} has no candidate {candidate_id}")
    reading = models_client.judge_story(spec, cand.story, stories.APP, timeout=JUDGE_WAIT_S)
    if reading is None:
        raise Unavailable("the judge gave no reading (strata-models is away or failed); try again later")
    st.rejudge(
        story_id,
        candidate_id,
        reading,
        known=stories.known_words(),
        weights=stories.WEIGHTS,
        judge_role=stories.JUDGE_ROLE,
    )
    return candidate_out(next(c for c in st.candidates(story_id) if c.id == candidate_id))


def structure_out(row: StoryStructure) -> StructureOut:
    return StructureOut(
        candidate=row.candidate, score=row.score, supports=row.supports, problems=row.problems, role=row.role, at=row.at
    )


def structure(s: Session, story_id: str, candidate_id: int | None) -> StructureOut:
    """The newest reading of the candidate in use (or the one named); KeyError (404) when there is none yet."""
    store_of(s).get(story_id)
    row = stories.structure(s.get_bind().engine, story_id, candidate_id)
    if row is None:
        raise KeyError(f"story {story_id!r} has no structure reading yet")
    return structure_out(row)


def read_structure(s: Session, story_id: str, candidate_id: int | None) -> StructureOut:
    """Ask strata-models to read the structure now and keep it (a new reading each time)."""
    engine = s.get_bind().engine
    store_of(s).get(story_id)
    row = stories.describe(engine, stories.store(engine), story_id, candidate_id, timeout=JUDGE_WAIT_S)
    if row is None:
        raise Unavailable("no structure reading (no candidate, or strata-models is away or failed); try again later")
    return structure_out(row)

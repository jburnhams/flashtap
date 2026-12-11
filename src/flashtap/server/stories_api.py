"""The Stories routes (docs/stories.md, "API"): what the Stories screen reads and does, over `flashtap.stories`.

Typed pydantic models, so the web app's types are generated from them. A run is minutes of model calls, so it goes on the
job queue (`jobs.STORY_RUN`) and the route returns at once with the story, a draft, already listed; the screen reads it
again as the candidates arrive. Everything that changes a story is a person's act (a pick, a status, a hand edit) or a
queued run; a candidate and its scores are never edited, only added to (strata-python's store).

Not here yet (the design lists them): more attempts from a candidate (`POST .../runs`), a judge pass on a manual change,
rescoring under new weights, and the rounds a story can make.
"""

import secrets
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine
from strata_python.db.web import DbSession as Db
from strata_python.stories import Json
from strata_python.stories.store import STATUSES, StoredCandidate, StoredRun, StoredScore, StoredStory, StoryStore
from strata_python.tasks.queue import Queue

from flashtap import jobs, stories


class ScoreOut(BaseModel):
    """The latest score of a candidate: the total, its parts and every issue found (computed by code, judged by the model)."""

    weights: str
    total: float
    parts: dict[str, float]
    issues: list[Json]
    judged: bool = Field(description="False when only the code half of the score exists (a hand edit not yet judged)")


class CandidateOut(BaseModel):
    id: int
    run: int | None
    round: int = Field(description="0 for the draft, then one more for each edit")
    parent: int | None
    source: str = Field(description="draft, edit or manual")
    story: Json
    patch_errors: list[str]
    score: ScoreOut | None


class RunOut(BaseModel):
    id: int
    n: int
    status: str
    cost: float


class StorySummary(BaseModel):
    """One line of the Stories list."""

    id: str
    title: str
    band: str
    status: str
    chosen: int | None = Field(description="The person's pick, a candidate id")
    best: int | None = Field(description="The best eligible candidate by score")
    used: int | None = Field(description="The candidate rounds would use: the pick, else the machine's")


class StoryDetail(StorySummary):
    spec: Json
    candidates: list[CandidateOut]
    runs: list[RunOut]


class NewStory(BaseModel):
    """A brief for a story: `spec` is what the writer is given (title, level, key facts, ...), `n` the edit rounds."""

    spec: dict[str, Any]
    band: str = ""
    n: int = Field(default=3, ge=0, le=6)


class Chosen(BaseModel):
    candidate_id: int | None = Field(description="A candidate of this story, or null to clear the pick")


class StatusIn(BaseModel):
    status: str


class ManualIn(BaseModel):
    """A person's edit: the whole story text as the roles write it, and the candidate it was made from."""

    story: dict[str, Any]
    parent: int | None = None


def _score(s: StoredScore | None) -> ScoreOut | None:
    if s is None:
        return None
    return ScoreOut(weights=s.weights, total=s.total, parts=s.parts, issues=s.issues, judged=s.judged_ok)


def _candidate(c: StoredCandidate) -> CandidateOut:
    return CandidateOut(
        id=c.id,
        run=c.run,
        round=c.round,
        parent=c.parent,
        source=c.source,
        story=c.story,
        patch_errors=c.patch_errors,
        score=_score(c.score),
    )


def _run(r: StoredRun) -> RunOut:
    return RunOut(id=r.id, n=r.n, status=r.status, cost=r.cost)


def _summary(s: StoredStory, best: int | None) -> StorySummary:
    used = s.chosen if s.chosen is not None else s.auto
    return StorySummary(
        id=s.id,
        title=str(s.spec.get("title", s.id)),
        band=s.band,
        status=s.status,
        chosen=s.chosen,
        best=best,
        used=used,
    )


def add_story_routes(app: FastAPI, queue: Callable[[], Queue]) -> None:
    """The Stories routes; `queue()` is the app's job queue, made on first use."""

    def st(s: Db) -> StoryStore:
        bind = s.get_bind()
        assert isinstance(bind, Engine)
        return stories.store(bind)

    def found(store: StoryStore, story_id: str) -> StoredStory:
        try:
            return store.get(story_id)
        except KeyError:
            raise HTTPException(404, f"no story {story_id}") from None

    @app.get("/api/v1/stories", response_model=list[StorySummary])
    def list_stories(s: Db, status: str | None = None, band: str | None = None) -> list[StorySummary]:  # pyright: ignore[reportUnusedFunction]
        if status is not None and status not in STATUSES:
            raise HTTPException(422, f"status is one of {', '.join(STATUSES)}")
        store = st(s)
        return [_summary(x, store.eligible_best(x.id)) for x in store.find(status=status, band=band)]

    @app.post("/api/v1/stories", response_model=StorySummary, status_code=201)
    def post_story(body: NewStory, s: Db) -> StorySummary:  # pyright: ignore[reportUnusedFunction]
        store = st(s)
        story_id = secrets.token_hex(8)
        row = store.create(story_id, body.spec, band=body.band)  # listed as a draft from now; the run fills it in
        queue().enqueue(
            jobs.STORY_RUN, {"id": story_id, "spec": body.spec, "band": body.band, "n": body.n}, resources=["stories"]
        )
        return _summary(row, None)

    @app.get("/api/v1/stories/{story_id}", response_model=StoryDetail)
    def get_story(story_id: str, s: Db) -> StoryDetail:  # pyright: ignore[reportUnusedFunction]
        store = st(s)
        row = found(store, story_id)
        base = _summary(row, store.eligible_best(story_id))
        return StoryDetail(
            **base.model_dump(),
            spec=row.spec,
            candidates=[_candidate(c) for c in store.candidates(story_id)],
            runs=[_run(r) for r in store.runs(story_id)],
        )

    @app.put("/api/v1/stories/{story_id}/chosen", response_model=StorySummary)
    def put_chosen(story_id: str, body: Chosen, s: Db) -> StorySummary:  # pyright: ignore[reportUnusedFunction]
        store = st(s)
        found(store, story_id)
        try:
            store.choose(story_id, body.candidate_id)
        except KeyError:
            raise HTTPException(404, f"story {story_id} has no candidate {body.candidate_id}") from None
        return _summary(store.get(story_id), store.eligible_best(story_id))

    @app.put("/api/v1/stories/{story_id}/status", response_model=StorySummary)
    def put_status(story_id: str, body: StatusIn, s: Db) -> StorySummary:  # pyright: ignore[reportUnusedFunction]
        store = st(s)
        found(store, story_id)
        if body.status not in STATUSES:
            raise HTTPException(422, f"status is one of {', '.join(STATUSES)}")
        store.set_status(story_id, body.status)
        return _summary(store.get(story_id), store.eligible_best(story_id))

    @app.post("/api/v1/stories/{story_id}/candidates", response_model=CandidateOut, status_code=201)
    def post_candidate(story_id: str, body: ManualIn, s: Db) -> CandidateOut:  # pyright: ignore[reportUnusedFunction]
        store = st(s)
        found(store, story_id)
        try:
            cid = store.add_manual(
                story_id, body.story, parent=body.parent, known=stories.known_words(), weights=stories.WEIGHTS
            )
        except KeyError:
            raise HTTPException(404, f"story {story_id} has no candidate {body.parent}") from None
        return _candidate(next(c for c in store.candidates(story_id) if c.id == cid))


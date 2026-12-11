"""Stories (docs/stories.md): the store over strata-python's tables, and the run that writes one.

The writing, judging, editing, scoring and choosing are strata-python's (`strata_python.stories`,
`strata_python.clients.models.run_story`, over strata-models' `write-story`, `judge-story` and `edit-story` roles);
this module only says which database, which app name and which words count as known. The word list is a score, never
given to the model (the owner, 2026-12-08): a story that strays from it loses points, it is not refused.
"""

from collections.abc import Mapping
from functools import cache
from typing import Any

from sqlalchemy.engine import Engine
from strata_python.clients import models as models_client
from strata_python.stories import BestOfN, Json
from strata_python.stories.store import StoredCandidate, StoredStory, StoryStore

from flashtap import lexicon
from flashtap.learners.models import STORY_TABLES

APP = "flashtap"
WEIGHTS = "v1"  # the name scores are kept under, so a later rescore under other weights is told apart
JUDGE_ROLE = "judge-story"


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


def summary(s: StoredStory, st: StoryStore) -> Json:
    """One line's worth for lists: the story, its status, the chosen candidate's id and the best eligible candidate's id."""
    best = st.eligible_best(s.id)
    return {"id": s.id, "band": s.band, "status": s.status, "chosen": s.chosen, "best": best}


def best(st: StoryStore, story_id: str) -> StoredCandidate | None:
    """The candidate to use: the person's choice, else the machine's pick, else nothing."""
    s = st.get(story_id)
    pick = s.chosen if s.chosen is not None else s.auto
    return next((c for c in st.candidates(story_id) if c.id == pick), None)

"""Stories (docs/stories.md): short read-aloud stories with listening questions, written and improved by strata-models.

Treated as an optimisation, not a convergence: a story is written, judged and edited a few times
(`strata_python.stories.best_of_n`), every candidate is kept with every score (strata-python's `StoryStore` on the
`story_*` tables in `learners/models.py`), the machine picks the best (`auto`) and a person may choose another
(`choose`). This module is the thin part that is Flashtap's: where the records live, the words a learner knows (a score
only, never given to the model), and the calls. The loop, the scoring and the store are strata-python's.

The model is called by `strata_python.clients.models.run_story` (roles write-story, judge-story and edit-story, prompt
v1, which strata-models' evals kept). Tests pass a fake `Runner` instead, so they need no service.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.engine import Engine
from strata_python.stories import BestOfN
from strata_python.stories.store import StoredCandidate, StoredStory, StoryStore

from flashtap import content
from flashtap.learners.models import STORIES

APP = "flashtap"
WEIGHTS = "v1"  # the name the scores are kept under, so a later rescore under other weights is told apart
JUDGE_ROLE = "judge-story"

Runner = Callable[[Mapping[str, Any], int, frozenset[str]], BestOfN | None]
"""(spec, edit rounds, the words a learner knows) -> every candidate, or None when no draft was written."""


def known_words() -> frozenset[str]:
    """Every picture word and its plural in the content packs: the early-years list a story's words are scored against."""
    out: set[str] = set()
    for w in content.load().words.values():
        out.add(w.word.lower())
        out.add((w.plural or f"{w.word}s").lower())
    return frozenset(out)


def store(engine: Engine) -> StoryStore:
    return StoryStore(engine, STORIES)


def run_models(spec: Mapping[str, Any], n: int, known: frozenset[str]) -> BestOfN | None:
    """The real runner: strata-models, three roles, up to `n` edit rounds."""
    from strata_python.clients import models

    return models.run_story(spec, APP, n=n, known=known)


@dataclass(frozen=True)
class Written:
    story: str
    candidates: list[int]  # the stored candidate ids, in the order they were made
    auto: int | None  # the machine's pick (judged candidates only), None when none was judged


def write(
    st: StoryStore, story_id: str, spec: Mapping[str, Any], *, n: int = 3, band: str = "", run: Runner = run_models
) -> Written:
    """Write a story from its brief and keep every candidate. Run again with the same id for another go: the brief must
    match what is stored (strata-python's `Conflict` otherwise), and the new run's candidates join the earlier ones."""
    if n < 0:
        raise ValueError("n is the number of edit rounds, 0 or more")
    st.create(story_id, dict(spec), band=band)
    result = run(spec, n, known_words())
    if result is None:
        raise RuntimeError("no draft was written (strata-models did not answer, or the answer was not a story)")
    ids = st.save_run(story_id, result, n=n, weights=WEIGHTS, judge_role=JUDGE_ROLE)
    return Written(story_id, ids, st.get(story_id).auto)


def choose(st: StoryStore, story_id: str, candidate: int | None) -> StoredStory:
    """A person's choice (None clears it, so the machine's pick stands). The candidate must belong to the story."""
    st.choose(story_id, candidate)
    return st.get(story_id)


def best(st: StoryStore, story_id: str) -> StoredCandidate | None:
    """The candidate to use: the person's choice, else the machine's pick, else nothing."""
    s = st.get(story_id)
    pick = s.chosen if s.chosen is not None else s.auto
    return next((c for c in st.candidates(story_id) if c.id == pick), None)

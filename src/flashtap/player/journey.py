"""Journeys: what the Flashtap player plays for a learner until the next sync (docs/player.md "Journeys").

The player has no engine, so each night Flashtap plans ahead for it. The engine picks one round at a time from the
whole log; a journey is the same scoring run once over the learner's log as it stands (`plan`): every kind the engine
would offer now, scored as it scores them, set asides and all, so a journey never opens a kind the engine would not.

- **Topics** are the kinds the engine would place, introduce, practise or check in a new form, best first, with no
  two of one area running where another area has one (as the engine balances a run), and at most `NEW_MOST` new
  skills, as the engine spaces new skills out (both utility@17). Each starts at the step the engine would play it at
  and carries rounds made ahead at every step the rule can reach, from the easiest to the top, since the rule may
  step anywhere and a restart goes a step higher.
- **Reviews** are known skills the engine would bring back or keep going, at their own step, for the rule's review
  rounds.
- **The rule's numbers** (`rule_for`) follow the engine's confidence: a new learner steps up on every right answer to
  find their level, easing to two right once the evidence builds (`SETTLED` answers), and one more for each degree the
  learner is struggling over every kind (`Knowledge.struggling`), as the engine slows its own climb (the owner,
  2026-11-30).
- **Rounds** are made with seeds the voice build has already voiced (`voice.swept_seeds`), so every line a journey
  says has a clip, and they carry their answers: the Worker judges with them. The page gets each round as Flashtap's
  own page does, answers included, to say at once whether a tap was right; the Worker judges again from its own copy.
- **Talk** is the learner's lines with their nickname filled in (`talk.pools`), for the moments the player has and
  the kinds in the journey.
- **Clips** (`clips`): every line the journey may say and the generated clip that says it. A line with none, or with
  only a grown-up's recording (which stays on Flashtap's server), is missing, and a journey with a missing clip is
  not published (`flashtap journey build` exits 1; the sync keeps yesterday's journey live).
"""

import random
import uuid
import zlib
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from flashtap import __version__, rounds, served, settings, soundclips, talk, voice
from flashtap.engine import learned, marks
from flashtap.engine.model import Graph, Knowledge, fold
from flashtap.engine.policy import POLICY, Candidate, Config, Past, Why, area, decide
from flashtap.engine.replay import as_of, likes_from
from flashtap.learners import store
from flashtap.learners.evidence import told_as_of
from flashtap.mechanics import Mode, Round
from flashtap.player.rule import Rule, Shape

if TYPE_CHECKING:
    from flashtap.templates.runtime import RuntimeTemplate

FORMAT = "flashtap-journey@1"
TOPICS = 8  # topics in a journey: a few sessions' worth before the journey starts again a step higher
REVIEWS = 3
PER_STEP = 6  # rounds made at each step; past that a step shows its rounds again (`repeat`)
NEW_MOST = 2  # new skills in one journey: the engine introduces one at a time and waits while it is new (NEW_GAP)
SETTLED = 40  # counted answers after which a step up needs two right in a row, not one
UP_MOST = 3
NEW = frozenset({Why.INTRODUCE})  # placement probes are not spaced out: the engine does not while placing either
TAUGHT = frozenset({Why.PLACEMENT, Why.INTRODUCE, Why.PRACTISE, Why.TRANSFER})
KEPT = frozenset({Why.REVIEW, Why.CONSOLIDATE})
PLAYER_MOMENTS = ("right", "retry", "missed", "start", "break")  # the player offers no choice of two


class Step(BaseModel):
    level: int
    says: str  # the step in a grown-up's words ("numbers to 10, 4 to pick from")
    rounds: list[Round]


class Topic(BaseModel):
    mode: Mode
    title: str  # the kind's name
    skill: str
    skill_title: str
    why: Why  # what the engine would play it for
    utility: float  # the engine's score for it, as planned
    start: int  # the step it starts at on the first pass
    steps: list[Step]  # every step it has, from the easiest; a review topic has only its own

    def shape(self) -> Shape:
        counts = {s.level: len(s.rounds) for s in self.steps}
        return Shape(start=self.start, rounds=[counts.get(i, 0) for i in range(max(counts) + 1)])


class Clips(BaseModel):
    """Every line the journey may say: its generated clip's file name (`<hash>.wav`, as the voice store names it and
    R2 will), or the reason it has none."""

    files: dict[str, str]  # line -> clip file
    missing: dict[str, Literal["none", "recorded only"]]

    @property
    def ready(self) -> bool:
        return not self.missing


class Journey(BaseModel):
    format: Literal["flashtap-journey@1"] = FORMAT
    id: str
    learner_id: str
    nickname: str
    made_at: datetime
    app_version: str
    policy: str  # the engine that planned it
    evidence: int  # counted answers it was planned from
    choices: int  # Flashtap's setting for rounds with no step (unused by the rule; recorded for the sync)
    tries: int
    rule: Rule
    seed: int = Field(ge=0, lt=2**32)  # the rule's shuffle seed (`rule.shuffle`)
    topics: list[Topic]
    reviews: list[Topic]
    talk: dict[str, list[str]]  # moment -> lines, the fixed one first, the nickname filled in
    clips: Clips

    def shapes(self) -> tuple[list[Shape], list[Shape]]:
        return [t.shape() for t in self.topics], [t.shape() for t in self.reviews]


def config(live: list[str] | None = None) -> Config:
    """The settings a journey is planned with: Flashtap's choices and tries, and the learned fit a new session on
    Flashtap would take (`learned.serving`, as `server/app.py` does), so both players rank kinds the same way."""
    hold = marks.parse_hold(settings.made_hold())
    return Config(
        choices=settings.choices(),
        tries=settings.tries(),
        fit=learned.serving(Path(settings.SETTINGS.home())),
        unvoiced=voice.unvoiced(voice.Store(voice.home()).read()),
        # the kinds marked live (`kindstatus.live_modes`) and not on hold: a draft is not put in a journey
        live=None if live is None else [i for i in live if not marks.held(hold, i)],
        held=dict.fromkeys(
            marks.held_now(hold, {}), 0
        ),  # the same where nothing has been marked live yet: every built-in kind is
    )


def rule_for(k: Knowledge) -> Rule:
    """The step rule's numbers for a learner from what the engine knows of them (module docstring)."""
    up = k.params.up + (k.counted >= SETTLED) + k.struggling()
    return Rule(up_after=min(UP_MOST, up), down_after=k.params.down)


def _ordered(cands: Sequence[Candidate], n: int, new_most: int) -> list[Candidate]:
    """Up to `n` candidates, best first, with no more than `new_most` new skills, and the next one from another area
    than the last wherever one is left."""
    pool = sorted(cands, key=lambda c: (-c.utility, c.mode))
    out: list[Candidate] = []
    new = 0
    while pool and len(out) < n:
        last = area(out[-1].skill) if out else None
        fits = [c for c in pool if new < new_most or c.action not in NEW]
        if not fits:
            break
        c = next((c for c in fits if area(c.skill) != last), fits[0])
        pool.remove(c)
        new += c.action in NEW
        out.append(c)
    return out


def plan(
    k: Knowledge,
    config: Config,
    now: datetime,
    key: str,
    likes: Mapping[str, float] | None = None,
    *,
    templates: "Mapping[str, RuntimeTemplate] | None" = None,
) -> tuple[list[Candidate], list[Candidate]]:
    """The topics and the reviews of a journey: the engine's candidates for a session starting `now`, as it would
    score them for its first round, split by what each is for (module docstring)."""
    c = decide(
        k,
        Past(started=now),
        config.model_copy(update={"choice_every": 0}),
        key,
        now,
        POLICY,
        likes=likes,
        templates=templates,
    )
    mode_values = {m.value for m in Mode}
    open_ = [x for x in c.candidates if x.set_aside is None and x.mode in mode_values]
    topics = _ordered([x for x in open_ if x.action in TAUGHT], TOPICS, NEW_MOST)
    reviews = _ordered([x for x in open_ if x.action in KEPT], REVIEWS, REVIEWS)
    if not topics:  # everything open is known: keep it going, a step at a time
        topics, reviews = reviews, []
    return topics, reviews


def _rounds(mode: Mode, level: int, n: int, key: str, tries: int) -> list[Round]:
    """`n` rounds of `mode` at step `level`, each with a seed the voice build has voiced, distinct where the step has
    that many seeds, the same for the same journey (`key`)."""
    rng = random.Random(f"{key}:{mode.value}:{level}")
    seeds = rng.sample(range(voice.swept_seeds(mode)), n)
    made: list[Round] = []
    for seed in seeds:
        r = served.keep(rounds.at_level(mode, level, seed))
        r.tries = rounds.tries_allowed(tries, r)
        made.append(r)
    return made


def _topic(c: Candidate, titles: Mapping[str, str], key: str, tries: int, per_step: int, review: bool) -> Topic:
    mode = Mode(c.mode)
    t = rounds.TEMPLATES[mode]
    start = c.level or 0
    levels = [start] if review else range(len(t.levels))
    return Topic(
        mode=mode,
        title=t.name,
        skill=c.skill,
        skill_title=titles.get(c.skill, c.skill),
        why=c.action,
        utility=c.utility,
        start=start,
        steps=[Step(level=i, says=t.levels[i].says, rounds=_rounds(mode, i, per_step, key, tries)) for i in levels],
    )


def said(j: "Journey | Iterable[Topic]", talk_lines: Mapping[str, Sequence[str]]) -> list[str]:
    """Every line a journey may say, cut as the voice build cuts them: its rounds' lines, its talk and the app's own."""
    topics = [*j.topics, *j.reviews] if isinstance(j, Journey) else list(j)
    out: dict[str, None] = {}
    for t in topics:
        for s in t.steps:
            for r in s.rounds:
                out.update(dict.fromkeys(voice.round_lines(r)))
    for pool in talk_lines.values():
        for line in pool:
            out.update(dict.fromkeys(voice.segments(line)))
    out.update(dict.fromkeys(voice.APP_LINES))
    return list(out)


def _fetched(c: voice.Clip) -> bool:
    return c.source == "recorded" and c.voice == soundclips.VOICE


def clips(lines: Iterable[str], m: voice.Manifest) -> Clips:
    """Each line's generated clips in the voice store's manifest `m` (its own, or a head and a tail it is said with,
    `voice.parts`, each under its own text as the player looks them up), or why it has none."""
    files: dict[str, str] = {}
    missing: dict[str, Literal["none", "recorded only"]] = {}
    # a generated clip, or a sound fetched from the shared recordings (`soundclips`, the owner's say-so 2026-12-09, for
    # personal use); a recording made on the Sounds screen is a person's voice and is never exported
    made = {line: c for line, c in m.clips.items() if c.source == "generated" or _fetched(c)}
    for line in lines:
        said = voice.parts(line, made)
        if said is not None:
            files.update((p, Path(made[p].file).name) for p in said)
        elif line in m.clips:
            missing[line] = "recorded only"
        else:
            missing[line] = "none"
    return Clips(files=files, missing=missing)


def make(
    k: Knowledge,
    *,
    learner_id: str,
    nickname: str,
    config: Config,
    now: datetime,
    book: talk.Book,
    manifest: voice.Manifest,
    titles: Mapping[str, str] | None = None,
    likes: Mapping[str, float] | None = None,
    journey_id: str | None = None,
    per_step: int = PER_STEP,
    templates: "Mapping[str, RuntimeTemplate] | None" = None,
) -> Journey:
    """A journey from what the engine knows (`k`), with no database: what `build` and the simulations share."""
    jid = journey_id or uuid.uuid4().hex
    names = titles or {}
    picked, kept_ = plan(k, config, now, jid, likes, templates=templates)
    topics = [_topic(c, names, jid, config.tries, per_step, review=False) for c in picked]
    reviews = [_topic(c, names, jid, config.tries, per_step, review=True) for c in kept_]
    pools = talk.pools(book, nickname).lines
    kinds = {t.mode for t in [*topics, *reviews]}
    lines = {m: pools[m] for m in PLAYER_MOMENTS} | {
        talk.intro_key(m): pools[talk.intro_key(m)] for m in sorted(kinds, key=lambda m: m.value)
    }
    return Journey(
        id=jid,
        learner_id=learner_id,
        nickname=nickname,
        made_at=now,
        app_version=__version__,
        policy=POLICY.id,
        evidence=k.counted,
        choices=config.choices,
        tries=config.tries,
        rule=rule_for(k),
        seed=zlib.crc32(jid.encode()),
        topics=topics,
        reviews=reviews,
        talk=lines,
        clips=clips(said([*topics, *reviews], lines), manifest),
    )


def build(
    db: Session,
    learner_id: str,
    g: Graph,
    config: Config,
    now: datetime,
    *,
    book: talk.Book,
    manifest: voice.Manifest,
    titles: Mapping[str, str] | None = None,
    journey_id: str | None = None,
    per_step: int = PER_STEP,
    templates: "Mapping[str, RuntimeTemplate] | None" = None,
) -> Journey:
    """The learner's next journey from their whole log, both players' answers and the grown-ups' overrides included,
    with their preferences from ratings and picks, as the engine reads them for a session starting `now`."""
    from flashtap.templates import native_body
    from flashtap.templates.runtime import load_runtime_templates

    bind = db.get_bind()
    eng = bind if isinstance(bind, Engine) else bind.engine
    if templates is None:
        loaded = load_runtime_templates(eng)
        templates = loaded or None
    row = store.learner_row(db, learner_id)
    k = fold(as_of(store.events(db, learner_id), now), g, told=told_as_of(store.told(db, learner_id), now))
    likes = likes_from(store.ratings(db, learner_id, include_trial=False), store.picks_of(db, learner_id), now)
    with native_body.use_engine_if_unscoped(lambda: eng):
        return make(
            k,
            learner_id=learner_id,
            nickname=row.nickname,
            config=config,
            now=now,
            book=book,
            manifest=manifest,
            titles=titles,
            likes=likes,
            journey_id=journey_id,
            per_step=per_step,
            templates=templates,
        )

"""Tomorrow's rounds, made overnight (learning-research `design/flashtap-way-forward.md`, phase 2 "The night job").

The owner, 2026-12-31: Flashtap makes each learner's next day of rounds at night, about twice the busiest day, and a
picker of its own chooses among them during play, so nothing is built while a child waits. This module is the first
part: the set and its rounds (`learners.models.MadeSet`, `MadeRound`), the job that makes them, and the checks every
round passes. Nothing plays from a set yet; `docs/night-job.md` says what is built and what is still to come.

What a night does for one learner (`make`):

1. **How many** (`wanted`): `made_factor` times the most rounds they answered in one day (04:00 to 04:00) over the
   last 30 days, and never fewer than `made_floor`.
2. **Which rounds**: the kinds and steps the present engine would weigh for them now (`policy.decide`'s candidates
   that are not set aside), so the pathway, live status and steps are read from one place. A ready draft that has
   never been live (`marks.ready`) is weighed as if it were live and made **on watch**: at most a fifth of the set,
   and three rounds of one template until it has six answers. Nothing on the hold list (`made_hold`) is made.
   **Negative** rounds (`marks.negative`) take at most a tenth of the set, need three tiles, and are made only once
   the learner is steady on a positive round of the same skill, where there is one.
3. **Shares by area** (`made_shares`, `area_of`): each area's part of the set. An area with too few rounds gives the
   rest of its share to the others.
4. **A spread of difficulty**: each kind at the learner's step, one below and one above, where the kind has them.
5. **Each round is fixed**: built once, with its seed, and stored as it will be sent.
6. **Checks** (`problems`): tiles that differ, one right tile where the round marks one, every picture there. A round
   that fails is dropped and counted against its kind.
7. **Carry over**: an unplayed round of the last good set is kept when the same kind and step are still wanted and
   it builds exactly as it did; otherwise it goes.
8. **When the night fails**: fewer rounds than the floor is a failed set, kept only as a record. The last good set
   stays as it was.
9. **Some wait for a review** (`engine/madereview.py`): the rounds are marked `due` here, for strata-agent's round
   review to ask for and answer. A template with a major finding is not made the next night.
10. **Stuck** (`without_stuck`): a kind the picker's rule calls stuck is not made, and the kinds on the skills it
    rests on are made in its place.
11. **Known** (`without_known`): a kind at its top step with 95% of its last 20 first answers right is made only
    when the engine says its review is due, or when the set would otherwise fall short, so a set is not filled with
    what the learner can already do.
12. **Aim** (`engine/aim.py`): each area has its own band with a soft edge, and inside an area the waves come first,
    then new before unsteady before known.
13. **Openers** (`openers`): ten of the set are rounds to open a sitting with, on kinds the learner knows, made whether
    or not a review is due and marked so the picker keeps them for it.

The same work by hand, in three sizes (`rebuild`): **withdraw** takes named kinds out of the set in play, **quick**
makes again only the rounds that no longer build as they were stored (or the named kinds'), and **full** is the night
job. A new learner's first set is the quick size, which for a learner with no set makes a whole one.
"""

import json
import math
import random
import re
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import CursorResult, delete, func, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from strata_python.db.writes import lock_row

from flashtap import cues
from flashtap.engine import aim, marks, sessions
from flashtap.engine.model import Graph, fold
from flashtap.engine.policy import CLOSED, Candidate, Config, SetAside, Why, decide
from flashtap.engine.replay import as_of, past_of
from flashtap.engine.template_policy import step_counts_of
from flashtap.learners import models, store
from flashtap.learners.evidence import told_as_of
from flashtap.learners.models import Attempt, MadeRound, MadeSet, utc
from flashtap.learners.store import Event
from flashtap.mechanics import Mode
from flashtap.pictures import ready
from flashtap.templates import native_body
from flashtap.templates.runtime import RuntimeTemplate, expand_candidates, load_runtime_templates, split_candidate_key

if TYPE_CHECKING:
    from flashtap.engine.picker import Answer

GOOD, FAILED = "good", "failed"
UNPLAYED, PLAYED, WITHDRAWN = "unplayed", "played", "withdrawn"

DAY_STARTS = 4  # local hour: a day runs 04:00 to 04:00, so a late evening counts with its own day
BUSIEST_OVER = timedelta(days=30)
PLAYED_WITHIN = timedelta(days=14)  # a learner away longer gets no new set; the one they have stays
SPREAD = (0, -1, 1)  # the learner's step first, then one easier, then one harder (never before a right answer)
LIKELY = 0.4  # a draft nobody has answered right is not made for a learner under this chance at its first step
PER_STEP = 2  # rounds of one kind at one step, at most: more of a kind is the same question again
SEED_LIMIT = 2**31
WITHDRAW, QUICK, FULL = "withdraw", "quick", "full"
SIZES = (WITHDRAW, QUICK, FULL)
KNOWN_LAST = 20  # the plan, "Known rounds go to spaced review only": the last 20 first answers of the kind,
KNOWN_SHARE = 0.95  # 95% of them right, at its top step
OPENERS = 10  # the plan: "every set holds at least ten rounds fit to open with"
OPENERS_MOST = 4  # but no more than one in this many, so a set made small by hand still has rounds to learn from
AGAIN_TRIES = 3  # fresh seeds a quick rebuild gives a round that no longer builds as it was stored
WATCH_SHARE = 5  # rounds on watch are at most one in this many of a set
_BUILT_IN = frozenset(m.value for m in Mode)
WATCH_PER = 3  # rounds of one template on watch in a set
WATCH_ANSWERS = 6  # until it has this many answers, from anyone
NEGATIVE_SHARE = 10  # negative rounds are at most one in this many of a set

# The plan's areas, by skill id prefix, first match wins. Anything else is "other".
AREAS: tuple[tuple[str, str], ...] = (
    ("maths.time", "measures"),
    ("maths.geometry", "measures"),
    ("maths.measure", "measures"),
    ("maths.", "number"),
    ("literacy.", "reading"),
    ("phonics.", "reading"),
    ("english.", "reading"),
    ("language.", "stories"),
    ("science.", "world"),
    ("geography.", "world"),
    ("cycle.", "world"),
    ("explore.", "world"),
)
OTHER = "other"
DRAWN = ("fraction", "drawing", "plates", "clock")  # drawn on a tile in place of its picture, the first one there is
BESIDE = ("caption", "label", "text")  # printed on a tile with whatever it draws
AREA_NAMES: tuple[str, ...] = (*dict.fromkeys(name for _, name in AREAS), OTHER)  # the setting's check reads these too
DEFAULT_SHARES = "reading=35,number=30,measures=10,stories=10,world=10,other=5"


def area_of(skill: str) -> str:
    return next((name for prefix, name in AREAS if skill.startswith(prefix)), OTHER)


def parse_shares(text: str) -> dict[str, float]:
    """`reading=35,number=30,...` as weights. Every area has one (0 when not named); they need not add up to 100."""
    names = {name for _, name in AREAS} | {OTHER}
    out = dict.fromkeys(sorted(names), 0.0)
    for part in filter(None, (p.strip() for p in text.split(","))):
        name, sep, value = part.partition("=")
        name = name.strip()
        if not sep or name not in names:
            raise ValueError(f"A share is written area=number, with an area from {', '.join(sorted(names))}: {part!r}.")
        try:
            weight = float(value)
        except ValueError:
            raise ValueError(f"The share of {name} must be a number, not {value.strip()!r}.") from None
        if not math.isfinite(weight) or weight < 0:
            raise ValueError(f"The share of {name} must be 0 or more, not {value.strip()!r}.")
        out[name] = weight
    if not any(out.values()):
        raise ValueError("At least one area needs a share above 0.")
    return out


def day_of(at: datetime) -> str:
    """The play day `at` falls in, in the server's local time."""
    return (at.astimezone() - timedelta(hours=DAY_STARTS)).date().isoformat()


def wanted(log: Sequence[Event], now: datetime, *, factor: int, floor: int) -> int:
    """How many rounds to have ready: `factor` times the busiest day of the last 30, never under `floor`."""
    days = Counter(
        day_of(e.answered_at)
        for e in log
        if e.struck is None and timedelta(0) <= now - utc(e.answered_at) <= BUSIEST_OVER
    )  # a device clock set ahead dates answers in the future: they are no day of the last 30
    return max(floor, factor * max(days.values(), default=0))


@dataclass(frozen=True)
class Slot:
    """One round to make: a candidate of the engine's at one step."""

    cand: Candidate
    level: int | None
    spread: int
    area: str


def plan(
    cands: Sequence[Candidate],
    steps: Mapping[str, int],
    shares: Mapping[str, float],
    n: int,
    per: int | None = None,
    order: Callable[[Candidate], tuple[int, ...]] | None = None,
    unmet: Container[str] = (),
) -> list[Slot]:
    """The `n` rounds to make from the open candidates: each area's share, the best candidates of an area first
    (by `order`, lowest first, then by the engine's weight), a kind's own step before the steps beside it. `per` is the
    most rounds of one kind at one step: `PER_STEP`, or as many as it takes for a learner with few kinds open to have a
    full set. Fewer than `n` when they cannot fill it. A kind in `unmet` is never made a step harder than the learner's
    own: nothing yet says they can do that one."""
    laid: list[tuple[Candidate, list[tuple[int | None, int]]]] = []
    for c in sorted(cands, key=lambda c: (order(c) if order is not None else (), -c.utility, c.mode)):
        levels: list[tuple[int | None, int]] = [(c.level, 0)]
        if c.level is not None:
            top = steps.get(c.mode)
            levels += [
                (c.level + d, d)
                for d in SPREAD[1:]
                if c.level + d >= 0 and (top is None or c.level + d < top) and not (d > 0 and c.mode in unmet)
            ]
        laid.append((c, levels))
    places = sum(len(levels) for _, levels in laid)
    if per is None:
        per = max(PER_STEP, math.ceil(n / places)) if places else PER_STEP
    by_area: defaultdict[str, list[Slot]] = defaultdict(list)
    for c, levels in laid:
        a = area_of(c.skill)
        for level, d in levels:
            by_area[a].extend(Slot(c, level, d, a) for _ in range(per))
    # Within an area: every kind at its own step, then every kind's second round, then the steps beside. A stable sort
    # on (spread order, which copy) keeps the candidates' order inside each pass.
    for a, slots in by_area.items():
        copy: Counter[tuple[str, int | None]] = Counter()
        keyed: list[tuple[int, int, int, Slot]] = []
        for i, s in enumerate(slots):
            k = (s.cand.mode, s.level)
            keyed.append((SPREAD.index(s.spread), copy[k], i, s))
            copy[k] += 1
        by_area[a] = [s for *_, s in sorted(keyed, key=lambda x: x[:3])]
    out: list[Slot] = []
    left: dict[str, list[Slot]] = {a: s for a, s in by_area.items() if s}
    need = n
    while need > 0 and left:
        # Each pass shares what is still needed among the areas that still have rounds, so an area that ran out has
        # passed the rest of its share on. An area with no share is used only once every area with one is used up.
        paid = [a for a in left if shares.get(a, 0.0) > 0]
        pool = paid or list(left)
        total = sum(shares.get(a, 0.0) for a in paid) or float(len(pool))
        took = 0
        for a in sorted(pool, key=lambda a: (-shares.get(a, 0.0), a)):
            weight = (shares.get(a, 0.0) if paid else 1.0) / total
            quota = min(len(left[a]), max(1, round(need * weight)), need - took)
            out += left[a][:quota]
            left[a] = left[a][quota:]
            took += quota
        need -= took
        left = {a: s for a, s in left.items() if s}
    return out[:n]


def first_met(c: Candidate, step: float) -> Candidate | None:
    """A draft on watch as a learner who has never answered it right meets it: at its first step, whatever the skills
    before it suggest, since a new board is new even where the sum is not. `step` is the chance a step is worth. None
    where even that is unlikely to come right (the owner, 2027-01-01, of rounds made at 15 and 22 in a hundred)."""
    p = min(0.98, c.p_right + step * (c.level or 0))
    return None if p < LIKELY else c.model_copy(update={"level": None if c.level is None else 0, "p_right": p})


def _face(o: Mapping[str, Any]) -> Any:
    """What a tile shows, as the board draws it (`web/play/Board.tsx` `tilePicture`): the first drawn thing it has in
    place of its picture, else the picture, with the lines printed beside it. Its `word` is read to a screen reader and
    never printed, so it tells apart only a tile that shows nothing else."""
    drawn = next((o[k] for k in DRAWN if o.get(k)), o.get("picture"))
    shown = [drawn, *(o.get(k) for k in BESIDE)]
    return shown if any(shown) else o.get("word")


def problems(payload: Mapping[str, Any]) -> list[str]:
    """What is wrong with a built round, as sentences; empty when it may be played."""
    r: dict[str, Any] = payload.get("round") or payload.get("template_round") or {}
    out: list[str] = []
    options: list[dict[str, Any]] = r.get("options") or []
    if options:
        ids: list[Any] = [o.get("id") for o in options]
        if len(set(ids)) != len(ids):
            out.append("Two tiles have the same id.")
        faces: list[str] = [repr(_face(o)) for o in options]
        if len(set(faces)) != len(faces):
            out.append("Two tiles look the same.")
        # Only a native choose round sends which tile is right; a template round's key stays on the server and was
        # checked when the template was verified.
        if all("correct" in o for o in options) and r.get("mechanic") == "choose":
            right = sum(1 for o in options if o["correct"])
            if right != 1:
                out.append(f"{right} tiles are right; a choose round has exactly one.")
    if not str(r.get("prompt") or "").strip():
        out.append("It has no prompt.")
    if not str(r.get("say") or "").strip():
        out.append("It says nothing.")
    return out


@dataclass
class Made:
    """What one learner's night came to."""

    learner_id: str
    set_id: str
    status: str
    wanted: int
    made: int = 0
    carried: int = 0
    dropped: dict[str, list[str]] = field(default_factory=dict[str, list[str]])  # kind -> why its rounds were dropped
    reason: str | None = None
    watch: int = 0  # rounds on watch in the set
    negative: int = 0
    stuck: list[str] = field(default_factory=list[str])  # kinds left out as stuck (`picker.stuck`)
    known: list[str] = field(default_factory=list[str])  # kinds left out as known with no review due (but to open with)
    openers: int = 0  # rounds to open a sitting with
    withdrawn: int = 0  # rounds a rebuild by hand took out of the set
    size: str = FULL

    def counts(self) -> dict[str, int]:
        return {
            "wanted": self.wanted,
            "made": self.made,
            "carried": self.carried,
            "dropped": sum(len(v) for v in self.dropped.values()),
            "watch": self.watch,
            "negative": self.negative,
            "stuck": len(self.stuck),
            "known": len(self.known),
            "openers": self.openers,
        }


def current(db: Session, learner_id: str) -> MadeSet | None:
    """The set the learner plays from: their latest good one."""
    return db.scalar(
        select(MadeSet)
        .where(MadeSet.learner_id == learner_id, MadeSet.status == GOOD)
        .order_by(MadeSet.made_at.desc(), MadeSet.id)
        .limit(1)
    )


def rounds_of(db: Session, set_id: str, state: str | None = None) -> list[MadeRound]:
    q = select(MadeRound).where(MadeRound.set_id == set_id)
    if state is not None:
        q = q.where(MadeRound.state == state)
    return list(db.scalars(q.order_by(MadeRound.id)))


def template_versions(db: Session) -> Callable[[MadeRound], int | None]:
    """What says which stored version of its template a made round was built from, or None when it has none.
    `MadeRound.version` is that only for a round built from a template. A built-in kind's round carries the kind's own
    version in the code, which is counted apart, so anything that looks the template up must ask here."""
    of_kind: dict[str, int | None] = {}  # each kind looked up once

    def version(r: MadeRound) -> int | None:
        if r.template_id is None or "template_round" in r.payload:
            return None if r.template_id is None else r.version
        if r.template_id not in of_kind:
            stored = native_body.stored_version(sessions.engine_of(db), r.template_id)
            of_kind[r.template_id] = None if stored is None else stored.version
        return of_kind[r.template_id]

    return version


def due(db: Session, now: datetime) -> list[str]:
    """The learners to make a set for: played in the last 14 days, or with no good set yet."""
    have = set(db.scalars(select(MadeSet.learner_id).where(MadeSet.status == GOOD)))
    return [
        x.id
        for x in store.list_learners(db)
        if x.id not in have or (x.last_played is not None and now - utc(x.last_played) <= PLAYED_WITHIN)
    ]


def _payload(
    db: Session, slot: Slot, choices: int, seed: int, config: Config, stored: int | None = None
) -> dict[str, Any]:
    c = slot.cand
    r, tr = sessions.build_round(
        db,
        c.mode,
        choices,
        seed,
        stored,
        None,
        slot.level,
        config,
        c.template_id,
        c.target_skill,
        force_template=stored is not None,
    )
    if r is not None:
        return {"round": r.model_dump(mode="json")}
    if tr is None:
        raise ValueError(f"{c.mode} built no round")
    return {"template_round": tr.model_dump(mode="json")}


def watching(engine: Engine, templates: Mapping[str, RuntimeTemplate], hold: Sequence[str]) -> set[str]:
    """The templates that may be made on watch: never live, their latest review clean (`marks.ready`), not
    on the hold list, and no built-in kind that was taken out of play."""
    from strata_python.templates.store import TemplateStore

    from flashtap.engine import watch  # here: it reads the picker, which imports this module
    from flashtap.rounds import DISABLED

    store_ = TemplateStore(engine, models.TEMPLATES)
    rows = {r.id: r for r in store_.list_templates()}
    with Session(engine) as s:
        pulled = watch.pulled_at(s)
    out: set[str] = set()
    for tid, tpl in templates.items():
        row = rows.get(tid)
        if row is None or row.status not in marks.NEVER_LIVE or row.live_version is not None:
            continue
        if tid in DISABLED or marks.held(hold, tid, tid, tpl.spec.generator.ref):
            continue
        if pulled.get(tid, 0) >= row.latest_version:
            continue  # pulled by play or by a grown-up: not again until a repaired version is reviewed
        version = store_.get_version(tid, row.latest_version)
        if version is not None and marks.ready(row.status, row.live_version, version.review_summary):
            out.add(tid)
    return out


def found_negative(db: Session, templates: Mapping[str, RuntimeTemplate]) -> dict[str, frozenset[int]]:
    """The steps the last review of each template's playing version named as negative questions."""
    v = models.TEMPLATES.versions
    rows = db.execute(
        select(v.c.template_id, v.c.version, v.c.review_summary).where(v.c.review_summary.contains(marks.FOUND))
    ).all()
    out: dict[str, frozenset[int]] = {}
    for tid, version, summary in rows:
        tpl = templates.get(tid)
        if tpl is not None and tpl.version == version and (steps := marks.found_negative(json.loads(summary))):
            out[tid] = steps
    return out


def answered(db: Session, template_ids: set[str]) -> Counter[str]:
    """How many answers each template has, from every learner's play."""
    if not template_ids:
        return Counter()
    rows = db.execute(select(Attempt.mode, func.count()).group_by(Attempt.mode)).all()
    out: Counter[str] = Counter()
    for mode, n in rows:
        if (tid := split_candidate_key(mode)[0]) in template_ids:
            out[tid] += int(n)
    return out


def steady_from(positive: set[str], history: "Sequence[Answer]") -> bool:
    """Whether a negative round of a skill may be made: the learner is steady on one of the kinds that ask the skill
    as a positive question (`positive`), or there is none."""
    from flashtap.engine import picker  # here: the picker imports this module

    by_mode: defaultdict[str, list[Answer]] = defaultdict(list)
    for a in history:
        if a.mode in positive:
            by_mode[a.mode].append(a)
    return not positive or any(picker.known(same) for same in by_mode.values())


def _tiles(payload: Mapping[str, Any]) -> int:
    r: Any = payload.get("round") or payload.get("template_round") or {}
    return len(r.get("options") or [])


def _facts(payload: Mapping[str, Any]) -> tuple[int, int, int | None]:
    """The version, choices and step a built round reports."""
    if (r := payload.get("round")) is not None:
        return r["version"], r["choices"], r["level"]
    tr = payload["template_round"]
    return tr["template_version"], tr["choices"], tr["level"]


_RAISED = ". Raised: "


def because(what: str, e: Exception) -> str:
    """Why a set failed, with the error in full: for the log, the set's record and the command line."""
    return f"{what}{_RAISED}{type(e).__name__}: {e}"


def told(reason: str) -> str:
    """The same for a page: an error's own words may hold a path or a learner's data, so only its kind is kept."""
    # Whichever join comes first: a run kept from before 0.152.0 used a colon, which no other reason has.
    what, *error = re.split(f"{re.escape(_RAISED)}|: ", reason, maxsplit=1)
    return f"{what} ({error[0].partition(':')[0]})." if error else reason


def without_stuck(
    cands: Sequence[Candidate], log: Sequence[Event], g: Graph, now: datetime
) -> tuple[list[Candidate], list[str]]:
    """The candidates a set is made from, and the kinds left out as stuck. A stuck kind (the picker's rule: 12 first
    answers at its lowest step in a fortnight, no better than a lucky tap) is not made, since the picker would not
    play it for a week. The kinds on the skills it rests on are made in its place: those the engine had only spaced
    out, or left for their band (`aim.placed` has looked at their sounds), join the plan, and each is weighed at least as the stuck kind was, so its rounds take the places left."""
    from flashtap.engine import picker  # here, not at the top: the picker reads this module

    by_mode: defaultdict[str, list[picker.Answer]] = defaultdict(list)
    for a in picker.answers(log):
        by_mode[a.mode].append(a)
    gone = [
        c
        for c in cands
        if c.set_aside not in CLOSED and picker.stuck(by_mode[c.mode], None if c.level is None else 0, now)
    ]
    if not gone:
        return [c for c in cands if c.set_aside is None], []
    names = {c.mode for c in gone}
    lift: dict[str, float] = {}  # skill a stuck kind rests on -> the most a stuck kind over it was weighed
    for c in gone:
        for q in g.before.get(c.skill, frozenset()):
            lift[q] = max(lift.get(q, c.utility), c.utility)
    out: list[Candidate] = []
    for c in cands:
        if c.mode in names:
            continue
        if c.skill in lift and c.set_aside not in CLOSED - {SetAside.LATER}:
            out.append(c.model_copy(update={"utility": max(c.utility, lift[c.skill]), "set_aside": None}))
        elif c.set_aside is None:
            out.append(c)
    return out, sorted(names)


def fully_known(c: Candidate, same: "Sequence[Answer]", steps: Mapping[str, int]) -> bool:
    """Whether a kind is known through and through: the engine would play it at its top step (a kind with no steps
    has only the one), and `KNOWN_SHARE` of its last `KNOWN_LAST` first answers were right. Fewer answers than that
    is not known yet, however good they were."""
    top = steps.get(c.mode)
    if c.level is not None and (top is None or c.level < top - 1):
        return False
    last = same[-KNOWN_LAST:]
    return len(last) == KNOWN_LAST and sum(a.right for a in last) >= KNOWN_SHARE * KNOWN_LAST


def without_known(
    cands: Sequence[Candidate], history: "Sequence[Answer]", steps: Mapping[str, int]
) -> tuple[list[Candidate], list[Candidate]]:
    """The candidates less the known kinds whose review is not due, and those kinds. The engine says when a review is
    due (`Why.REVIEW`: the skill is mastered and its recall has faded), so a known kind comes back on the engine's
    spacing and not every night."""
    by_mode: defaultdict[str, list[Answer]] = defaultdict(list)
    for a in history:
        by_mode[a.mode].append(a)
    gone = {c.mode for c in cands if c.action is not Why.REVIEW and fully_known(c, by_mode[c.mode], steps)}
    return [c for c in cands if c.mode not in gone], [c for c in cands if c.mode in gone]


def _let_go(db: Session) -> None:
    """End the session's transaction and give its connection back, before a wait on another service: a night's new
    lines can take half an hour to speak, and the database ends a session that sits in a transaction for two minutes
    (strata-python's `idle_in_transaction_s`). The rows already read stay readable; the next query starts a new
    transaction. Nothing may be waiting to be written when this is called, or half a set would be kept."""
    if db.new or db.dirty or db.deleted:
        raise RuntimeError("a set's rows are written at its end, not while its rounds are still being made")
    expire, db.expire_on_commit = db.expire_on_commit, False
    try:
        db.commit()
    finally:
        db.expire_on_commit = expire


@dataclass
class _Night:
    """What every round of one learner's build reads: the engine, the templates, the candidates and the marks."""

    db: Session
    engine: Engine
    expanded: Mapping[str, RuntimeTemplate]
    steps: Mapping[str, int]
    config: Config
    weighed: Sequence[Candidate]  # every candidate of the engine's, set aside or not
    open: list[Candidate]
    stuck: list[str]
    known: list[Candidate]  # open kinds left out as known: made only when the rest cannot fill the set
    away: Mapping[str, int]  # kind -> how many bands it sits from its own area's (`aim.placed`)
    beneath: set[str]  # kinds on the skills a stuck kind rests on: first in the plan, whatever their band
    log: Sequence[Event]
    pictures: Callable[[Mapping[str, Any]], bool | None]
    now: datetime
    hold: Sequence[str]
    on_watch: set[str]
    history: "Sequence[Answer]"
    positive_of: Mapping[str, set[str]]  # skill -> the kinds that ask it as a positive question
    found_negative: Mapping[str, frozenset[int]] = field(default_factory=dict[str, frozenset[int]])  # template -> steps
    review_out: set[str] | frozenset[str] = frozenset()  # templates a review held back for tonight

    def tid_of(self, c: Candidate) -> str:
        return c.template_id or split_candidate_key(c.mode)[0]

    def held(self, c: Candidate) -> bool:
        tpl = self.expanded.get(c.mode)
        if (c.template_id or c.mode) in self.review_out:
            return True  # a review found a major fault in it last night (`madereview.held`): it sits this night out
        return marks.held(self.hold, c.mode, c.template_id, tpl.spec.generator.ref if tpl is not None else None)

    def on_hold(self, r: MadeRound) -> bool:
        """Whether a round already made is of a kind on the hold list."""
        tpl = self.expanded.get(r.mode)
        return marks.held(self.hold, r.mode, r.template_id, tpl.spec.generator.ref if tpl is not None else None)

    def waits(self, c: Candidate) -> bool:
        """Whether the easier kind of its skill has yet to go well (`marks.follows`)."""
        tpl = self.expanded.get(c.mode)
        right = Counter(split_candidate_key(a.mode)[0] for a in self.history if a.right)
        return marks.waits(self.tid_of(c), tpl.spec.extensions if tpl is not None else None, right)

    def negative_at(self, c: Candidate, level: int | None) -> bool:
        tpl = self.expanded.get(c.mode)
        return marks.negative(
            c.mode, level, tpl.spec.extensions if tpl is not None else None, self.found_negative.get(self.tid_of(c), ())
        )

    def spoken(self, c: Candidate, payload: Mapping[str, Any]) -> dict[str, Any]:
        """`payload` with its short cue (`cues.py`) beside it, for the voice check alone: which cue a round gets is
        settled when it is played, so what is stored is the round and nothing more."""
        tpl = self.expanded.get(c.mode)
        found = cues.of(c.template_id or split_candidate_key(c.mode)[0], tpl.spec.extensions if tpl else None)
        return {**payload, "cue": found[1] if found else ""}

    def steady(self, c: Candidate) -> bool:
        return steady_from(set(self.positive_of.get(c.skill, set())), self.history)

    def stored(self, c: Candidate) -> int | None:
        """The stored version a built-in kind's round is made from, or None for one played as it was built in (and
        for a template that is no built-in kind, which is always made from the store). One on watch is what its review
        read, and one made live at a later version than its first is what was published: left to the built-in road it
        would be its first version, whatever had been repaired since."""
        tid, tpl = self.tid_of(c), self.expanded.get(c.mode)
        if tpl is None or c.mode not in _BUILT_IN:
            return None
        return tpl.version if tid in self.on_watch or tpl.version > 1 else None

    def build(self, slot: Slot, seed: int) -> tuple[dict[str, Any], list[str]]:
        """The round of `slot` with `seed`, and what is wrong with it (empty when it may be played). Raises when it
        does not build at all."""
        c = slot.cand
        with native_body.use_engine_if_unscoped(lambda: self.engine):
            tpl = self.expanded.get(c.mode)
            # a step lays out its own number of tiles, as a decision of the engine's does
            laid = tpl.step_choices(slot.level, self.config.choices) if tpl is not None else self.config.choices
            payload = _payload(self.db, slot, laid, seed, self.config, self.stored(c))
        level = _facts(payload)[2]
        wrong = problems(payload)
        if level != slot.level:
            wrong.append(f"It was built at step {level}, not {slot.level}.")
        if not wrong and (there := self.pictures(payload)) is not True:
            # Not known is not there: play may show such a round, since the board can still draw, but a set is kept.
            wrong.append(
                "A picture it draws is missing."
                if there is False
                else "strata-etch did not say its pictures are there."
            )
        return payload, wrong

    def row(
        self,
        slot: Slot,
        seed: int,
        payload: dict[str, Any],
        set_id: str,
        learner_id: str,
        *,
        quick: bool,
        watch: bool,
        negative: bool,
        opener: bool = False,
    ) -> MadeRound:
        c = slot.cand
        version, choices, level = _facts(payload)
        return MadeRound(
            id=uuid.uuid4().hex,
            set_id=set_id,
            learner_id=learner_id,
            mode=c.mode,
            template_id=c.template_id,
            target_skill=c.target_skill,
            version=version,
            choices=choices,
            seed=seed,
            level=level,
            skill=c.skill,
            area=slot.area,
            spread=slot.spread,
            p_right=c.p_right,
            payload=payload,
            watch=watch,
            negative=negative,
            quick=quick,
            opener=opener,
        )

    def openers(self) -> list[tuple[Candidate, int]]:
        """The kinds fit to open a sitting with, the likeliest right first: known to the learner, open, neither on
        watch nor a negative question, at the step last played or below it. A kind left out as known is among them. With
        each, whether that is a step below the learner's own (-1) or at it (0)."""
        from flashtap.engine import picker

        by_mode: defaultdict[str, list[Answer]] = defaultdict(list)
        for a in self.history:
            by_mode[a.mode].append(a)
        fit: list[tuple[float, Candidate, int]] = []
        for c in self.weighed:
            same = by_mode[c.mode]
            if c.set_aside in CLOSED or c.mode in self.stuck or self.held(c) or not picker.known(same):
                continue
            last = same[-1].level
            level = c.level if c.level is None or last is None else min(c.level, last)
            if self.tid_of(c) in self.on_watch or self.negative_at(c, level):
                continue
            p = picker.predicted(c.p_right, level, same, self.now)
            below = 0 if level is None or c.level is None or level == c.level else -1
            fit.append((p, c.model_copy(update={"level": level}), below))
        return [(c, below) for _, c, below in sorted(fit, key=lambda x: (-x[0], x[1].mode))]


def _night(
    db: Session,
    learner_id: str,
    g: Graph,
    config: Config,
    now: datetime,
    key: str,
    pictures: Callable[[Mapping[str, Any]], bool | None] | None,
    hold: Sequence[str],
) -> _Night:
    """The build's context for one learner: what the engine weighs for them now, less what is stuck or held."""
    from flashtap.engine import madereview, picker, waits  # here: they import this module

    log = store.events(db, learner_id)
    engine = sessions.engine_of(db)
    templates = load_runtime_templates(engine)
    # A ready draft is weighed as a live kind would be, so the pathway, its prerequisites and its voice decide whether
    # this learner may meet it, as they do for any round, but as one that teaches nothing yet (`marks.WEIGHED`). What
    # comes of it is marked on watch.
    on_watch = watching(engine, templates, hold)
    templates = {k: replace(t, status=marks.WEIGHED) if k in on_watch else t for k, t in templates.items()}
    if on_watch and config.live is not None:
        config = config.model_copy(update={"live": [*config.live, *sorted(on_watch - set(config.live))]})
    expanded = {t.key: t for t in expand_candidates(templates)}
    steps = step_counts_of(list(expanded.values()))
    config = config.model_copy(update={"choice_every": 0, "rate_every": 0})  # a set is plain rounds
    k = fold(as_of(log, now), g, told=told_as_of(store.told(db, learner_id), now), step_counts=steps)
    with native_body.use_engine_if_unscoped(lambda: engine):
        # A day's set is no session's first round. `decide` lays that one out a step below the learner's own to warm
        # up (`Past.breather`), which would put the whole set a step low and hide that a top step is known.
        past = replace(past_of(now, [], log, key, now, 0), eased=[True])
        choice = decide(k, past, config, f"{key}:0", now, templates=templates, taste=False)
    # The drafts that wait for a skill first: `aim` may open a kind left for its band, never one not ready yet.
    ready = waits.hold_back(choice.candidates, expanded, on_watch, k)
    weighed, away = aim.placed(ready, expanded, aim.area_bands(expanded, k, area_of), config, area_of)
    night = _Night(
        db=db,
        engine=engine,
        expanded=expanded,
        steps=steps,
        config=config,
        weighed=weighed,
        open=[],
        stuck=[],
        known=[],
        away=away,
        beneath=set(),
        log=log,
        pictures=pictures or _pictures,
        now=now,
        hold=hold,
        on_watch=on_watch,
        history=picker.answers(as_of(log, now)),
        positive_of={},
        found_negative=found_negative(db, templates),
        review_out=madereview.held(db, now),
    )
    positive: dict[str, set[str]] = {}
    for x in weighed:
        if not night.negative_at(x, x.level):
            positive.setdefault(x.skill, set()).add(x.mode)
    night.positive_of = positive
    # Held kinds leave first: one that is held and stuck is not made for the hold, so it is not named as stuck and
    # nothing is made in its place.
    free = [c for c in weighed if not night.held(c) and not night.waits(c)]
    right = {a.mode for a in night.history if a.right}
    started: list[Candidate] = []
    for c in free:
        # A negative kind keeps its own step: an easier one may have too few tiles to be made at all.
        new = night.tid_of(c) in on_watch and c.mode not in right and not night.negative_at(c, c.level)
        if (met := first_met(c, picker.STEP) if new else c) is not None:
            started.append(met)
    free = started
    night.open, night.stuck = without_stuck(free, as_of(log, now), g, now)
    # After the stuck rule: a known kind a stuck one rests on is still made, whether the engine had it open already or
    # the rule brought it in, since it is there to be practised.
    rests = {q for c in free if c.mode in night.stuck for q in g.before.get(c.skill, frozenset[str]())}
    _, night.known = without_known([c for c in night.open if c.skill not in rests], night.history, steps)
    gone = {c.mode for c in night.known}
    night.open = [c for c in night.open if c.mode not in gone]
    night.beneath = {c.mode for c in night.open if c.skill in rests}
    night.away = {m: d for m, d in away.items() if m not in night.beneath}
    return night


def make(
    db: Session,
    learner_id: str,
    g: Graph,
    config: Config,
    now: datetime,
    *,
    factor: int,
    floor: int,
    shares: Mapping[str, float],
    pictures: Callable[[Mapping[str, Any]], bool | None] | None = None,
    hold: Sequence[str] = (),
    quick: bool = False,
    voiced: Callable[[Mapping[str, Any]], list[str]] | None = None,
) -> Made:
    """Make `learner_id`'s next set and commit it. `pictures` says whether every picture a built round draws is
    there, or None when that could not be found out (`ready.answer` on the served shapes by default). `quick` marks
    every new round as made by a quick rebuild (a new learner's first set)."""
    store.get_learner(db, learner_id)
    set_id = uuid.uuid4().hex
    night = _night(db, learner_id, g, config, now, set_id, pictures, hold)
    open_, steps, on_watch = night.open, night.steps, night.on_watch
    n = wanted(night.log, now, factor=factor, floor=floor)
    out = Made(learner_id=learner_id, set_id=set_id, status=GOOD, wanted=n, stuck=night.stuck)
    last = current(db, learner_id)
    source = last.id if last is not None else None  # read now: the set carried rounds must still be in when they move
    old: defaultdict[tuple[str, int | None], list[MadeRound]] = defaultdict(list)
    for row in rounds_of(db, last.id, UNPLAYED) if last is not None else []:
        if not row.quick:  # a quick rebuild's round was played from unreviewed: the night makes it again
            old[(row.mode, row.level)].append(row)
    rng = random.Random(set_id)  # noqa: S311 - a seed for a round, nothing secret
    kept: list[MadeRound] = []
    # Each kept round's marks tonight (on watch, negative, to open with, its place beside the learner's step, which may
    # have moved since it was made), written at the end.
    marked: list[tuple[bool, bool, bool, int]] = []
    fresh: list[MadeRound] = []
    seen: set[str] = set()  # the same round twice in a set is one round
    failed: Counter[tuple[str, int | None]] = Counter()
    had = answered(db, on_watch)
    from flashtap.engine import watch

    # Three weeks on watch with too few answers: the limit of three a night goes.
    lifted = watch.overdue(db, night.engine, now)
    of_template: Counter[str] = Counter()  # rounds on watch in this set, by template

    def attempt(slot: Slot, opener: bool = False) -> None:
        c = slot.cand
        if failed[(c.mode, slot.level)] >= PER_STEP:
            return  # a kind that keeps failing at a step is not built there again tonight
        tid = night.tid_of(c)
        watch, negative = tid in on_watch, night.negative_at(c, slot.level)
        if watch and (
            out.watch >= n // WATCH_SHARE
            or (had[tid] < WATCH_ANSWERS and of_template[tid] >= WATCH_PER and tid not in lifted)
        ):
            return
        if negative and (out.negative >= n // NEGATIVE_SHARE or not night.steady(c)):
            return
        had_ = old[(c.mode, slot.level)]
        # One that was made for the same use first, so a round kept to open with stays one from night to night.
        before = next((r for r in had_ if r.opener == opener), had_[-1] if had_ else None)
        if before is not None:
            had_.remove(before)
        seed = before.seed if before is not None else rng.randrange(SEED_LIMIT)
        try:
            payload, wrong = night.build(slot, seed)
        except Exception as e:  # any failure to build is the kind's: drop the round, name it, carry on with the rest
            out.dropped.setdefault(c.mode, []).append(f"{type(e).__name__}: {e}")
            failed[(c.mode, slot.level)] += 1
            return
        if wrong:
            out.dropped.setdefault(c.mode, []).extend(wrong)
            failed[(c.mode, slot.level)] += 1
            return
        if negative and _tiles(payload) < marks.NEGATIVE_TILES:
            return  # a negative question needs at least three things to choose from; no fault of the kind's
        shown = f"{c.mode}|{slot.level}|{payload!r}"
        if shown in seen:
            return
        if voiced is not None:
            # last, since it costs the most (after the rounds left out for their tiles or as a repeat, which need no
            # clip): every line as one whole clip, there and of a sensible length
            _let_go(db)
            try:
                wrong = voiced(night.spoken(c, payload))
            except Exception as e:  # its lines could not be worked out: the round's fault, not the night's
                wrong = [f"Its voice could not be checked: {type(e).__name__}: {e}"]
            if wrong:
                out.dropped.setdefault(c.mode, []).extend(wrong)
                failed[(c.mode, slot.level)] += 1
                return
        seen.add(shown)
        out.watch += watch
        out.negative += negative
        of_template[tid] += watch
        out.openers += opener
        if before is not None and before.payload == payload:
            kept.append(before)
            marked.append((watch, negative, opener, slot.spread))
            return
        fresh.append(
            night.row(
                slot,
                seed,
                payload,
                set_id,
                learner_id,
                quick=quick,
                watch=watch,
                negative=negative,
                opener=opener,
            )
        )

    # The rounds to open with are made first, so nothing else in the set can take their place: one of each known kind,
    # the likeliest right first, then round again until there are enough.
    wanted_openers = min(OPENERS, n // OPENERS_MOST)
    known = night.openers()
    for c, below in [o for _ in range(wanted_openers) for o in known]:
        if out.openers >= wanted_openers:
            break
        attempt(Slot(c, c.level, below, area_of(c.skill)), opener=True)

    def order(c: Candidate) -> tuple[int, ...]:
        return (-1,) if c.mode in night.beneath else aim.rank(c)  # what a stuck kind rests on comes before all

    tried: Counter[tuple[str, int | None]] = Counter()
    need = n - out.openers
    # Never answered right yet: not made a step harder, unless the set would otherwise be too short to play from.
    # A negative kind's own step may have too few tiles to be made at all, so its harder one is how it is first met.
    unmet = {c.mode for c in open_ if not night.negative_at(c, c.level)} - {a.mode for a in night.history if a.right}
    # Tonight's kinds by the soft edge. Enough is two rounds of each at its own step filling the set, so a few near
    # kinds are not asked over and over while easier ones are open.
    tonight = aim.near(open_, night.away, rng, lambda kinds: kinds * PER_STEP >= need)
    first = plan(tonight, steps, shares, need, order=order, unmet=unmet)
    for slot in first:
        tried[(slot.cand.mode, slot.level)] += 1
        attempt(slot)
    # Rounds were dropped: fill their places from what the plan left out, in the same order of areas and kinds. Then
    # from the kinds left out as known: a set of rounds the learner can do is better than yesterday's again. Last, and
    # only as far as the set needs to be played from, a step harder on kinds never answered right.
    per = 2 * max((n for n in tried.values()), default=PER_STEP)  # twice as many of each as the first pass asked
    # The known kinds may be all there is, and a kind alone has to be able to fill the set.
    passes: list[tuple[int, Sequence[Candidate], int, Container[str]]] = [
        (n, open_, per, unmet),
        (n, night.known, max(per, n), unmet),
        (min(floor, n), open_, per, ()),
    ]
    for enough, more, each, waiting in passes:
        if len(fresh) + len(kept) >= enough:
            continue
        skip = Counter(tried)
        for slot in plan(more, steps, shares, len(more) * len(SPREAD) * each, each, order=order, unmet=waiting):
            key = (slot.cand.mode, slot.level)
            if skip[key] > 0:
                skip[key] -= 1
                continue
            if len(fresh) + len(kept) >= enough:
                break
            tried[key] += 1
            attempt(slot)
    out.made, out.carried = len(fresh), len(kept)
    in_set = {r.mode for r in fresh if not r.opener}
    in_set |= {r.mode for r, (_, _, opener, _) in zip(kept, marked, strict=True) if not opener}
    # What a person put back after a review goes on to the next set though the plan has no place for it: they said it is
    # to be played. Read again here, since one may have been put back while this ran, and under the learner's lock until
    # the set is committed: `putback.restore` takes it too, so a round goes back either before this reads or after the
    # new set is in play, and never into a set that has just stopped being it.
    from flashtap.engine import putback

    back: list[MadeRound] = []
    lock_row(db, models.Learner, learner_id)
    if last is not None:
        ids = {r.id for r in kept}
        for r in rounds_of(db, last.id, UNPLAYED):
            shown = f"{r.mode}|{r.level}|{r.payload!r}"
            if r.id not in ids and shown not in seen and putback.stays(r, now) and not night.on_hold(r):
                seen.add(shown)
                back.append(r)
    # One that was tried to fill the set and failed its checks is named as dropped, with why, and not as left out.
    out.known = sorted(c.mode for c in night.known if c.mode not in in_set and c.mode not in out.dropped)
    playable = out.made + out.carried  # those put back are on top: the set is big enough without them
    if playable < min(floor, n):
        out.status = FAILED
        out.reason = f"Only {playable} of {n} rounds could be made; the set before stays in play."
        db.rollback()
        db.add(
            MadeSet(
                id=set_id, learner_id=learner_id, made_at=now, status=FAILED, counts=out.counts(), reason=out.reason
            )
        )
        db.commit()
        return out
    out.carried += len(back)
    db.add(MadeSet(id=set_id, learner_id=learner_id, made_at=now, status=GOOD, counts=out.counts()))
    db.flush()
    if kept or back:
        # Moved only while they are still where they were read: a build by hand beside the night job may have carried
        # the same rounds into its own set, and taking them from it would leave the newest set short of what it counts.
        moved = db.execute(
            update(MadeRound)
            .where(
                MadeRound.id.in_([r.id for r in (*kept, *back)]),
                MadeRound.set_id == source,
                MadeRound.state == UNPLAYED,
            )
            .values(set_id=set_id)
            .execution_options(synchronize_session=False)
        )
        if cast("CursorResult[Any]", moved).rowcount != len(kept) + len(back):
            raise RuntimeError("another build carried this learner's rounds while this one ran")
        for row, marks_ in zip(kept, marked, strict=True):
            row.watch, row.negative, row.opener, row.spread = marks_
    db.add_all(fresh)
    db.flush()
    if last is not None:
        # What was not carried goes: the learner's step moved, or the round no longer builds as it did. Played and
        # withdrawn rounds keep their rows, which the log points to.
        for row in rounds_of(db, last.id, UNPLAYED):
            db.delete(row)
    from flashtap.engine import madereview  # here: it imports this module

    madereview.choose(db, set_id)  # which of them strata-agent reviews before play
    # A template in a set on watch for the first time: its three weeks start here, kept with the set itself.
    watch.note_entered(db, now, commit=False)
    db.commit()
    return out


def _pictures(payload: Mapping[str, Any]) -> bool | None:
    from flashtap.mechanics import Round
    from flashtap.templates.runtime import TemplateRoundOut

    if (r := payload.get("round")) is not None:
        return ready.answer(Round.model_validate(r))
    return ready.answer(TemplateRoundOut.model_validate(payload["template_round"]))


def make_all(
    db: Session,
    g: Graph,
    config: Config,
    now: datetime,
    *,
    factor: int,
    floor: int,
    shares: Mapping[str, float],
    only: Sequence[str] | None = None,
    hold: Sequence[str] = (),
    voiced: Callable[[Mapping[str, Any]], list[str]] | None = None,
) -> list[Made]:
    """A set for every learner who is due one (or for `only`). One learner's failure does not stop the others: whatever
    goes wrong for one (their log, a template, the engine's choice) is that learner's failed night, recorded where it
    can be, and the set they had stays."""
    out: list[Made] = []
    for lid in only if only is not None else due(db, now):
        try:
            out.append(
                make(db, lid, g, config, now, factor=factor, floor=floor, shares=shares, hold=hold, voiced=voiced)
            )
        except Exception as e:
            db.rollback()
            failed = Made(lid, uuid.uuid4().hex, FAILED, 0, reason=because("The set could not be made", e))
            try:
                db.add(
                    MadeSet(
                        id=failed.set_id,
                        learner_id=lid,
                        made_at=now,
                        status=FAILED,
                        counts=failed.counts(),
                        reason=failed.reason,
                    )
                )
                db.commit()
            except Exception:
                db.rollback()
            out.append(failed)
    return out


def named(row: MadeRound | Candidate, names: Sequence[str]) -> bool:
    """Whether `row` is of a kind in `names`: by the candidate's key, or by the template it is made from."""
    return row.mode in names or (row.template_id is not None and row.template_id in names)


def withdraw(db: Session, learner_id: str, names: Sequence[str]) -> Made:
    """The withdraw size: the named kinds leave the set in play at once. Their unplayed rounds are removed; a played
    one keeps its row, which its decision points to, and is never picked again, even when the set goes round.
    Nothing is made."""
    if not names:
        raise ValueError("Name the templates to withdraw.")
    store.get_learner(db, learner_id)  # an unknown learner fails, as it does in the other sizes
    cur = current(db, learner_id)
    out = Made(learner_id, cur.id if cur is not None else "", GOOD, 0, size=WITHDRAW)
    if cur is None:
        return out
    for row in rounds_of(db, cur.id):
        if not named(row, names) or row.state == WITHDRAWN:
            continue
        # Removed only while it is still unplayed: one picked since it was read has a decision that points to it, so
        # it keeps its row and is marked instead.
        if row.state != UNPLAYED or not _take(db, row):
            db.execute(
                update(MadeRound)
                .where(MadeRound.id == row.id)
                .values(state=WITHDRAWN)
                .execution_options(synchronize_session=False)
            )
        out.withdrawn += 1
    db.commit()
    return out


def quick(
    db: Session,
    learner_id: str,
    g: Graph,
    config: Config,
    now: datetime,
    *,
    names: Sequence[str] = (),
    factor: int,
    floor: int,
    shares: Mapping[str, float],
    pictures: Callable[[Mapping[str, Any]], bool | None] | None = None,
    hold: Sequence[str] = (),
    voiced: Callable[[Mapping[str, Any]], list[str]] | None = None,
) -> Made:
    """The quick size: every unplayed round of the set in play (or only the named kinds') is built again as it was
    made. One that builds the same and still passes the checks stays. One that does not (its template, a picture or
    a line changed) is made again with a fresh seed, checked, and put in its place in the same set, marked `quick`;
    with nothing that passes, it goes, as does a round of a kind now held, stuck or not played. A named kind the set holds no unplayed round of gets rounds at the learner's
    step. Played rounds are not touched, and everything lands in one commit, so play carries on through it. A learner
    with no set gets a whole first one."""
    store.get_learner(db, learner_id)
    cur = current(db, learner_id)
    if cur is None:
        out = make(
            db,
            learner_id,
            g,
            config,
            now,
            factor=factor,
            floor=floor,
            shares=shares,
            pictures=pictures,
            hold=hold,
            quick=True,
            voiced=voiced,
        )
        out.size = QUICK
        return out
    night = _night(db, learner_id, g, config, now, f"{cur.id}:quick:{now.isoformat()}", pictures, hold)
    from flashtap.engine import putback  # here: it imports this module

    playable = {
        c.mode: c
        for c in night.weighed
        if c.set_aside not in CLOSED and c.mode not in night.stuck and not night.held(c)
    }
    out = Made(learner_id, cur.id, GOOD, 0, stuck=night.stuck, size=QUICK)
    rng = random.Random(f"{cur.id}:{now.isoformat()}")  # noqa: S311 - a seed for a round, nothing secret
    rows = rounds_of(db, cur.id, UNPLAYED)
    seen = {f"{r.mode}|{r.level}|{r.payload!r}" for r in rows}
    fresh: list[tuple[MadeRound | None, MadeRound]] = []  # (the round it takes the place of, the new round)
    gone: list[MadeRound] = []

    def again(
        slot: Slot, first: int | None, was: dict[str, Any] | None = None, negative: bool = False
    ) -> tuple[int, dict[str, Any]] | None:
        """A round of `slot` that passes: with seed `first` where it has one, then with fresh ones. `was` is the
        round it takes the place of: only a round that comes out as it was may be one the set already holds. A
        `negative` round needs its three tiles."""
        why: list[str] = []
        for seed in [*([first] if first is not None else []), *(rng.randrange(SEED_LIMIT) for _ in range(AGAIN_TRIES))]:
            try:
                payload, wrong = night.build(slot, seed)
            except Exception as e:
                why = [f"{type(e).__name__}: {e}"]
                continue
            shown = f"{slot.cand.mode}|{slot.level}|{payload!r}"
            if wrong:
                why = wrong
                continue
            if negative and _tiles(payload) < marks.NEGATIVE_TILES:
                why = ["A negative round needs three tiles or more."]
                continue
            if shown in seen and payload != was:
                continue
            if voiced is not None and payload != was:
                # Last, as in `make`, since it costs the most: no clip is made for a round that is not kept. A round
                # that comes out as it was keeps the clips the night checked; a new one has its own checked.
                _let_go(db)
                try:
                    wrong = voiced(night.spoken(slot.cand, payload))
                except Exception as e:
                    wrong = [f"Its voice could not be checked: {type(e).__name__}: {e}"]
                if wrong:
                    why = wrong
                    continue
            seen.add(shown)
            return seed, payload
        if why:
            out.dropped.setdefault(slot.cand.mode, []).extend(why)
        return None

    for row in rows:
        if names and not named(row, names):
            continue
        c = playable.get(row.mode)
        if c is None and putback.stays(row, now) and not night.on_hold(row):
            out.carried += 1  # its kind may sit out for another round's fault; play still asks if it may be played
            continue
        if c is None:
            out.dropped.setdefault(row.mode, []).append("It is not played now.")
            gone.append(row)
            continue
        slot = Slot(c, row.level, row.spread, row.area)
        got = again(slot, row.seed, row.payload, row.negative)
        if got is None:
            gone.append(row)
        elif got[1] == row.payload:
            out.carried += 1
        else:
            new = night.row(
                slot,
                got[0],
                got[1],
                cur.id,
                learner_id,
                quick=True,
                watch=row.watch,
                negative=row.negative,
                opener=row.opener,
            )
            fresh.append((row, new))
    if names:
        held = {r.mode for r in rows if not r.opener}  # one kept to open with is not one to play today
        # A kind left out as known is made when it is asked for by name.
        wanted_ = [c for c in [*night.open, *night.known] if named(c, names) and c.mode not in held]
        # Every named kind gets its rounds at the learner's step: the shares by area are for a whole set, and would
        # leave out a named kind of an area with no share.
        for slot in [Slot(c, c.level, 0, area_of(c.skill)) for c in wanted_ for _ in range(PER_STEP)]:
            c = slot.cand
            negative = night.negative_at(c, slot.level)
            if (negative and not night.steady(c)) or (got := again(slot, None, None, negative)) is None:
                continue
            watch = night.tid_of(c) in night.on_watch
            made_ = night.row(slot, got[0], got[1], cur.id, learner_id, quick=True, watch=watch, negative=negative)
            fresh.append((None, made_))
    for before, row in fresh:
        # Only while the old round is still unplayed: one picked while this ran was shown, and stays as it was shown.
        if before is None or _take(db, before):
            db.add(row)
            out.made += 1
    for row in gone:
        _take(db, row)
    db.commit()
    return out


def _take(db: Session, row: MadeRound) -> bool:
    took = db.execute(
        delete(MadeRound)
        # still in the set it was read from: a night job running beside this may have carried it to a newer one
        .where(MadeRound.id == row.id, MadeRound.set_id == row.set_id, MadeRound.state == UNPLAYED)
        .execution_options(synchronize_session=False)
    )
    return cast("CursorResult[Any]", took).rowcount == 1


def rebuild(
    db: Session,
    g: Graph,
    config: Config,
    now: datetime,
    size: str,
    *,
    names: Sequence[str] = (),
    only: Sequence[str] | None = None,
    factor: int,
    floor: int,
    shares: Mapping[str, float],
    hold: Sequence[str] = (),
    voiced: Callable[[Mapping[str, Any]], list[str]] | None = None,
) -> list[Made]:
    """The job by hand in one of three sizes (`SIZES`), for `only` or for everyone it applies to: withdraw and quick
    for every learner, full for every learner who is due a set. A rebuild that fails for a learner leaves their set
    as it was and says why."""
    if size not in SIZES:
        raise ValueError(f"A rebuild is one of {', '.join(SIZES)}, not {size!r}.")
    if size == WITHDRAW and not names:
        raise ValueError("Name the templates to withdraw.")
    if size == FULL:
        return make_all(
            db, g, config, now, factor=factor, floor=floor, shares=shares, only=only, hold=hold, voiced=voiced
        )
    out: list[Made] = []
    for lid in only if only is not None else [x.id for x in store.list_learners(db)]:
        try:
            if size == WITHDRAW:
                out.append(withdraw(db, lid, names))
            else:
                out.append(
                    quick(
                        db,
                        lid,
                        g,
                        config,
                        now,
                        names=names,
                        factor=factor,
                        floor=floor,
                        shares=shares,
                        hold=hold,
                        voiced=voiced,
                    )
                )
        except Exception as e:
            db.rollback()
            why = because(f"The {size} rebuild failed and the set stays as it was", e)
            out.append(Made(lid, "", FAILED, 0, reason=why, size=size))
    return out

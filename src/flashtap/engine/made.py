"""Tomorrow's rounds, made overnight (learning-research `design/flashtap-way-forward.md`, phase 2 "The night job").

The owner, 2026-12-31: Flashtap makes each learner's next day of rounds at night, about twice the busiest day, and a
picker of its own chooses among them during play, so nothing is built while a child waits. This module is the first
part: the set and its rounds (`learners.models.MadeSet`, `MadeRound`), the job that makes them, and the checks every
round passes. Nothing plays from a set yet; `docs/night-job.md` says what is built and what is still to come.

What a night does for one learner (`make`):

1. **How many** (`wanted`): `made_factor` times the most rounds they answered in one day (04:00 to 04:00) over the
   last 30 days, and never fewer than `made_floor`.
2. **Which rounds**: the kinds and steps the present engine would weigh for them now (`policy.decide`'s candidates
   that are not set aside), so the pathway, live status and steps are read from one place. The plan's own rule (ready
   drafts on watch, bands by area) replaces this when the picker does.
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
9. **Stuck** (`without_stuck`): a kind the picker's rule calls stuck is not made, and the kinds on the skills it
   rests on are made in its place.

The same work by hand, in three sizes (`rebuild`): **withdraw** takes named kinds out of the set in play, **quick**
makes again only the rounds that no longer build as they were stored (or the named kinds'), and **full** is the night
job. A new learner's first set is the quick size, which for a learner with no set makes a whole one.
"""

import math
import random
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, delete, select, update
from sqlalchemy.orm import Session

from flashtap.engine import sessions
from flashtap.engine.model import Graph, fold
from flashtap.engine.policy import CLOSED, Candidate, Config, decide
from flashtap.engine.replay import as_of, past_of
from flashtap.engine.template_policy import step_counts_of
from flashtap.learners import store
from flashtap.learners.evidence import told_as_of
from flashtap.learners.models import MadeRound, MadeSet, utc
from flashtap.learners.store import Event
from flashtap.pictures import ready
from flashtap.templates import native_body
from flashtap.templates.runtime import expand_candidates, load_runtime_templates

GOOD, FAILED = "good", "failed"
UNPLAYED, PLAYED, WITHDRAWN = "unplayed", "played", "withdrawn"

DAY_STARTS = 4  # local hour: a day runs 04:00 to 04:00, so a late evening counts with its own day
BUSIEST_OVER = timedelta(days=30)
PLAYED_WITHIN = timedelta(days=14)  # a learner away longer gets no new set; the one they have stays
SPREAD = (0, -1, 1)  # the learner's step first, then one easier, then one harder
PER_STEP = 2  # rounds of one kind at one step, at most: more of a kind is the same question again
SEED_LIMIT = 2**31
WITHDRAW, QUICK, FULL = "withdraw", "quick", "full"
SIZES = (WITHDRAW, QUICK, FULL)
AGAIN_TRIES = 3  # fresh seeds a quick rebuild gives a round that no longer builds as it was stored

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
    cands: Sequence[Candidate], steps: Mapping[str, int], shares: Mapping[str, float], n: int, per: int | None = None
) -> list[Slot]:
    """The `n` rounds to make from the open candidates: each area's share, the best candidates of an area first, a
    kind's own step before the steps beside it. `per` is the most rounds of one kind at one step: `PER_STEP`, or as
    many as it takes for a learner with few kinds open to have a full set. Fewer than `n` when they cannot fill it."""
    laid: list[tuple[Candidate, list[tuple[int | None, int]]]] = []
    for c in sorted(cands, key=lambda c: (-c.utility, c.mode)):
        levels: list[tuple[int | None, int]] = [(c.level, 0)]
        if c.level is not None:
            top = steps.get(c.mode)
            levels += [(c.level + d, d) for d in SPREAD[1:] if c.level + d >= 0 and (top is None or c.level + d < top)]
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
    stuck: list[str] = field(default_factory=list[str])  # kinds left out as stuck (`picker.stuck`)
    withdrawn: int = 0  # rounds a rebuild by hand took out of the set
    size: str = FULL

    def counts(self) -> dict[str, int]:
        return {
            "wanted": self.wanted,
            "made": self.made,
            "carried": self.carried,
            "dropped": sum(len(v) for v in self.dropped.values()),
            "stuck": len(self.stuck),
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


def due(db: Session, now: datetime) -> list[str]:
    """The learners to make a set for: played in the last 14 days, or with no good set yet."""
    have = set(db.scalars(select(MadeSet.learner_id).where(MadeSet.status == GOOD)))
    return [
        x.id
        for x in store.list_learners(db)
        if x.id not in have or (x.last_played is not None and now - utc(x.last_played) <= PLAYED_WITHIN)
    ]


def _payload(db: Session, slot: Slot, choices: int, seed: int, config: Config) -> dict[str, Any]:
    c = slot.cand
    r, tr = sessions.build_round(
        db, c.mode, choices, seed, None, None, slot.level, config, c.template_id, c.target_skill
    )
    if r is not None:
        return {"round": r.model_dump(mode="json")}
    if tr is None:
        raise ValueError(f"{c.mode} built no round")
    return {"template_round": tr.model_dump(mode="json")}


def _facts(payload: Mapping[str, Any]) -> tuple[int, int, int | None]:
    """The version, choices and step a built round reports."""
    if (r := payload.get("round")) is not None:
        return r["version"], r["choices"], r["level"]
    tr = payload["template_round"]
    return tr["template_version"], tr["choices"], tr["level"]


def without_stuck(
    cands: Sequence[Candidate], log: Sequence[Event], g: Graph, now: datetime
) -> tuple[list[Candidate], list[str]]:
    """The candidates a set is made from, and the kinds left out as stuck. A stuck kind (the picker's rule: 12 first
    answers at its lowest step in a fortnight, no better than a lucky tap) is not made, since the picker would not
    play it for a week. The kinds on the skills it rests on are made in its place: those the engine had only spaced
    out join the plan, and each is weighed at least as the stuck kind was, so its rounds take the places left."""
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
        if c.skill in lift and c.set_aside not in CLOSED:
            out.append(c.model_copy(update={"utility": max(c.utility, lift[c.skill]), "set_aside": None}))
        elif c.set_aside is None:
            out.append(c)
    return out, sorted(names)


@dataclass
class _Night:
    """What every round of one learner's build reads: the engine, the templates and the candidates."""

    db: Session
    engine: Any
    expanded: Mapping[str, Any]
    steps: Mapping[str, int]
    config: Config
    open: list[Candidate]
    stuck: list[str]
    log: Sequence[Event]
    pictures: Callable[[Mapping[str, Any]], bool | None]

    def build(self, slot: Slot, seed: int) -> tuple[dict[str, Any], list[str]]:
        """The round of `slot` with `seed`, and what is wrong with it (empty when it may be played). Raises when it
        does not build at all."""
        c = slot.cand
        with native_body.use_engine_if_unscoped(lambda: self.engine):
            tpl = self.expanded.get(c.mode)
            # a step lays out its own number of tiles, as a decision of the engine's does
            laid = tpl.step_choices(slot.level, self.config.choices) if tpl is not None else self.config.choices
            payload = _payload(self.db, slot, laid, seed, self.config)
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
        self, slot: Slot, seed: int, payload: dict[str, Any], set_id: str, learner_id: str, quick: bool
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
            quick=quick,
        )


def _night(
    db: Session,
    learner_id: str,
    g: Graph,
    config: Config,
    now: datetime,
    key: str,
    pictures: Callable[[Mapping[str, Any]], bool | None] | None,
) -> tuple[_Night, list[Candidate]]:
    """The build's context, and every candidate the engine weighed (set aside or not)."""
    log = store.events(db, learner_id)
    engine = sessions.engine_of(db)
    templates = load_runtime_templates(engine)
    expanded = {t.key: t for t in expand_candidates(templates)}
    steps = step_counts_of(list(expanded.values()))
    config = config.model_copy(update={"choice_every": 0, "rate_every": 0})  # a set is plain rounds
    k = fold(as_of(log, now), g, told=told_as_of(store.told(db, learner_id), now), step_counts=steps)
    with native_body.use_engine_if_unscoped(lambda: engine):
        choice = decide(k, past_of(now, [], log, key, now, 0), config, f"{key}:0", now, templates=templates)
    open_, stuck = without_stuck(choice.candidates, log, g, now)
    return _Night(db, engine, expanded, steps, config, open_, stuck, log, pictures or _pictures), choice.candidates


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
    quick: bool = False,
) -> Made:
    """Make `learner_id`'s next set and commit it. `pictures` says whether every picture a built round draws is
    there, or None when that could not be found out (`ready.answer` on the served shapes by default). `quick` marks
    every new round as made by a quick rebuild (a new learner's first set)."""
    store.get_learner(db, learner_id)
    set_id = uuid.uuid4().hex
    night, _ = _night(db, learner_id, g, config, now, set_id, pictures)
    open_, steps = night.open, night.steps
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
    fresh: list[MadeRound] = []
    seen: set[str] = set()  # the same round twice in a set is one round
    failed: Counter[tuple[str, int | None]] = Counter()

    def attempt(slot: Slot) -> None:
        c = slot.cand
        if failed[(c.mode, slot.level)] >= PER_STEP:
            return  # a kind that keeps failing at a step is not built there again tonight
        before = old[(c.mode, slot.level)].pop() if old[(c.mode, slot.level)] else None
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
        shown = f"{c.mode}|{slot.level}|{payload!r}"
        if shown in seen:
            return
        seen.add(shown)
        if before is not None and before.payload == payload:
            kept.append(before)
            return
        fresh.append(night.row(slot, seed, payload, set_id, learner_id, quick))

    tried: Counter[tuple[str, int | None]] = Counter()
    first = plan(open_, steps, shares, n)
    for slot in first:
        tried[(slot.cand.mode, slot.level)] += 1
        attempt(slot)
    if len(fresh) + len(kept) < n:
        # Rounds were dropped: fill their places from what the plan left out, in the same order of areas and kinds.
        skip = Counter(tried)
        per = 2 * max((n for n in tried.values()), default=PER_STEP)  # twice as many of each as the first pass asked
        for slot in plan(open_, steps, shares, len(open_) * len(SPREAD) * per, per):
            key = (slot.cand.mode, slot.level)
            if skip[key] > 0:
                skip[key] -= 1
                continue
            if len(fresh) + len(kept) >= n:
                break
            attempt(slot)
    out.made, out.carried = len(fresh), len(kept)
    playable = out.made + out.carried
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
    db.add(MadeSet(id=set_id, learner_id=learner_id, made_at=now, status=GOOD, counts=out.counts()))
    db.flush()
    if kept:
        # Moved only while they are still where they were read: a build by hand beside the night job may have carried
        # the same rounds into its own set, and taking them from it would leave the newest set short of what it counts.
        moved = db.execute(
            update(MadeRound)
            .where(MadeRound.id.in_([r.id for r in kept]), MadeRound.set_id == source, MadeRound.state == UNPLAYED)
            .values(set_id=set_id)
            .execution_options(synchronize_session=False)
        )
        if cast("CursorResult[Any]", moved).rowcount != len(kept):
            raise RuntimeError("another build carried this learner's rounds while this one ran")
    db.add_all(fresh)
    db.flush()
    if last is not None:
        # What was not carried goes: the learner's step moved, or the round no longer builds as it did. Played and
        # withdrawn rounds keep their rows, which the log points to.
        for row in rounds_of(db, last.id, UNPLAYED):
            db.delete(row)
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
) -> list[Made]:
    """A set for every learner who is due one (or for `only`). One learner's failure does not stop the others: whatever
    goes wrong for one (their log, a template, the engine's choice) is that learner's failed night, recorded where it
    can be, and the set they had stays."""
    out: list[Made] = []
    for lid in only if only is not None else due(db, now):
        try:
            out.append(make(db, lid, g, config, now, factor=factor, floor=floor, shares=shares))
        except Exception as e:
            db.rollback()
            failed = Made(
                lid, uuid.uuid4().hex, FAILED, 0, reason=f"The set could not be made: {type(e).__name__}: {e}"
            )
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
    cur = current(db, learner_id)
    out = Made(learner_id, cur.id if cur is not None else "", GOOD, 0, size=WITHDRAW)
    if cur is None:
        return out
    for row in rounds_of(db, cur.id):
        if not named(row, names) or row.state == WITHDRAWN:
            continue
        if row.state == UNPLAYED:
            db.delete(row)
        else:
            row.state = WITHDRAWN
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
) -> Made:
    """The quick size: every unplayed round of the set in play (or only the named kinds') is built again as it was
    made. One that builds the same and still passes the checks stays. One that does not (its template, a picture or
    a line changed) is made again with a fresh seed, checked, and put in its place in the same set, marked `quick`;
    with nothing that passes, it goes. A named kind the set holds no unplayed round of gets rounds at the learner's
    step. Played rounds are not touched, and everything lands in one commit, so play carries on through it. A learner
    with no set gets a whole first one."""
    store.get_learner(db, learner_id)
    cur = current(db, learner_id)
    if cur is None:
        out = make(
            db, learner_id, g, config, now, factor=factor, floor=floor, shares=shares, pictures=pictures, quick=True
        )
        out.size = QUICK
        return out
    night, weighed = _night(db, learner_id, g, config, now, f"{cur.id}:quick:{now.isoformat()}", pictures)
    playable = {c.mode: c for c in weighed if c.set_aside not in CLOSED and c.mode not in night.stuck}
    out = Made(learner_id, cur.id, GOOD, 0, stuck=night.stuck, size=QUICK)
    rng = random.Random(f"{cur.id}:{now.isoformat()}")  # noqa: S311 - a seed for a round, nothing secret
    rows = rounds_of(db, cur.id, UNPLAYED)
    seen = {f"{r.mode}|{r.level}|{r.payload!r}" for r in rows}
    fresh: list[tuple[MadeRound | None, MadeRound]] = []  # (the round it takes the place of, the new round)
    gone: list[MadeRound] = []

    def again(slot: Slot, first: int | None) -> tuple[int, dict[str, Any]] | None:
        """A round of `slot` that passes: with seed `first` where it has one, then with fresh ones."""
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
            elif seed == first or shown not in seen:
                seen.add(shown)
                return seed, payload
        if why:
            out.dropped.setdefault(slot.cand.mode, []).extend(why)
        return None

    for row in rows:
        if names and not named(row, names):
            continue
        c = playable.get(row.mode)
        if c is None:
            out.dropped.setdefault(row.mode, []).append("It is not played now.")
            gone.append(row)
            continue
        slot = Slot(c, row.level, row.spread, row.area)
        got = again(slot, row.seed)
        if got is None:
            gone.append(row)
        elif got[1] == row.payload:
            out.carried += 1
        else:
            fresh.append((row, night.row(slot, got[0], got[1], cur.id, learner_id, True)))
    if names:
        held = {r.mode for r in rows}
        new = [c for c in night.open if named(c, names) and c.mode not in held]
        for slot in plan(new, night.steps, shares, PER_STEP * len(new), PER_STEP):
            if slot.spread == 0 and (got := again(slot, None)) is not None:
                fresh.append((None, night.row(slot, got[0], got[1], cur.id, learner_id, True)))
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
        .where(MadeRound.id == row.id, MadeRound.state == UNPLAYED)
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
) -> list[Made]:
    """The job by hand in one of three sizes (`SIZES`), for `only` or for everyone it applies to: withdraw and quick
    for every learner, full for every learner who is due a set. A rebuild that fails for a learner leaves their set
    as it was and says why."""
    if size not in SIZES:
        raise ValueError(f"A rebuild is one of {', '.join(SIZES)}, not {size!r}.")
    if size == WITHDRAW and not names:
        raise ValueError("Name the templates to withdraw.")
    if size == FULL:
        return make_all(db, g, config, now, factor=factor, floor=floor, shares=shares, only=only)
    out: list[Made] = []
    for lid in only if only is not None else [x.id for x in store.list_learners(db)]:
        try:
            if size == WITHDRAW:
                out.append(withdraw(db, lid, names))
            else:
                out.append(quick(db, lid, g, config, now, names=names, factor=factor, floor=floor, shares=shares))
        except Exception as e:
            db.rollback()
            why = f"The {size} rebuild failed and the set stays as it was: {type(e).__name__}: {e}"
            out.append(Made(lid, "", FAILED, 0, reason=why, size=size))
    return out

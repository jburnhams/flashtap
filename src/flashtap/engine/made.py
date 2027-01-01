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
"""

import math
import random
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from flashtap.engine import marks, sessions
from flashtap.engine.model import Graph, fold
from flashtap.engine.policy import Candidate, Config, decide
from flashtap.engine.replay import as_of, past_of
from flashtap.engine.template_policy import step_counts_of
from flashtap.learners import models, store
from flashtap.learners.evidence import told_as_of
from flashtap.learners.models import Attempt, MadeRound, MadeSet, utc
from flashtap.learners.store import Event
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
SPREAD = (0, -1, 1)  # the learner's step first, then one easier, then one harder
PER_STEP = 2  # rounds of one kind at one step, at most: more of a kind is the same question again
SEED_LIMIT = 2**31
WATCH_SHARE = 5  # rounds on watch are at most one in this many of a set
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
    watch: int = 0  # rounds on watch in the set
    negative: int = 0

    def counts(self) -> dict[str, int]:
        return {
            "wanted": self.wanted,
            "made": self.made,
            "carried": self.carried,
            "dropped": sum(len(v) for v in self.dropped.values()),
            "watch": self.watch,
            "negative": self.negative,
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


def watching(engine: Engine, templates: Mapping[str, RuntimeTemplate], hold: Sequence[str]) -> set[str]:
    """The templates that may be made on watch: never live, no built-in kind, their latest review clean
    (`marks.ready`), and not on the hold list."""
    from strata_python.templates.store import TemplateStore

    from flashtap.engine import watch  # here: it reads the picker, which imports this module
    from flashtap.rounds import Mode

    store_ = TemplateStore(engine, models.TEMPLATES)
    rows = {r.id: r for r in store_.list_templates()}
    with Session(engine) as s:
        pulled = watch.pulled_at(s)
    out: set[str] = set()
    for tid, tpl in templates.items():
        row = rows.get(tid)
        if row is None or row.status not in marks.NEVER_LIVE or row.live_version is not None:
            continue
        if tid in Mode._value2member_map_ or marks.held(hold, tid, tid, tpl.spec.generator.ref):
            continue
        if pulled.get(tid, 0) >= row.latest_version:
            continue  # pulled by play or by a grown-up: not again until a repaired version is reviewed
        version = store_.get_version(tid, row.latest_version)
        if version is not None and marks.ready(row.status, row.live_version, version.review_summary):
            out.add(tid)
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
    voiced: Callable[[Mapping[str, Any]], list[str]] | None = None,
) -> Made:
    """Make `learner_id`'s next set and commit it. `pictures` says whether every picture a built round draws is
    there, or None when that could not be found out (`ready.answer` on the served shapes by default)."""
    store.get_learner(db, learner_id)
    log = store.events(db, learner_id)
    engine = sessions.engine_of(db)
    templates = load_runtime_templates(engine)
    # A ready draft is weighed as a live kind would be, so the pathway, its prerequisites and its voice decide whether
    # this learner may meet it, as they do for any round. What comes of it is marked on watch.
    on_watch = watching(engine, templates, hold)
    templates = {k: replace(t, status="live") if k in on_watch else t for k, t in templates.items()}
    if on_watch and config.live is not None:
        config = config.model_copy(update={"live": [*config.live, *sorted(on_watch - set(config.live))]})
    expanded = {t.key: t for t in expand_candidates(templates)}
    steps = step_counts_of(list(expanded.values()))
    set_id = uuid.uuid4().hex
    config = config.model_copy(update={"choice_every": 0, "rate_every": 0})  # a set is plain rounds
    k = fold(as_of(log, now), g, told=told_as_of(store.told(db, learner_id), now), step_counts=steps)
    with native_body.use_engine_if_unscoped(lambda: engine):
        choice = decide(k, past_of(now, [], log, set_id, now, 0), config, f"{set_id}:0", now, templates=templates)
    # A template a review found a major fault in last night sits this night out (`madereview.held`).
    from flashtap.engine import madereview  # here: it imports this module

    out_tonight = madereview.held(db, now)

    def tid_of(c: Candidate) -> str:
        return c.template_id or split_candidate_key(c.mode)[0]

    def generator_of(c: Candidate) -> str | None:
        tpl = expanded.get(c.mode)
        return tpl.spec.generator.ref if tpl is not None else None

    def negative_at(c: Candidate, level: int | None) -> bool:
        tpl = expanded.get(c.mode)
        return marks.negative(c.mode, level, tpl.spec.extensions if tpl is not None else None)

    open_ = [
        c
        for c in choice.candidates
        if c.set_aside is None
        and not marks.held(hold, c.mode, c.template_id, generator_of(c))
        and (c.template_id or c.mode) not in out_tonight
    ]
    n = wanted(log, now, factor=factor, floor=floor)
    out = Made(learner_id=learner_id, set_id=set_id, status=GOOD, wanted=n)
    last = current(db, learner_id)
    source = last.id if last is not None else None  # read now: the set carried rounds must still be in when they move
    old: defaultdict[tuple[str, int | None], list[MadeRound]] = defaultdict(list)
    for row in rounds_of(db, last.id, UNPLAYED) if last is not None else []:
        old[(row.mode, row.level)].append(row)
    rng = random.Random(set_id)  # noqa: S311 - a seed for a round, nothing secret
    kept: list[MadeRound] = []
    fresh: list[MadeRound] = []
    seen: set[str] = set()  # the same round twice in a set is one round
    failed: Counter[tuple[str, int | None]] = Counter()
    had = answered(db, on_watch)
    from flashtap.engine import watch

    lifted = watch.overdue(
        db, engine, now
    )  # three weeks on watch with too few answers: the limit of three a night goes
    of_template: Counter[str] = Counter()  # rounds on watch in this set, by template
    positive_of: dict[str, set[str]] = {}  # skill -> the kinds that ask it as a positive question
    for x in choice.candidates:
        if not negative_at(x, x.level):
            positive_of.setdefault(x.skill, set()).add(x.mode)
    from flashtap.engine import picker  # here: the picker imports this module

    history = picker.answers(as_of(log, now))

    def attempt(slot: Slot) -> None:
        c = slot.cand
        if failed[(c.mode, slot.level)] >= PER_STEP:
            return  # a kind that keeps failing at a step is not built there again tonight
        tid = tid_of(c)
        watch, negative = tid in on_watch, negative_at(c, slot.level)
        if watch and (
            out.watch >= n // WATCH_SHARE
            or (had[tid] < WATCH_ANSWERS and of_template[tid] >= WATCH_PER and tid not in lifted)
        ):
            return
        if negative and (
            out.negative >= n // NEGATIVE_SHARE or not steady_from(positive_of.get(c.skill, set()), history)
        ):
            return
        before = old[(c.mode, slot.level)].pop() if old[(c.mode, slot.level)] else None
        seed = before.seed if before is not None else rng.randrange(SEED_LIMIT)
        try:
            with native_body.use_engine_if_unscoped(lambda: engine):
                tpl = expanded.get(c.mode)
                # a step lays out its own number of tiles, as a decision of the engine's does
                laid = tpl.step_choices(slot.level, config.choices) if tpl is not None else config.choices
                payload = _payload(db, slot, laid, seed, config)
        except Exception as e:  # any failure to build is the kind's: drop the round, name it, carry on with the rest
            out.dropped.setdefault(c.mode, []).append(f"{type(e).__name__}: {e}")
            failed[(c.mode, slot.level)] += 1
            return
        version, choices, level = _facts(payload)
        wrong = problems(payload)
        if level != slot.level:
            wrong.append(f"It was built at step {level}, not {slot.level}.")
        if not wrong and (there := (pictures or _pictures)(payload)) is not True:
            # Not known is not there: play may show such a round, since the board can still draw, but a set is kept.
            wrong.append(
                "A picture it draws is missing."
                if there is False
                else "strata-etch did not say its pictures are there."
            )
        if wrong:
            out.dropped.setdefault(c.mode, []).extend(wrong)
            failed[(c.mode, slot.level)] += 1
            return
        if negative and _tiles(payload) < marks.NEGATIVE_TILES:
            return  # a negative question needs at least three things to choose from; no fault of the kind's
        shown = f"{c.mode}|{level}|{payload!r}"
        if shown in seen:
            return
        if voiced is not None:
            # last, since it costs the most (after the rounds left out for their tiles or as a repeat, which need no
            # clip): every line as one whole clip, there, of a sensible length and heard back
            try:
                wrong = voiced(payload)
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
        if before is not None and before.payload == payload:
            before.watch, before.negative = watch, negative  # as it is marked tonight
            kept.append(before)
            return
        fresh.append(
            MadeRound(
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
            )
        )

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

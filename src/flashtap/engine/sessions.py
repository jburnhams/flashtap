"""The engine's sessions on the learner records (spec §15): start one, ask for its next decision, replay a learner's.

`POST /api/v1/sessions` starts a session with a snapshot of the settings it will run with. `POST .../next {seq}` asks
for decision number `seq` (0, 1, 2 ...): the first time it is made, logged and returned; asked again (a retry after a
lost answer, a reload) the logged one comes back unchanged, so a decision is never made twice and its round is never
swapped for another. Asking past the next number is refused, as is asking after the session has ended.

A decision is made from the learner's whole log as the server has it (`replay.as_of` at the decision's time, the same
function a replay uses), the grown-ups' overrides standing then and the learner's preferences then (their ratings and
earlier picks), so remaking it later from the log gives the same choice.

A choice between two activities (`Action.CHOICE`) is answered by the learner: `POST .../decisions/{seq}/pick {offer}`
records which, once (the same pick again is acknowledged, another refused), and only while it is still the session's
latest decision, so the next decision and a replay of it see the same pick. The round played is then the picked offer.
"""

import logging
import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Self

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import Engine, exists, func, or_, select
from sqlalchemy.orm import Session

from flashtap import cues, rounds, served
from flashtap.engine import correction, held, simulate, template_policy
from flashtap.engine.evaluate import Score, scores
from flashtap.engine.model import Graph, fold
from flashtap.engine.policy import (
    CLOSED,
    POLICY,
    REPLAYS,
    Action,
    Candidate,
    Choice,
    Config,
    Logged,
    SetAside,
    Why,
    decide,
    explain,
    from_template,
    is_trial_rationale,
)
from flashtap.engine.replay import as_of, likes_from, past_of, replay
from flashtap.games import GameOut
from flashtap.learners import store
from flashtap.learners.evidence import told_as_of
from flashtap.learners.models import Attempt, Decision, MadeRound, Sitting, Tombstone, utc
from flashtap.learners.store import Conflict, Event, IdText, now
from flashtap.mechanics import Mode, Round
from flashtap.pictures import ready
from flashtap.templates import native_body
from flashtap.templates.runtime import (
    TemplateRoundOut,
    build_template_round,
    built_round_to_api,
    load_runtime_templates,
    resolve_template_spec,
    split_candidate_key,
)

if TYPE_CHECKING:
    from flashtap.engine.picker import Picked
    from flashtap.templates.runtime import RuntimeTemplate


class SessionIn(BaseModel):
    learner_id: str = IdText


class Resume(BaseModel):
    """The round held from before, still unanswered: play it as decision `seq` of this session."""

    seq: int
    next: "Next"
    last: bool  # the session's time is up: start a new one after this round


class SessionInfo(BaseModel):
    """`POST /api/v1/sessions`: the session, the policy that will plan it and the settings it runs with."""

    id: str
    learner_id: str
    policy: str
    config: Config
    started_at: datetime
    resume: Resume | None = None


class NextIn(BaseModel):
    seq: int = Field(ge=0, le=10_000)
    games: bool = False  # whether a stand-alone game can be drawn here (it needs WebGPU), so may be offered


class OfferOut(BaseModel):
    """One of a choice's two rounds, ready to play once picked, with its picture and name for the learner."""

    mode: str
    title: str  # the kind's name, said aloud: "Counting"
    picture: str
    skill: str
    skill_title: str
    round: Round | None = None
    template_round: TemplateRoundOut | None = None
    why: str


class PickIn(BaseModel):
    offer: int = Field(ge=0, le=1)


class Next(BaseModel):
    """`POST /api/v1/sessions/{id}/next`: a round to play (`round` for legacy kinds, `template_round` for DB-only
    templates), an offered break, or the end of the session, with rationale codes and what else was weighed."""

    id: str
    session_id: str
    seq: int
    at: datetime
    policy: str
    action: Action
    round: Round | None
    template_round: TemplateRoundOut | None = None
    skill: str | None
    skill_title: str | None
    rationale: list[Why]
    why: str
    probability: float
    rounds_played: int  # rounds played in this session before this decision
    candidates: list[Candidate]
    offers: list[OfferOut] | None = None  # a choice's two rounds; `round` is the picked one's once picked
    picked: int | None = None
    rate: bool = False  # ask how the round was (three faces) once it is over
    # the round's sign and short cue, and how much of its sentence this learner still needs (`cues.py`); None: the
    # sentence is said whole and then the board opens
    cue: cues.Cue | None = None
    game: GameOut | None = None  # a stand-alone game offered before the round (`games.py`)


SessionInfo.model_rebuild()
Resume.model_rebuild()

log_ = logging.getLogger(__name__)
MAX_SKIPS = 3  # kinds skipped for one decision before the failure is raised


def start(db: Session, learner_id: str, config: Config, at: datetime | None = None) -> SessionInfo:
    store.get_learner(db, learner_id)
    when = at or now()
    x = Sitting(
        id=uuid.uuid4().hex,
        learner_id=learner_id,
        started_at=when,
        last_at=when,
        policy=POLICY.id,
        config=config.model_dump(),
    )
    db.add(x)
    db.commit()
    return SessionInfo(id=x.id, learner_id=learner_id, policy=POLICY.id, config=config, started_at=when)


def _sitting(db: Session, session_id: str) -> tuple[Sitting, Config]:
    x = db.get(Sitting, session_id)
    if x is None or x.policy is None or x.config is None:
        raise KeyError(f"No engine session {session_id}: start one with POST /api/v1/sessions.")
    return x, Config.model_validate(x.config)


def _logged(db: Session, session_id: str) -> list[Logged]:
    return [
        store.logged(d)
        for d in db.scalars(select(Decision).where(Decision.session_id == session_id).order_by(Decision.seq))
    ]


_MODE_VALUES_S = frozenset(m.value for m in Mode)


def _engine_of(db: Session) -> Engine:
    bind = db.get_bind()
    return bind if isinstance(bind, Engine) else bind.engine


def _build_for(
    db: Session,
    mode: str,
    choices: int,
    seed: int | None,
    version: int | None,
    content: dict[str, int] | None,
    level: int | None,
    config: Config,
    template_id: str | None = None,
    target_skill: str | None = None,
    snapshot_hashes: Mapping[str, str] | None = None,
    force_template: bool = False,
) -> tuple[Round | None, TemplateRoundOut | None]:
    split_tid, split_skill = split_candidate_key(mode)
    tid = template_id or split_tid
    eff_target = target_skill or split_skill
    if not force_template and mode in _MODE_VALUES_S and tid == mode:
        m = Mode(mode)
        with native_body.use_engine_if_unscoped(lambda: _engine_of(db)):
            r = served.keep(served.recall(m, choices, seed, version, content or None, level))
        r.tries = rounds.tries_allowed(config.tries, r)
        return r, None
    built = build_template_round(
        _engine_of(db),
        tid,
        version=version,
        level=level,
        choices=choices if level is None else None,
        seed=seed,
        target_skill=eff_target,
        snapshot_hashes=snapshot_hashes,
    )
    if config.tries == 0:
        tries: int | None = None
    elif built.spec.mechanics.scoring == "option_match":
        tries = max(1, min(config.tries, max(1, len(built.built.options) - 1)))
    else:
        tries = config.tries
    return None, built_round_to_api(built, tries=tries)


# The night job builds rounds exactly as a decision does (`engine/made.py`).
build_round = _build_for
engine_of = _engine_of


def _first_answers(db: Session, d: Logged, mode: str) -> list[bool]:
    """Whether the learner's latest first answers to this kind before decision `d` were right, oldest first: as many as
    `cues` asks about. Read up to the decision's own time and never its own answer (a device's clock can put that
    first), so the decision built again later says the same. Answers struck by then and trial rounds are left out, as
    they are of everything else that says what a learner knows."""
    learner = select(Sitting.learner_id).where(Sitting.id == d.session_id).scalar_subquery()
    latest = db.scalars(
        select(Attempt.first_correct)
        .where(
            Attempt.learner_id == learner,
            Attempt.mode == mode,
            Attempt.answered_at <= d.at,
            Attempt.trial.is_(False),
            or_(Attempt.decision_id.is_(None), Attempt.decision_id != d.id),
            ~exists().where(Tombstone.event_id == Attempt.event_id, Tombstone.at <= d.at),
        )
        .order_by(Attempt.answered_at.desc(), Attempt.event_id)
        .limit(cues.KNOWN_ROUNDS)
    )
    return list(latest)[::-1]


def _cue(
    db: Session,
    d: Logged,
    r: Round | None,
    tr: TemplateRoundOut | None,
    templates: Mapping[str, "RuntimeTemplate"] | None,
) -> cues.Cue | None:
    shown = r or tr
    if shown is None:
        return None
    mode = r.mode.value if r is not None else tr.template_id if tr is not None else ""
    tpl = (templates or {}).get(mode)
    extensions = tpl.spec.extensions if tpl is not None else None
    if tr is not None and (tpl is None or tpl.version != tr.template_version):
        # A version on trial or on watch, or one since replaced: its own cue, not the live version's.
        extensions = resolve_template_spec(_engine_of(db), mode, tr.template_version)[0].extensions
    return cues.for_round(
        mode,
        extensions,
        prompt=shown.prompt,
        hear=shown.hear,
        lead=shown.lead,
        first_answers=_first_answers(db, d, tr.candidate_key if tr is not None else mode),
    )


def _out(
    db: Session,
    d: Logged,
    earlier: list[Logged],
    config: Config,
    titles: dict[str, str],
    templates: Mapping[str, "RuntimeTemplate"] | None = None,
) -> Next:
    played = sum(1 for x in earlier if x.played() is not None and x.seq < d.seq)
    r: Round | None = None
    tr: TemplateRoundOut | None = None
    if d.action is Action.ROUND and d.mode is not None and d.choices is not None:
        r, tr = _build_for(
            db,
            d.mode,
            d.choices,
            d.seed,
            d.version,
            d.content,
            d.level,
            config,
            d.template_id,
            d.target_skill,
            d.snapshots,
            force_template=from_template(d.rationale),
        )
    offers: list[OfferOut] | None = None
    if d.action is Action.CHOICE and d.offers is not None:
        offers = []
        for i, o in enumerate(d.offers):
            o_round, o_tr = _build_for(
                db,
                o.mode,
                o.choices,
                o.seed,
                o.version,
                o.content,
                o.level,
                config,
                o.template_id,
                o.target_skill,
                o.snapshots,
            )
            tpl = templates.get(o.template_id or split_candidate_key(o.mode)[0]) if templates else None
            if o.mode in _MODE_VALUES_S:
                m_enum = Mode(o.mode)
                title = rounds.MODE_NAMES[m_enum][0]
                pic = rounds.PICTURES[m_enum]
            else:
                title = tpl.title if tpl is not None else o.mode
                pic = tpl.icon_picture if tpl is not None else "red-question-mark"
            offers.append(
                OfferOut(
                    mode=o.mode,
                    title=title,
                    picture=pic,
                    skill=o.skill,
                    skill_title=titles.get(o.skill, o.skill),
                    round=o_round,
                    template_round=o_tr,
                    why=explain(d.model_copy(update={"rationale": []}), titles, config, played, i, templates=templates),
                )
            )
        if d.picked is not None:
            r = offers[d.picked].round
            tr = offers[d.picked].template_round
    skill = o.skill if (o := d.offered(d.picked)) is not None else d.skill
    return Next(
        id=d.id,
        session_id=d.session_id,
        seq=d.seq,
        at=d.at,
        policy=d.policy,
        action=d.action,
        round=r,
        template_round=tr,
        skill=skill,
        skill_title=titles.get(skill) if skill else None,
        rationale=d.rationale,
        why=explain(d, titles, config, played, d.picked, templates=templates),
        probability=d.probability,
        rounds_played=played,
        candidates=d.candidates,
        offers=offers,
        picked=d.picked,
        rate=d.rate,
        cue=_cue(db, d, r, tr, templates),
    )


def _row(d: Logged, c: Choice, learner_id: str) -> Decision:
    return Decision(
        id=d.id,
        learner_id=learner_id,
        session_id=d.session_id,
        seq=d.seq,
        at=d.at,
        policy=c.policy,
        action=c.action.value,
        mode=c.mode,
        version=c.version,
        choices=c.choices,
        seed=c.seed,
        level=c.level,
        probe=c.probe,
        content=c.content,
        skill=c.skill,
        rationale=[w.value for w in c.rationale],
        probability=c.probability,
        candidates=[x.model_dump(mode="json") for x in c.candidates],
        offers=[o.model_dump(mode="json") for o in c.offers] if c.offers is not None else None,
        rate=c.rate,
        snapshots=c.snapshots,
    )


def _unbuildable(db: Session, c: Choice, config: Config) -> list[str]:
    """The kinds of a failed decision that cannot be built: its round's, or, for a choice of two, each offer's that fails
    to build alone. Empty when none can be named (the failure is not a kind's, or it is already set aside)."""
    modes = [c.mode] if c.mode is not None else [o.mode for o in c.offers or []]
    bad: list[str] = []
    for m in modes:
        if m in config.broken:
            continue
        if c.mode is not None:
            bad.append(m)
            continue
        offer = next(o for o in c.offers or [] if o.mode == m)
        try:
            _build_for(
                db,
                offer.mode,
                offer.choices,
                offer.seed,
                offer.version,
                offer.content,
                offer.level,
                config,
                offer.template_id,
            )
        except Exception:  # any failure to build is the kind's
            bad.append(m)
    return bad


def _short_of_pictures(out: Next, c: Choice, config: Config) -> list[str]:
    """The kinds of a decision whose round draws a picture strata-etch does not have, as `_unbuildable` names them."""
    if ready.complete(out):  # one question for the whole decision: its round, a template's, or both offers'
        return []
    short = [c.mode] if c.mode is not None else [o.mode for o in out.offers or [] if not ready.complete(o)]
    return [m for m in short if m not in config.broken]


def learner_of(db: Session, session_id: str) -> str:
    return _sitting(db, session_id)[0].learner_id


def again(db: Session, session_id: str, seq: int, titles: dict[str, str]) -> Next:
    """Decision `seq` as it was made, built once more."""
    _, config = _sitting(db, session_id)
    made = _logged(db, session_id)
    return _out(db, made[seq], made, config, titles, load_runtime_templates(_engine_of(db)))


def _taken_back(names: tuple[str, str], config: Config, live: list[str] | None) -> bool:
    """Whether a kind that was live when the session started is not now."""
    return live is not None and config.live is not None and any(n in config.live and n not in live for n in names)


def _on_hold(templates: Mapping[str, "RuntimeTemplate"]) -> list[str]:
    from flashtap import settings
    from flashtap.engine import marks

    return marks.held_now(marks.parse_hold(settings.made_hold()), templates)


def _pulled_since(db: Session, row: Decision) -> bool:
    """Whether a decision's round was made on watch and its template has been pulled at that version since: a round
    kept for a reload is then not shown again."""
    from flashtap.engine import watch  # here: it reads the picker, which imports this module

    made_id = (row.picker or {}).get("made")
    r = db.get(MadeRound, str(made_id)) if made_id else None
    if r is None or not r.watch or r.template_id is None:
        return False
    return watch.pulled_at(db).get(r.template_id, 0) >= r.version


def playable(db: Session, decision_id: str, config: Config, live: list[str] | None) -> bool:
    """Whether a decision made earlier can still be played and its answer judged: its round still builds, its template
    is neither retired nor on hold, a trial is still on trial at that version, and a kind live when the session started (`config.live`)
    has not since been taken back (`live`: the kinds live now)."""
    row = db.get(Decision, decision_id)
    if row is None:
        return False
    if _pulled_since(db, row):
        return False
    d = store.logged(row)
    templates = load_runtime_templates(_engine_of(db), include_retired=True)
    picked_one = d.offered(d.picked)
    shown = [picked_one] if picked_one is not None else list(d.offers or [])
    slots = {(t.template_id, t.version): t.run_id for t in config.trial_candidates or []}
    stopped = set(_on_hold(templates))
    for o in shown if d.action is Action.CHOICE else [d]:
        if o.mode is None or o.choices is None:
            return False
        tid = o.template_id or split_candidate_key(o.mode)[0]
        if tid in stopped or o.mode in stopped:  # put on the hold list since: a reload does not show it again
            return False
        tpl = templates.get(tid)
        trial = is_trial_rationale(o.rationale)
        if tpl is not None and tpl.status == "retired":
            return False
        if trial:
            if tpl is None or o.version is None or tpl.trial_version != o.version:
                return False
            run = (tpl.trial_meta or {}).get("run_id")
            if slots.get((tid, o.version), run) not in (None, run):
                return False
        elif _taken_back((o.mode, tid), config, live):
            return False
        try:
            _build_for(
                db,
                o.mode,
                o.choices,
                o.seed,
                o.version,
                o.content,
                o.level,
                config,
                o.template_id,
                o.target_skill,
                o.snapshots,
                force_template=from_template(o.rationale),
            )
        except Exception as e:  # whatever stops it being built stops it being judged
            log_.warning("a held %s round can no longer be played: %s: %s", o.mode, type(e).__name__, e)
            return False
    return True


PICK_TRIES = 5  # made rounds tried for one decision before the engine's own round is played


def _as_made(payload: Mapping[str, Any], r: Round | None, tr: TemplateRoundOut | None) -> bool:
    """Whether the round built now is the one stored when the set was made. Tries are the sitting's, not the round's."""
    name, built = ("round", r) if r is not None else ("template_round", tr)
    if built is None or name not in payload:
        return False
    now_, then = built.model_dump(mode="json"), dict(payload[name])
    now_.pop("tries", None)
    then.pop("tries", None)
    return now_ == then


def _from_set(
    db: Session,
    learner_id: str,
    log: Sequence[Event],
    when: datetime,
    key: str,
    c: Choice,
    config: Config,
    templates: Mapping[str, "RuntimeTemplate"],
) -> "tuple[Picked, Choice] | None":
    """The engine's round `c` replaced by one from the learner's made set, or None when the engine's own is played:
    the picker is off, there is no good set, nothing in it may be played, or the picker failed (logged, never raised:
    a learner is not left without a round). A made round is played only if it still builds exactly as it was stored,
    since the answer is judged by building it again; one that does not is withdrawn."""
    from flashtap import settings

    if not settings.picker():
        return None

    # What the engine could play now is what may be played now: a kind taken back since the night is not among its
    # candidates, or is there set aside as closed. One only spaced out (its area or kind has had its share) may be
    # played: the picker does its own spacing. So may one set aside for its band alone: the night works a band out for
    # each area (`engine/aim.py`), and a round of it is in the set only when its own area had got there.
    # The engine looks at the band before the sounds, so those are looked at here.
    def waits(x: Candidate) -> bool:
        tpl = templates.get(x.template_id or split_candidate_key(x.mode)[0])
        return tpl is None or template_policy.unvoiced(tpl, config.unvoiced)

    allowed = {
        x.mode for x in c.candidates if x.set_aside not in CLOSED or (x.set_aside is SetAside.LATER and not waits(x))
    } - {*config.broken, *config.held}
    try:
        # A savepoint: a failure undoes only what the picker did. The caller's transaction holds the learner's lock
        # and what it has read, and rolling all of it back would let another request take this decision's number.
        with db.begin_nested():
            return _picked(db, learner_id, log, when, key, c, config, templates, allowed)
    except Exception:
        log_.exception("the picker failed for decision %s: the engine's round is played", key)
    return None


def _picked(
    db: Session,
    learner_id: str,
    log: Sequence[Event],
    when: datetime,
    key: str,
    c: Choice,
    config: Config,
    templates: Mapping[str, "RuntimeTemplate"],
    allowed: set[str],
) -> "tuple[Picked, Choice] | None":
    from flashtap import settings
    from flashtap.engine import made, marks, picker, watch

    current = made.current(db, learner_id)
    if current is None:
        return None
    hold = marks.parse_hold(settings.made_hold())

    pulled = watch.pulled_at(db)

    def may(r: MadeRound) -> bool:
        """Whether the kind may be played now. A round on watch is of a draft, which the engine never weighs: it may
        be played while its template is still the version made and has not been made live, retired or held. One the
        engine's canary has on trial meanwhile is still on watch (`marks.NEVER_LIVE`)."""
        if not r.watch:
            return r.mode in allowed
        tid = r.template_id or split_candidate_key(r.mode)[0]
        tpl = templates.get(tid)
        return (
            tpl is not None
            and pulled.get(tid, 0) < r.version  # pulled: its played rounds do not come back or go round either
            and tpl.status in marks.NEVER_LIVE
            and tpl.version == r.version
            and tid not in config.broken
            and r.mode not in config.broken
            and not marks.held(hold, r.mode, tid, tpl.spec.generator.ref)
        )

    skip: set[str] = {r.id for r in made.rounds_of(db, current.id) if not may(r)}
    form = correction.form_at(db, learner_id, when, Path(settings.SETTINGS.home()))
    shares = made.parse_shares(settings.made_shares())
    weights = picker.parse_weights(settings.picker_weights())
    # Both read once for a decision that picks more than once: neither changes while it does.
    record = picker.records(db, {(r.mode, r.level) for r in made.rounds_of(db, current.id)})
    showings = picker.shown(db, learner_id)
    for _ in range(PICK_TRIES):
        p = picker.pick(
            db,
            learner_id,
            log,
            when,
            key,
            shares=shares,
            weights=weights,
            form=form,
            skip=frozenset(skip),
            record=record,
            showings=showings,
        )
        if p is None:
            return None
        r = p.row
        tpl = templates.get(r.template_id or split_candidate_key(r.mode)[0])
        # A built-in kind stored as a template's round was made from its stored version, not the built-in one.
        stored = r.mode in _MODE_VALUES_S and "template_round" in r.payload
        content = rounds.content_of(Mode(r.mode)) if r.mode in _MODE_VALUES_S and not stored else {}
        snapshots = dict(tpl.snapshots) if tpl is not None and r.template_id is not None else None
        try:
            built = _build_for(
                db,
                r.mode,
                r.choices,
                r.seed,
                r.version,
                content,
                r.level,
                config,
                r.template_id,
                r.target_skill,
                snapshots,
                force_template=stored,
            )
            same = _as_made(r.payload, *built)
        except Exception as e:
            log_.warning("made round %s of %s no longer builds: %s: %s", r.id, r.mode, type(e).__name__, e)
            same = False
        if not same:
            r.state = made.WITHDRAWN  # kept with the decision that is logged; the night job makes it afresh
            skip.add(r.id)
            continue
        why = [
            Why.MADE,
            *([Why.STORED] if stored else []),
            *([Why.WATCH] if r.watch else []),
            *([Why.GENTLE] if p.opener else []),
            *([Why.AGAIN] if p.again else []),
            *([Why.BACK] if p.back else []),
            *([Why.FOLLOW] if p.follow else []),
        ]
        return p, Choice(
            policy=picker.POLICY,
            action=Action.ROUND,
            mode=r.mode,
            version=r.version,
            content=content,
            choices=r.choices,
            seed=r.seed,
            level=r.level,
            skill=r.skill,
            rationale=why,
            probability=p.probability,
            candidates=c.candidates,
            rate=c.rate,
            template_id=r.template_id,
            target_skill=r.target_skill,
            snapshots=snapshots,
        )
    return None


def next_decision(
    db: Session, session_id: str, seq: int, g: Graph, titles: dict[str, str], at: datetime | None = None
) -> Next:
    sitting, config = _sitting(db, session_id)
    # The learner's lock before the read and the clock: attempts and strikes take it before stamping their time, so
    # the log read here is exactly the log `as_of(when)` rebuilds in a replay, and two requests for one number queue
    # (the second then finds the first's decision).
    store.hold(db, sitting.learner_id)
    made = _logged(db, session_id)
    templates = load_runtime_templates(_engine_of(db))
    if seq < len(made):
        db.rollback()
        return _out(db, made[seq], made, config, titles, templates)
    if made and made[-1].action is Action.END:
        db.rollback()
        raise Conflict("This session has ended: start a new one.")
    if seq != len(made):
        raise ValueError(f"The next decision in this session is number {len(made)}, not {seq}.")
    when = at or now()
    log = store.events(db, sitting.learner_id)
    started = utc(sitting.started_at)
    likes = likes_from(
        store.ratings(db, sitting.learner_id, include_trial=False), store.picks_of(db, sitting.learner_id), when
    )
    from flashtap.engine.template_policy import step_counts_of
    from flashtap.templates.runtime import expand_candidates

    # A session begun before the trial was retired may still hold slots: they end at this decision. By number, not by
    # emptying the list, so the decisions before it replay with the slots they were drawn from.
    if any(s.revoked_at_seq is None for s in config.trial_candidates or []):
        ended = [
            s if s.revoked_at_seq is not None else s.model_copy(update={"revoked_at_seq": seq})
            for s in config.trial_candidates or []
        ]
        config = config.model_copy(update={"trial_candidates": ended})
        sitting.config = config.model_dump()

    # The hold list keeps a kind out of everything the engine plays, not only out of the night's set. Read at each
    # decision, so a kind held during a session stops there; one let go is back from the next session.
    if stopped := [i for i in _on_hold(templates) if i not in config.held]:
        config = config.model_copy(update={"held": {**config.held, **dict.fromkeys(stopped, seq)}})
        sitting.config = config.model_dump()

    step_counts = step_counts_of(expand_candidates(templates))
    for attempt in range(MAX_SKIPS + 1):
        chosen = None
        k = fold(
            as_of(log, when), g, told=told_as_of(store.told(db, sitting.learner_id), when), step_counts=step_counts
        )
        with native_body.use_engine_if_unscoped(lambda: _engine_of(db)):
            c = decide(
                k,
                past_of(started, made, log, session_id, when, seq),
                config,
                f"{session_id}:{seq}",
                when,
                likes=likes,
                templates=templates,
            )
        if c.action is Action.ROUND and not is_trial_rationale(c.rationale):
            # Where the learner has a set made overnight, the round is one of those (`engine/picker.py`). The engine
            # still says when to break, end or offer two, and plays its own canary trials.
            chosen = _from_set(db, sitting.learner_id, log, when, f"{session_id}:{seq}", c, config, templates)
            if chosen is not None:
                c = chosen[1]
        d = Logged(id=uuid.uuid4().hex, session_id=session_id, seq=seq, at=when, **c.model_dump())
        try:
            out = _out(
                db, d, [*made, d], config, titles, templates
            )  # builds the round: a kind that cannot be built fails here
            # A round missing a picture is set aside as a kind that cannot be built is; past MAX_SKIPS it is shown
            # anyway, with the bundled drawings.
            if attempt < MAX_SKIPS and (short := _short_of_pictures(out, c, config)):
                db.rollback()
                config = config.model_copy(update={"broken": [*config.broken, *short]})
                sitting.config = config.model_dump()
                db.commit()
                continue
            row = _row(d, c, sitting.learner_id)
            if chosen is not None:
                row.picker = chosen[0].log
                chosen[0].row.state, chosen[0].row.played_at = "played", when  # shown once (`made.PLAYED`)
            db.add(row)
            held.keep(db, sitting.learner_id, out)
            db.commit()  # the unique (session, seq) backs up the lock
        except Exception as e:
            db.rollback()
            bad = _unbuildable(db, c, config)
            if not bad or attempt == MAX_SKIPS:
                raise
            # One kind failing must not end the session: skip it for the rest of this session, say so, and decide again.
            log_.error("skipping %s in session %s decision %d: %s: %s", bad, session_id, seq, type(e).__name__, e)
            config = config.model_copy(update={"broken": [*config.broken, *bad]})
            sitting.config = config.model_dump()
            db.commit()
            continue
        return out
    raise AssertionError("unreachable")


def pick(
    db: Session, session_id: str, seq: int, offer: int, titles: dict[str, str], at: datetime | None = None
) -> Next:
    """The learner's pick of offer `offer` in choice `seq`: recorded once, and only while it is the latest decision."""
    sitting, config = _sitting(db, session_id)
    store.hold(db, sitting.learner_id)  # picks change what later decisions see, so they queue with them
    x = db.scalar(select(Decision).where(Decision.session_id == session_id, Decision.seq == seq))
    if x is None or x.action != Action.CHOICE.value or not x.offers:
        db.rollback()
        raise KeyError(f"No choice {seq} in session {session_id}.")
    if x.picked is not None:
        db.rollback()
        if x.picked != offer:
            raise Conflict(f"Choice {seq} was already answered with offer {x.picked}; a pick is never changed.")
    else:
        later = db.scalar(
            select(func.count()).select_from(Decision).where(Decision.session_id == session_id, Decision.seq > seq)
        )
        if later:
            db.rollback()
            raise Conflict(f"The session has moved on past choice {seq}: it can no longer be picked from.")
        x.picked = offer
        x.picked_at = at or now()
        held.picked(db, sitting.learner_id, session_id, seq, offer)
        db.commit()
    made = _logged(db, session_id)
    templates = load_runtime_templates(_engine_of(db))
    return _out(db, made[seq], made, config, titles, templates)


class SimulatedIn(BaseModel):
    learners: int = Field(default=40, ge=4, le=200)
    sessions: int = Field(default=6, ge=1, le=20)
    seed: int = Field(default=1, ge=0)


class ReplayIn(BaseModel):
    """`POST /api/v1/evaluations/replay`: the policy to replay with (only the current one is kept) and the data, one of
    a learner's records or a simulation."""

    policy: str = POLICY.id
    learner_id: str | None = None
    simulated: SimulatedIn | None = None

    @model_validator(mode="after")
    def _one(self) -> Self:
        if (self.learner_id is None) == (self.simulated is None):
            raise ValueError("replay needs a learner_id or a simulated dataset, not both")
        return self


class ReplayOut(BaseModel):
    policy: str
    dataset: str
    decisions: int  # logged decisions remade
    reproduced: int  # of which identical
    differences: list[str]
    scores: list[Score]  # how well each model predicted each first answer from the ones before it; best first
    simulation: simulate.SimReport | None


def evaluate(db: Session, body: ReplayIn, g: Graph) -> ReplayOut:
    if body.policy not in REPLAYS:
        kept = ", ".join(sorted(REPLAYS))
        raise ValueError(f"Only {kept} can be replayed; {body.policy} is not kept.")
    if body.simulated is not None:
        s = body.simulated
        rep = simulate.report(s.learners, s.sessions, s.seed, g)
        return ReplayOut(
            policy=POLICY.id,
            dataset=f"simulated: {s.learners} learners, {s.sessions} sessions, seed {s.seed}",
            decisions=0,
            reproduced=0,
            differences=[],
            scores=rep.scores,
            simulation=rep,
        )
    learner = body.learner_id or ""
    store.get_learner(db, learner)
    log = store.events(db, learner)
    made = store.decisions(db, learner)
    sittings = {x.id: (x.started_at, x.config) for x in store.sessions_of(db, learner)}
    with native_body.use_engine_if_unscoped(lambda: _engine_of(db)):
        same, diffs = replay(
            log,
            made,
            sittings,
            g,
            store.ratings(db, learner, include_trial=False),
            store.told(db, learner),
            templates=load_runtime_templates(_engine_of(db)),
        )
    n = db.scalar(select(func.count()).select_from(Decision).where(Decision.learner_id == learner)) or 0
    return ReplayOut(
        policy=POLICY.id,
        dataset=f"learner {learner}",
        decisions=n,
        reproduced=same,
        differences=diffs,
        scores=scores([log], g),
        simulation=None,
    )

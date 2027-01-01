"""Reading and writing the learner records: learners, attempts (idempotent by event_id), tombstones, ratings, a
grown-up's overrides, export and delete.

The server judges every attempt itself: the browser sends the round's (mode, version, choices, seed, content) and the
first answer, and the round is rebuilt here to decide whether that answer was right (the spec's rule that the server
owns the truth). An attempt on a round made from packs the server no longer has (a pack's version was raised between
the round being served and answered) is refused rather than judged against today's round, which may be another. A browser that sends the same attempt twice (a retry after a lost answer, or a queue replayed) gets the
same acknowledgement; one that sends a different attempt under a used event_id is refused (409), since an event, once
logged, is never rewritten (§14).
"""

import re
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal, Self, cast

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.orm import Session
from strata_python.tasks.flight import Conflict as FlightConflict

from flashtap import __version__, mistakes, rounds, served, storypictures
from flashtap.engine.policy import Action, Candidate, Config, Logged, Offer, Why, from_template, is_trial_rationale
from flashtap.learners import engagement, misconceptions
from flashtap.learners.engagement import Engagement, Offered, Pick, Rated
from flashtap.learners.evidence import Event, Observer, Says, SkillUse, Told
from flashtap.learners.misconceptions import MisconceptionReport
from flashtap.learners.models import (
    ID_LENGTH,
    NICKNAME_LENGTH,
    Attempt,
    Decision,
    GamePlay,
    HeldRound,
    Learner,
    MadeRound,
    MadeSet,
    Override,
    PlayerEvent,
    Rating,
    Sitting,
    Tombstone,
    utc,
)
from flashtap.learners.report import (
    MODELS,
    ModelInfo,
    SkillInfo,
    SkillReport,
    differences,
    known_misconceptions,
    skill_reports,
)
from flashtap.learners.taps import TapSummary
from flashtap.mechanics import PLACE, SEED_LIMIT, Mode, arranged_right

IdText = Field(pattern=rf"^[0-9a-fA-F-]{{8,{ID_LENGTH}}}$")  # a UUID, with or without its dashes
IdOrNone = Field(default=None, pattern=rf"^[0-9a-fA-F-]{{8,{ID_LENGTH}}}$")


class Conflict(FlightConflict):
    """A write that would contradict what is stored (answered 409, through strata_python.web's error map)."""


def now() -> datetime:
    return datetime.now(UTC)


# Learners


class LearnerRow(BaseModel):
    id: str
    nickname: str
    created_at: datetime
    attempts: int  # rounds recorded, struck ones included
    last_played: datetime | None


_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def nickname_of(text: str) -> str:
    """A nickname as stored: trimmed, 1 to 40 characters, one line."""
    name = " ".join(text.split())
    if not name:
        raise ValueError("A nickname needs at least one letter.")
    if len(name) > NICKNAME_LENGTH or _CONTROL.search(name):
        raise ValueError(f"A nickname is one line of at most {NICKNAME_LENGTH} characters.")
    return name


def _taken(db: Session, name: str, other_than: str | None = None) -> None:
    for lid, nick in db.execute(select(Learner.id, Learner.nickname)):
        if nick.casefold() == name.casefold() and lid != other_than:
            raise Conflict(f"There is already a learner called {nick}.")


def list_learners(db: Session) -> list[LearnerRow]:
    stats = {
        lid: (n, last)
        for lid, n, last in db.execute(
            select(Attempt.learner_id, func.count(), func.max(Attempt.presented_at)).group_by(Attempt.learner_id)
        )
    }
    return [
        LearnerRow(
            id=x.id,
            nickname=x.nickname,
            created_at=utc(x.created_at),
            attempts=stats.get(x.id, (0, None))[0],
            last_played=utc(last) if (last := stats.get(x.id, (0, None))[1]) else None,
        )
        for x in db.scalars(select(Learner).order_by(Learner.nickname))
    ]


def get_learner(db: Session, learner_id: str) -> Learner:
    x = db.get(Learner, learner_id)
    if x is None:
        raise KeyError(f"No learner {learner_id}: removed, or never added.")
    return x


def learner_row(db: Session, learner_id: str) -> LearnerRow:
    get_learner(db, learner_id)
    return next(r for r in list_learners(db) if r.id == learner_id)


def add_learner(db: Session, nickname: str, at: datetime | None = None) -> LearnerRow:
    name = nickname_of(nickname)
    _taken(db, name)
    x = Learner(id=uuid.uuid4().hex, nickname=name, created_at=at or now())
    db.add(x)
    db.commit()
    return learner_row(db, x.id)


def rename_learner(db: Session, learner_id: str, nickname: str) -> LearnerRow:
    x = get_learner(db, learner_id)
    name = nickname_of(nickname)
    _taken(db, name, other_than=learner_id)
    x.nickname = name
    db.commit()
    return learner_row(db, learner_id)


def delete_learner(db: Session, learner_id: str) -> None:
    """The learner and everything recorded about them (sessions, attempts, tombstones), at once and for good (§17).
    Deleted explicitly, child rows first, rather than trusting ON DELETE CASCADE alone: the cascade is there too, but a
    SQLite connection without foreign keys on would silently leave the attempts behind."""
    get_learner(db, learner_id)
    from flashtap.engine import shared  # here: the engine imports this module

    shared.forget(db, learner_id)  # the shared log's copy first: if it cannot be cleared, nothing is deleted
    attempts = select(Attempt.event_id).where(Attempt.learner_id == learner_id)
    db.execute(delete(Tombstone).where(Tombstone.event_id.in_(attempts)))
    db.execute(delete(Rating).where(Rating.learner_id == learner_id))
    db.execute(delete(Override).where(Override.learner_id == learner_id))
    db.execute(delete(HeldRound).where(HeldRound.learner_id == learner_id))
    db.execute(delete(MadeRound).where(MadeRound.learner_id == learner_id))  # rounds made ahead, then their sets
    db.execute(delete(MadeSet).where(MadeSet.learner_id == learner_id))
    db.execute(delete(Attempt).where(Attempt.learner_id == learner_id))
    db.execute(delete(Decision).where(Decision.learner_id == learner_id))
    db.execute(delete(Sitting).where(Sitting.learner_id == learner_id))
    db.execute(delete(Learner).where(Learner.id == learner_id))
    db.commit()


# Attempts


class FirstAnswer(BaseModel):
    """The first answer given: one option's id (a one-tap round), a placement, or a verifier/template response."""

    option: str | None = None
    placement: dict[str, str] | None = None
    response: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _one(self) -> Self:
        given = sum(x is not None for x in (self.option, self.placement, self.response))
        if given != 1:
            raise ValueError("first_answer needs exactly one of option, placement, or response")
        return self


class AttemptIn(BaseModel):
    """`POST /api/attempts`: one round answered, sent once the round is over (or left)."""

    event_id: str = IdText
    learner_id: str = IdText
    session_id: str = IdText
    mode: str  # the kind or DB template key played (never mixed)
    version: int = Field(ge=1)
    choices: int = Field(ge=rounds.MIN_CHOICES, le=rounds.MAX_CHOICES)
    seed: int = Field(ge=0, lt=SEED_LIMIT)
    level: int | None = Field(default=None, ge=0)  # the round's step of difficulty as served; None: no step (by hand)
    # The round's `content` as served: the packs it drew from and their versions. Sent back so the server judges the
    # round that was shown; None (a browser from before 0.7.0, or a queue it left) is judged against the packs as
    # they are now, which is what that browser was served unless a pack changed in between.
    content: dict[str, int] | None = None
    # Pinned input snapshot hashes as served for DB-backed template rounds.
    snapshots: dict[str, str] | None = None
    # Who chose the kind: the grown-up (mixed, or the kind itself), the engine (next), or the device (offline: the
    # engine could not be reached, so the round came from those the device kept of the kinds it had chosen that visit),
    # or the Flashtap player (player: a round from the journey Flashtap made it, chosen by the player's step rule and
    # imported by `flashtap player import`, docs/player.md).
    asked: str
    presented_at: AwareDatetime
    answered_at: AwareDatetime
    first_answer: FirstAnswer
    tries: int = Field(ge=1, le=100)
    outcome: Literal["right", "missed", "left"]
    decision_id: str | None = IdOrNone  # the engine's decision this round answers (POST /api/v1/sessions/{id}/next)
    # How the round was tapped (learners/taps.py); None from a board that keeps none. Never part of what makes two
    # sendings the same event (`_same`): it describes the answer, it is not the answer.
    taps: TapSummary | None = None


class Ack(BaseModel):
    event_id: str
    first_correct: bool
    duplicate: bool  # this event was already logged; nothing changed


_MODE_VALUES_STORE = frozenset(m.value for m in Mode)


def _is_legacy_attempt(a: AttemptIn) -> bool:
    return a.mode in _MODE_VALUES_STORE and a.first_answer.response is None


def first_right(a: AttemptIn) -> tuple[rounds.Round, bool]:
    """The round rebuilt and whether the first answer was right, without checking the rest of the attempt's story
    (tries, outcome, times) against it: the player's import needs the verdict first, to tell a player that judged
    otherwise from one that sent a bad record (`flashtap.player.activity`). ValueError (400) for a template or pack
    version no longer kept, or an answer the round does not have."""
    r = served.recall(Mode(a.mode), a.choices, a.seed, a.version, a.content, a.level)
    ans = a.first_answer
    if r.mechanic in PLACE:
        if ans.placement is None:
            raise ValueError("a placing round is answered with a placement")
        pieces, places = {p.id for p in r.pieces}, {s.id for s in r.places}
        if not set(ans.placement) <= pieces or not set(ans.placement.values()) <= places:
            raise ValueError("the placement names a piece or place this round does not have")
        right = arranged_right(r, ans.placement)
    else:
        if ans.option is None or ans.option not in {o.id for o in r.options}:
            raise ValueError("the first answer is not one of this round's options")
        right = ans.option == r.answer
    return r, right


def _judge_template(db: Session, a: AttemptIn) -> tuple[Any, bool]:
    from sqlalchemy import Engine

    from flashtap.templates.registry import default_registry
    from flashtap.templates.runtime import build_template_round, split_candidate_key

    bind = db.get_bind()
    eng = bind if isinstance(bind, Engine) else bind.engine
    tid, target_skill = split_candidate_key(a.mode)
    snap_hashes = a.snapshots
    if snap_hashes is None and a.decision_id is not None:
        dec = db.get(Decision, a.decision_id)
        if dec is not None and dec.snapshots:
            snap_hashes = dec.snapshots
    try:
        built = build_template_round(
            eng,
            tid,
            version=a.version,
            level=a.level,
            choices=a.choices if a.level is None else None,
            seed=a.seed,
            target_skill=target_skill,
            snapshot_hashes=snap_hashes,
        )
    except KeyError as exc:
        raise ValueError(str(exc)) from exc
    ans = a.first_answer
    scoring = built.spec.mechanics.scoring
    if ans.response is not None:
        response: dict[str, Any] = dict(ans.response)
    elif scoring == "arrangement_match":
        if ans.placement is None:
            raise ValueError("a placing round is answered with a placement")
        response = {"placement": ans.placement}
    elif scoring == "option_match" or (ans.option is not None and built.built.options):
        # A round of tiles answered on the choice board, whoever marks it (Compare with the guess).
        if ans.option is None or ans.option not in {o.id for o in built.built.options}:
            raise ValueError("the first answer is not one of this round's options")
        response = {"option_id": ans.option}
    else:
        raise ValueError(f"template scoring {scoring!r} requires first_answer.response")
    gen = default_registry().get(built.spec.generator.ref, built.spec.generator.version)
    right = bool(gen.check(built.built.key, response).correct)
    if right and (a.tries != 1 or a.outcome != "right"):
        raise ValueError("the first answer was right, so the round ended there: one try, outcome right")
    if not right and a.outcome == "right" and a.tries < 2:
        raise ValueError("the first answer was wrong, so a right outcome took more than one try")
    if a.answered_at < a.presented_at:
        raise ValueError("answered_at is before presented_at")
    return built, right


def _without_private(response: dict[str, Any], private: set[str]) -> dict[str, Any]:
    """A spoken response with each private turn reduced to that it was one: whatever a client sent for it, its words
    are never written."""
    turns = response.get("turns")
    if not isinstance(turns, list):
        return response
    kept: list[object] = []
    for turn in cast("list[object]", turns):
        entry = cast("dict[str, Any]", turn) if isinstance(turn, dict) else {}
        kept.append({"id": entry["id"], "private": True} if str(entry.get("id")) in private else cast("Any", turn))
    return {**response, "turns": kept}


def _storable(a: AttemptIn, built: Any) -> dict[str, Any]:
    """The first answer as it may be logged. An open calendar question asks something personal (a birth month, a
    favourite), so strata-python's `redact` drops what was said before it is ever written."""
    out = a.first_answer.model_dump(exclude_none=True)
    if built.spec.generator.ref == "strata.maths.calendar_days" and a.first_answer.response is not None:
        from strata_python.maths import calendar_days

        params = calendar_days.CalendarDaysParams.model_validate(built.built.key["params"])
        out["response"] = calendar_days.redact(params, a.first_answer.response)
        if params.is_open:
            # Marked beside the response, where no client can send it (`FirstAnswer` drops it), for `_sent_answer`.
            out["redacted"] = True
    if built.spec.generator.ref == "strata.maths.spoken_answer" and a.first_answer.response is not None:
        from strata_python.maths.spoken_answer import SpokenAnswerParams

        turns = SpokenAnswerParams.model_validate(built.built.key["params"]).turns
        private = {t.id for t in turns if t.private}
        if private:
            out["response"] = _without_private(a.first_answer.response, private)
            out["redacted"] = True
    return out


def _sent_answer(old: Attempt, a: AttemptIn) -> dict[str, Any]:
    """`a`'s first answer in the form `old` was logged in, so a retry of a redacted attempt is still the same one."""
    out = a.first_answer.model_dump(exclude_none=True)
    if old.first_answer.get("redacted") and a.first_answer.response is not None:
        was = old.first_answer.get("response", {})
        if "turns" in was:
            private = {str(t.get("id")) for t in was["turns"] if t.get("private")}
            out["response"] = _without_private(a.first_answer.response, private)
            out["redacted"] = True
            return out
        answered = a.first_answer.response.get("answer") is not None
        out["response"] = {"answer": None, "answered": answered, "events": []}
        out["redacted"] = True
    return out


def _row_template(a: AttemptIn, built: Any, right: bool, received: datetime, *, trial: bool = False) -> Attempt:
    tapped = next((o for o in built.built.options if o.id == a.first_answer.option), None)
    if built.target_skill is not None and built.spec.curriculum.dynamic_skills:
        rest = [
            {"skill": s.skill, "role": "secondary" if s.role == "primary" else s.role}
            for s in built.spec.curriculum.skills
            if s.skill != built.target_skill
        ]
        skills = [{"skill": built.target_skill, "role": "primary"}, *rest]
    else:
        show = str(built.built.stimulus.get("show") or "")
        skills = [
            {"skill": storypictures.credited(s.skill, show), "role": s.role} for s in built.spec.curriculum.skills
        ]
    return Attempt(
        event_id=a.event_id,
        learner_id=a.learner_id,
        session_id=a.session_id,
        mode=a.mode,
        version=built.template_version,
        choices=built.choices,
        seed=built.seed,
        level=built.level,
        content=a.content or {},
        snapshots=dict(built.snapshots),
        mechanic=built.spec.mechanics.interaction,
        options=len(built.built.options) if built.spec.mechanics.scoring == "option_match" else 0,
        skills=skills,
        asked=str(a.asked),
        presented_at=a.presented_at.astimezone(UTC),
        answered_at=a.answered_at.astimezone(UTC),
        first_answer=_storable(a, built),
        first_correct=right,
        tries=a.tries,
        outcome=a.outcome,
        received_at=received,
        decision_id=a.decision_id,
        distractor=tapped.distractor if tapped is not None else None,
        traps=None,
        trial=trial,
        taps=a.taps.model_dump() if a.taps is not None else None,
    )


def _check_decision_template(db: Session, a: AttemptIn, built: Any) -> None:
    d = db.get(Decision, a.decision_id)
    if d is None or d.learner_id != a.learner_id or d.session_id != a.session_id:
        raise ValueError(f"No decision {a.decision_id} in session {a.session_id} for this learner.")
    chosen = (d.action, d.mode, d.version, d.choices, d.seed, d.level)
    if d.action == "choice":
        o = logged(d).offered(d.picked)
        if o is None:
            raise ValueError(f"Decision {a.decision_id} is a choice nobody has picked from yet.")
        chosen = ("round", o.mode, o.version, o.choices, o.seed, o.level)
    if chosen != ("round", a.mode, built.template_version, built.choices, built.seed, built.level):
        raise ValueError(f"Decision {a.decision_id} chose a different round.")
    other = db.scalar(select(Attempt.event_id).where(Attempt.decision_id == a.decision_id))
    if other is not None:
        raise Conflict(f"Decision {a.decision_id} was already answered by event {other}.")


def _judge(a: AttemptIn) -> tuple[rounds.Round, bool]:
    r, right = first_right(a)
    if right and (a.tries != 1 or a.outcome != "right"):
        raise ValueError("the first answer was right, so the round ended there: one try, outcome right")
    if not right and a.outcome == "right" and a.tries < 2:
        raise ValueError("the first answer was wrong, so a right outcome took more than one try")
    if a.answered_at < a.presented_at:
        raise ValueError("answered_at is before presented_at")
    return r, right


def _row(a: AttemptIn, r: rounds.Round, right: bool, received: datetime, *, trial: bool = False) -> Attempt:
    tapped = next((o for o in r.options if o.id == a.first_answer.option), None)  # None for a placing round
    return Attempt(
        event_id=a.event_id,
        learner_id=a.learner_id,
        session_id=a.session_id,
        mode=r.mode.value,
        version=r.version,
        choices=r.choices,
        seed=r.seed,
        level=r.level,
        content=r.content,
        mechanic=r.mechanic.value,
        options=0 if r.mechanic in PLACE else len(r.options),
        skills=[{"skill": s.skill, "role": s.role.value} for s in r.skills],
        asked=str(a.asked),  # a Mode is a StrEnum: its value
        presented_at=a.presented_at.astimezone(UTC),
        answered_at=a.answered_at.astimezone(UTC),
        first_answer=a.first_answer.model_dump(exclude_none=True),
        first_correct=right,
        tries=a.tries,
        outcome=a.outcome,
        received_at=received,
        decision_id=a.decision_id,
        distractor=tapped.distractor if tapped is not None else None,
        traps=mistakes.traps(r) if tapped is not None else None,
        trial=trial,
        taps=a.taps.model_dump() if a.taps is not None else None,
    )


def _same(old: Attempt, a: AttemptIn) -> bool:
    """Whether `a` is the attempt already logged as `old`, compared with what the browser sent rather than with a
    round rebuilt now: a retry of an attempt logged before a pack changed is still the same attempt."""
    sent = (
        a.learner_id,
        a.session_id,
        a.mode,
        a.version,
        a.choices,
        a.seed,
        a.level,
        str(a.asked),
        _sent_answer(old, a),
        a.tries,
        a.outcome,
        a.decision_id,
    )
    kept = (
        old.learner_id,
        old.session_id,
        old.mode,
        old.version,
        old.choices,
        old.seed,
        old.level,
        old.asked,
        old.first_answer,
        old.tries,
        old.outcome,
        old.decision_id,
    )
    return (
        sent == kept
        and (a.content is None or a.content == old.content)
        and (utc(old.presented_at), utc(old.answered_at)) == (a.presented_at, a.answered_at)
    )


def hold(db: Session, learner_id: str) -> None:
    """Take the learner's row lock until this transaction ends, before reading the clock for a receipt, a strike or an
    engine decision. Those three are then serialised per learner, so a time stamped under the lock orders them as the
    database saw them: an attempt stamped before a decision was committed before the decision read the log, and one
    stamped after waited for it. Without it, an attempt stamped first but committed after a decision's read would be
    missing from the decision and present in its replay (engine/replay.py `as_of`). A no-op UPDATE locks the row on
    Postgres and takes SQLite's write lock."""
    db.execute(update(Learner).where(Learner.id == learner_id).values(nickname=Learner.nickname))


def record(db: Session, a: AttemptIn, at: datetime | None = None) -> Ack:
    get_learner(db, a.learner_id)
    if a.mode == Mode.MIXED.value:
        raise ValueError("mode is the kind played; a mixed round reports its own kind")
    if a.asked in ("offline", "player") and a.decision_id is not None:
        raise ValueError(f"a round chosen {a.asked}, not by the engine, answers no engine decision")
    hold(db, a.learner_id)
    # A duplicate first, before the round is rebuilt: the packs may have moved on since it was logged.
    old = db.get(Attempt, a.event_id)
    if old is not None:
        if not _same(old, a):
            raise Conflict(
                f"Event {a.event_id} is already logged with different contents; an event is never rewritten."
            )
        db.rollback()  # nothing to write: let the lock go
        if not old.trial:
            _copy_answer(
                db, old.decision_id, old.event_id, old.mode, old.first_correct, old.answered_at
            )  # a failed copy is made again
        return Ack(event_id=a.event_id, first_correct=old.first_correct, duplicate=True)
    dec = db.get(Decision, a.decision_id) if a.decision_id is not None else None
    is_trial = dec is not None and is_trial_rationale(dec.rationale)
    stored = dec is not None and from_template(dec.rationale)
    if _is_legacy_attempt(a) and not stored and a.snapshots is None:
        from flashtap.templates import native_body

        bind = db.get_bind()
        with native_body.use_engine_if_unscoped(lambda: bind if isinstance(bind, Engine) else bind.engine):
            r, right = _judge(a)
        row = _row(a, r, right, at or now(), trial=False)
        if a.decision_id is not None:
            _check_decision(db, a, r)
        logged_mode = r.mode.value
    else:
        built, right = _judge_template(db, a)
        row = _row_template(a, built, right, at or now(), trial=is_trial)
        if a.decision_id is not None:
            _check_decision_template(db, a, built)
        logged_mode = a.mode
    sitting = db.get(Sitting, a.session_id)
    if sitting is None:
        db.add(Sitting(id=a.session_id, learner_id=a.learner_id, started_at=row.presented_at, last_at=row.answered_at))
        db.flush()  # the session first: with no relationship() between them, the ORM does not order the two inserts
    elif sitting.learner_id != a.learner_id:
        raise Conflict(f"Session {a.session_id} belongs to another learner.")
    else:
        if sitting.policy is None:  # an engine session keeps the start it was given: its time limit counts from there
            sitting.started_at = min(utc(sitting.started_at), row.presented_at)
        sitting.last_at = max(utc(sitting.last_at), row.answered_at)
    db.add(row)
    db.commit()
    if not is_trial:
        _copy_answer(db, a.decision_id, a.event_id, logged_mode, right, row.answered_at)
    return Ack(event_id=a.event_id, first_correct=right, duplicate=False)


def _copy_answer(db: Session, decision_id: str | None, event_id: str, mode: str, right: bool, at: datetime) -> None:
    """The shared recommender's copy of the decision gets its answer (engine/shared.py); a copy, never a failure."""
    d = db.get(Decision, decision_id) if decision_id is not None else None
    if d is not None:
        from flashtap.engine import shared  # here: the engine imports this module

        shared.log_answer(db, d, event_id, mode, right, at)


def _check_decision(db: Session, a: AttemptIn, r: rounds.Round) -> None:
    """An attempt that names a decision answers the round that decision chose, in its session, once."""
    d = db.get(Decision, a.decision_id)
    if d is None or d.learner_id != a.learner_id or d.session_id != a.session_id:
        raise ValueError(f"No decision {a.decision_id} in session {a.session_id} for this learner.")
    chosen = (d.action, d.mode, d.version, d.choices, d.seed, d.content, d.level)
    if d.action == "choice":  # the round is the offer the learner picked
        o = logged(d).offered(d.picked)
        if o is None:
            raise ValueError(f"Decision {a.decision_id} is a choice nobody has picked from yet.")
        chosen = ("round", o.mode, o.version, o.choices, o.seed, o.content, o.level)
    if chosen != ("round", r.mode.value, r.version, r.choices, r.seed, r.content, r.level):
        raise ValueError(f"Decision {a.decision_id} chose a different round.")
    other = db.scalar(select(Attempt.event_id).where(Attempt.decision_id == a.decision_id))
    if other is not None:
        raise Conflict(f"Decision {a.decision_id} was already answered by event {other}.")


def strike(db: Session, event_id: str, reason: str, at: datetime | None = None) -> None:
    """Strike an attempt out of every estimate (a tombstone; the attempt itself stays in the log). Striking twice keeps
    the first reason."""
    x = db.get(Attempt, event_id)
    if x is None:
        raise KeyError(f"No attempt {event_id}.")
    reason = " ".join(reason.split())[:200] or "struck out by a grown-up"
    hold(db, x.learner_id)
    first = db.get(Tombstone, event_id) is None
    if first:
        db.add(Tombstone(event_id=event_id, reason=reason, at=at or now()))
    db.commit()
    d = db.get(Decision, x.decision_id) if x.decision_id is not None else None
    if first and d is not None:
        from flashtap.engine import shared  # here: the engine imports this module

        shared.log_strike(db, d, event_id, x.mode, at or now())


# Ratings


class RatingIn(BaseModel):
    """`POST /api/attempts/{event_id}/rating`: how the learner said the round was, on three faces."""

    value: Literal[-1, 0, 1]
    scale: engagement.Scale = "enjoyment"


class RatingAck(BaseModel):
    event_id: str
    scale: engagement.Scale
    value: int
    duplicate: bool


def rate(db: Session, event_id: str, body: RatingIn, at: datetime | None = None) -> RatingAck:
    """Keep a rating of a recorded round: once per round and scale. Sent again with the same face it is
    acknowledged; with another it is refused (409), as an attempt is: a log entry is never rewritten."""
    x = db.get(Attempt, event_id)
    if x is None:
        raise KeyError(f"No attempt {event_id}: a round is rated once it is recorded.")
    hold(db, x.learner_id)
    old = db.get(Rating, (event_id, body.scale))
    if old is not None:
        db.rollback()
        if old.value != body.value:
            raise Conflict(f"Round {event_id} is already rated {old.value}; a rating is never rewritten.")
        return RatingAck(event_id=event_id, scale=body.scale, value=old.value, duplicate=True)
    db.add(Rating(event_id=event_id, scale=body.scale, learner_id=x.learner_id, value=body.value, at=at or now()))
    db.commit()
    return RatingAck(event_id=event_id, scale=body.scale, value=body.value, duplicate=False)


def ratings(db: Session, learner_id: str, *, include_trial: bool = True) -> list[Rated]:
    q = (
        select(Rating, Attempt.session_id, Attempt.mode)
        .join(Attempt, Attempt.event_id == Rating.event_id)
        .where(Rating.learner_id == learner_id)
    )
    if not include_trial:
        q = q.where(Attempt.trial.is_(False))
    q = q.order_by(Rating.at, Rating.event_id)
    return [
        Rated(
            event_id=r.event_id,
            session_id=sid,
            mode=mode,
            scale=cast("engagement.Scale", r.scale),
            value=r.value,
            at=utc(r.at),
        )
        for r, sid, mode in db.execute(q).all()
    ]


# Overrides


class OverrideIn(BaseModel):
    """`POST /api/v1/learners/{id}/overrides`: a grown-up's observation of one skill (spec §15 "scoped human
    observation"): the skill is its scope, `observer` its source label."""

    skill: str = Field(min_length=1, max_length=80)
    says: Says
    observer: Observer
    note: str = Field(default="", max_length=200)


def told(db: Session, learner_id: str) -> list[Told]:
    """Every override for the learner, withdrawn ones too, oldest first."""
    q = select(Override).where(Override.learner_id == learner_id).order_by(Override.at, Override.id)
    return [
        Told(
            id=x.id,
            skill=x.skill,
            says=cast("Says", x.says),
            observer=cast("Observer", x.observer),
            note=x.note,
            at=utc(x.at),
            withdrawn_at=utc(x.withdrawn_at) if x.withdrawn_at is not None else None,
        )
        for x in db.scalars(q)
    ]


def tell(db: Session, learner_id: str, body: OverrideIn, skills: set[str], at: datetime | None = None) -> Told:
    get_learner(db, learner_id)
    if body.skill not in skills:
        raise ValueError(f"No skill {body.skill} in the content packs.")
    note = " ".join(body.note.split())
    hold(db, learner_id)  # stamped under the lock, as attempts are, so a replay knows which decisions saw it
    x = Override(
        id=uuid.uuid4().hex,
        learner_id=learner_id,
        skill=body.skill,
        says=body.says,
        observer=body.observer,
        note=note,
        at=at or now(),
    )
    db.add(x)
    db.commit()
    return next(t for t in told(db, learner_id) if t.id == x.id)


def withdraw(db: Session, learner_id: str, override_id: str, at: datetime | None = None) -> None:
    """Stop an override counting from now. Withdrawing twice keeps the first time."""
    hold(db, learner_id)
    # Read under the lock, fresh from the database: a copy read before it could miss a withdrawal committed meanwhile
    # and overwrite its time, which would change what a decision made between the two saw on replay.
    x = db.get(Override, override_id, populate_existing=True)
    if x is None or x.learner_id != learner_id:
        db.rollback()
        raise KeyError(f"No override {override_id} for this learner.")
    if x.withdrawn_at is None:
        x.withdrawn_at = at or now()
    db.commit()


def events(db: Session, learner_id: str) -> list[Event]:
    """The learner's log, oldest first, each attempt with its tombstone's reason when struck."""
    q = (
        select(Attempt, Tombstone.reason, Tombstone.at)
        .outerjoin(Tombstone, Tombstone.event_id == Attempt.event_id)
        .where(Attempt.learner_id == learner_id)
        .order_by(Attempt.presented_at, Attempt.event_id)
    )
    return [
        Event(
            event_id=x.event_id,
            session_id=x.session_id,
            mode=x.mode,
            version=x.version,
            choices=x.choices,
            seed=x.seed,
            level=x.level,
            content=x.content,
            mechanic=x.mechanic,
            options=x.options,
            skills=[SkillUse(skill=s["skill"], role=s["role"]) for s in x.skills],
            asked=x.asked,
            presented_at=utc(x.presented_at),
            answered_at=utc(x.answered_at),
            first_answer=x.first_answer,
            first_correct=x.first_correct,
            tries=x.tries,
            outcome=x.outcome,
            struck=reason,
            received_at=utc(x.received_at),
            struck_at=utc(at) if (at := cast("datetime | None", struck_at)) is not None else None,  # None: not struck
            decision_id=x.decision_id,
            distractor=x.distractor,
            traps=x.traps,
            trial=bool(x.trial),
            taps=x.taps,
        )
        for x, reason, struck_at in db.execute(q).all()
    ]


# The running score


class RunningScore(BaseModel):
    """`GET /api/learners/{id}/score`: every round the learner has answered, ever, by whether the first answer was
    right. All time, not per session: the number a child sees grow. Struck rounds are left out (a grown-up said they
    were not the learner's answer), and so are rounds never answered, which are never recorded."""

    right: int
    wrong: int


def score(db: Session, learner_id: str) -> RunningScore:
    get_learner(db, learner_id)
    # Counted in the database, not from `events`: the score is read on every visit to Play, and the log grows forever.
    q = (
        select(Attempt.first_correct, func.count())
        .outerjoin(Tombstone, Tombstone.event_id == Attempt.event_id)
        .where(Attempt.learner_id == learner_id, Tombstone.event_id.is_(None))
        .group_by(Attempt.first_correct)
    )
    counts = {bool(right): n for right, n in db.execute(q)}
    return RunningScore(right=counts.get(True, 0), wrong=counts.get(False, 0))


# Reports


class Profile(BaseModel):
    """`GET /api/learners/{id}/profile`: the learner, what was recorded and every skill's estimates and state."""

    learner: LearnerRow
    sessions: int
    struck: int
    models: list[ModelInfo]
    skills: list[SkillReport]
    misconceptions: list[MisconceptionReport]  # every one a round has offered them, suspected first
    engagement: Engagement


def offered(made: list[Logged]) -> list[Offered]:
    """Every choice between two activities in the learner's decisions."""
    out: list[Offered] = []
    for d in made:
        if d.action is Action.CHOICE and d.offers is not None and len(d.offers) == 2:
            o = d.offered(d.picked)
            out.append(
                Offered(
                    first=d.offers[0].mode,
                    second=d.offers[1].mode,
                    picked=o.mode if o is not None else None,
                    at=d.picked_at,
                )
            )
    return out


def profile(
    db: Session,
    learner_id: str,
    skills: list[SkillInfo],
    log: list[Event] | None = None,
    said: list[Told] | None = None,
    rated: list[Rated] | None = None,
    made: list[Logged] | None = None,
) -> Profile:
    log = events(db, learner_id) if log is None else log
    said = told(db, learner_id) if said is None else said
    rated = ratings(db, learner_id, include_trial=False) if rated is None else rated
    made = decisions(db, learner_id) if made is None else made
    names = {m.value: n for m, (n, _) in rounds.MODE_NAMES.items()}
    return Profile(
        learner=learner_row(db, learner_id),
        sessions=db.scalar(select(func.count()).select_from(Sitting).where(Sitting.learner_id == learner_id)) or 0,
        struck=sum(e.struck is not None for e in log),
        models=MODELS,
        skills=skill_reports(log, skills, said),
        misconceptions=misconceptions.report(log, known_misconceptions()),
        engagement=engagement.report(log, rated, offered(made), names),
    )


# The Flashtap player's moves (0.38.0, docs/player.md; logged by `flashtap.player.activity`)


class Move(StrEnum):
    """What the player's step rule did (docs/player.md, "The step rule"; logged by `flashtap.player.activity`)."""

    STEP_UP = "step_up"  # right enough times running: the next round one step harder
    STEP_DOWN = "step_down"  # wrong enough times running: one step easier
    SKIP = "skip"  # still failing at the lowest step: the topic is left for now
    TOPIC_DONE = "topic_done"  # enough rounds played, or enough right at the topic's top step
    RESTART = "restart"  # the journey ran out: started again, each topic a step higher
    REPEAT = "repeat"  # no fresh round left at a step: one already answered shown again (weaker evidence)
    CLIP_MISSING = "clip_missing"  # a line's clip failed to play on the device: the browser's voice said it


class PathRow(BaseModel):
    """A move as the export carries it."""

    event_id: str
    session_id: str
    journey_id: str
    kind: Move
    mode: str | None
    step_from: int | None
    step_to: int | None
    attempt_id: str | None
    rule: dict[str, Any]
    detail: dict[str, Any]
    at: datetime
    received_at: datetime


def path_of(db: Session, learner_id: str) -> list[PathRow]:
    """A learner's moves on the player, oldest first (their export, and the nightly job's reading of the path)."""
    rows = db.scalars(
        select(PlayerEvent).where(PlayerEvent.learner_id == learner_id).order_by(PlayerEvent.at, PlayerEvent.event_id)
    )
    return [
        PathRow(
            event_id=x.event_id,
            session_id=x.session_id,
            journey_id=x.journey_id,
            kind=Move(x.kind),
            mode=x.mode,
            step_from=x.step_from,
            step_to=x.step_to,
            attempt_id=x.attempt_id,
            rule=x.rule,
            detail=x.detail,
            at=utc(x.at),
            received_at=utc(x.received_at),
        )
        for x in rows
    ]


class SessionOut(BaseModel):
    id: str
    started_at: datetime
    last_at: datetime
    policy: str | None = None  # an engine session's policy and settings (absent before 0.6.0)
    config: Config | None = None


class GameRow(BaseModel):
    """A game offered to a learner, as it is kept (models.GamePlay)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    game: str
    player: str
    offered_at: datetime
    session_id: str | None
    seq: int | None
    declined_at: datetime | None
    started_at: datetime | None
    run_id: int | None
    ladder_version: int | None
    level: int | None
    levels: int | None
    ended_at: datetime | None
    tried: int | None
    finished: bool | None
    score: float | None


def games_of(db: Session, learner_id: str) -> list[GameRow]:
    rows = db.scalars(
        select(GamePlay).where(GamePlay.learner_id == learner_id).order_by(GamePlay.offered_at, GamePlay.id)
    )
    return [GameRow.model_validate(x) for x in rows]


class Export(BaseModel):
    """Everything held about one learner (§17), and the estimates made from it, so a rebuild can be checked."""

    # @2 (0.6.0) adds the engine's decisions and each session's policy; @3 (0.7.0) each attempt's and decision's
    # content packs; @4 (0.8.0) ratings, a grown-up's overrides, and choices with their picks; @5 (0.11.0) each
    # attempt's and decision's step of difficulty; @6 (0.12.0) each attempt's distractor and traps, each decision's
    # probe, and each skill's fluency and suspected misconceptions; @7 (0.13.0) each skill's transfer evidence, and
    # generalised read from it; @8 (0.38.0) the Flashtap player's moves; @9
    # (0.126.0) the games offered and played. Older files still read, with none of what
    # they lack.
    format: Literal[
        "flashtap-learner@1",
        "flashtap-learner@2",
        "flashtap-learner@3",
        "flashtap-learner@4",
        "flashtap-learner@5",
        "flashtap-learner@6",
        "flashtap-learner@7",
        "flashtap-learner@8",
        "flashtap-learner@9",
    ] = "flashtap-learner@9"
    exported_at: datetime
    app_version: str
    learner: LearnerRow
    sessions: list[SessionOut]
    events: list[Event]
    decisions: list[Logged] = Field(default_factory=list[Logged])
    ratings: list[Rated] = Field(default_factory=list[Rated])
    overrides: list[Told] = Field(default_factory=list[Told])
    path: list[PathRow] = Field(default_factory=list[PathRow])  # the player's moves (@8)
    games: list[GameRow] = Field(default_factory=list[GameRow])  # (@9)
    models: list[ModelInfo]
    skills: list[SkillReport]


def sessions_of(db: Session, learner_id: str) -> list[SessionOut]:
    rows = db.scalars(select(Sitting).where(Sitting.learner_id == learner_id).order_by(Sitting.started_at, Sitting.id))
    return [
        SessionOut(
            id=x.id,
            started_at=utc(x.started_at),
            last_at=utc(x.last_at),
            policy=x.policy,
            config=Config.model_validate(x.config) if x.config is not None else None,
        )
        for x in rows
    ]


def logged(x: Decision) -> Logged:
    from flashtap.templates.runtime import split_candidate_key

    version_num = int(x.policy.rsplit("@", 1)[1]) if "@" in x.policy else 0
    template_id: str | None = None
    target_skill: str | None = None
    if version_num >= 62 and x.mode is not None:
        template_id, target_skill = split_candidate_key(x.mode)
    return Logged(
        id=x.id,
        session_id=x.session_id,
        seq=x.seq,
        at=utc(x.at),
        policy=x.policy,
        action=Action(x.action),
        mode=x.mode,
        version=x.version,
        choices=x.choices,
        seed=x.seed,
        level=x.level,
        probe=x.probe,
        content=x.content,
        skill=x.skill,
        rationale=[Why(w) for w in x.rationale],
        probability=x.probability,
        candidates=[Candidate.model_validate(c) for c in x.candidates],
        offers=[Offer.model_validate(o) for o in x.offers] if x.offers is not None else None,
        rate=x.rate,
        picked=x.picked,
        picked_at=utc(x.picked_at) if x.picked_at is not None else None,
        template_id=template_id,
        target_skill=target_skill,
        snapshots=x.snapshots,
    )


def decisions(db: Session, learner_id: str) -> list[Logged]:
    q = (
        select(Decision)
        .where(Decision.learner_id == learner_id)
        .order_by(Decision.at, Decision.session_id, Decision.seq)
    )
    return [logged(x) for x in db.scalars(q)]


def picks_of(db: Session, learner_id: str) -> list[Pick]:
    """The choices between two activities the learner answered, as `engine.replay.picks` reads them from the decisions,
    but from only the columns it needs: every round ever dealt is a decision row with its candidates, and rebuilding
    all of them to find the few picks made each next round slower with every round played (0.58.1)."""
    q = (
        select(Decision.offers, Decision.picked, Decision.picked_at)
        .where(
            Decision.learner_id == learner_id, Decision.action == Action.CHOICE.value, Decision.picked_at.is_not(None)
        )
        .order_by(Decision.at, Decision.session_id, Decision.seq)
    )
    out: list[Pick] = []
    for offers, picked, picked_at in db.execute(q):
        if offers is None or picked_at is None or picked is None or not 0 <= picked < len(offers):
            continue
        chosen = Offer.model_validate(offers[picked])
        other = Offer.model_validate(offers[1 - picked]) if len(offers) == 2 else chosen
        out.append(Pick(picked=chosen.mode, passed=other.mode, at=utc(picked_at)))
    return out


def export(db: Session, learner_id: str, skills: list[SkillInfo], at: datetime | None = None) -> Export:
    # One read of the log for both the events and the estimates: a second read could see a round recorded or
    # struck in between (READ COMMITTED), and the export would then not rebuild to its own estimates.
    log, said, rated, made = (
        events(db, learner_id),
        told(db, learner_id),
        ratings(db, learner_id),
        decisions(db, learner_id),
    )
    p = profile(db, learner_id, skills, log, said, rated, made)
    return Export(
        exported_at=at or now(),
        app_version=__version__,
        learner=p.learner,
        sessions=sessions_of(db, learner_id),
        events=log,
        decisions=made,
        ratings=rated,
        overrides=said,
        path=path_of(db, learner_id),
        games=games_of(db, learner_id),
        models=p.models,
        skills=p.skills,
    )


# The export format each per-skill field was first recorded in: an older export read today gets the field's default,
# which is not what the log rebuilds to, so a rebuild leaves it out rather than calling it a difference. The rules of
# a field it did record are compared as they are now: a state read by a rule since changed (Generalised, 0.13.0) is
# reported, as it is a real difference.
ADDED: dict[str, int] = {"told": 4, "fluency": 6, "suspected": 6, "transfer": 7}


def rebuild(saved: Export, skills: list[SkillInfo] | None = None) -> list[str]:
    """Rebuild the estimates from an export's events and say where they differ from the ones it carries (none: the
    log reproduces them exactly). `skills` defaults to the skills the export reported on, so an export from an older
    pack still compares like with like."""
    known = (
        skills
        if skills is not None
        else [SkillInfo(id=s.skill, title=s.title, domain=s.domain, strand=s.strand) for s in saved.skills]
    )
    at = int(saved.format.rsplit("@", 1)[1])
    absent = frozenset(f for f, since in ADDED.items() if at < since)
    return differences(saved.skills, skill_reports(saved.events, known, saved.overrides), absent)

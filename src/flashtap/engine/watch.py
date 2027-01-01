"""What play decides about a template on watch (learning-research `design/flashtap-way-forward.md`, phase 3 steps 2
and 3 and its check): it is made live, or pulled back to draft, by its first answers. No one approves either.

- **Counted**: the first answer to the first showing of a made round that was on watch, at the template's latest
  version, from any learner. A rushed answer, an answer struck by a grown-up and an answer to a round shown before
  (`picker.first_showings`) are left out: none of them says how good the round is.
- **Live**: `LIVE_ANSWERS` counted answers and a share right clearly above chance for the tiles the rounds offered
  (`clearly_above`: fewer than `ALPHA` of runs of pure guessing would do as well). It must still pass the checks a
  grown-up's publish does; a template that does not is pulled, with that as the reason.
- **Pulled**: `PULL_ANSWERS` counted answers and a share right no better than chance, or a grown-up's "Not this". It
  goes back to draft, its unplayed rounds are withdrawn, and it is not ready again (`pulled_at`) until a later
  version has a clean review.
- **Three weeks**: from the night a template first entered a set (`entered`, kept by the night job). One that gets
  there with too few answers is not pulled: the limit of three rounds a night is lifted for it (`overdue`, read by
  `made.make`) and the weekly report names it.

Every step is a row of `watch_events`, with the counts it was decided on, so the report and whoever repairs a pulled
template can read why. `settle` is run by the night job before it makes the sets.
"""

import logging
import uuid
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import exp, lgamma, log
from pathlib import Path
from typing import Any, cast

from sqlalchemy import CursorResult, Engine, select, update
from sqlalchemy.orm import Session
from strata_python import oslib
from strata_python.templates.store import TemplateStore

from flashtap import settings, voice
from flashtap.engine import marks
from flashtap.learners import models, taps
from flashtap.learners.models import Attempt, Decision, MadeRound, Tombstone, WatchEvent, utc
from flashtap.mechanics import Mode

log_ = logging.getLogger(__name__)

ENTERED, LIVE, PULLED, NOT_THIS = "entered", "live", "pulled", "not_this"
NOTE_MAX = 500  # `WatchEvent.note`: the route and the command both refuse a longer one before anything is changed
LIVE_ANSWERS = 15  # counted answers before a template can be made live
PULL_ANSWERS = 6  # and before it can be pulled for doing no better than chance
ALPHA = 0.05  # "clearly above chance": guessing alone does this well less often than one time in twenty
# A board with no tiles to tap (a word typed, pieces placed) cannot be guessed at one in N. It is held to this
# instead, so that one right answer in fifteen does not make it live. A guess: no such template has been on watch.
OPEN_CHANCE = 0.2
LIMIT = timedelta(weeks=3)
WAITS = "waits_for_voice"  # in `settle`'s result only: good answers, and clips a publish needs not yet made
CLIP_MISSING = "ASSETS_CLIP_MISSING"  # strata-python's verifier, for a template that `requires_audio_clips`
AT_CHANCE, NOT_VERIFIED, BY_A_GROWN_UP = "no_better_than_chance", "publish_verification_failed", "not_this"


@dataclass(frozen=True)
class Standing:
    """A template's counted answers on watch at one version."""

    template_id: str
    version: int
    answers: int = 0
    right: int = 0
    chance: float = 0.0  # the mean chance of a lucky first tap over the counted answers
    left_out: int = 0  # rushed, struck or to a round shown before

    def counts(self) -> dict[str, Any]:
        return {
            "answers": self.answers,
            "right": self.right,
            "chance": round(self.chance, 3),
            "left_out": self.left_out,
        }


def clearly_above(right: int, n: int, chance: float) -> bool:
    """Whether `right` of `n` is more than guessing at `chance` would give but one time in twenty: the upper tail of
    the binomial. The tile counts of the rounds differ a little, so `chance` is their mean, which is near enough.
    Each term is worked in logarithms: a template can stay undecided for a thousand answers, and the plain
    coefficient of that many is past what a float holds."""
    if n <= 0 or right <= 0:
        return False
    p = min(max(chance, 0.0), 1.0)
    if p in (0.0, 1.0):
        return p == 0.0
    lp, lq = log(p), log(1 - p)
    tail = sum(
        exp(lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1) + k * lp + (n - k) * lq) for k in range(right, n + 1)
    )
    return tail < ALPHA


def verdict(s: Standing) -> str | None:
    """`LIVE`, `PULLED` or None (still on watch) for a standing."""
    # The chances were summed as floats: fifteen thirds come to a hair under five, and five right is at chance.
    if s.answers >= PULL_ANSWERS and s.right <= s.chance * s.answers + 1e-9:
        return PULLED
    if s.answers >= LIVE_ANSWERS and clearly_above(s.right, s.answers, s.chance):
        return LIVE
    return None


def _chance(options: int) -> float:
    return 1 / options if options >= 2 else OPEN_CHANCE


def standings(db: Session, versions: Mapping[str, int]) -> dict[str, Standing]:
    """The standing of each template in `versions` (template -> the version on watch)."""
    if not versions:
        return {}
    rounds = {
        r.id: r.template_id
        for r in db.scalars(select(MadeRound).where(MadeRound.watch, MadeRound.template_id.in_(sorted(versions))))
        if r.template_id is not None and r.version == versions[r.template_id]
    }
    tally: dict[str, list[float]] = {t: [0, 0, 0.0, 0] for t in versions}  # answers, right, chance summed, left out
    if rounds:
        kept = Decision.picker
        shown: dict[str, tuple[str, bool]] = {}  # decision -> (template, whether it was the round's first showing)
        for id_, made_id, again, back, unseen in db.execute(
            select(
                Decision.id,
                kept["made"].as_string(),
                kept["again"].as_boolean(),
                kept["back"].as_boolean(),
                kept["unseen"].as_boolean(),
            ).where(Decision.policy.like("picker@%"), Decision.picker.is_not(None))
        ):
            if made_id in rounds and not unseen:
                shown[id_] = (rounds[made_id], not (again or back))
        struck = set(db.scalars(select(Tombstone.event_id)))
        for a in db.scalars(select(Attempt).where(Attempt.decision_id.in_(sorted(shown)))):
            tid, first = shown[a.decision_id or ""]
            t = tally[tid]
            rushed = taps.rushed(taps.read(a.taps), a.first_correct)
            if not first or rushed or a.event_id in struck or a.outcome == "left":
                t[3] += 1
                continue
            t[0] += 1
            t[1] += a.first_correct
            t[2] += _chance(a.options)
    return {
        tid: Standing(tid, versions[tid], int(n), int(right), chance / n if n else 0.0, int(out))
        for tid, (n, right, chance, out) in tally.items()
    }


# The record.


def _note(
    db: Session,
    template_id: str,
    version: int,
    event: str,
    now: datetime,
    *,
    reason: str | None = None,
    note: str | None = None,
    counts: Mapping[str, Any] | None = None,
) -> None:
    db.add(
        WatchEvent(
            id=uuid.uuid4().hex,
            template_id=template_id,
            version=version,
            event=event,
            at=now,
            reason=reason,
            note=note,
            counts=dict(counts) if counts is not None else None,
        )
    )


def events(db: Session, since: datetime | None = None, until: datetime | None = None) -> list[WatchEvent]:
    """The record, oldest first."""
    q = select(WatchEvent).order_by(WatchEvent.at, WatchEvent.id)
    if since is not None:
        q = q.where(WatchEvent.at >= since)
    if until is not None:
        q = q.where(WatchEvent.at < until)
    return list(db.scalars(q))


def pulled_at(db: Session) -> dict[str, int]:
    """Each pulled template and the latest version it was pulled at. It is not ready again until a later version has
    a clean review (`made.watching`)."""
    out: dict[str, int] = {}
    for tid, version in db.execute(
        select(WatchEvent.template_id, WatchEvent.version).where(WatchEvent.event == PULLED)
    ):
        out[tid] = max(out.get(tid, version), version)
    return out


def entered(db: Session) -> dict[tuple[str, int], datetime]:
    """When each template's version first entered a set."""
    return {
        (tid, version): utc(at)
        for tid, version, at in db.execute(
            select(WatchEvent.template_id, WatchEvent.version, WatchEvent.at)
            .where(WatchEvent.event == ENTERED)
            .order_by(WatchEvent.at.desc())
        )
    }


def note_entered(db: Session, now: datetime, *, commit: bool = True) -> list[str]:
    """Record the templates that are in a set on watch for the first time. Run whenever a set is made
    (`made.make`), by the night job or by hand, so the three weeks run from that night. `made.make` passes
    `commit=False` so the entries are kept with the set, in its one commit: a failure here after the set was
    kept would be recorded as a failed night beside a good set."""
    known = entered(db)
    fresh = sorted(
        {
            (tid, version)
            for tid, version in db.execute(select(MadeRound.template_id, MadeRound.version).where(MadeRound.watch))
            if tid is not None and (tid, version) not in known
        }
    )
    for tid, version in fresh:
        _note(db, tid, version, ENTERED, now)
    if commit:
        db.commit()
    return [tid for tid, _ in fresh]


def _settled(db: Session) -> set[tuple[str, int]]:
    return {
        (tid, version)
        for tid, version in db.execute(
            select(WatchEvent.template_id, WatchEvent.version).where(WatchEvent.event.in_((LIVE, PULLED)))
        )
    }


def overdue(db: Session, engine: Engine, now: datetime) -> dict[str, datetime]:
    """The templates on watch now for more than three weeks, and when each entered. Only what is still on watch: an
    entry of a version since replaced, or of a template a grown-up published, lifts no limit and is named nowhere."""
    since = entered(db)
    return {
        tid: since[(tid, version)]
        for tid, version in on_watch(db, engine).items()
        if now - since[(tid, version)] > LIMIT
    }


# What is done about it.


def withdraw(db: Session, template_id: str | None, mode: str | None = None, version: int | None = None) -> int:
    """Take a template's unplayed rounds (or, with no template, a built-in kind's) out of every learner's set, only
    those of `version` when one is given. They keep their rows, which the log points to."""
    which = [MadeRound.template_id == template_id if template_id is not None else MadeRound.mode == mode]
    if version is not None and template_id is not None:
        which.append(MadeRound.version == version)
    done = db.execute(update(MadeRound).where(*which, MadeRound.state == "unplayed").values(state="withdrawn"))
    return int(cast("CursorResult[Any]", done).rowcount or 0)


def _keep(db: Session, add: Callable[[], None]) -> None:
    """Write the record of a step the template store has already taken. The store commits on a connection of its
    own, so the two cannot be one transaction: a failed commit here is tried once more, so that a template is not
    left live with no record. A pull whose record is lost mends itself: the draft is still ready, stays on watch,
    and is pulled again the next night."""
    try:
        add()
        db.commit()
    except Exception:
        db.rollback()
        add()
        db.commit()


@contextmanager
def _deciding() -> Generator[None]:
    """One at a time, across processes: a pull and the last look before a publish. The store's publish compares
    nothing, so without this a grown-up's "Not this" landing between that look and the write would be published
    over. Both run on the machine that holds Flashtap's home, so a file lock there is enough."""
    home = Path(settings.SETTINGS.home())
    home.mkdir(parents=True, exist_ok=True)
    with (home / ".watch.lock").open("a+") as lock, oslib.file_lock(lock):
        yield


def pull(
    engine: Engine,
    db: Session,
    template_id: str,
    now: datetime,
    *,
    reason: str,
    note: str | None = None,
    counts: Mapping[str, Any] | None = None,
    version: int | None = None,
) -> bool:
    """Pull a template that has never been live back to draft, with the reason kept, and withdraw its unplayed
    rounds. False when it is not such a template (live, retired or unknown), or is no longer at `version`, the one
    the answers were about (a repaired version saved meanwhile is not blocked by them): nothing is changed."""
    store = TemplateStore(engine, models.TEMPLATES)
    with _deciding():
        row = store.get_template(template_id)
        if row is None or row.status not in marks.NEVER_LIVE or row.live_version is not None:
            return False
        if version is not None and row.latest_version != version:
            return False
        if row.status != "draft":
            # Raises ValueError when it changed meanwhile: whoever changed it decides, and tomorrow night looks again.
            store.set_status(template_id, "draft", note=f"pulled from watch ({reason})")
        at = row.latest_version

        def add() -> None:
            _note(db, template_id, at, PULLED, now, reason=reason, note=note, counts=counts)
            withdraw(db, template_id)

        _keep(db, add)
    log_.warning("pulled from watch: template=%s version=%d reason=%s", template_id, row.latest_version, reason)
    return True


def _go_live(engine: Engine, db: Session, s: Standing, now: datetime, voice_store: voice.Store | None) -> str | None:
    """Make a template live as a grown-up's publish would, by the same checks (with `voice_store`, that its clips
    are there). Returns what happened: `LIVE`, `PULLED`, `WAITS` (for its clips), or None when it moved on while it
    was being checked."""
    from flashtap.templates import api as templates_api

    store = TemplateStore(engine, models.TEMPLATES)
    report = templates_api.verify_version(engine, s.template_id, s.version, mode="publish", voice_store=voice_store)
    if report is not None and not report.ok:
        failed = {i.code for i in report.issues if i.severity == "error"}
        if failed == {CLIP_MISSING}:
            # Its answers are good and only its clips are wanting. That is no fault of the template: it stays on
            # watch, and goes live the night after a voice build has made them.
            return WAITS
    if report is None or not report.ok:
        done = pull(engine, db, s.template_id, now, reason=NOT_VERIFIED, counts=s.counts(), version=s.version)
        return PULLED if done else None
    version = store.get_version(s.template_id, s.version)
    summary = {**((version.review_summary if version is not None else None) or {}), **templates_api.summary_of(report)}
    # Read again, the checks having taken a while: a version saved or a publish by hand meanwhile wins, and the
    # answers to the older version make nothing live. Under the lock a pull takes, so a grown-up's "Not this" is
    # either seen here or finds the template live. (A version saved or a publish by hand takes no lock: one in the
    # moment between this read and the store's write is not caught.)
    with _deciding():
        row = store.get_template(s.template_id)
        if (
            row is None
            or row.status not in marks.NEVER_LIVE
            or row.live_version is not None
            or row.latest_version != s.version
            or pulled_at(db).get(s.template_id, 0) >= s.version
        ):
            return None
        note = f"made live by play ({s.right} of {s.answers} right)"
        live = store.publish(s.template_id, s.version, review_summary=summary, note=note)
        if s.template_id in Mode._value2member_map_:
            # A built-in kind's own status is kept in step, as a publish by hand keeps it.
            templates_api.sync_legacy_status(engine, db, row, live, Mode(s.template_id), "live", note)

    def add() -> None:
        _note(db, s.template_id, s.version, LIVE, now, counts=s.counts())
        # Its rounds still waiting are rounds of a live template now: with the mark left on, play would refuse them
        # (`sessions` plays a round on watch only while its template has never been live).
        db.execute(
            update(MadeRound)
            .where(MadeRound.template_id == s.template_id, MadeRound.version == s.version, MadeRound.watch)
            .values(watch=False)
        )

    _keep(db, add)
    log_.info("made live by play: template=%s version=%d %s", s.template_id, s.version, s.counts())
    return LIVE


def mend(db: Session, engine: Engine) -> int:
    """Clear the watch mark on the made rounds of a template that is live at their version. `_go_live` does it as it
    publishes, but the store's publish and that write are two commits, and a publish by hand clears nothing: with
    the mark left on, play would refuse the rounds. Run at the start of every `settle`."""
    store = TemplateStore(engine, models.TEMPLATES)
    marked = db.execute(select(MadeRound.template_id, MadeRound.version).where(MadeRound.watch)).all()
    n = 0
    for tid, version in sorted({(str(t), v) for t, v in marked if t is not None}):
        row = store.get_template(tid)
        if row is not None and row.live_version == version:
            done = db.execute(
                update(MadeRound)
                .where(MadeRound.template_id == tid, MadeRound.version == version, MadeRound.watch)
                .values(watch=False)
            )
            n += int(cast("CursorResult[Any]", done).rowcount or 0)
    db.commit()
    return n


def on_watch(db: Session, engine: Engine) -> dict[str, int]:
    """The templates on watch now and the version each is at: entered, never live, and nothing decided."""
    store = TemplateStore(engine, models.TEMPLATES)
    done = _settled(db)
    out: dict[str, int] = {}
    for tid, version in entered(db):
        row = store.get_template(tid)
        if (
            row is not None
            and (tid, version) not in done
            and row.status in marks.NEVER_LIVE
            and row.live_version is None
            and row.latest_version == version
        ):
            out[tid] = version
    return out


def release_trials(engine: Engine) -> list[str]:
    """Take every template the retired two-stage trial left in `trial` back to draft, so it is an ordinary ready
    draft: on watch when the night job first makes it. Its clean review is on its version still. A live template
    that had a later version on trial is left as it is: only its live version is played. Run at the start of
    every `settle`, and does nothing once none is left."""
    store = TemplateStore(engine, models.TEMPLATES)
    out: list[str] = []
    for row in store.list_templates(status="trial"):
        if row.live_version is None:
            store.set_status(row.id, "draft", note="the trial machinery is retired: on watch when first made")
            out.append(row.id)
    return out


def settle(
    engine: Engine, db: Session, now: datetime, *, voice_store: voice.Store | None = None
) -> dict[str, list[str]]:
    """Make live or pull every template on watch whose answers say so. One template's failure does not stop the
    rest: it stays on watch and tomorrow night looks again."""
    out: dict[str, list[str]] = {LIVE: [], PULLED: [], WAITS: []}
    try:
        release_trials(engine)
        mend(db, engine)
    except Exception:
        db.rollback()
        log_.exception("the trials could not be released or the watch marks of live templates cleared")
    for tid, s in sorted(standings(db, on_watch(db, engine)).items()):
        try:
            what = verdict(s)
            if what == PULLED:
                done = pull(engine, db, tid, now, reason=AT_CHANCE, counts=s.counts(), version=s.version)
                what = PULLED if done else None
            elif what == LIVE:
                what = _go_live(engine, db, s, now, voice_store)
        except Exception:
            db.rollback()
            log_.exception("a template on watch could not be settled: %s", tid)
            continue
        if what is not None:
            out[what].append(tid)
    return out


def not_this(
    engine: Engine,
    db: Session,
    template_id: str | None,
    now: datetime,
    *,
    note: str | None = None,
    mode: str | None = None,
    version: int | None = None,
) -> dict[str, Any]:
    """A grown-up's "Not this": the template's unplayed rounds leave every set at once, and one on watch is pulled.
    A live template stays live (taking it down is the Templates page's job), as does a built-in kind, named by
    `mode` with no template, and a draft never made is left as it is; the use is logged either way. `version` is
    the version of the round that was refused, when the caller knows it: a later version on watch by now is not
    pulled for what an earlier one showed. The answer's `version` is the one pulled, or None."""
    row = TemplateStore(engine, models.TEMPLATES).get_template(template_id) if template_id is not None else None
    if row is None and (template_id is not None or mode is None):
        raise KeyError(f"There is no template {template_id!r}.")
    # Pulled only when it is on watch. A draft that has never been in a set loses nothing to play here, and a pull
    # would keep it from ever going on watch at this version.
    # At the version that is on watch: a repaired version saved in between is not the one refused.
    watching = on_watch(db, engine)
    at = watching.get(row.id) if row is not None else None
    was_pulled = (
        row is not None
        and at is not None
        and version in (None, at)
        and pull(engine, db, row.id, now, reason=BY_A_GROWN_UP, note=note, version=at)
    )
    withdrawn = 0 if was_pulled else withdraw(db, template_id, mode, version)
    name, noted = (row.id, version or row.latest_version) if row is not None else (str(mode), 0)
    _note(db, name, noted, NOT_THIS, now, note=note, counts={"pulled": was_pulled, "withdrawn": withdrawn})
    db.commit()
    return {
        "template_id": template_id,
        "pulled": was_pulled,
        "withdrawn": withdrawn,
        "version": at if was_pulled else None,
    }


def rows(db: Session, engine: Engine, now: datetime) -> Sequence[tuple[Standing, datetime | None, bool]]:
    """Each template on watch with its standing, when it entered and whether it is past the three weeks."""
    versions = on_watch(db, engine)
    since, late = entered(db), overdue(db, engine, now)
    return [(s, since.get((tid, s.version)), tid in late) for tid, s in sorted(standings(db, versions).items())]

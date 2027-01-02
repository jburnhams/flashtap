"""Work the server does on its own, on strata-python's job queue (`strata_python.tasks.queue`; 0.14.0).

The kinds. **Rounds make** (`engine/made.py`): each learner's next day of rounds, made at night. **Engine fit** (0.31.0): fit the scheduler's learned weights from every learner's decisions, check them
offline and on simulated learners, and write the result beside the settings (`engine/learned.py`), where the next
session takes it from if both checks passed; queued at every start, so the nightly rebuild refits from the day's play.
**Talk write** (0.17.0): fill the pools of varied lines around a round (`talk.write`, the write role of
strata-models), then queue a voice build so they are said in the recorded voice. **Voice build**: make every line
Flashtap says that has no clip yet, or whose clip came from another speak model or other settings (`voice.build`,
what `flashtap voice build` runs), with the talk lines filled in for every learner's nickname (`voice.wanted`). The owner asked for it to happen by
itself: new rounds bring new sentences (the first steps did), and a deploy restarts the server, so `start` queues one
build each time the server starts. `dedupe` keeps it to one at a time however often the server restarts, and the
`voice` resource keeps two builds from writing the clip store at once.

A build that leaves lines unmade (strata-models is away, or busy with something larger) raises `RetryLater`, so the
queue runs it again after `RETRY_S`, up to its retries (`RETRIES`); each run makes only what is still missing. A
line that fails every time ends the job as failed, its sentence in `error` (`GET /api/jobs`), and the next start tries
again. Every phonics sound is made too (strata-models' `sound`); a recording made on the Sounds screen is kept over it.
A learner added or renamed queues one more build (`learner_build`), so their name is said before they first play.

The queue's table is in the learner records' schema (`learners.models.JOBS`); the worker runs in the server process
(`server/app.py` `run_jobs`), each job in a process of its own at idle priority, so play never waits on it.
"""

import json
import logging
import time
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, cast

from sqlalchemy.engine import Engine
from strata_python import files
from strata_python.tasks.progress import report_progress
from strata_python.tasks.queue import Job, Queue, Worker
from strata_python.tasks.retry import RetryLater

from flashtap import soundclips, talk, verdicts, voice
from flashtap.learners import db as learner_db
from flashtap.learners import store
from flashtap.learners.models import JOBS

ENGINE_FIT = "engine_fit"
PLAYER_SYNC = "player_sync"
AGENT_VERDICT = verdicts.JOB
VOICE_BUILD = "voice_build"
SOUNDS_FETCH = "sounds_fetch"
TALK_WRITE = "talk_write"
STORY_RUN = "story_run"
STORY_EDIT = "story_edit"
ROUNDS_MAKE = "rounds_make"
VOICE_LINES = "voice_lines"
RETRY_S = 15 * 60.0  # strata-models restarts, or finishes a long batch, in minutes; no need to ask every few seconds
BUILD_S = 30 * 60.0  # then a voice build lets the jobs waiting behind it run: one of them makes tomorrow's rounds
ROUNDS_FIRST = 10  # rounds to play are made before any job already waiting: clips can come later, the day cannot
RETRIES = 8  # about two hours of trying, then the next start


def voice_build(job: Job) -> dict[str, Any]:
    """Make the clips that are missing or stale; the counts, and the sounds left to record, as the job's result.
    Options: `limit`, the first that many lines only (as `flashtap voice build --limit`), for a quick build."""
    # From before the lines are worked out: after a new version or template that alone can take the half hour. They are
    # kept (`voice.kept`), so the next try starts on the clips.
    until = time.monotonic() + BUILD_S
    # Only the kinds some learner can reach soon (the owner, 2026-12-01: "made on an as needed basis"), unless asked
    # for every line (`all`, as `flashtap voice build` does): about 4,000 of 33,000 lines for a learner at the start.
    modes = None if job.options.get("all") else reachable()
    wanted = (
        voice.wanted(nicknames(), modes, story_lines())
        if job.options.get("talk", True)
        else voice.lines_for(modes or [])
    )
    limit = job.options.get("limit")
    if isinstance(limit, int) and limit > 0:
        wanted = wanted[:limit]
    now = voice.speak_settings()
    made = voice.made(wanted)  # a line ending in a noun is two clips (voice.split)
    clips = len(made)
    have = voice.Store(voice.home()).read().clips
    # From what is there already, so a build that stops for others has got further each time, which the queue asks of a
    # job it runs again and again.
    done = sum(line in have and not voice.stale(have[line], now) for line in made)

    def said(line: str) -> None:
        nonlocal done
        done += not line.startswith("FAILED")  # a clip that was not made is not progress
        report_progress(min(done, clips), clips, line)

    r = voice.build(
        voice.Store(voice.home()),
        wanted,
        now=now,
        say=said,
        stop=lambda: job.stopping or time.monotonic() >= until,
    )
    if r.left:  # stopped between clips: the server is shutting down (the rest may be at once), or others have waited
        after = 0 if job.stopping else 60.0  # long enough for the worker to take the next job first
        raise RetryLater(f"stopped with {len(r.left)} of {clips} clips still to do", after_s=after)
    if r.failed:
        line, why = next(iter(r.failed.items()))
        raise RetryLater(f"{len(r.failed)} of {clips} clips not made yet; {line}: {why}", after_s=RETRY_S)
    return {"made": len(r.made), "kept": len(r.kept)}


def sounds_fetch(job: Job) -> dict[str, Any]:
    """Fetch the recording of every phonics sound that has none (`soundclips`); sounds that could not be fetched are
    tried again in a quarter of an hour, and a later start tries them again."""
    r = soundclips.fetch(voice.Store(voice.home()))
    if r.failed:
        line, why = next(iter(r.failed.items()))
        raise RetryLater(f"{len(r.failed)} sounds not fetched yet; {line}: {why}", after_s=RETRY_S)
    return {"fetched": len(r.made)}


def reachable() -> set[str]:
    """Every kind of round some learner can meet soon (`policy.within_reach`), and every template of those bands that is
    no built-in kind (`voice.template_only`), from their whole log as it stands; with no learners yet, what a new
    learner can (the job runs in a process of its own, so it opens the records)."""
    from sqlalchemy.orm import Session

    from flashtap.engine import model, policy
    from flashtap.engine.replay import as_of
    from flashtap.engine.template_policy import band_of_template
    from flashtap.learners.evidence import told_as_of

    g = model.graph()
    now = datetime.now(UTC)
    with Session(learner_db.open_engine()) as s:
        ids = [x.id for x in store.list_learners(s)]
        known = [model.fold(as_of(store.events(s, i), now), g, told=told_as_of(store.told(s, i), now)) for i in ids]
    known = known or [model.fold([], g)]
    last = max(policy.furthest_band(k) for k in known)
    templates = {tid for tid, t in voice.template_only().items() if band_of_template(t) <= last}
    return set[str]().union(templates, *(policy.within_reach(k) for k in known))


def nicknames() -> list[str]:
    """Every learner's nickname, from the learner records (the job runs in a process of its own, so it opens them)."""
    from sqlalchemy.orm import Session

    with Session(learner_db.open_engine()) as s:
        return [x.nickname for x in store.list_learners(s)]


def story_lines() -> list[str]:
    """What chosen stories say aloud (`stories.spoken`), from the records, for the voice build."""
    from flashtap import stories

    engine = learner_db.open_engine()
    try:
        return stories.spoken(stories.store(engine))
    finally:
        engine.dispose()


def talk_write(job: Job) -> dict[str, Any]:
    """Fill the talk pools (`talk.write`), then queue a voice build for what was written. Moments the write role did
    not answer are tried again later; what was written is voiced at once either way."""
    keys = list(talk.moments())
    done = 0

    def said(line: str) -> None:
        nonlocal done
        done += 1
        report_progress(done, len(keys), line)

    w = talk.write(talk.Store(voice.home()), keys, say=said, stop=lambda: job.stopping)
    if any(w.added.values()):
        queue_learner_build(queue(learner_db.open_engine()))  # the job runs in a process of its own: its own engine
    if w.left:
        raise RetryLater(f"stopped with {len(w.left)} of {len(keys)} moments still to write", after_s=0)
    if w.failed:
        key, why = next(iter(w.failed.items()))
        raise RetryLater(f"{len(w.failed)} of {len(keys)} moments not written yet; {key}: {why}", after_s=RETRY_S)
    if w.short:  # the model answered, but too few lines passed the checks: ask again, up to the queue's retries
        raise RetryLater(f"{len(w.short)} of {len(keys)} moments not full yet; {w.short[0]}", after_s=RETRY_S)
    return {"added": sum(w.added.values()), "full": len(w.full), "refused": sum(map(len, w.refused.values()))}


def story_run(job: Job) -> dict[str, Any]:
    """Write one story and its judged edits (`stories.write`), every candidate kept for the Stories screen. The job's
    options are the story's id, its spec and its band and how many edit rounds; a run that gave no draft (strata-models
    away or the writer failed) is tried again later, up to the queue's retries."""
    from flashtap import stories

    a = job.options
    engine = learner_db.open_engine()
    try:
        st = stories.store(engine)
        result = stories.write(st, a["id"], a["spec"], band=a.get("band", ""), n=int(a.get("n", 3)))
        if result is not None:
            try:
                stories.describe(engine, st, a["id"])  # the structure reading of the candidate in use
            except Exception:  # a failed reading must not fail (and so retry) a run whose candidates are already kept
                logging.getLogger(__name__).exception("no structure reading for story %s", a["id"])
    finally:
        engine.dispose()
    if result is None:
        raise RetryLater(f"no draft for story {a['id']}", after_s=RETRY_S)
    return {"story": a["id"], "candidates": len(result.candidates), "best": result.winner.total}


def story_edit(job: Job) -> dict[str, Any]:
    """Make the edit a person asked for (`stories.suggest`) and hand the story back to the Review queue. Its status was
    set to `review` ("edit requested") when the request was queued so Review skips it; it goes back to `draft` however
    this ends, with the reason in the result, so a failed edit never strands a story. No retry: the person asked in
    words and can ask again."""
    from flashtap import stories

    a = job.options
    engine = learner_db.open_engine()
    try:
        st = stories.store(engine)
        cid: int | None = None
        try:
            cid, problems = stories.suggest(st, a["id"], a["prompt"])
            if cid is not None:
                try:
                    stories.describe(engine, st, a["id"])  # the structure reading of the candidate now in use
                except Exception:  # as in story_run: the edit is kept, the reading can be asked for again
                    logging.getLogger(__name__).exception("no structure reading for story %s", a["id"])
        except (
            Exception
        ) as e:  # a model service that is away or a store error: say so in the result, never retry a request in words
            logging.getLogger(__name__).exception("no edit for story %s", a["id"])
            problems = [str(e)]
        finally:
            if st.get(a["id"]).status == "review":
                st.set_status(a["id"], "draft")
    finally:
        engine.dispose()
    return {"story": a["id"], "candidate": cid, "problems": problems}


def engine_fit(job: Job) -> dict[str, Any]:
    """`flashtap engine fit --write`, as a job: the fit's id, whether it is served, and why, as the job's result."""
    from sqlalchemy.orm import Session

    from flashtap import settings
    from flashtap.engine import correction, learned, model, simulate

    engine = learner_db.open_engine()
    with Session(engine) as s:
        rows = learned.rows_from(s, model.graph())
        corrected = correction.refit(s, Path(settings.SETTINGS.home()), datetime.now(UTC))
    engine.dispose()
    f = simulate.guard(learned.make(rows, datetime.now(UTC)))
    home = Path(settings.SETTINGS.home())
    learned.write(f, home)
    return {"fit": f.id, "rows": f.rows, "served": f.passed, "reason": f.reason, "correction": corrected}


SYNC_STAMP = "player-sync.json"  # beside the settings: when the last full sync sent every journey
NIGHT = range(1, 6)  # local hours a full sync is due in (the owner, 2026-11-30: the full sync nightly, a pull hourly)
FULL_EVERY = timedelta(hours=20)  # at most one full sync a night, however often the server restarts
FULL_AT_LATEST = timedelta(hours=36)  # a server off all night syncs in full when it is back


def player_sync(job: Job) -> dict[str, Any]:
    """`flashtap player sync` as a job (player/sync.py): the pull, and with `full` the push. The player away, or a
    journey kept back for a clip the voice build has not made yet, is tried again later (`RETRY_S`); a record refused
    is left on the player and named in the result."""
    from sqlalchemy.orm import Session

    from flashtap.player import sync

    full = bool(job.options.get("full"))
    engine = learner_db.open_engine()
    try:
        with Session(engine) as s:
            done = sync.sync(sync.configured(), s, datetime.now(UTC), full=full)
    except sync.HttpError as e:
        raise RetryLater(f"the player did not answer: {e}", after_s=RETRY_S) from e
    finally:
        engine.dispose()
    if done.pulled.attempts:
        # Answers played on the player move a learner along the pathway with no session started here: one more voice
        # build for their reach, so the next journeys' clips are made (a journey waits while any is missing).
        queue_learner_build(queue(learner_db.open_engine()))
    if done.pushed is not None:
        if done.pushed.kept:
            name, why = next(iter(done.pushed.kept.items()))
            raise RetryLater(f"{len(done.pushed.kept)} journey(s) kept back; {name}: {why}", after_s=RETRY_S)
        stamp = _stamp_path()
        stamp.parent.mkdir(parents=True, exist_ok=True)
        files.write_text_atomic(stamp, json.dumps({"full_at": datetime.now(UTC).isoformat()}))
    return done.model_dump(mode="json")


def _stamp_path() -> Path:
    from flashtap import settings

    return Path(settings.SETTINGS.home()) / SYNC_STAMP


def full_sync_due(now: datetime, last: datetime | None) -> bool:
    """Whether the hour's sync should be a full one: none for `FULL_EVERY`, and it is night, or none for long."""
    if last is None:
        return True
    gone = now - last
    return gone >= FULL_AT_LATEST or (gone >= FULL_EVERY and now.astimezone().hour in NIGHT)


def last_full_sync() -> datetime | None:
    try:
        return datetime.fromisoformat(json.loads(_stamp_path().read_text(encoding="utf-8"))["full_at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None  # never, or a stamp nobody can read: a full sync is the safe answer


def queue_player_sync(q: Queue, now: datetime | None = None) -> None:
    """Each hour (`server/app.py` `run_jobs`): a pull, or a full sync when one is due. `dedupe` keeps one of each kind
    waiting however long the player is away, and the `player` resource keeps two from running at once."""
    full = full_sync_due(now or datetime.now(UTC), last_full_sync())
    q.enqueue(PLAYER_SYNC, {"full": full}, dedupe=True, resources=["player"])


MADE_STAMP = "rounds-made.json"  # beside the settings: when the night job last ran to its end
MAKE_FROM = 3  # local hour the night job is due from: after the nightly redeploy, before the day starts at 04:00


def rounds_make(job: Job) -> dict[str, Any]:
    """The night job (`engine/made.py`): tomorrow's rounds for every learner who is due a set, or for the learner ids
    in the option `learners`. A learner whose set failed keeps the one before, and the job's result
    (`GET /api/jobs`) gives the reason. The options `size` (`made.SIZES`: withdraw, quick, or full, which is the
    night job and the default) and `templates` (the kinds a withdraw or a quick rebuild is for) make it a rebuild
    by hand."""
    from sqlalchemy.orm import Session

    from flashtap import kindstatus, settings
    from flashtap.engine import made, marks, model, watch
    from flashtap.player import journey
    from flashtap.templates import api as templates_api

    asked: Any = job.options.get("learners")
    only: list[str] | None = [str(x) for x in asked] if isinstance(asked, list) else None  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    size = str(job.options.get("size") or made.FULL)
    named: Any = job.options.get("templates")
    names: list[str] = [str(x) for x in named] if isinstance(named, list) else []  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    engine = learner_db.open_engine()
    try:
        with Session(engine) as s:
            # What play has decided about the templates on watch comes first, so tonight's sets are made without
            # a pulled template and a template made live is weighed as a live one. Never for named learners only.
            settled = (
                watch.settle(engine, s, datetime.now(UTC), voice_store=voice.Store(voice.home()))
                if only is None
                else {}
            )
            live = templates_api.live_ids(engine)
            config = journey.config(live if live is not None else kindstatus.live_modes(s))
            # Taking rounds out makes no clip, so strata-models is not asked.
            voiced = voice.made_voice() if size != made.WITHDRAW else None
            if voiced is None and size != made.WITHDRAW:
                logging.getLogger(__name__).error(
                    "strata-models does not answer: tonight's rounds keep the clips they have"
                )
            try:
                done = made.rebuild(
                    s,
                    model.graph(),
                    config,
                    datetime.now(UTC),
                    size,
                    names=names,
                    only=only,
                    factor=settings.made_factor(),
                    floor=settings.made_floor(),
                    shares=made.parse_shares(settings.made_shares()),
                    hold=marks.parse_hold(settings.made_hold()),
                    voiced=voiced,
                )
            except ValueError as e:
                # A size or a list of templates that cannot be run is the same at every retry: say so and stop.
                return {
                    "learners": 0,
                    "made": 0,
                    "carried": 0,
                    "dropped": 0,
                    "failed": [str(e)],
                    "size": size,
                    "withdrawn": 0,
                    "stuck": [],
                    "known": [],
                    "voice": {"checked": False},
                }
    finally:
        engine.dispose()
    if (
        only is None and size == made.FULL
    ):  # a job for named learners is not the night's run, and must not stand in for it
        stamp = Path(_stamp_path().parent) / MADE_STAMP
        stamp.parent.mkdir(parents=True, exist_ok=True)
        files.write_text_atomic(stamp, json.dumps({"at": datetime.now(UTC).isoformat()}))
    failed = [d.reason for d in done if d.status == made.FAILED]
    if failed:
        # Not raised: the queue would run the whole job again within the hour, and a set that fell short tonight is
        # short for a reason a retry does not mend. The result names it, and tomorrow night tries again.
        logging.getLogger(__name__).error("%d of %d sets failed: %s", len(failed), len(done), failed[0])
    return {
        "learners": len(done),
        "made": sum(d.made for d in done),
        "carried": sum(d.carried for d in done),
        "dropped": sum(d.counts()["dropped"] for d in done),
        "failed": failed,
        "watch": settled,
        "size": size,
        "withdrawn": sum(d.withdrawn for d in done),
        "stuck": sorted({k for d in done for k in d.stuck}),
        "known": sorted({k for d in done for k in d.known}),
        "voice": voiced.result() if voiced is not None else {"checked": False},
    }


def last_made() -> datetime | None:
    try:
        text = (Path(_stamp_path().parent) / MADE_STAMP).read_text(encoding="utf-8")
        return datetime.fromisoformat(json.loads(text)["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def make_due(now: datetime, last: datetime | None, zone: tzinfo | None = None) -> bool:
    """Whether the night job should run: never run, or `last` was on an earlier night than `now` (so once a night
    however often the server restarts, and a server that was off at 03:00 makes the set when it is back). A night
    begins at `MAKE_FROM` by the local clock (`zone`, the server's when not given) and is named by the date it began
    on, read off the clock's own face: on a night the clocks change there is no instant to work out, which a skipped
    or a repeated 03:00 would make wrong."""
    if last is None:
        return True

    def night(at: datetime) -> date:
        return (at.astimezone(zone).replace(tzinfo=None) - timedelta(hours=MAKE_FROM)).date()

    return night(last) < night(now)


def queue_rounds_make(q: Queue, now: datetime | None = None) -> None:
    """Each quarter of an hour (`server/app.py` `run_jobs`): queue the night job when it is due. `dedupe` keeps one
    waiting, and the `rounds` resource keeps a rebuild by hand from running beside it."""
    if make_due(now or datetime.now(UTC), last_made()):
        q.enqueue(ROUNDS_MAKE, dedupe=True, resources=["rounds"], priority=ROUNDS_FIRST)


def queue_first_set(q: Queue, learner_id: str) -> None:
    """A new learner's first set, so there is something checked to play before the first night: the quick size of the
    rebuild, which for a learner with no set makes a whole one at the step their record starts at. If it fails, the
    engine serves them as before and the night tries again."""
    options = {"learners": [learner_id], "size": "quick"}
    q.enqueue(ROUNDS_MAKE, options, resources=["rounds"], priority=ROUNDS_FIRST)


def agent_verdict(job: Job) -> dict[str, Any]:
    """Tell strata-agent what a person made of its draft (`verdicts.send`)."""
    engine = learner_db.open_engine()
    try:
        return verdicts.send(job, queue(engine))
    finally:
        engine.dispose()


def voice_lines(job: Job) -> dict[str, Any]:
    """Make clips for the lines in `lines`: what a marked board answered with, which depends on the answer given and so
    is in no round to be found beforehand (`queue_lines`)."""
    wanted = [str(x) for x in cast("list[object]", job.options.get("lines") or [])]
    r = voice.build(voice.Store(voice.home()), wanted, now=voice.speak_settings(), stop=lambda: job.stopping)
    if r.failed or r.left:
        raise RetryLater(f"{len(r.failed) + len(r.left)} of {len(wanted)} lines not made yet", after_s=RETRY_S)
    return {"made": len(r.made), "kept": len(r.kept)}


HANDLERS: dict[str, Callable[[Job], Any]] = {
    SOUNDS_FETCH: sounds_fetch,
    VOICE_BUILD: voice_build,
    VOICE_LINES: voice_lines,
    TALK_WRITE: talk_write,
    ENGINE_FIT: engine_fit,
    STORY_RUN: story_run,
    STORY_EDIT: story_edit,
    PLAYER_SYNC: player_sync,
    ROUNDS_MAKE: rounds_make,
    AGENT_VERDICT: agent_verdict,
}


def queue(engine: Engine) -> Queue:
    return Queue(engine, JOBS, retries=RETRIES)


def start(q: Queue, *, isolate: bool = True) -> Worker:
    """Queue the start-up talk and build (or find the ones already queued) and start a worker for every kind here."""
    q.enqueue(TALK_WRITE, dedupe=True, resources=["talk"])
    q.enqueue(
        SOUNDS_FETCH, dedupe=True, resources=["voice"]
    )  # before the build, so no sound is made that a recording replaces
    q.enqueue(VOICE_BUILD, dedupe=True, resources=["voice"])
    # Before the rounds, even ones left waiting by the last server: the night plans them by the newest fit.
    q.enqueue(ENGINE_FIT, dedupe=True, resources=["engine"], priority=ROUNDS_FIRST + 1)
    return Worker(q, HANDLERS, isolate=isolate, lower_priority=True).start()


def queue_learner_build(q: Queue) -> None:
    """One more voice build after any running now (a learner added, or new talk written): its own dedupe key, so it
    waits behind a build already running, which read the nicknames when it started, instead of being folded into it."""
    q.enqueue(VOICE_BUILD, {"after": "learners"}, dedupe=True, resources=["voice"])


def queue_lines(q: Queue, texts: Iterable[str]) -> None:
    """Have clips made for what was just said with none, so that the next learner told it hears the recorded voice. The
    browser says it meanwhile."""
    lines = voice.unmade(voice.Store(voice.home()), texts)
    if lines:
        q.enqueue(VOICE_LINES, {"lines": sorted(lines)}, dedupe=True, resources=["voice"])

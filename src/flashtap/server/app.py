"""The application server: `flashtap serve` starts the FastAPI backend and serves the built React app.

    flashtap serve [--host 127.0.0.1] [--port 8361]

API (JSON): GET /api/health; GET and PUT /api/settings {mode?, choices?, tries?} (both from strata_python.web);
GET /api/modes (each kind of round with its mechanic); GET /api/round?mode=&choices=&seed=&version=&level= (each defaults
to the settings; a fresh seed when none is given; a version other than the template's current one is refused with 400;
`level`, a step of difficulty, instead of `choices`, as the engine makes them);
GET /api/rounds?mode=&count=&choices= (count fresh rounds at once, 1 to 20, for a device to keep for when it cannot reach
the server; web/src/reserve.ts); GET /api/content (the content packs as rows: skills, curriculum objectives, phonics sets).
Learner records (src/flashtap/learners/): GET and POST /api/learners {nickname}; PATCH and DELETE /api/learners/{id};
GET /api/learners/{id}/profile (every skill's estimates and state); GET /api/learners/{id}/score
(the running score Play shows: rounds whose first answer was right and wrong, all time, struck ones left out); GET /api/learners/{id}/skills/{skill}/evidence
(the attempts behind it, newest first); GET /api/learners/{id}/export (everything held, as a JSON download);
POST /api/attempts (one round answered; idempotent by event_id); POST /api/attempts/{event_id}/strike {reason};
PUT /api/attempts/{event_id}/ink (the pen recording of a logged attempt, at most 2 MB);
POST /api/attempts/{event_id}/rating {value} (the three faces: 1, 0 or -1; once per round).
A grown-up's overrides (spec §15): POST /api/v1/learners/{id}/overrides {skill, says, observer, note}; POST
/api/v1/learners/{id}/overrides/{override_id}/withdraw. The profile carries them, and engagement (ratings, picks,
patterns as hypotheses).
The adaptive engine (src/flashtap/engine/): POST /api/v1/sessions {learner_id} (a session it plans, with its settings);
POST /api/v1/sessions/{id}/next {seq} (decision number seq: a round, a break or the end, with rationale codes; asked
again, the same one); POST /api/v1/sessions/{id}/decisions/{seq}/pick {offer} (the learner's pick from a choice of
two, once); POST /api/v1/evaluations/replay {learner_id | simulated} (remake the logged decisions and score
the models' predictions).
The recorded voice (src/flashtap/voice.py): GET /api/v1/voice (each line with a clip, and every phonics sound with its
clip or none); GET /api/v1/voice/clips/{name} (a clip, cached for good: named by its content); PUT
/api/v1/voice/recordings?line=/ʃ/ (a WAV body: a person's recording of a sound, kept over any made one); DELETE
/api/v1/voice/recordings?line=/ʃ/. Talk (src/flashtap/talk.py): GET /api/v1/learners/{id}/talk, what may be said at
each moment around a round, with the learner's nickname filled in.
Background work (src/flashtap/jobs.py, strata_python.tasks.web): GET /api/jobs, /api/jobs/counts, /api/jobs/{id};
POST /api/jobs/{id}/cancel, /api/jobs/{id}/retry. `flashtap serve` queues a talk write and a voice build at every
start; adding or renaming a learner queues one more build.
Every other path serves the web app (`src/flashtap/server/static/index.html` when built with `cd web && npm run build`,
else the plain stand-in `landing.html`), so a reload or a shared link opens that screen: the app routes in the browser."""

import asyncio
import logging
import os
import re
import threading
from collections import defaultdict
from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session
from strata_python import web
from strata_python.db.web import DbSession, add_database, database
from strata_python.tasks.queue import Queue
from strata_python.tasks.ticker import Ticker
from strata_python.tasks.web import add_jobs

from flashtap import (
    __version__,
    content,
    games,
    jobs,
    kindstatus,
    rounds,
    served,
    settings,
    stories_api,
    talk,
    verdicts,
    voice,
    wordsource,
)
from flashtap.engine import appraisal, held, learned, madereview, model, outline, sessions, tomorrow
from flashtap.engine.policy import Action, Config
from flashtap.learners import db as learner_db
from flashtap.learners import ink, store
from flashtap.learners.evidence import Told
from flashtap.learners.report import EvidenceRow, SkillInfo, evidence_rows
from flashtap.pictures import library as picture_library
from flashtap.pictures import ready as picture_ready
from flashtap.player import activity, journey, sync
from flashtap.rounds import MAX_CHOICES, MIN_CHOICES, SEED_LIMIT, Mechanic, Mode, Round
from flashtap.templates import api as templates_api
from flashtap.templates import native_body, overlays_api, seed
from flashtap.templates import trials as template_trials

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
LANDING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "landing.html")
RESERVE_MOST = 20  # rounds a device may ask to keep at once (GET /api/rounds)
PORT = 8361  # python-app-template's 8360 plus one, so both can run on one machine


class ModeInfo(BaseModel):
    mode: Mode
    name: str
    description: str
    mechanic: Mechanic | None  # None for Mixed, which plays every kind


class NicknameIn(BaseModel):
    nickname: str


class StrikeIn(BaseModel):
    reason: str = ""


def _offered(mode: Mode) -> None:
    """A retired kind (`rounds.DISABLED`) is not served, even when asked for by name."""
    if mode in rounds.DISABLED:
        raise ValueError(f"{mode.value} is no longer played")


def create_app() -> FastAPI:
    # health, settings and (last) the web app's page routes come from the shared library; the routes between are this app's own
    app = web.base_app("flashtap", __version__, settings.SETTINGS, commit=web.source_commit(__file__))
    web.add_error_handlers(app)  # ValueError -> 400 with its sentence, as ErrorBody

    @app.get("/api/modes", response_model=list[ModeInfo])
    def get_modes() -> list[ModeInfo]:  # pyright: ignore[reportUnusedFunction]
        return [
            ModeInfo(mode=m, name=n, description=d, mechanic=t.mechanic if (t := rounds.TEMPLATES.get(m)) else None)
            for m, (n, d) in rounds.MODE_NAMES.items()
            if m not in rounds.DISABLED
        ]

    @app.get("/api/round", response_model=Round)
    def get_round(  # pyright: ignore[reportUnusedFunction]
        mode: Mode | None = None,
        choices: Annotated[int | None, Query(ge=MIN_CHOICES, le=MAX_CHOICES)] = None,
        seed: Annotated[int | None, Query(ge=0, lt=SEED_LIMIT)] = None,
        version: Annotated[int | None, Query(ge=1)] = None,
        level: Annotated[int | None, Query(ge=0)] = None,
    ) -> Round:
        played = mode or settings.mode()
        _offered(played)
        with native_body.use_engine_if_unscoped(lambda: database(app).engine()):
            if level is not None:  # a step of difficulty lays out its own number of choices (rounds.Level)
                if choices is not None:
                    raise ValueError("a step of difficulty sets the number of choices: send level or choices, not both")
                r = served.keep(rounds.at_level(played, level, seed, version))
            elif seed is not None:  # a named round is that round
                r = served.keep(rounds.generate(played, choices or settings.choices(), seed, version))
            else:
                r = served.keep(drawable(lambda: rounds.generate(played, choices or settings.choices(), None, version)))
        r.tries = rounds.tries_allowed(settings.tries(), r)
        return r

    @app.get("/api/rounds", response_model=list[Round])
    def get_rounds(  # pyright: ignore[reportUnusedFunction]
        mode: Mode | None = None,
        count: Annotated[int, Query(ge=1, le=RESERVE_MOST)] = 8,
        choices: Annotated[int | None, Query(ge=MIN_CHOICES, le=MAX_CHOICES)] = None,
    ) -> list[Round]:
        # Rounds a device keeps for when it cannot reach the server (web/src/reserve.ts): each made and checked here,
        # fresh seeds, judged here like any other once answered. One request for the lot, so keeping a reserve costs
        # one request every few rounds rather than one per round.
        played = mode or settings.mode()
        _offered(played)
        n = choices or settings.choices()
        with native_body.use_engine_if_unscoped(lambda: database(app).engine()):
            out = [rounds.generate(played, n) for _ in range(count)]
            if not picture_ready.complete(RoundList(rounds=out)):  # one question for the lot, then only if short
                out = [drawable(lambda: rounds.generate(played, n)) for _ in range(count)]
            out = [served.keep(r) for r in out]
        for r in out:
            r.tries = rounds.tries_allowed(settings.tries(), r)
        return out

    registry = content.load()
    summary = content.summarise(registry, {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})

    @app.get("/api/content", response_model=content.ContentSummary)
    def get_content() -> content.ContentSummary:  # pyright: ignore[reportUnusedFunction]
        return summary  # the packs ship with the app and are read once, so the summary is built once too

    add_database(app, learner_db.PROJECT, default=learner_db.default_url)
    voice_store = voice.Store(voice.home())
    answered = add_engine_routes(app, model.graph(registry), {s.id: s.title for s in summary.skills})
    add_learner_routes(
        app,
        [SkillInfo(id=s.id, title=s.title, domain=s.domain, strand=s.strand) for s in summary.skills],
        voice_store=voice_store,
        answered=answered,
    )
    add_teacher_routes(
        app,
        model.graph(registry),
        [SkillInfo(id=s.id, title=s.title, domain=s.domain, strand=s.strand) for s in summary.skills],
    )
    add_story_routes(app)
    add_template_routes(app, voice_store)
    add_overlay_routes(app, voice_store)
    add_voice_routes(app, voice_store)
    add_jobs(app, lambda: job_queue(app))

    @app.get("/api/pictures/library")
    def get_picture_library() -> picture_library.PictureLibrary:
        return picture_library.library()

    # The pictures are folders under static/ (noto/, lucide/), which add_web does not serve: mount them first. Only
    # when built, as add_web does for assets: a checkout that has not been built serves the landing page without them.
    if os.path.isdir(os.path.join(STATIC, "pictures")):
        app.mount("/pictures", StaticFiles(directory=os.path.join(STATIC, "pictures")), name="pictures")
    web.add_web(app, STATIC, LANDING)
    return app


# The learner records: opened (and migrated) on the first request that needs them, once per app, so serving rounds
# never waits on the database and a server nobody records on never creates one (strata_python.db.web).
Db = DbSession


def add_learner_routes(
    app: FastAPI,
    skills: list[SkillInfo],
    *,
    voice_store: voice.Store | None = None,
    answered: Callable[[Session, str], None] | None = None,
) -> None:
    """The learner records' routes (src/flashtap/learners/)."""
    titles = {s.id: s.title for s in skills}

    @app.get("/api/learners", response_model=list[store.LearnerRow])
    def get_learners(s: Db) -> list[store.LearnerRow]:  # pyright: ignore[reportUnusedFunction]
        return store.list_learners(s)

    # A new nickname is said in the talk lines (flashtap.talk): one more voice build makes its clips before it plays.
    @app.post("/api/learners", response_model=store.LearnerRow, status_code=201)
    def post_learner(body: NicknameIn, s: Db) -> store.LearnerRow:  # pyright: ignore[reportUnusedFunction]
        row = store.add_learner(s, body.nickname)
        jobs.queue_learner_build(job_queue(app))
        jobs.queue_first_set(job_queue(app), row.id)  # something checked to play before the first night
        return row

    @app.patch("/api/learners/{learner_id}", response_model=store.LearnerRow)
    def patch_learner(learner_id: str, body: NicknameIn, s: Db) -> store.LearnerRow:  # pyright: ignore[reportUnusedFunction]
        row = store.rename_learner(s, learner_id, body.nickname)
        jobs.queue_learner_build(job_queue(app))
        return row

    # The review of made rounds (`engine/madereview.py`): strata-agent's round review asks which rounds wait, and
    # hands back what it found. Nothing of a learner goes either way.
    @app.get("/api/v1/made/reviews/due", response_model=list[madereview.Wanted])
    def made_reviews_due(db: Db) -> list[madereview.Wanted]:
        return madereview.due(db)

    @app.post("/api/v1/made/reviews", response_model=madereview.RecordedOut)
    def made_reviews(reviews: list[madereview.Review], db: Db) -> madereview.RecordedOut:
        done = madereview.record(db, datetime.now(UTC), reviews)
        return madereview.RecordedOut(**done.counts(), dropped=done.dropped)

    # Tomorrow's rounds, to skim, and a grown-up's "Not this" on one (`engine/tomorrow.py`). A person's decision on
    # a strata-agent draft, so its authoring run is told.
    @app.get("/api/v1/made/rounds", response_model=list[tomorrow.MadeRow])
    def made_rounds(db: Db) -> list[tomorrow.MadeRow]:  # pyright: ignore[reportUnusedFunction]
        return tomorrow.rows(db)

    # The night job by hand, and how the last one went, the night's own included (`tomorrow.rebuild`).
    @app.get("/api/v1/made/rebuild", response_model=tomorrow.RebuildOut | None)
    def made_rebuild_latest() -> tomorrow.RebuildOut | None:  # pyright: ignore[reportUnusedFunction]
        return tomorrow.latest(job_queue(app))

    @app.post("/api/v1/made/rebuild", response_model=tomorrow.RebuildOut, status_code=202)
    def made_rebuild(body: tomorrow.RebuildIn) -> tomorrow.RebuildOut:  # pyright: ignore[reportUnusedFunction]
        return tomorrow.rebuild(job_queue(app), body)

    @app.post("/api/v1/made/not-this", response_model=tomorrow.NotThisOut)
    def made_not_this(body: tomorrow.NotThisIn, db: Db) -> tomorrow.NotThisOut:  # pyright: ignore[reportUnusedFunction]
        eng = database(app).engine()
        done = tomorrow.not_this(eng, db, body, datetime.now(UTC))
        prior = templates_api.stored_template(eng, done.template_id) if done.pulled and done.template_id else None
        if prior is not None and done.version is not None:
            # The version that was pulled, not whatever is latest by now: the verdict is about that one.
            judged = templates_api.judged_withdrawal(eng, prior, done.version, "other", body.note)
            verdicts.tell(job_queue(app), judged)
        return done

    @app.get("/api/v1/learners/{learner_id}/talk", response_model=talk.TalkOut)
    def get_talk(learner_id: str, s: Db) -> talk.TalkOut:  # pyright: ignore[reportUnusedFunction]
        return talk.pools(talk.Store(voice.home()).read(), store.learner_row(s, learner_id).nickname)

    @app.delete("/api/learners/{learner_id}", status_code=204)
    def delete_learner(learner_id: str, s: Db) -> Response:  # pyright: ignore[reportUnusedFunction]
        store.get_learner(s, learner_id)
        # The recordings first: if one cannot go, the learner stays and the delete can be asked again.
        ink.store(database(app).engine()).delete_learner(learner_id)
        store.delete_learner(s, learner_id)
        return Response(status_code=204)

    @app.get("/api/learners/{learner_id}/profile", response_model=store.Profile)
    def get_profile(learner_id: str, s: Db) -> store.Profile:  # pyright: ignore[reportUnusedFunction]
        return store.profile(s, learner_id, skills)

    @app.get("/api/learners/{learner_id}/score", response_model=store.RunningScore)
    def get_score(learner_id: str, s: Db) -> store.RunningScore:  # pyright: ignore[reportUnusedFunction]
        return store.score(s, learner_id)

    @app.get("/api/learners/{learner_id}/skills/{skill}/evidence", response_model=list[EvidenceRow])
    def get_evidence(learner_id: str, skill: str, s: Db) -> list[EvidenceRow]:  # pyright: ignore[reportUnusedFunction]
        store.get_learner(s, learner_id)
        with native_body.use_engine_if_unscoped(lambda: database(app).engine()):
            return evidence_rows(store.events(s, learner_id), skill, titles)

    @app.get("/api/learners/{learner_id}/export", response_model=store.Export)
    def get_export(learner_id: str, s: Db, response: Response) -> store.Export:  # pyright: ignore[reportUnusedFunction]
        out = store.export(s, learner_id, skills)
        name = re.sub(r"[^A-Za-z0-9]+", "-", out.learner.nickname).strip("-").lower() or "learner"
        response.headers["Content-Disposition"] = f'attachment; filename="flashtap-{name}.json"'
        return out

    @app.post("/api/attempts", response_model=store.Ack)
    def post_attempt(body: store.AttemptIn, s: Db) -> store.Ack:  # pyright: ignore[reportUnusedFunction]
        ack = store.record(s, body)
        if body.decision_id is not None and answered is not None:
            answered(s, body.learner_id)
        from flashtap.learners.models import Attempt, Decision

        attempt = s.get(Attempt, body.event_id)
        if attempt is not None and attempt.trial:
            dec = s.get(Decision, attempt.decision_id) if attempt.decision_id is not None else None
            template_trials.observe_trial_attempt(s, database(app).engine(), attempt, dec, voice_store=voice_store)
        return ack

    @app.put("/api/attempts/{event_id}/ink", status_code=204)
    def put_ink(event_id: str, body: dict[str, Any], s: Db) -> Response:  # pyright: ignore[reportUnusedFunction]
        try:
            ink.keep(s, database(app).engine(), event_id, body)
        except ink.TooLarge as exc:
            raise HTTPException(413, str(exc)) from exc
        return Response(status_code=204)

    @app.post("/api/attempts/{event_id}/strike", status_code=204)
    def post_strike(event_id: str, body: StrikeIn, s: Db) -> Response:  # pyright: ignore[reportUnusedFunction]
        store.strike(s, event_id, body.reason)
        return Response(status_code=204)

    @app.post("/api/attempts/{event_id}/rating", response_model=store.RatingAck)
    def post_rating(event_id: str, body: store.RatingIn, s: Db) -> store.RatingAck:  # pyright: ignore[reportUnusedFunction]
        ack = store.rate(s, event_id, body)
        from flashtap.learners.models import Attempt, Rating

        attempt = s.get(Attempt, event_id)
        rating = s.get(Rating, (event_id, body.scale))
        if attempt is not None and attempt.trial and rating is not None:
            template_trials.observe_trial_rating(s, database(app).engine(), attempt, rating)
        return ack

    known = set(titles)

    @app.post("/api/v1/learners/{learner_id}/overrides", response_model=Told, status_code=201)
    def post_override(learner_id: str, body: store.OverrideIn, s: Db) -> Told:  # pyright: ignore[reportUnusedFunction]
        return store.tell(s, learner_id, body, known)

    @app.post("/api/v1/learners/{learner_id}/overrides/{override_id}/withdraw", status_code=204)
    def post_withdraw(learner_id: str, override_id: str, s: Db) -> Response:  # pyright: ignore[reportUnusedFunction]
        store.withdraw(s, learner_id, override_id)
        return Response(status_code=204)


def add_engine_routes(app: FastAPI, g: model.Graph, titles: dict[str, str]) -> Callable[[Session, str], None]:
    """The adaptive engine's routes (src/flashtap/engine/; spec §15's /v1 contracts under /api)."""

    def new_session(s: Session, learner_id: str, broken: list[str]) -> sessions.SessionInfo:
        eng = database(app).engine()
        db_live = templates_api.live_ids(eng)
        trial_max_active = settings.trial_max_active()
        trial_max_per_band = settings.trial_max_per_band()
        if db_live is not None:
            template_trials.rotate_trial_slots(eng, max_active=trial_max_active, max_per_band=trial_max_per_band, db=s)
            trial_candidates = template_trials.active_trial_snapshots(
                eng, max_active=trial_max_active, max_per_band=trial_max_per_band
            )
        else:
            trial_candidates = []
        config = Config(
            choices=settings.choices(),
            tries=settings.tries(),
            max_rounds=settings.session_rounds(),
            max_minutes=settings.session_minutes(),
            break_every=settings.break_every(),
            choice_every=settings.choice_every(),
            rate_every=settings.rate_every(),
            # the latest fit whose offline check passed (`flashtap engine fit`, engine/learned.py), else none
            fit=learned.serving(Path(settings.SETTINGS.home())),
            unvoiced=voice.unvoiced(voice.Store(voice.home()).read()),
            live=db_live
            if db_live is not None
            else kindstatus.live_modes(s),  # DB templates authoritative when populated (even when empty)
            trial_max_active=trial_max_active,
            trial_max_per_band=trial_max_per_band,
            trial_candidates=trial_candidates,
            broken=broken,
        )
        # The voice is made for the kinds learners can reach (jobs.voice_build), and a session is where a learner moves
        # on: one more build after it, which makes nothing when every reachable line already has its clip.
        jobs.queue_learner_build(job_queue(app))
        return sessions.start(s, learner_id, config)

    # Starting a session and making one ahead each look for a held round and then make one: one at a time for each
    # learner, so two requests never both make it (this server is one process).
    turns: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def hold_next_session(s: Session, learner_id: str) -> None:
        """A session has ended: make the next one's first round now, so the next load has it (engine/held.py)."""
        try:
            s.commit()  # nothing of this request's left open while it waits its turn
            with turns[learner_id]:
                if not held.waiting(s, learner_id):
                    sessions.next_decision(s, new_session(s, learner_id, []).id, 0, g, titles)
                    held.ahead(s, learner_id)
        except Exception:  # the next load makes it instead; this request has already been answered in full
            s.rollback()
            logging.getLogger(__name__).exception("could not make the next session's first round ahead")

    def answered(s: Session, learner_id: str) -> None:
        """An answer is logged: the hold moves on if the session had moved on without it (engine/held.py)."""
        try:
            ended = held.settle(s, learner_id, lambda session_id, seq: sessions.again(s, session_id, seq, titles))
        except Exception:  # the answer is already logged: the next load sorts the hold out
            s.rollback()
            logging.getLogger(__name__).exception("could not move the held round on")
            return
        if ended:
            hold_next_session(s, learner_id)

    @app.post("/api/v1/sessions", response_model=sessions.SessionInfo, status_code=201)
    def post_session(body: sessions.SessionIn, s: Db) -> sessions.SessionInfo:  # pyright: ignore[reportUnusedFunction]
        # A round still unanswered is played on from, from the database alone (engine/held.py).
        def playable(decision_id: str, config: Config) -> bool:
            ids = templates_api.live_ids(database(app).engine())
            return sessions.playable(s, decision_id, config, ids if ids is not None else kindstatus.live_modes(s))

        with turns[body.learner_id]:
            resumed, broken = held.resume(s, body.learner_id, playable)
            if resumed is None:
                return new_session(s, body.learner_id, broken)
        if resumed.resume is not None:  # a game offered before this round and not yet answered is still there
            resumed.resume.next.game = games.open_at(s, resumed.id, resumed.resume.seq)
        return resumed

    @app.get("/api/v1/kinds/status", response_model=list[kindstatus.KindStatus])
    def get_kind_status(s: Db) -> list[kindstatus.KindStatus]:  # pyright: ignore[reportUnusedFunction]
        """Every kind of round, draft or live, with the right answers it has had (a live kind is chosen for learners)."""
        return kindstatus.statuses(s)

    @app.get("/api/v1/kinds/{mode}", response_model=kindstatus.KindDetail)
    def get_kind(mode: Mode, s: Db) -> kindstatus.KindDetail:  # pyright: ignore[reportUnusedFunction]
        """One kind for review: its steps, skills and how it has been played, step by step."""
        return kindstatus.detail(s, mode)

    @app.put("/api/v1/kinds/status", response_model=list[kindstatus.KindStatus])
    def put_kind_status(body: kindstatus.StatusIn, s: Db) -> list[kindstatus.KindStatus]:  # pyright: ignore[reportUnusedFunction]
        """Publish kinds (`live`) or take them back to drafts. Sessions already started keep the kinds they began with."""
        kindstatus.set_status(s, body.modes, body.status, body.note)
        return kindstatus.statuses(s)

    @app.get("/api/v1/learners/{learner_id}/journey", response_model=journey.Journey)
    def get_journey(learner_id: str, s: Db) -> journey.Journey:  # pyright: ignore[reportUnusedFunction]
        # The journey the Flashtap player would be sent if it were planned now (docs/player.md "Journeys"): for a
        # grown-up to see, and the shape the player's Worker reads its journeys in (player/src/journey.ts).
        return journey.build(
            s,
            learner_id,
            g,
            journey.config(kindstatus.live_modes(s)),
            store.now(),
            book=talk.Store(voice.home()).read(),
            manifest=voice.Store(voice.home()).read(),
            titles=titles,
        )

    @app.post("/api/v1/player/activity", response_model=activity.Imported)
    def post_activity(body: activity.Activity, s: Db) -> activity.Imported:  # pyright: ignore[reportUnusedFunction]
        # What the Flashtap player recorded, logged as `flashtap player import` logs a file; `taken` are the ids the
        # player may drop. Its body is the shape the Worker writes its activity in (player/src/worker.ts).
        return activity.import_activity(s, body)

    @app.post("/api/v1/sessions/{session_id}/next", response_model=sessions.Next)
    def post_next(session_id: str, body: sessions.NextIn, s: Db) -> sessions.Next:  # pyright: ignore[reportUnusedFunction]
        out = sessions.next_decision(s, session_id, body.seq, g, titles)
        if body.games and out.picked is None:
            out.game = games.invite(s, session_id, out.seq, out.action, out.rounds_played, g)
        if out.action is Action.END:
            hold_next_session(s, sessions.learner_of(s, session_id))
        return out

    def at_games[T](ask: Callable[[], T]) -> T:
        try:
            return ask()
        except games.Unreachable as e:
            raise HTTPException(503, str(e)) from e

    @app.get("/api/v1/learners/{learner_id}/games", response_model=list[games.GameStanding])
    def get_games(learner_id: str, s: Db) -> list[games.GameStanding]:  # pyright: ignore[reportUnusedFunction]
        return games.standings(s, learner_id)

    @app.post("/api/v1/learners/{learner_id}/games/{slug}", response_model=games.GameOut, status_code=201)
    def post_game(learner_id: str, slug: str, s: Db) -> games.GameOut:  # pyright: ignore[reportUnusedFunction]
        return games.open_for(s, learner_id, slug)

    @app.post("/api/v1/games/{play_id}/start", response_model=games.GameOut)
    def post_game_start(play_id: str, s: Db) -> games.GameOut:  # pyright: ignore[reportUnusedFunction]
        return at_games(lambda: games.start(s, play_id))

    @app.post("/api/v1/games/{play_id}/decline", response_model=games.GameOut)
    def post_game_decline(play_id: str, s: Db) -> games.GameOut:  # pyright: ignore[reportUnusedFunction]
        return games.decline(s, play_id)

    @app.post("/api/v1/games/{play_id}/end", response_model=games.GameOut)
    def post_game_end(play_id: str, s: Db) -> games.GameOut:  # pyright: ignore[reportUnusedFunction]
        return at_games(lambda: games.end(s, play_id))

    @app.post("/api/v1/sessions/{session_id}/decisions/{seq}/pick", response_model=sessions.Next)
    def post_pick(session_id: str, seq: int, body: sessions.PickIn, s: Db) -> sessions.Next:  # pyright: ignore[reportUnusedFunction]
        return sessions.pick(s, session_id, seq, body.offer, titles)

    @app.post("/api/v1/evaluations/replay", response_model=sessions.ReplayOut)
    def post_replay(body: sessions.ReplayIn, s: Db) -> sessions.ReplayOut:  # pyright: ignore[reportUnusedFunction]
        return sessions.evaluate(s, body, g)

    return answered


class RoundList(BaseModel):
    rounds: list[Round]


def drawable(make: Callable[[], Round], tries: int = 4) -> Round:
    """A fresh round whose pictures are all there; the last one made if none of `tries` was."""
    r = make()
    for _ in range(tries - 1):
        if picture_ready.complete(r):
            break
        r = make()
    return r


def add_story_routes(app: FastAPI) -> None:
    """The stories API (docs/stories.md "API", flashtap.stories_api): the Stories screen's list, one story with every
    candidate and score, a person's pick, status and hand edit, and runs, which are jobs."""

    @app.get("/api/v1/stories", response_model=list[stories_api.StoryRow])
    def get_stories(  # pyright: ignore[reportUnusedFunction]
        s: Db, status: str | None = None, band: str | None = None
    ) -> list[stories_api.StoryRow]:
        return stories_api.listing(s, status=status, band=band)

    @app.post("/api/v1/stories", response_model=stories_api.Started, status_code=202)
    def post_story(body: stories_api.StoryIn, s: Db) -> stories_api.Started:  # pyright: ignore[reportUnusedFunction]
        return stories_api.start(s, job_queue(app), body.id, body.spec, body.band, body.n)

    @app.get("/api/v1/stories/{story_id}", response_model=stories_api.StoryDetail)
    def get_story(story_id: str, s: Db) -> stories_api.StoryDetail:  # pyright: ignore[reportUnusedFunction]
        return stories_api.detail(s, story_id)

    @app.get("/api/v1/stories/{story_id}/structure", response_model=stories_api.StructureOut)
    def get_story_structure(  # pyright: ignore[reportUnusedFunction]
        story_id: str, s: Db, candidate: int | None = None
    ) -> stories_api.StructureOut:
        return stories_api.structure(s, story_id, candidate)

    @app.post("/api/v1/stories/{story_id}/structure", response_model=stories_api.StructureOut)
    def post_story_structure(  # pyright: ignore[reportUnusedFunction]
        story_id: str, s: Db, candidate: int | None = None
    ) -> stories_api.StructureOut:
        return stories_api.read_structure(s, story_id, candidate)

    @app.post("/api/v1/stories/{story_id}/runs", response_model=stories_api.Started, status_code=202)
    def post_story_run(story_id: str, body: stories_api.RunIn, s: Db) -> stories_api.Started:  # pyright: ignore[reportUnusedFunction]
        return stories_api.more(s, job_queue(app), story_id, body.n)

    @app.post("/api/v1/stories/{story_id}/edit", response_model=stories_api.Started, status_code=202)
    def post_story_edit(story_id: str, body: stories_api.EditIn, s: Db) -> stories_api.Started:  # pyright: ignore[reportUnusedFunction]
        return stories_api.suggest(s, job_queue(app), story_id, body.prompt)

    @app.post("/api/v1/stories/{story_id}/candidates", response_model=stories_api.CandidateOut, status_code=201)
    def post_story_candidate(  # pyright: ignore[reportUnusedFunction]
        story_id: str, body: stories_api.ManualIn, s: Db
    ) -> stories_api.CandidateOut:
        return stories_api.add_manual(s, story_id, body)

    @app.post("/api/v1/stories/{story_id}/candidates/{candidate_id}/judge", response_model=stories_api.CandidateOut)
    def post_story_judge(  # pyright: ignore[reportUnusedFunction]
        story_id: str, candidate_id: int, s: Db
    ) -> stories_api.CandidateOut:
        return stories_api.judge(s, story_id, candidate_id)

    @app.put("/api/v1/stories/{story_id}/chosen", response_model=stories_api.StoryDetail)
    def put_story_chosen(story_id: str, body: stories_api.ChosenIn, s: Db) -> stories_api.StoryDetail:  # pyright: ignore[reportUnusedFunction]
        return stories_api.choose(s, story_id, body.candidate_id)

    @app.put("/api/v1/stories/{story_id}/status", response_model=stories_api.StoryDetail)
    def put_story_status(story_id: str, body: stories_api.StatusIn, s: Db) -> stories_api.StoryDetail:  # pyright: ignore[reportUnusedFunction]
        return stories_api.set_status(s, story_id, body.status)


def add_template_routes(app: FastAPI, voice_store: voice.Store) -> None:
    """DB-backed round templates, generator capabilities, verification, and publish routes (flashtap.templates)."""

    @app.get("/api/v1/templates/capabilities", response_model=templates_api.CapabilitiesOut)
    def get_template_capabilities(s: Db) -> templates_api.CapabilitiesOut:  # pyright: ignore[reportUnusedFunction]
        del s
        return templates_api.capabilities(database(app).engine())

    @app.get("/api/v1/templates/pictures")
    def get_template_pictures(s: Db) -> dict[str, list[str]]:  # pyright: ignore[reportUnusedFunction]
        del s
        return {"pictures": templates_api.picture_names(database(app).engine())}

    @app.post("/api/v1/templates/verify", response_model=templates_api.VerificationReport)
    def post_template_verify(body: templates_api.VerifyIn, s: Db) -> templates_api.VerificationReport:  # pyright: ignore[reportUnusedFunction]
        del s
        return templates_api.verify_spec(
            database(app).engine(),
            body.spec,
            mode=body.mode,
            seeds=body.seeds,
            voice_store=voice_store,
        )

    @app.get("/api/v1/templates/trials", response_model=template_trials.TrialQueueOut)
    def get_template_trials(s: Db) -> template_trials.TrialQueueOut:  # pyright: ignore[reportUnusedFunction]
        del s
        return templates_api.trial_queue(database(app).engine())

    @app.post("/api/v1/templates/trials/rotate", response_model=template_trials.TrialQueueOut)
    def post_template_trials_rotate(s: Db) -> template_trials.TrialQueueOut:  # pyright: ignore[reportUnusedFunction]
        return templates_api.rotate_trials(database(app).engine(), db=s)

    @app.get("/api/v1/templates", response_model=list[templates_api.TemplateSummary])
    def get_templates(s: Db, status: templates_api.TemplateStatus | None = None) -> list[templates_api.TemplateSummary]:  # pyright: ignore[reportUnusedFunction]
        del s
        return templates_api.list_templates(database(app).engine(), status=status)

    @app.get("/api/v1/templates/{template_id}", response_model=templates_api.TemplateDetail)
    def get_template(template_id: str, s: Db) -> templates_api.TemplateDetail:  # pyright: ignore[reportUnusedFunction]
        del s
        detail = templates_api.get_template(database(app).engine(), template_id)
        if detail is None:
            raise HTTPException(404, f"no template {template_id}")
        return detail

    @app.get("/api/v1/templates/{template_id}/versions", response_model=list[templates_api.TemplateVersionOut])
    def get_template_versions(template_id: str, s: Db) -> list[templates_api.TemplateVersionOut]:  # pyright: ignore[reportUnusedFunction]
        del s
        versions = templates_api.list_versions(database(app).engine(), template_id)
        if versions is None:
            raise HTTPException(404, f"no template {template_id}")
        return versions

    @app.get("/api/v1/templates/{template_id}/round", response_model=templates_api.TemplateRoundOut)
    def get_template_round(  # pyright: ignore[reportUnusedFunction]
        template_id: str,
        s: Db,
        version: Annotated[int | None, Query(ge=1)] = None,
        level: Annotated[int | None, Query(ge=0)] = None,
        choices: Annotated[int | None, Query(ge=MIN_CHOICES, le=MAX_CHOICES)] = None,
        seed: Annotated[int | None, Query(ge=0, lt=SEED_LIMIT)] = None,
    ) -> templates_api.TemplateRoundOut:
        del s
        try:
            return templates_api.template_round(
                database(app).engine(),
                template_id,
                version=version,
                level=level,
                choices=choices,
                seed=seed,
                tries=settings.tries(),
            )
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/v1/templates/{template_id}/check", response_model=templates_api.TemplateCheckOut)
    def post_template_check(  # pyright: ignore[reportUnusedFunction]
        template_id: str,
        body: templates_api.TemplateCheckIn,
        s: Db,
    ) -> templates_api.TemplateCheckOut:
        del s
        try:
            return templates_api.check_response(database(app).engine(), template_id, body)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/v1/templates/{template_id}/play", response_model=templates_api.TemplatePlayOut)
    def post_template_play(  # pyright: ignore[reportUnusedFunction]
        template_id: str,
        body: templates_api.TemplatePlayIn,
        s: Db,
    ) -> templates_api.TemplatePlayOut:
        del s
        try:
            return templates_api.play_step(database(app).engine(), template_id, body)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/v1/templates/{template_id}/hear", response_model=templates_api.TemplateHeardOut)
    async def post_template_hear(  # pyright: ignore[reportUnusedFunction]
        template_id: str,
        request: Request,
        seed: int,
        version: int | None = None,
        level: int | None = None,
    ) -> templates_api.TemplateHeardOut:
        # Stopped as soon as it is too long, so an oversized upload is never held whole.
        wav = bytearray()
        async for chunk in request.stream():
            wav += chunk
            if len(wav) > templates_api.MAX_TAKE_BYTES:
                raise ValueError("a take is a short WAV recording")
        try:
            # Transcription waits on the GPU queue: off the event loop, so other requests carry on.
            return await asyncio.to_thread(
                templates_api.hear_take,
                database(app).engine(),
                template_id,
                bytes(wav),
                version=version,
                level=level,
                seed=seed,
            )
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/v1/templates/{template_id}/versions", response_model=templates_api.SaveVersionOut, status_code=201)
    def post_template_version(template_id: str, body: templates_api.SaveVersionIn, s: Db) -> Any:  # pyright: ignore[reportUnusedFunction]
        del s
        try:
            out, report = templates_api.save_version(database(app).engine(), template_id, body)
        except templates_api.TemplateConflictError as exc:
            raise HTTPException(409, f"concurrent version conflict for template {template_id}") from exc
        if out is None:
            return JSONResponse(status_code=400, content=report.model_dump(mode="json"))
        return out

    @app.post(
        "/api/v1/templates/{template_id}/versions/{version}/verify",
        response_model=templates_api.VerificationReport,
    )
    def post_template_version_verify(  # pyright: ignore[reportUnusedFunction]
        template_id: str, version: int, body: templates_api.VerifyVersionIn, s: Db
    ) -> templates_api.VerificationReport:
        del s
        report = templates_api.verify_version(
            database(app).engine(),
            template_id,
            version,
            mode=body.mode,
            seeds=body.seeds,
            voice_store=voice_store,
        )
        if report is None:
            raise HTTPException(404, f"no version {version} for template {template_id}")
        return report

    @app.post("/api/v1/templates/{template_id}/publish", response_model=templates_api.PublishOut)
    def post_template_publish(template_id: str, body: templates_api.PublishIn, s: Db) -> Any:  # pyright: ignore[reportUnusedFunction]
        out, report = templates_api.publish_version(
            database(app).engine(),
            template_id,
            body,
            voice_store=voice_store,
            db=s,
        )
        if report is None:
            raise HTTPException(404, f"no version {body.version} for template {template_id}")
        if out is None:
            return JSONResponse(status_code=400, content=report.model_dump(mode="json"))
        judged = templates_api.judged_use(
            database(app).engine(), template_id, body.version, body.verdict_reason, body.note
        )
        verdicts.tell(job_queue(app), judged)
        jobs.queue_learner_build(job_queue(app))  # its lines need clips before a learner meets it
        return out

    @app.post("/api/v1/templates/{template_id}/status", response_model=templates_api.TemplateSummary)
    def post_template_status(template_id: str, body: templates_api.StatusIn, s: Db) -> templates_api.TemplateSummary:  # pyright: ignore[reportUnusedFunction]
        eng = database(app).engine()
        prior = templates_api.stored_template(eng, template_id)
        updated = templates_api.set_template_status(eng, template_id, body, db=s, seen=prior)
        if updated is None or prior is None:
            raise HTTPException(404, f"no template {template_id}")
        if body.status == "retired" or body.verdict_reason:  # back to draft alone does not say the draft was at fault
            version = templates_api.version_in_question(prior)
            judged = templates_api.judged_withdrawal(eng, prior, version, body.verdict_reason, body.note)
            verdicts.tell(job_queue(app), judged)
        return updated

    @app.post("/api/v1/templates/{template_id}/trial", response_model=templates_api.TemplateSummary)
    def post_template_start_trial(  # pyright: ignore[reportUnusedFunction]
        template_id: str, body: templates_api.StartTrialIn, s: Db
    ) -> templates_api.TemplateSummary:
        del s
        updated = templates_api.start_trial(database(app).engine(), template_id, body)
        if updated is None:
            raise HTTPException(404, f"no template {template_id}")
        jobs.queue_learner_build(job_queue(app))  # as when published: a trial round is a learner's round
        return updated

    @app.post("/api/v1/templates/{template_id}/trial/promote", response_model=templates_api.PublishOut)
    def post_template_promote_trial(  # pyright: ignore[reportUnusedFunction]
        template_id: str, body: templates_api.PromoteTrialIn, s: Db
    ) -> Any:
        out, report = templates_api.promote_trial(
            database(app).engine(), template_id, body, voice_store=voice_store, db=s
        )
        if report is None:
            raise HTTPException(404, f"no active trial for template {template_id}")
        if out is None:
            return JSONResponse(status_code=400, content=report.model_dump(mode="json"))
        promoted = out.template.live_version
        if promoted is not None:
            judged = templates_api.judged_use(
                database(app).engine(), template_id, promoted, body.verdict_reason, body.note
            )
            verdicts.tell(job_queue(app), judged)
        jobs.queue_learner_build(job_queue(app))  # its lines need clips before a learner meets it
        return out

    @app.post("/api/v1/templates/{template_id}/trial/quarantine", response_model=templates_api.TemplateSummary)
    def post_template_quarantine_trial(  # pyright: ignore[reportUnusedFunction]
        template_id: str, body: templates_api.QuarantineTrialIn, s: Db
    ) -> templates_api.TemplateSummary:
        eng = database(app).engine()
        prior = templates_api.stored_template(eng, template_id)
        if prior is not None and body.expected_version is None:  # withdraw the version the verdict will be about
            body.expected_version = prior.trial_version
        updated = templates_api.quarantine_trial(eng, template_id, body, db=s)
        if updated is None or prior is None:
            raise HTTPException(404, f"no active trial for template {template_id}")
        judged = templates_api.judged_withdrawal(eng, prior, body.expected_version, body.verdict_reason, body.note)
        verdicts.tell(job_queue(app), judged)
        return updated

    @app.post("/api/v1/templates/{template_id}/rollback", response_model=templates_api.PublishOut)
    def post_template_rollback(  # pyright: ignore[reportUnusedFunction]
        template_id: str, body: templates_api.RollbackLiveIn, s: Db
    ) -> Any:
        prior = templates_api.stored_template(database(app).engine(), template_id)
        if prior is not None and body.expected_live_version is None:  # as for a trial
            body.expected_live_version = prior.live_version
        out, report = templates_api.rollback_live(
            database(app).engine(), template_id, body, voice_store=voice_store, db=s
        )
        if report is None:
            raise HTTPException(404, f"no template or rollback revision for {template_id}")
        if out is None:
            return JSONResponse(status_code=400, content=report.model_dump(mode="json"))
        eng, left = database(app).engine(), body.expected_live_version
        if left != out.template.live_version:
            judged = templates_api.judged_withdrawal(eng, prior, left, body.verdict_reason, body.note)
            verdicts.tell(job_queue(app), judged)
        jobs.queue_learner_build(job_queue(app))  # its lines need clips before a learner meets it
        return out


def add_overlay_routes(app: FastAPI, voice_store: voice.Store) -> None:
    """DB-backed story and spoken-lesson `TemplateOverlay` routes (`flashtap.templates.overlays_api`)."""
    from strata_python.templates.overlay import OverlayKind

    @app.get("/api/v1/overlays", response_model=list[overlays_api.OverlaySummary])
    def get_overlays(  # pyright: ignore[reportUnusedFunction]
        s: Db,
        overlay_kind: OverlayKind | None = None,
        status: templates_api.TemplateStatus | None = None,
        primary_skill: str | None = None,
    ) -> list[overlays_api.OverlaySummary]:
        del s
        return overlays_api.list_overlays(
            database(app).engine(),
            overlay_kind=overlay_kind,
            status=status,
            primary_skill=primary_skill,
        )

    @app.get("/api/v1/overlays/{overlay_id}", response_model=overlays_api.OverlayDetail)
    def get_overlay_detail(overlay_id: str, s: Db) -> overlays_api.OverlayDetail:  # pyright: ignore[reportUnusedFunction]
        del s
        detail = overlays_api.get_overlay(database(app).engine(), overlay_id)
        if detail is None:
            raise HTTPException(404, f"no overlay {overlay_id}")
        return detail

    @app.post("/api/v1/overlays/verify", response_model=templates_api.VerificationReport)
    def post_overlay_verify(body: overlays_api.VerifyOverlayIn, s: Db) -> templates_api.VerificationReport:  # pyright: ignore[reportUnusedFunction]
        del s
        return overlays_api.verify_overlay_spec(
            database(app).engine(),
            body.spec,
            overlay_kind=body.overlay_kind,
            mode=body.mode,
            voice_store=voice_store,
        )

    @app.post(
        "/api/v1/overlays/{overlay_id}/versions",
        response_model=overlays_api.SaveOverlayVersionOut,
        status_code=201,
    )
    def post_overlay_version(overlay_id: str, body: overlays_api.SaveOverlayVersionIn, s: Db) -> Any:  # pyright: ignore[reportUnusedFunction]
        del s
        try:
            out, report = overlays_api.save_overlay_version(database(app).engine(), overlay_id, body)
        except overlays_api.OverlayConflictError as exc:
            raise HTTPException(409, str(exc)) from exc
        if out is None:
            return JSONResponse(status_code=400, content=report.model_dump(mode="json"))
        return out

    @app.post("/api/v1/overlays/{overlay_id}/publish", response_model=overlays_api.PublishOverlayOut)
    def post_overlay_publish(overlay_id: str, body: overlays_api.PublishOverlayIn, s: Db) -> Any:  # pyright: ignore[reportUnusedFunction]
        del s
        out, report = overlays_api.publish_overlay_version(
            database(app).engine(),
            overlay_id,
            body,
            voice_store=voice_store,
        )
        if report is None:
            raise HTTPException(404, f"no version {body.version} for overlay {overlay_id}")
        if out is None:
            return JSONResponse(status_code=400, content=report.model_dump(mode="json"))
        verdicts.tell(job_queue(app), overlays_api.judged_use(database(app).engine(), overlay_id, body))
        return out


def add_teacher_routes(app: FastAPI, g: model.Graph, skills: list[SkillInfo]) -> None:
    """The teacher's pages (src/flashtap/engine/outline.py, appraisal.py): the pathway, learners laid over it, and one
    learner's recent activity and appraisal."""
    titles = {s.id: s.title for s in skills}
    pathway_outline = outline.outline(g, titles)  # the packs and templates ship with the app: made once

    @app.get("/api/v1/pathway", response_model=outline.Outline)
    def get_pathway() -> outline.Outline:  # pyright: ignore[reportUnusedFunction]
        return pathway_outline

    @app.get("/api/v1/pathway/learners", response_model=appraisal.Overlay)
    def get_overlay(s: Db, ids: Annotated[list[str], Query()] = []) -> appraisal.Overlay:  # pyright: ignore[reportUnusedFunction]  # noqa: B006
        return appraisal.overlay(s, ids, g, skills)

    @app.get("/api/v1/learners/{learner_id}/appraisal", response_model=appraisal.Appraisal)
    def get_appraisal(learner_id: str, s: Db) -> appraisal.Appraisal:  # pyright: ignore[reportUnusedFunction]
        return appraisal.appraise(s, learner_id, g, skills)


def add_voice_routes(app: FastAPI, store: voice.Store) -> None:
    """The recorded voice (flashtap.voice): which lines have clips, the clips, and a person's recordings of the sounds."""

    def sound(line: str) -> voice.SoundRow:
        for row in voice.sound_rows(store.read()):
            if row.line == line:
                return row
        raise ValueError(f"{line!r} is not a sound of the phonics inventory: only sounds are recorded here")

    @app.get("/api/v1/voice", response_model=voice.VoiceOut)
    def get_voice() -> Response:  # pyright: ignore[reportUnusedFunction]
        return Response(voice.voice_json(store), media_type="application/json")

    @app.get("/api/v1/voice/clips/{name}", response_class=FileResponse)
    def get_clip(name: str) -> FileResponse:  # pyright: ignore[reportUnusedFunction]
        path = store.path_of(name)
        if path is None or not path.is_file():
            raise HTTPException(404, f"no clip {name}")
        # named by the hash of its bytes, so a clip never changes under its name: the browser keeps it
        return FileResponse(
            path, media_type="audio/wav", headers={"Cache-Control": "public, max-age=31536000, immutable"}
        )

    @app.put("/api/v1/voice/recordings", response_model=voice.SoundRow)
    async def put_recording(line: str, request: Request) -> voice.SoundRow:  # pyright: ignore[reportUnusedFunction]
        sound(line)
        wav = await request.body()
        if len(wav) > voice.MAX_RECORDING_BYTES:
            raise ValueError(f"a recording is at most {voice.MAX_RECORDING_S:g} seconds")
        store.put(line, wav, source="recorded", voice="recording")  # read_wav refuses what is not a short PCM WAV
        return sound(line)

    @app.delete("/api/v1/voice/recordings", status_code=204)
    def delete_recording(line: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        c = store.clip(sound(line).line)
        if c is None or c.source != "recorded":
            raise HTTPException(404, f"no recording of {line}")
        store.remove(line)
        return Response(status_code=204)


def job_queue(app: FastAPI) -> Queue:
    """The app's job queue, on its database, made on first use (the routes' first request, or `run_jobs` at start)."""
    q: Queue | None = getattr(app.state, "jobs", None)
    if q is None:
        q = app.state.jobs = jobs.queue(database(app).engine())
    return q


def refresh_words(app: FastAPI) -> None:
    """Read the words again, and where they changed save them as the snapshot templates are checked against."""
    if wordsource.refresh():
        seed.save_default_snapshots(database(app).engine())


def run_jobs(app: FastAPI, *, isolate: bool = True) -> FastAPI:
    """Run the background work while `app` serves: at start-up, queue a voice build and start the worker (which opens
    the database, so a served app always has one); at shutdown, stop it. Only `main` (`flashtap serve`) asks for it,
    so an app made in a test or by `openapi` starts no worker and asks strata-models for nothing."""
    inner = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a: Any) -> AsyncGenerator[Any]:
        async with inner(a) as state:
            worker = jobs.start(job_queue(app), isolate=isolate)
            # the player's sync, hourly, only where the Worker is configured (docs/player.md "Sync")
            ticker = Ticker(3600, lambda: jobs.queue_player_sync(job_queue(app)), name="player-sync", immediately=True)
            if sync.is_configured():
                ticker.start()
            # the night job, asked about every quarter of an hour so it starts soon after 03:00 (docs/night-job.md)
            night = Ticker(900, lambda: jobs.queue_rounds_make(job_queue(app)), name="rounds-make", immediately=True)
            night.start()
            words = Ticker(600, lambda: refresh_words(app), name="live-words", immediately=True)
            if wordsource.enabled():
                words.start()
            try:
                yield state
            finally:
                ticker.stop()
                night.stop()
                words.stop()
                worker.stop()

    app.router.lifespan_context = lifespan
    return app


def main(argv: Sequence[str] | None = None) -> None:
    web.serve(run_jobs(create_app()), argv, default_port=PORT, banner=f"settings: {settings.SETTINGS.path()}")

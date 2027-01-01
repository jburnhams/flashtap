"""The learner records (plan PR 4; the spec's §14 event store): who plays, when, and every round they answered.

Nine tables in the app's schema (strata_python.db; migrations in `src/flashtap/migrations/`):

- `learners`: a pseudonymous id (random, means nothing outside this database) and a nickname chosen by the grown-up.
  Nothing else: no age, birth date, year group, school or photo (AGENTS.md rule 8, spec §17). What comes next is
  decided by evidence of ability, so nothing here could be used to gate by age.
- `sessions`: one sitting, named by the browser (a fresh id each time Play opens for a learner), so attempts sent
  later, or twice, still land in the right one (§14: the client queues, the server reconciles idempotently).
- `attempts`: append-only, one row per round answered, keyed by the browser's `event_id`. A row stores what is needed
  to rebuild the round (kind, version, choices, seed, and the version of each content pack it drew from) and the
  skills it gave evidence on *as they were when it was played*, so a later change to a template or a pack cannot
  rewrite a learner's history. Only the first answer is judged
  (§10: retries are teaching, not independent evidence); the number of tries and how the round ended are kept beside
  it for the engagement work later (P4).
- `decisions`: what the adaptive engine chose for a session, and why (plan PR 5; the class below says more).
- `ratings`: how a learner said a round was, on three faces (P4, spec §11: "optional child-friendly 3-point
  enjoyment ... scales"), one per round and scale. A voluntary report, kept apart from the evidence: it never moves an
  estimate of what they know, only what the engine offers (a preference).
- `overrides`: a grown-up's observation of one skill ("can do it", "not yet"; §13 "manual teacher/parent overrides
  with source-labelled evidence", §15 `POST /v1/learners/{id}/overrides`), labelled with who said it. Append-only but
  for `withdrawn_at`, set once: a withdrawn override counts for nothing from then on, as a struck attempt does.
- `game_plays`: a stand-alone game offered, played and how it went (`games.py`). Never evidence of a skill.
- `player_events`: the Flashtap player's moves along a learner's journey (step up, skip, restart ...; 0.38.0).
- `tombstones`: an attempt struck out by a grown-up ("someone else was playing") and why. The attempt stays, so the
  log is still append-only; every estimate skips struck attempts.

Deleting a learner deletes their rows in every table (`ON DELETE CASCADE`; §17 export and delete). Nothing here keeps
derived state: estimates are computed from the attempts on every read (`report.py`), so they are rebuilt from the
event log by construction, which is the PR's exit criterion.
"""

from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, MetaData, String, UniqueConstraint, false
from sqlalchemy.orm import DeclarativeBase, Mapped, MappedAsDataclass, mapped_column
from strata_python.captures.store import capture_tables
from strata_python.db import NAMING_CONVENTION
from strata_python.recommend.store import recommend_tables
from strata_python.stories.store import story_tables
from strata_python.tasks.queue import jobs_table
from strata_python.templates.store import overlay_tables, templates_tables

ID_LENGTH = 36  # a UUID as text, the longest id the browser sends; ours are 32 hex digits
MODE_LENGTH = 120  # a kind of round: the lesson kinds are `lesson_<sort>_<skill id>`, 57 characters and more
NICKNAME_LENGTH = 40


class Base(MappedAsDataclass, DeclarativeBase):  # written out, not make_base(): ty cannot subclass a returned type
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSON,
        dict[str, int]: JSON,
        dict[str, list[str]]: JSON,
        list[dict[str, str]]: JSON,
        list[dict[str, Any]]: JSON,
        list[str]: JSON,
    }


def utc(at: datetime) -> datetime:
    """`at` as an aware UTC time. SQLite hands back the naive UTC time it was given; Postgres an aware one."""
    return at.replace(tzinfo=UTC) if at.tzinfo is None else at.astimezone(UTC)


class RoundStatus(Base):
    """Whether a kind of round is `draft` (built and playable by hand, never chosen for a learner) or `live` (the engine
    may choose it). A kind with no row is a draft once any row exists; an install with none at all plays every kind. A
    session snapshots the live kinds when it starts (`Config.live`), so a replay uses the same."""

    __tablename__ = "round_status"
    mode: Mapped[str] = mapped_column(String(MODE_LENGTH), primary_key=True)
    status: Mapped[str] = mapped_column(String(8))  # draft or live
    changed_at: Mapped[datetime]
    note: Mapped[str] = mapped_column(String(200), default="", server_default="")


class Learner(Base):
    __tablename__ = "learners"
    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    nickname: Mapped[str] = mapped_column(String(NICKNAME_LENGTH))
    created_at: Mapped[datetime]


class Sitting(Base):
    """A session (§14). Named Sitting here because SQLAlchemy's own Session is everywhere beside it."""

    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime]  # when the engine started it, or else the earliest attempt's presented_at
    last_at: Mapped[datetime]  # the latest attempt's answered_at
    # Set for a session the adaptive engine plans (POST /api/v1/sessions): its policy and the settings it started
    # with (engine/policy.py `Config`), so every decision in it replays with the same. None for one the browser named.
    policy: Mapped[str | None] = mapped_column(String(32), default=None)
    config: Mapped[dict[str, Any] | None] = mapped_column(default=None)


class HeldRound(Base):
    """The engine's round a learner has been given and not yet answered, as it was sent, so the next page load shows
    it at once and a refresh cannot swap it for another (`engine/held.py`). One per learner."""

    __tablename__ = "held_rounds"

    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int]
    loads: Mapped[int]  # page loads it has been shown again on
    payload: Mapped[dict[str, Any]]  # the `engine.sessions.Next` that was sent


class MadeSet(Base):
    """One run of the night job for one learner (`engine/made.py`): the rounds made ahead for their next day. Kept
    whether it was good or failed, so the counts of every night can be reported; only a good one is played from."""

    __tablename__ = "made_sets"
    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    made_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(16))  # "good", or "failed": too few rounds passed, the last good stays
    counts: Mapped[dict[str, int]]  # wanted, made, carried, dropped
    reason: Mapped[str | None] = mapped_column(default=None)  # why it failed, for the grown-up


class MadeRound(Base):
    """One round made ahead, fixed: what rebuilds it, what it shows (`payload`, exactly as it will be sent) and
    whether it has been played. A carried round keeps its row and moves to the newer set."""

    __tablename__ = "made_rounds"
    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    set_id: Mapped[str] = mapped_column(ForeignKey("made_sets.id", ondelete="CASCADE"), index=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(MODE_LENGTH))  # the engine's candidate key: a kind, or template:skill
    template_id: Mapped[str | None] = mapped_column(String(MODE_LENGTH))
    target_skill: Mapped[str | None]
    version: Mapped[int]
    choices: Mapped[int]
    seed: Mapped[int]
    level: Mapped[int | None]
    skill: Mapped[str]
    area: Mapped[str] = mapped_column(String(40))  # the share of the set it was made under (`made.AREAS`)
    spread: Mapped[int]  # -1 a step below the learner's, 0 at it, 1 above
    p_right: Mapped[float] = mapped_column(Float)  # the engine's chance of a right first answer at the learner's step
    payload: Mapped[dict[str, Any]]  # {"round": ...} or {"template_round": ...}, as `sessions.Next` sends them
    state: Mapped[str] = mapped_column(String(16), default="unplayed")  # unplayed, played or withdrawn
    played_at: Mapped[datetime | None] = mapped_column(default=None)
    # Made by a quick rebuild (`made.quick`): it may be played before any review, and the next night makes it again.
    quick: Mapped[bool] = mapped_column(default=False, server_default=false())
    # The marks the picker reads (`engine/marks.py`): made from a ready draft that has never been live, and a round
    # that asks a negative question. Neither is ever the first question, and negative rounds are kept apart.
    watch: Mapped[bool] = mapped_column(default=False, server_default=false())
    negative: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Made to open a sitting with (`made.OPENERS`): on a kind the learner knows, kept by the picker for the first
    # question after time away while there is anything else to play.
    opener: Mapped[bool] = mapped_column(default=False, server_default=false())
    # The agent review of made rounds (`engine/madereview.py`): None when the round was not drawn for one, else "due",
    # "clean", "minor" or "major". A major finding also withdraws the round. `review_notes` keeps what was found and
    # the model that read it, for the weekly report and for whoever repairs the template.
    review: Mapped[str | None] = mapped_column(String(16), default=None, index=True)
    review_notes: Mapped[dict[str, Any] | None] = mapped_column(default=None)
    reviewed_at: Mapped[datetime | None] = mapped_column(default=None)


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        Index("ix_attempts_learner_id_presented_at", "learner_id", "presented_at"),
        # A kind's record at a step across all play, which the picker reads for each decision (`engine/picker.py`).
        Index("ix_attempts_mode_level", "mode", "level"),
    )

    event_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"))
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    # The round: (mode, version, choices, seed, content, level) rebuilds it exactly (rounds.generate). `content` is the
    # content packs it drew from, {pack: version}: a word or sound changed in a pack changes the round a seed gives,
    # so without it a rebuild after a pack's version is raised would show, and judge, a round nobody saw.
    mode: Mapped[str] = mapped_column(String(MODE_LENGTH))
    version: Mapped[int]
    choices: Mapped[int]
    seed: Mapped[int]
    content: Mapped[dict[str, int]]
    mechanic: Mapped[str] = mapped_column(String(32))
    options: Mapped[int]  # how many tiles a one-tap round offered (its chance of a lucky tap); 0 for a placing round
    skills: Mapped[list[dict[str, str]]]  # [{"skill": id, "role": primary|secondary|confound}] as played
    asked: Mapped[str] = mapped_column(
        String(32)
    )  # who chose the kind: "mixed" or the kind (the grown-up), "next" (the
    # engine) or "offline" (the device, from rounds it kept, while the server could not be reached)
    presented_at: Mapped[datetime]
    answered_at: Mapped[datetime]  # the first answer
    first_answer: Mapped[dict[str, Any]]  # {"option": id} or {"placement": {piece: place}}
    first_correct: Mapped[bool]  # judged by the server from the rebuilt round, never taken from the browser
    tries: Mapped[int]  # taps or checks used, the first included
    outcome: Mapped[str] = mapped_column(String(16))  # right, missed (ran out of tries) or left (moved on unanswered)
    received_at: Mapped[datetime]
    # The engine's decision this round answered (None when the grown-up chose the kind). Not a foreign key: a
    # decision and its attempt are deleted together with their learner, and the store checks it matches on the way in.
    decision_id: Mapped[str | None] = mapped_column(String(ID_LENGTH), default=None, index=True)
    # The step of difficulty the round was made at (rounds.Level), None for one played by hand or made before 0.11.0.
    level: Mapped[int | None] = mapped_column(default=None)
    # What the first answer's option was (0.12.0, `mistakes.py`), stored when the round is judged so a later change to
    # a pack or to the rules cannot rewrite it: `distractor`, the generator that chose the option tapped ("" when it
    # was right); `traps`, each misconception a wrong option of the round could show, with those options' ids. Both
    # None for a placing round and for an attempt from before 0.12.0, which then gives no evidence of a misconception.
    distractor: Mapped[str | None] = mapped_column(String(32), default=None)
    traps: Mapped[dict[str, list[str]] | None] = mapped_column(default=None)
    # Pinned input snapshot hashes ({source: version_hash}) for DB-backed template rounds (round-templates.md §1).
    snapshots: Mapped[dict[str, str] | None] = mapped_column(JSON, default=None)
    # Canary trial flag (review-and-trial.md): excluded from BKT mastery, stairs, misconceptions, and pathway bands.
    trial: Mapped[bool] = mapped_column(default=False, server_default=false())
    # How the round was tapped (0.128.0, `learners/taps.py`): a small summary, never a stream of pointer positions.
    # None for a round whose board keeps none and for every earlier attempt. Not sent to the player's copy.
    taps: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)


class Decision(Base):
    """One decision of the adaptive engine (spec §12, §14): what it chose and why, every candidate it weighed with
    its utility and its chance of being picked, and the policy that made it. Append-only, like the attempts: a
    replay (engine/replay.py) remakes each one from the log as it stood and compares."""

    __tablename__ = "decisions"
    __table_args__ = (UniqueConstraint("session_id", "seq"),)

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    seq: Mapped[int]  # 0, 1, 2 ... within the session: the browser asks for the next by number, so a retry is safe
    at: Mapped[datetime]
    policy: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(16))  # round, break or end
    mode: Mapped[str | None] = mapped_column(String(MODE_LENGTH))
    version: Mapped[int | None]
    choices: Mapped[int | None]
    seed: Mapped[int | None]
    content: Mapped[dict[str, int] | None]  # the round's content packs and versions, as on its attempt; None: no round
    skill: Mapped[str | None] = mapped_column(String(80))
    rationale: Mapped[list[str]]
    probability: Mapped[float]
    candidates: Mapped[list[dict[str, Any]]]
    # A choice between two activities (action "choice", P4): the two rounds offered, as {mode, version, choices,
    # seed, content, skill, rationale}, and which one the learner picked and when (None until they do; a pick is
    # refused once the session has moved past it, so a replay sees the pick exactly as the next decision did).
    offers: Mapped[list[dict[str, Any]] | None] = mapped_column(default=None)
    picked: Mapped[int | None] = mapped_column(default=None)
    picked_at: Mapped[datetime | None] = mapped_column(default=None)
    rate: Mapped[bool] = mapped_column(default=False, server_default=false())  # ask how the round was, after it
    level: Mapped[int | None] = mapped_column(default=None)  # a round's step of difficulty (policy utility@4 on)
    probe: Mapped[str | None] = mapped_column(String(80), default=None)  # a misconception its round checks (utility@5)
    snapshots: Mapped[dict[str, str] | None] = mapped_column(JSON, default=None)
    # The picker's log of a round it chose from the made set (`engine/picker.py`): the set and round, the predicted
    # chance, the day's rate, each factor and the other candidates. None on the engine's own decisions.
    picker: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)


class GamePlay(Base):
    """A stand-alone game (strata-game) offered to a learner, and what came of it (`games.py`). Not an attempt: a game
    touches several skills loosely, so it is evidence of none. `score` is the game's own, from 0 to 1, how much of the
    level they did by themselves, and moves only the level the game is next played at.
    The names of the levels, what was missed and what each map was stay with the game, under `player`: an id made up for
    this learner in this game, which says nothing about them."""

    __tablename__ = "game_plays"

    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    game: Mapped[str] = mapped_column(String(60))
    player: Mapped[str] = mapped_column(String(64))
    offered_at: Mapped[datetime]
    # Where in a session it was offered: before the round of decision `seq`. None: a grown-up opened it.
    session_id: Mapped[str | None] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), unique=True, default=None
    )
    seq: Mapped[int | None] = mapped_column(default=None)
    declined_at: Mapped[datetime | None] = mapped_column(default=None)
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    run_id: Mapped[int | None] = mapped_column(default=None)  # the game's own number for it
    ladder_version: Mapped[int | None] = mapped_column(default=None)  # of its levels, which can change
    level: Mapped[int | None] = mapped_column(default=None)
    levels: Mapped[int | None] = mapped_column(default=None)
    ended_at: Mapped[datetime | None] = mapped_column(default=None)
    tried: Mapped[int | None] = mapped_column(default=None)  # puzzles
    finished: Mapped[bool | None] = mapped_column(default=None)  # every puzzle done, not left early
    score: Mapped[float | None] = mapped_column(Float, default=None)  # None: nothing was tried


class Rating(Base):
    """How a round was, said by the learner on three faces: 1 (liked it), 0 (all right), -1 (did not). Optional: a
    round nobody rated has no row. `at` is when the server took it (under the learner's lock, like a receipt), so a
    replay knows which ratings a decision could see."""

    __tablename__ = "ratings"
    event_id: Mapped[str] = mapped_column(ForeignKey("attempts.event_id", ondelete="CASCADE"), primary_key=True)
    scale: Mapped[str] = mapped_column(String(16), primary_key=True)  # "enjoyment"; difficulty may follow (§11)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    value: Mapped[int]
    at: Mapped[datetime]


class Override(Base):
    """A grown-up's observation of one skill: what they said (`says`: "can" or "not_yet"), who they are to the learner
    (`observer`: "parent" or "teacher", the source label), an optional note, and when. Withdrawn, it stays, with the
    time it stopped counting."""

    __tablename__ = "overrides"
    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    skill: Mapped[str] = mapped_column(String(80))
    says: Mapped[str] = mapped_column(String(16))
    observer: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(String(200))
    at: Mapped[datetime]
    withdrawn_at: Mapped[datetime | None] = mapped_column(default=None)


class WatchEvent(Base):
    """One step of a template on watch (`engine/watch.py`): the night it first entered a set, made live by play,
    pulled (with the reason), or a grown-up's "Not this". Names a template, never a learner; `counts` keeps the
    answers it was decided on."""

    __tablename__ = "watch_events"
    id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    template_id: Mapped[str] = mapped_column(String(MODE_LENGTH), index=True)
    version: Mapped[int]
    event: Mapped[str] = mapped_column(String(16))  # entered, live, pulled or not_this
    at: Mapped[datetime]
    reason: Mapped[str | None] = mapped_column(String(64), default=None)
    note: Mapped[str | None] = mapped_column(String(500), default=None)
    counts: Mapped[dict[str, Any] | None] = mapped_column(default=None)


class Tombstone(Base):
    __tablename__ = "tombstones"
    event_id: Mapped[str] = mapped_column(ForeignKey("attempts.event_id", ondelete="CASCADE"), primary_key=True)
    reason: Mapped[str] = mapped_column(String(200))
    at: Mapped[datetime]


class PlayerEvent(Base):
    """One move the Flashtap player made along a learner's journey (0.38.0, docs/player.md): a step up or down, a topic
    skipped or done, a journey restarted, a round shown again, a clip that failed to play. Append-only and keyed by the
    player's own `event_id`, so an activity file imported twice lands once. Evidence about the path, never about a
    skill: estimates read only the attempts, which the player's rounds land in like any other (asked "player")."""

    __tablename__ = "player_events"
    event_id: Mapped[str] = mapped_column(String(ID_LENGTH), primary_key=True)
    learner_id: Mapped[str] = mapped_column(ForeignKey("learners.id", ondelete="CASCADE"), index=True)
    # The player's session and journey: not foreign keys, as a session with no answered round has no `sessions` row
    # and journeys live in the player.
    session_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    journey_id: Mapped[str] = mapped_column(String(ID_LENGTH))
    kind: Mapped[str] = mapped_column(String(16))  # player.activity.Move
    mode: Mapped[str | None] = mapped_column(String(MODE_LENGTH))  # the topic's kind of round, where there is one
    step_from: Mapped[int | None]
    step_to: Mapped[int | None]
    attempt_id: Mapped[str | None] = mapped_column(String(ID_LENGTH))  # the answer that led to it, where one did
    rule: Mapped[dict[str, Any]]  # the step rule's settings it ran under, as the journey gave them
    detail: Mapped[dict[str, Any]]  # what else the move needs said (a clip's line), {} when nothing
    at: Mapped[datetime]  # when the player made it (its clock)
    received_at: Mapped[datetime]  # when Flashtap imported it


# Background work (0.14.0, `flashtap.jobs`): strata-python's job queue, a table in this schema so its migrations make
# it and it lives where the records do (SQLite in a checkout, the shared Postgres when deployed). It holds what the
# server does on its own, such as making the voice's clips, and nothing about a learner.
JOBS = jobs_table(Base.metadata)


# Stories (docs/stories.md): strata-python's tables for a story, its candidates, their scores and the runs that made
# them, declared here so this schema's migrations create them. Nothing in them names a learner or an age: `band` is a
# pathway band. `flashtap.stories` is the one place that opens a store over them.
STORY_TABLES = story_tables(Base.metadata)
# The shared recommender's log: a copy of the engine's decisions that 0.153.0 stopped writing (`decisions` has them all).
# The tables stay, with what they held, until the owner says to drop them; a deleted learner still goes from them.
RECOMMEND = recommend_tables(Base.metadata)
TEMPLATES = templates_tables(
    Base.metadata
)  # DB-backed round templates, immutable versions, and pinned input snapshots (templates/)
OVERLAYS = overlay_tables(Base.metadata)  # versioned story and spoken-lesson template overlays (templates/overlays.py)
# Pen recordings (learners/ink.py): a row per recording; the strokes are files in the data folder, never in a table.
CAPTURES = capture_tables(Base.metadata)


class StoryStructure(Base):
    """One reading of a story candidate's structure (docs/stories.md "Structure readings"): who is in it, what happens in
    which sentence, causes, counts and wrong answers, as strata-models' `describe-story` role gave it, held to the text
    by `strata_python.stories.structure_checks`. Append-only, so a re-reading keeps the earlier ones and the newest per
    candidate is the one in use. Not part of strata-python's story tables, which it does not own: a candidate id and a
    story id point into them without a foreign key, as their tables are declared apart. Nothing here names a learner."""

    __tablename__ = "story_structures"
    id: Mapped[int] = mapped_column(primary_key=True, init=False, autoincrement=True)
    story: Mapped[str] = mapped_column(String(120))
    candidate: Mapped[int]
    reading: Mapped[dict[str, Any]] = mapped_column(JSON)  # the model's JSON, as given
    score: Mapped[float] = mapped_column(Float)  # the share of checks passed, 0..1
    supports: Mapped[dict[str, bool]] = mapped_column(JSON)  # which round kinds the reading can feed
    problems: Mapped[list[str]] = mapped_column(JSON)  # the checks that failed, in words
    role: Mapped[str] = mapped_column(String(200))  # the role and preset that read it
    at: Mapped[float] = mapped_column(Float)
    __table_args__ = (Index("ix_story_structures_candidate", "story", "candidate", "id"),)

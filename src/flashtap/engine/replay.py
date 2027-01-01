"""Replaying the engine's logged decisions (spec §14: "record generator seed, source versions and policy selection
probabilities for offline replay"; §15 `POST /v1/evaluations/replay`).

Each decision is made again from what the server knew when it made it: the attempts received by then (struck or not as
they stood then), the session's earlier decisions, its start and settings, the same key for the draw and the same
time. The engine is a pure function of those, so a decision that comes out different means the log, the policy or the
code under it changed, and the replay says which decision and how. Only the current policy is kept, as only the current
version of each round template and content pack is: a decision made by another policy, or for a round drawn from packs
since changed (its `content`, the versions its attempt records too), is reported, not remade: the round it served
can no longer be rebuilt, and a difference would come from the packs, not the log. A change to a skill pack the round
does not draw from still shows as a difference in the candidates.

What else the decision could see is rebuilt the same way: the grown-ups' overrides standing then
(`evidence.told_as_of`), and the learner's preferences from the ratings received and the choices picked by then
(`likes_as_of`). A pick is refused once a later decision in its session exists (sessions.pick), so the pick a replay
sees is the one the next decision saw. Older policies' decisions (`utility@1`, `@2`) are remade by the current code
over the kinds of round their version weighed (policy.OFFERS); it decides as 1 did when there are no choices, ratings
or overrides (policy.REPLAYS). A decision before `utility@7` is remade on the skill graph without the first steps'
skills, which joined it then (`Graph.without`): their edges change the readiness and reach of the kinds they open;
one before `utility@8` without Same shape's skill, which joined it then (`policy.SKILLS_SINCE`).
`maths.number` version 2's two edges are a pack change like any other and show as differences in the candidates.
A decision that served or offered a round of a template version no longer kept (Quick look and Quick dots version 1,
replaced with `utility@10`) is reported, not remade, as one from changed packs is: its round cannot be rebuilt (Codex on
#64). One that only weighed such a kind among its candidates is remade, and its candidates show as a difference.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from flashtap import rounds
from flashtap.engine.model import Graph, fold
from flashtap.engine.pace import usual
from flashtap.engine.policy import (
    REPLAYS,
    Action,
    Choice,
    Config,
    Logged,
    Past,
    decide,
    is_trial_rationale,
    kept,
    later_skills,
)
from flashtap.learners.engagement import Pick, Rated, as_of_ratings, preferences
from flashtap.learners.evidence import Event, Told, ordered, told_as_of
from flashtap.mechanics import Mode

if TYPE_CHECKING:
    from flashtap.templates.runtime import RuntimeTemplate


def received(e: Event) -> datetime:
    return e.received_at or e.answered_at  # an export from before 0.6.0 has no receipt time


def as_of(events: Sequence[Event], at: datetime) -> list[Event]:
    """The log as the server had it at `at`: attempts received by then, struck only if struck by then."""
    out: list[Event] = []
    for e in events:
        if received(e) > at:
            continue
        if e.struck is not None and e.struck_at is not None and e.struck_at > at:
            e = e.model_copy(update={"struck": None, "struck_at": None})
        out.append(e)
    return out


def past_of(
    started: datetime, decisions: Sequence[Logged], events: Sequence[Event], session: str, at: datetime, seq: int
) -> Past:
    """Session `session` as it stood when its decision `seq` was made, with the learner's usual pace before it."""
    seen = as_of(events, at)
    here = [e for e in ordered(seen) if e.session_id == session and e.struck is None]
    mine = [d for d in sorted(decisions, key=lambda d: d.seq) if d.session_id == session and d.seq < seq]
    return Past(
        # a session made ahead starts when it is first opened, after its first decision (engine/held.py)
        started=min(started, at),
        decisions=[(d.action, d.played()) for d in mine],
        eased=[d.eased() for d in mine if d.action in (Action.ROUND, Action.CHOICE) and d.played() is not None],
        answers=[(e.mode, e.first_correct) for e in here],
        seconds=[e.seconds for e in here],
        usual=usual(seen, session),
        trials=sum(1 for d in mine if is_trial_rationale(d.rationale)),
    )


def picks(decisions: Sequence[Logged]) -> list[Pick]:
    """Every choice answered, from the logged decisions."""
    out: list[Pick] = []
    for d in decisions:
        o = d.offered(d.picked)
        if d.action is Action.CHOICE and o is not None and d.offers is not None and d.picked_at is not None:
            other = d.offers[1 - (d.picked or 0)] if len(d.offers) == 2 else o
            out.append(Pick(picked=o.mode, passed=other.mode, at=d.picked_at))
    return out


def likes_as_of(ratings: Sequence[Rated], decisions: Sequence[Logged], at: datetime) -> dict[str, float]:
    """The preferences a decision made at `at` could see: ratings received and choices picked by then."""
    return likes_from(ratings, picks(decisions), at)


def likes_from(ratings: Sequence[Rated], made: Sequence[Pick], at: datetime) -> dict[str, float]:
    """`likes_as_of` from picks already read (`store.picks_of`)."""
    return preferences(as_of_ratings(ratings, at), [p for p in made if p.at <= at])


def remake(
    d: Logged,
    events: Sequence[Event],
    decisions: Sequence[Logged],
    started: datetime,
    config: Config,
    g: Graph,
    ratings: Sequence[Rated] = (),
    told: Sequence[Told] = (),
    seen: dict[str, dict[str, float]] | None = None,
    *,
    templates: Mapping[str, "RuntimeTemplate"] | None = None,
) -> Choice:
    """Decision `d` made again from what its time could see; `seen`, when given, gets every candidate's features
    (`features.py`), which is how a fit (`learned.py`) reads decisions made before features were worked out."""
    policy = kept(d.policy)
    # made before some first steps' skills joined the graph: remade without them
    if later := later_skills(policy.version):
        g = g.without(later)
    step_counts: dict[str, int] | None = None
    if policy.version >= 62 and templates is not None:
        from flashtap.engine.template_policy import step_counts_of
        from flashtap.templates.runtime import expand_candidates

        step_counts = step_counts_of(expand_candidates(templates))
    k = fold(as_of(events, d.at), g, policy.params, told_as_of(told, d.at), step_counts=step_counts)
    past = past_of(started, decisions, events, d.session_id, d.at, d.seq)
    likes = likes_as_of(ratings, decisions, d.at)
    return decide(
        k,
        past,
        config.as_at(d.seq),
        f"{d.session_id}:{d.seq}",
        d.at,
        policy=policy,
        likes=likes,
        seen=seen,
        templates=templates,
    )


def _fields(c: Choice) -> dict[str, object]:
    return Choice.model_validate(c.model_dump(include=set(Choice.model_fields))).model_dump(mode="json")


def remade_exactly(d: Logged, c: Choice) -> bool:
    """Whether `c`, decision `d` remade, is `d` in every field and candidate, as `replay` compares them (an export
    from before 0.7.0 recorded no packs, so its content is not compared)."""
    a, b = _fields(d), _fields(c)
    if d.content is None:
        b["content"] = None
    return a == b


def replay(
    events: Sequence[Event],
    decisions: Sequence[Logged],
    sessions: dict[str, tuple[datetime, Config | None]],
    g: Graph,
    ratings: Sequence[Rated] = (),
    told: Sequence[Told] = (),
    *,
    templates: Mapping[str, "RuntimeTemplate"] | None = None,
) -> tuple[int, list[str]]:
    """Remake every decision; return how many came out identical and a sentence for each that did not."""
    mode_values = {m.value for m in Mode}
    same, out = 0, list[str]()
    for d in sorted(decisions, key=lambda d: (d.at, d.session_id, d.seq)):
        where = f"decision {d.seq} of session {d.session_id}"
        if not d.policy.startswith("utility@"):
            # The picker's choice (`picker.py`) is not remade: it was drawn from the learner's made set, which an
            # export does not carry. It is neither the same nor a difference, and its log is on the decision.
            continue
        if d.policy not in REPLAYS:
            out.append(
                f"{where}: made by {d.policy}, which is not kept (now {', '.join(sorted(REPLAYS, key=_version))})"
            )
            continue
        served = [(d.mode, d.version), *((o.mode, o.version) for o in d.offers or [])]
        if not is_trial_rationale(d.rationale):
            old = [
                (Mode(m), v)
                for m, v in served
                if m is not None and m in mode_values and v is not None and v != rounds.TEMPLATES[Mode(m)].version
            ]
            if old:
                m, v = old[0]
                t = rounds.TEMPLATES[m]
                out.append(f"{where}: made a round of {t.name} version {v}, which is not kept (now {t.version})")
                continue
            if templates is not None:
                from flashtap.templates.runtime import split_candidate_key

                old_tpl = [
                    (tid, v, templates[tid].version)
                    for m, v in served
                    if m is not None
                    and m not in mode_values
                    and v is not None
                    and (tid := split_candidate_key(m)[0]) in templates
                    and v != templates[tid].version
                ]
                if old_tpl:
                    tid, v, cur_v = old_tpl[0]
                    out.append(f"{where}: made a round of template {tid} version {v}, which is not kept (now {cur_v})")
                    continue
        drawn = [(d.mode, d.content), *((o.mode, o.content) for o in d.offers or [])]
        moved = [
            (c, now)
            for m, c in drawn
            if m is not None and m in mode_values and c and c != (now := rounds.content_of(Mode(m)))
        ]
        if moved:
            made, now = (", ".join(f"{k}@{v}" for k, v in sorted(c.items())) for c in moved[0])
            out.append(f"{where}: made from {made}, which are not kept (now {now})")
            continue
        started, config = sessions.get(d.session_id, (None, None))
        if started is None or config is None:
            out.append(f"{where}: its session's start and settings are not in the log")
            continue
        a, b = _fields(d), _fields(remake(d, events, decisions, started, config, g, ratings, told, templates=templates))
        if d.content is None:
            b["content"] = None  # an export from before 0.7.0 recorded no packs (all were at 1): nothing to compare
        diff = [k for k in a if a[k] != b[k]]  # `remade_exactly` is the same comparison
        if diff:
            parts = [f"{k} was {a[k]!r}, remade {b[k]!r}" for k in diff if k != "candidates"]
            out.append(f"{where}: " + "; ".join([*parts, *(["the candidates differ"] if "candidates" in diff else [])]))
        else:
            same += 1
    return same, out


def _version(policy_id: str) -> tuple[str, int]:
    """A policy id's sort key: by name, then by version as a number, so utility@10 comes after utility@9."""
    name, _, version = policy_id.partition("@")
    return name, int(version or 0)

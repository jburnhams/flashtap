"""A model reads some of the rounds made overnight before a learner sees them (learning-research
`design/flashtap-way-forward.md`, phase 2, night job step 8: "An agent review of some").

Which rounds (`choose`): every made round of a kind nobody has answered yet, and one in ten of the rest, drawn at
random. The plan's wording is "a template on watch"; that mark is not built yet, and its smaller points settle on
"a template never played", which is what is read here. A carried round keeps the review it had.

What the reader is given (`view`): the round as words. The prompt, what is said, each tile's word, caption and what
is said when it is tapped, and which tile is right where the round carries that. It is not shown the board, so it
cannot find a picture that draws wrongly; the checks of `made.problems` and `pictures/ready.py` cover what is there,
not how it looks.

What comes of it (`review`): `clean`, `minor` or `major` on the round, with the findings kept. A major finding
withdraws the round, and `held` keeps its template out of the next night's set (`made.make`), one night only: a
repaired template is made again, and read again while nobody has answered it.

When the model is away the rounds stay `due` and stay in play: a night with no reader is not a failed night. The job
(`jobs.rounds_review`) asks again for about two hours.
"""

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal, cast

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from strata_python.client import Unavailable

from flashtap.engine import made
from flashtap.learners.models import Attempt, MadeRound, MadeSet

APP = "flashtap"
ROLE = "text"  # strata-models: text in, text out, on the local model, so a night's reading costs nothing
DUE, CLEAN, MINOR, MAJOR = "due", "clean", "minor", "major"
ONE_IN = 10  # of the rounds of kinds already played
HOLD = timedelta(hours=36)  # covers the next night (24 h on) and not the one after
MAX_TOKENS = 700
MAX_FINDINGS = 8  # kept per round: a reader that lists more is repeating itself

SYSTEM = (
    "You check one round of a picture game for early learners before a child sees it. The child hears the line said"
    " aloud, sees the tiles and taps or places them. British English. You are given the round as words: a tile's"
    " picture is named by its word. Report only real faults, each with a severity. major: the round cannot be"
    " answered fairly or teaches something false (the tile marked right is wrong, a second tile is also right, the"
    " question does not match the tiles, the wording gives the answer away or contradicts itself, a statement is"
    " untrue, something unsuitable for a young child). minor: a child can still answer fairly but something should"
    " be mended (awkward or American wording, a spelling slip, feedback that does not help). Do not report matters"
    " of taste, the absence of pictures in this text, or anything you would only guess at. No faults is the usual"
    " answer: then return an empty list."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["major", "minor"]},
                    "text": {"type": "string"},
                },
                "required": ["severity", "text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["findings"],
    "additionalProperties": False,
}


class Finding(BaseModel):
    severity: Literal["major", "minor"]
    text: str


class Answer(BaseModel):
    findings: list[Finding]


Ask = Callable[[str], dict[str, Any]]  # the round as words -> the role's result: {json, model, ...}


def ask_default(prompt: str) -> dict[str, Any]:
    from strata_python.clients import models

    return models.ask(prompt, APP, role=ROLE, system=SYSTEM, schema=SCHEMA, max_tokens=MAX_TOKENS, temperature=0)


def _key(row: MadeRound) -> str:
    """What a finding is held against: the template where the round came from one, else the kind."""
    return row.template_id or row.mode


def choose(db: Session, set_id: str, played: set[str] | None = None) -> int:
    """Mark the rounds of a set that are to be read, and say how many. Only rounds with no review yet are drawn, so
    a carried round is not read twice. Called once for a set, when it is made (`made.make`): a second call would
    draw a tenth of what the first left."""
    rows = [r for r in made.rounds_of(db, set_id, made.UNPLAYED) if r.review is None]
    if not rows:
        return 0
    if played is None:  # kinds anyone has answered; given only by a caller that already knows
        modes = {r.mode for r in rows}
        played = set(db.scalars(select(Attempt.mode).where(Attempt.mode.in_(modes)).distinct()))
    fresh = [r for r in rows if r.mode not in played]
    rest = [r for r in rows if r.mode in played]
    rng = random.Random(f"review:{set_id}")  # noqa: S311 - a draw of rounds to read, nothing secret
    drawn = rng.sample(rest, math.ceil(len(rest) / ONE_IN)) if rest else []
    for r in (*fresh, *drawn):
        r.review = DUE
    db.flush()
    return len(fresh) + len(drawn)


def _tile(o: Mapping[str, Any]) -> str:
    name = str(o.get("word") or o.get("label") or o.get("picture") or o.get("id") or "?")
    parts = [name]
    if o.get("caption"):
        parts.append(f"caption {o['caption']!r}")
    if o.get("correct") is True:
        parts.append("RIGHT")
    if o.get("feedback"):
        parts.append(f"says {o['feedback']!r}")
    return "- " + "; ".join(parts)


def _maps(value: object) -> list[Mapping[str, Any]]:
    """The mappings in a list read from stored JSON, which says nothing of its shape."""
    items = cast("list[object]", value) if isinstance(value, list) else []
    return [cast("Mapping[str, Any]", x) for x in items if isinstance(x, Mapping)]


def view(payload: Mapping[str, Any]) -> str:
    """The round as words for the reader. Nothing of a learner is in a made round's payload, and none is added."""
    r: Mapping[str, Any] = payload.get("round") or payload.get("template_round") or {}
    lines = [f"Kind: {r.get('mode') or r.get('template_id')}; step {r.get('level')}."]
    lines.append(f"How it is answered: {r.get('mechanic') or r.get('interaction')}.")
    skills = [str(s.get("id") or s.get("skill") or "") for s in _maps(r.get("skills"))]
    if any(skills):
        lines.append(f"Skills: {', '.join(s for s in skills if s)}.")
    lines.append(f"Heading: {r.get('prompt')!r}")
    lines.append(f"Said aloud: {r.get('say')!r}")
    if r.get("lead"):
        lines.append(f"Said in steps first: {r['lead']!r}")
    if r.get("show"):
        lines.append(f"Shown above the tiles: {r['show']!r}")
    options: list[Mapping[str, Any]] = r.get("options") or []
    if options:
        lines.append("Tiles:")
        lines.extend(_tile(o) for o in options)
        if not any(o.get("correct") is True for o in options):
            lines.append("(Which tile is right is not given here: judge the question and the tiles.)")
    for name in ("pieces", "places"):
        if r.get(name):
            said = [str(x.get("label") or x.get("word") or x.get("id")) for x in _maps(r[name])]
            lines.append(f"{name.capitalize()}: {', '.join(said)}")
    if r.get("answer"):
        lines.append(f"Answer: {r['answer']!r}")
    return "\n".join(lines)


def verdict(findings: list[Finding]) -> str:
    if any(f.severity == "major" for f in findings):
        return MAJOR
    return MINOR if findings else CLEAN


@dataclass
class Reviewed:
    """What one run of the review came to."""

    clean: int = 0
    minor: int = 0
    major: int = 0
    left: int = 0  # still due: the model was away, or its answer could not be read
    dropped: dict[str, list[str]] = field(default_factory=dict[str, list[str]])  # template or kind -> major findings
    away: str | None = None  # why the run stopped early

    def counts(self) -> dict[str, int]:
        return {"clean": self.clean, "minor": self.minor, "major": self.major, "left": self.left}


def review(db: Session, now: datetime, ask: Ask | None = None, learner_id: str | None = None) -> Reviewed:
    """Read every round that is due in the sets in play, one at a time, each kept as soon as it is read so a run cut
    short loses nothing. A round played before its turn is left as it is: `due` on a played round is what the weekly
    report counts as shown before it was read."""
    out = Reviewed()
    q = (
        select(MadeRound)
        .join(MadeSet, MadeSet.id == MadeRound.set_id)
        .where(MadeRound.review == DUE, MadeRound.state == made.UNPLAYED, MadeSet.status == made.GOOD)
        .order_by(MadeRound.set_id, MadeRound.id)
    )
    if learner_id is not None:
        q = q.where(MadeRound.learner_id == learner_id)
    ids = [r.id for r in db.scalars(q)]
    for n, rid in enumerate(ids):
        row = db.get(MadeRound, rid)
        if row is None or row.review != DUE or row.state != made.UNPLAYED:
            continue  # played, carried away or read by another run since the list was made
        try:
            got = (ask or ask_default)(view(row.payload))
        except Unavailable as e:
            out.away, out.left = str(e), out.left + len(ids) - n
            break
        try:
            found = Answer.model_validate(got.get("json")).findings[:MAX_FINDINGS]
        except ValidationError:
            out.left += 1  # not an answer: the round stays due and in play, and the next run asks again
            continue
        result = verdict(found)
        row.review = result
        row.reviewed_at = now
        row.review_notes = {"model": str(got.get("model") or ""), "findings": [f.model_dump() for f in found]}
        if result == MAJOR:
            row.state = made.WITHDRAWN
            out.dropped.setdefault(_key(row), []).extend(f.text for f in found if f.severity == "major")
        setattr(out, result, getattr(out, result) + 1)
        db.commit()
    return out


def held(db: Session, now: datetime) -> set[str]:
    """Templates and kinds a review found a major fault in since the night before: not made tonight."""
    rows = db.execute(
        select(MadeRound.template_id, MadeRound.mode).where(
            MadeRound.review == MAJOR, MadeRound.reviewed_at >= now - HOLD
        )
    )
    return {t or m for t, m in rows}

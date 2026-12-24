"""What a person made of a draft strata-agent wrote, told to strata-agent: used as it is, used after an edit, or turned down.

strata-agent's own checks only say its readers were satisfied. Whether the draft was used is decided here, on the Kinds
pages, so the decision is sent back to the authoring run that wrote it (its `docs/authoring.md`, "A person's verdict"):

- published, or a trial promoted: `approved`; or `edited` when the version is a person's, saved over strata-agent's;
- retired, a trial pulled back, or a live version rolled back: `rejected`. Taken back to draft: `rejected` only when a
  reason was picked, because a kind also goes back to draft for things that are not the draft's fault.

Only what a person decides in the app or by its API is sent. A trial the canary rules promote or stop is a measurement,
and `flashtap templates import` restores decisions made before, so neither says anything new.

Sent only when `FLASHTAP_AGENT_URL` (strata-agent's address) is in the server's environment. The decision never waits on
it: it is a job on the queue (`jobs.AGENT_VERDICT`), tried again for over two days while strata-agent is away. Nothing
about a learner is sent: a run id, the verdict, the reason, the person's note and, for an edited template,
its text. An edited story or lesson goes without: it is laid out differently here from what strata-agent wrote, so its
run page could show nothing useful of what changed."""

import json
import logging
import os
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Literal, Protocol, TypeVar

from strata_python.http import Http
from strata_python.tasks.queue import Job, Queue
from strata_python.tasks.retry import RetryLater

log = logging.getLogger(__name__)

URL_VAR = "FLASHTAP_AGENT_URL"
JOB = "agent_verdict"
# strata-agent's list, the same for a round, a story, a lesson and a picture, so they can be counted together.
Reason = Literal["", "incorrect", "unclear", "too_hard", "too_easy", "looks_wrong", "off_brief", "not_needed", "other"]
Verdict = Literal["approved", "edited", "rejected"]
NOTE_CHARS, TEXT_CHARS = 2000, 400_000  # the most strata-agent takes
FIRST_RETRY_S, LAST_RETRY_S = 15 * 60.0, 24 * 3600.0  # doubling: the queue's eight retries then span over two days
PASSING = frozenset({0, 401, 403, 408, 429})  # not reached, not signed in yet, busy: worth asking again, as any 5xx is


class Version(Protocol):
    """What a stored template version and a stored overlay version have in common."""

    @property
    def version(self) -> int: ...
    @property
    def content_hash(self) -> str: ...
    @property
    def author(self) -> str: ...
    @property
    def author_run_id(self) -> str | None: ...


V = TypeVar("V", bound=Version)


@dataclass(frozen=True)
class Judged:
    run_id: int
    verdict: Verdict
    reason: Reason = ""
    note: str = ""
    final_text: str = ""


def run_of(v: Version) -> int | None:
    """The authoring run that wrote a version, or None when it is not strata-agent's. A brief may name a run id of its
    own, which is no run strata-agent could find, so only a plain number counts, and only one short enough to be a row's id."""
    raw = (v.author_run_id or "").strip()
    return int(raw) if v.author == "strata-agent" and raw.isascii() and raw.isdigit() and len(raw) <= 18 else None


def content_hash(v: Version) -> str:
    return v.content_hash


def used[V: Version](
    versions: Sequence[V],
    version: int,
    *,
    reason: Reason = "",
    note: str = "",
    text: str = "",
    content: Callable[[V], object] = content_hash,
) -> Judged | None:
    """The verdict in publishing `version`. A person's version judges the strata-agent one it was saved over: the
    nearest older version that is not a person's. `content` is what has to differ for that to be an edit."""
    older = sorted((v for v in versions if v.version <= version), key=lambda v: -v.version)
    if not older or older[0].version != version:
        return None
    wrote = next((v for v in older if v.author != "human"), None)
    run = None if wrote is None else run_of(wrote)
    if wrote is None or run is None:
        return None
    if content(wrote) == content(older[0]):  # its own version, or the same content saved again by hand
        return Judged(run, "approved", note=note)
    return Judged(run, "edited", reason or "other", note, text if len(text) <= TEXT_CHARS else "")


def turned_down(
    versions: Sequence[Version], version: int | None, *, reason: Reason = "", note: str = ""
) -> Judged | None:
    """The verdict in withdrawing `version`. A person's own version says nothing about strata-agent's."""
    run = next((run_of(v) for v in versions if v.version == version), None)
    return None if run is None else Judged(run, "rejected", reason or "other", note)


def spec_text(spec: dict[str, Any]) -> str:
    return json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False)


def agent_url() -> str:
    return os.environ.get(URL_VAR, "").strip().rstrip("/")


def tell(q: Queue, judged: Judged | None) -> int | None:
    """Queue the verdict; the job's id, or None when there is nothing to say or nobody to tell. The decision is already
    kept when this is called, so a queue that cannot take the job is logged and never turns it into a failure."""
    if judged is None or not agent_url():
        return None
    # The request id is made here, once per decision: a retry of the job is then known for the same one however late.
    options = {**asdict(judged), "note": judged.note.strip()[:NOTE_CHARS], "request_id": uuid.uuid4().hex}
    try:
        return q.enqueue(JOB, options, domain=f"agent-run:{judged.run_id}", resources=["agent"])
    except Exception:
        log.exception("could not queue the verdict on authoring run %s", judged.run_id)
        return None


def send(job: Job, q: Queue) -> dict[str, Any]:
    """The job. strata-agent keeps the last verdict it was given, so one that waited while a newer decision on the same
    run was made is dropped: sent late, it would overrule what the person decided since."""
    newest = q.page(kind=JOB, domain=job.domain, limit=1).items
    if newest and int(newest[0].id) != job.id:
        return {"skipped": "a newer decision was made on this run"}
    url = agent_url()
    if not url:
        return {"skipped": f"{URL_VAR} is not set"}
    body = {**job.options, "source": "flashtap"}
    run_id = body.pop("run_id")
    # One attempt a time: the queue does the waiting. A 429 is not slept on here for the same reason.
    reply = Http("flashtap", min_interval=0, attempts=1).post(f"{url}/api/authoring/{run_id}/verdicts", json_body=body)
    if reply.ok:
        return {"sent": body["verdict"], "run": run_id}
    why = f"strata-agent answered {reply.status}: {reply.error or reply.text()[:300]}"
    # A strata-agent older than this route says "Not Found"; one that has it names the run it does not know.
    if reply.status in PASSING or reply.status >= 500 or (reply.status == 404 and '"Not Found"' in reply.text()):
        raise RetryLater(why, after_s=min(FIRST_RETRY_S * 2**job.attempts, LAST_RETRY_S))
    log.warning("verdict on authoring run %s refused: %s", run_id, why)
    return {"refused": why}  # asking again would get the same answer

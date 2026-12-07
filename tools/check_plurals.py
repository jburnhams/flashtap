"""Ask strata-models' `text` role for each catalogue picture's plural, and record where it disagrees with the catalogue.

Why: the catalogue's plurals are the regular "+s" or a hand list, and no teacher has read them. A language model is a
second opinion, not a person's check: its answers go to `src/flashtap/pictures/plural_checks.json`, and the catalogue's
`plural_checked` stays false until someone who teaches reads the list. Plural rounds ("How many cats?") wait on that.

Run on the machine that serves strata-models (port 8366 by default; `STRATA_MODELS_URL` overrides it):
    uv run python tools/check_plurals.py            # writes plural_checks.json, with claude-haiku-5-5 at low priority
    uv run python tools/check_plurals.py --limit 20  # a quick look first

A call that fails stops the run with the error; it is not written down as "agrees" or "disagrees".
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "src/flashtap/pictures/catalogue.json"
OUT = ROOT / "src/flashtap/pictures/plural_checks.json"
APP = "flashtap-plurals"
MODEL = "claude-haiku-5-5-api"  # the cloud offer for the text role (the batch API takes this id; "claude-haiku-5-5" was refused)
CHUNK = 25  # names per job: 25 picture names in one answer, not one per picture
POLL_EVERY_S = 60  # how often a waiting run asks whether its batch jobs have finished
PROMPT = (
    "These are picture names from a picture game for young children in England, where a child is asked how many. "
    "Give the plural of each name as a British English speaker would say it when there are two or more. "
    'For each name, set "kind" to "noun" when the name is a noun with a plural, "not_a_noun" when it is not a noun '
    '(a phrase, a verb, an adjective), or "unknown" when you cannot tell. Put the plural in "plural" when the kind is '
    '"noun", and "" otherwise. Reply with JSON {{"plurals": [{{"name": "...", "kind": "...", "plural": "..."}}]}}: '
    "one entry per name, the names exactly as given, in the same order, and nothing else.\n\nNames:\n{names}"
)
SCHEMA = {
    "type": "object",
    "properties": {
        "plurals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    # "unknown" and "not_a_noun" are answers too: the model may not force a plural onto a word
                    "kind": {"type": "string", "enum": ["noun", "not_a_noun", "unknown"]},
                    "plural": {"type": "string"},
                },
                "required": ["name", "kind", "plural"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["plurals"],
    "additionalProperties": False,  # the batch API requires it
}
MAX_TOKENS = (
    4000  # room for the model's own reasoning as well as the answer: at 200 a reply came back empty (2026-12-06)
)


def pair_answers(names: list[str], answer: list[dict[str, str]]) -> dict[str, tuple[str, str]]:
    """The model's (kind, plural) for each name. Refuses an answer that misses a name, repeats one or adds one: a row
    is never recorded against the wrong picture. A kind other than "noun" carries no plural to compare."""
    got = {a["name"]: (a["kind"], a["plural"]) for a in answer}
    if len(got) != len(answer) or set(got) != set(names):
        raise ValueError(f"the answer names {sorted(got)} do not match the asked names {sorted(names)}")
    for name, (kind, plural) in got.items():
        if kind == "noun" and not plural.strip():
            raise ValueError(f"{name!r} is a plural with no plural given")
    return got


def agrees(catalogue_plural: str, model_plural: str) -> bool:
    """Equal ignoring case and surrounding space: "cherries" and " Cherries " agree; "mice" and "mouses" do not."""
    return catalogue_plural.strip().lower() == model_plural.strip().lower()


def compare(catalogue_plural: str, kind: str, model_plural: str) -> bool:
    """A word the model says is not a noun, or cannot place, never agrees: it is a row for a person to read."""
    return kind == "noun" and agrees(catalogue_plural, model_plural)


def write(rows: list[dict]) -> None:
    """Replace the checkpoint atomically: a failed write leaves the previous one readable, so a rerun can resume."""
    disagree = sum(1 for r in rows if not r["agrees"])
    text = json.dumps(
        {"version": 2, "checked": len(rows), "disagree": disagree, "rows": rows}, ensure_ascii=False, indent=1
    )
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(text + "\n", encoding="utf8")
    os.replace(tmp, OUT)


def still_current(row: dict, picture: dict) -> bool:
    """True while a saved row is still about this picture: the same name, and a title plural that is the one asked about
    or one the checks later accepted. A picture changed any other way is checked again."""
    accepted = (row["plural"], row.get("accepted_plural"), row.get("title_plural"))
    return picture["name"] == row["name"] and picture["title_plural"] in accepted


def put_row(rows: list[dict], answered: dict) -> None:
    """Write a first-check answer into the rows. A row for the same name keeps what later stages and the owner put on
    it; only the first check's own fields change. A row for another name is replaced: it was about something else."""
    for i, old in enumerate(rows):
        if old["id"] == answered["id"]:
            rows[i] = {**old, **answered} if old["name"] == answered["name"] else answered
            return
    rows.append(answered)


def job_result(job_id: int) -> dict | None:
    """One non-blocking look at a bulk job: its result once done, None while queued or running. Raises JobFailed for a
    job that failed or was cancelled. Uses the locked strata-python client (0.2.29), which has no `poll`."""
    from strata_python.clients import models

    row = models.request("GET", f"/api/jobs/{int(job_id)}?wait=0")
    status = str(row.get("status") or "")
    if status in ("queued", "running"):
        return None
    if status != "done":
        raise models.JobFailed(str(row.get("error") or f"job {job_id} was {status}"), row)
    result = row.get("result")
    if not isinstance(result, dict):
        raise models.JobFailed(f"job {job_id} finished without a dict result", row)
    return result


def main(argv: list[str]) -> int:
    from strata_python.clients import models

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=0, help="check only the first N pictures (0: all)")
    args = parser.parse_args(argv)
    catalogue = json.loads(CATALOGUE.read_text(encoding="utf8"))["pictures"]
    pictures = catalogue[: args.limit] if args.limit else catalogue
    # Resumable: each answer is written as it comes, so a failed call keeps the earlier ones and a rerun skips them.
    # A saved row is reused only while it is still about the picture (still_current): a changed picture is checked again.
    current = {p["id"]: p for p in catalogue}
    saved = json.loads(OUT.read_text(encoding="utf8"))["rows"] if OUT.exists() else []
    # No saved row is thrown away before its picture has a new answer: the later stages' answers and the owner's titles
    # live on these rows, and a --limit run does not reach every picture.
    rows: list[dict] = [r for r in saved if r["id"] in current]
    fresh = {r["id"] for r in rows if still_current(r, current[r["id"]])}
    pending = [p for p in pictures if p["id"] not in fresh]
    # One bulk call queues every chunk at once, so the batch API takes them together (a call of 20 or more goes through
    # it, at half the price). Each chunk is one job; its rows are written as its job finishes, so a stop loses nothing.
    chunks = [pending[i : i + CHUNK] for i in range(0, len(pending), CHUNK)]
    if not chunks:
        write(rows)
        print(f"{len(rows)} checked, nothing pending; written to {OUT}")
        return 0
    items = [
        {
            "prompt": PROMPT.format(names="\n".join(f"- {p['name']}" for p in batch)),
            "schema": SCHEMA,
            "max_tokens": MAX_TOKENS,
        }
        for batch in chunks
    ]
    job_ids = models.submit_many("text", items, APP, priority="low", model=MODEL, batch=True)
    waiting = dict(zip(job_ids, chunks, strict=True))
    failed: list[tuple[int, str]] = []  # a chunk that fails is named and left out; the other chunks are still kept
    print(f"queued {len(job_ids)} chunks as bulk jobs {job_ids[0]}..{job_ids[-1]}", file=sys.stderr)
    while waiting:
        for job_id, batch in list(waiting.items()):
            try:
                result = job_result(job_id)
                if result is None:
                    continue
                names = [p["name"] for p in batch]
                answers = pair_answers(names, result["json"]["plurals"])
            except (models.JobFailed, ValueError) as e:
                failed.append((job_id, str(e)))
                del waiting[job_id]
                continue
            del waiting[job_id]
            for p in batch:
                kind, model_plural = answers[p["name"]]
                put_row(
                    rows,
                    {
                        "id": p["id"],
                        "name": p["name"],
                        "plural": p["title_plural"],
                        "model_kind": kind,
                        "model_plural": model_plural,
                        "agrees": compare(p["title_plural"], kind, model_plural),
                    },
                )
            write(rows)
            print(f"{len(rows)} of {len(catalogue)} checked", file=sys.stderr)
        if waiting:
            time.sleep(POLL_EVERY_S)
    if failed:
        for job_id, why in failed:
            print(f"job {job_id} failed and was left out: {why}", file=sys.stderr)
        write(rows)
        print(f"{len(failed)} chunks failed; rerun to check their names again", file=sys.stderr)
        return 1
    disagree = [r for r in rows if not r["agrees"]]
    write(rows)
    print(f"{len(rows)} checked, {len(disagree)} disagree; written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

"""Give every catalogue picture a title (singular and plural) and write it into the catalogue.

The rules are in src/flashtap/pictures/titles.py; this file makes the calls. Answers go to `plural_checks.json` as they
arrive, so a stopped run resumes without asking again. Run after tools/run_plural_checks.py, on the machine that serves
strata-models:
    uv run python tools/run_title_checks.py            # ask what is missing, then write the catalogue
    uv run python tools/run_title_checks.py --no-ask   # only write what is already answered
    uv run python tools/run_title_checks.py --set noto:performing-arts mask masks   # the owner's own title
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from typing import Any

from build_pictures import plural as rule_plural
from run_plural_checks import (
    APP,
    CATALOGUE,
    CHUNK,
    MAX_TOKENS,
    load_catalogue,
    load_rows,
    picture_path,
    render,
    save,
)

from flashtap.pictures.plurals import norm
from flashtap.pictures.titles import agree_pair, noun_plural, singular_votes, with_title

LOCAL = ("qwen3.5-9b-vl", "gemma-4-12b-vl")
CLOUD = ("gemini-3.5-flash-lite-api", "claude-haiku-5-5-api")

SINGULAR_PROMPT = (
    "These are plural words from a picture game for young children in England, where a child is asked how many. For "
    "each one give the singular: what a British English speaker says for exactly one of them, without 'a' or 'one'. "
    'Keep the same words and change only what the number changes ("hockey sticks" gives "hockey stick", "dice" gives '
    '"die"). Where one word serves for both ("fish"), repeat it. Reply with JSON {{"singulars": [{{"plural": "...", '
    '"singular": "..."}}]}}: one entry per plural, the plurals exactly as given, and nothing else.\n\nPlurals:\n{words}'
)
SINGULAR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "singulars": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"plural": {"type": "string"}, "singular": {"type": "string"}},
                "required": ["plural", "singular"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["singulars"],
    "additionalProperties": False,
}
TITLE_PROMPT = (
    "This picture is in a counting game for young children in England, where a child is asked how many. Its label in "
    'the picture set is "{name}", which is not a word a child can count. Look at the picture and give the short name a '
    'child would use for it: "singular" for exactly one (without "a") and "plural" for two or more, in British English. '
    "It must be something you can count: for a substance, name the countable thing drawn (a bowl of rice, bowls of "
    "rice). Use as few words as still say what is drawn. Lower case unless it is a proper name. Reply with JSON "
    '{{"singular": "...", "plural": "..."}} and nothing else.'
)
TITLE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"singular": {"type": "string"}, "plural": {"type": "string"}},
    "required": ["singular", "plural"],
    "additionalProperties": False,
}


def answers_of(row: dict[str, Any], stage: str) -> dict[str, dict[str, str]]:
    return row.setdefault("answers", {}).setdefault(stage, {})


def pairs_of(row: dict[str, Any], stage: str) -> dict[str, tuple[str, str]]:
    return {m: (a["singular"], a["plural"]) for m, a in answers_of(row, stage).items()}


def ask_singulars(
    models: Any, model: str, rows: list[dict[str, Any]], plurals: dict[str, str], keep: Callable[[], None]
) -> None:
    """Each distinct plural is asked once, in chunks, and its answer is written on every row that has it."""
    todo = [r for r in rows if model not in singular_votes(r, plurals[r["id"]])]
    words = sorted({plurals[r["id"]] for r in todo})
    chunks = [words[i : i + CHUNK] for i in range(0, len(words), CHUNK)]
    items = [
        {
            "prompt": SINGULAR_PROMPT.format(words="\n".join(f"- {w}" for w in c)),
            "schema": SINGULAR_SCHEMA,
            "max_tokens": MAX_TOKENS,
        }
        for c in chunks
    ]
    if not items:
        return
    for chunk, job in zip(chunks, models.submit_many("text", items, APP, "normal", model, None, True), strict=True):
        try:
            got = {norm(a["plural"]): a["singular"] for a in models.wait(job)["json"]["singulars"]}
        except Exception as e:  # a failed chunk is named and skipped, not written down as an answer
            print(f"{model}: chunk from {chunk[0]!r} failed: {e}", file=sys.stderr)
            continue
        for r in todo:
            word = plurals[r["id"]]
            if word in chunk and norm(word) in got:
                answers_of(r, "singular")[model] = {"singular": got[norm(word)], "plural": word}
        keep()  # before waiting for the next job, so a stop loses nothing already answered


def ask_titles(
    models: Any,
    model: str,
    rows: list[dict[str, Any]],
    catalogue: dict[str, dict[str, Any]],
    keep: Callable[[], None],
) -> None:
    todo = [r for r in rows if model not in answers_of(r, "title")]
    items = []
    for r in todo:
        p = catalogue[r["id"]]
        picture = picture_path(r["id"], p["emoji"])
        if p["emoji"]:
            render(p["emoji"], picture)
        elif not picture.exists():
            raise SystemExit(f"{r['id']} has no emoji to draw: put its picture at {picture}")
        items.append(
            {
                "prompt": TITLE_PROMPT.format(name=p["name"]),
                "schema": TITLE_SCHEMA,
                "max_tokens": MAX_TOKENS,
                "image": str(picture.resolve()),
            }
        )
    if not items:
        return
    jobs = models.submit_many("vision-language", items, APP, "normal", model, None, True)
    for r, job in zip(todo, jobs, strict=True):
        try:
            a = models.wait(job)["json"]
        except Exception as e:
            print(f"{model}: {r['id']} failed: {e}", file=sys.stderr)
            continue
        answers_of(r, "title")[model] = {"singular": a["singular"], "plural": a["plural"]}
        keep()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--no-ask", action="store_true", help="ask no model; write what is already answered")
    parser.add_argument(
        "--set",
        nargs=3,
        action="append",
        default=[],
        metavar=("ID", "SINGULAR", "PLURAL"),
        help="record the owner's own title for a picture; no model is asked",
    )
    args = parser.parse_args(argv)

    catalogue = load_catalogue()
    rows = load_rows()  # matched to the catalogue by id and name, so a renamed picture starts again
    for picture_id, singular, plural in args.set:
        i = next(i for i, r in enumerate(rows) if r["id"] == picture_id)  # an unknown id is an error
        rows[i] = with_title(rows[i], (singular, plural), "owner")  # refuses a blank word before anything is saved
    plurals = {r["id"]: found for r in rows if (found := noun_plural(r)) is not None}
    # Nouns whose plural is not the one the rule makes from the name need their singular asked for.
    differ = [r for r in rows if r["id"] in plurals and norm(plurals[r["id"]]) != norm(rule_plural(r["name"])[0])]
    # A picture nobody has asked about yet is not "not a noun": run the plural checks on it first.
    other = [r for r in rows if r["id"] not in plurals and (r.get("answers") or {}).get("name")]
    print(
        f"{len(plurals)} nouns ({len(differ)} need a singular), {len(other)} to name from the picture", file=sys.stderr
    )

    if not (args.no_ask or args.set):
        from strata_python.clients import models

        def keep() -> None:
            save(rows)

        def unsettled_singulars() -> list[dict[str, Any]]:
            return [r for r in differ if agree_pair(singular_votes(r, plurals[r["id"]])) is None]

        for model in LOCAL:
            ask_singulars(models, model, differ, plurals, keep)
        # The cloud models break a tie, and are not asked where the two already agree.
        for model in CLOUD:
            ask_singulars(models, model, unsettled_singulars(), plurals, keep)
        for model in LOCAL:
            ask_titles(models, model, other, catalogue, keep)
        for model in CLOUD:
            ask_titles(models, model, [r for r in other if agree_pair(pairs_of(r, "title")) is None], catalogue, keep)

    titled: dict[str, dict[str, Any]] = {}
    for i, r in enumerate(rows):
        if r.get("title_by") == "owner" or str(r.get("title_by", "")).startswith(
            "report:"
        ):  # set by hand: no model answer replaces it
            titled[r["id"]] = r
            continue
        noun = plurals.get(r["id"])
        stage = "singular" if noun is not None else "title"
        if noun is not None and r not in differ:
            titled[r["id"]] = rows[i] = with_title(r, (r["name"], noun), "name")
            continue
        pairs = singular_votes(r, noun) if noun is not None else pairs_of(r, stage)
        pair = agree_pair(pairs)
        if pair is None:
            continue
        backers = sorted(m for m, p in pairs.items() if (norm(p[0]), norm(p[1])) == (norm(pair[0]), norm(pair[1])))
        titled[r["id"]] = rows[i] = with_title(r, pair, f"{stage}: {' + '.join(backers)}")
    save(rows)

    data = json.loads(CATALOGUE.read_text(encoding="utf8"))
    for p in data["pictures"]:
        row = titled.get(p["id"])
        p["plural_checked"] = row is not None
        if row is not None:
            p["title_singular"], p["title_plural"] = row["title_singular"], row["title_plural"]
    CATALOGUE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    missing = [r["name"] for r in rows if r["id"] not in titled]
    print(f"{len(titled)} of {len(rows)} pictures titled; no agreement: {', '.join(missing) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

"""Run the plural stages (src/flashtap/pictures/plurals.py) over the picture catalogue and record what the models said.

Why: no teacher has read the catalogue's plurals yet, so each name is asked of several models, and the answer is taken
only where they agree. Answers and decisions go to `src/flashtap/pictures/plural_checks.json` as they arrive, so a
stopped run resumes where it left off. The stages themselves live in the app package; this file only does the calls.

Usage (on the machine that serves strata-models; `STRATA_MODELS_URL` overrides the default address):
    uv run python tools/run_plural_checks.py                   # every stage, for rows the first check disagreed with
    uv run python tools/run_plural_checks.py --stage picture   # one stage
    uv run python tools/run_plural_checks.py --all --limit 20  # any unaccepted picture, a quick look first
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from flashtap.pictures.plurals import (
    STAGES,
    Answer,
    Stage,
    align,
    decide,
    migrate_legacy,
    norm,
    pending,
    prefer,
    record,
    stored_answers,
)

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "src/flashtap/pictures/catalogue.json"
OUT = ROOT / "src/flashtap/pictures/plural_checks.json"
PICS = Path(os.environ.get("FLASHTAP_PLURAL_PICTURES", ROOT / ".plural-pictures")).resolve()  # renders, not in git
APP = "flashtap-plurals"
CHUNK = 25  # names per text call: one batch for 25 names, not one per name

NAME_PROMPT = (
    "These are picture names from a picture game for young children in England, where a child is asked how many. "
    "Give the plural of each name as a British English speaker would say it when there are two or more. "
    'For each name, set "kind" to "noun" when the name is a noun with a plural, "not_a_noun" when it is not a noun '
    '(a phrase, a verb, an adjective), or "unknown" when you cannot tell. Put the plural in "plural" when the kind is '
    '"noun", and "" otherwise. Reply with JSON {{"plurals": [{{"name": "...", "kind": "...", "plural": "..."}}]}}: '
    "one entry per name, the names exactly as given, in the same order, and nothing else.\n\nNames:\n{names}"
)
PICTURE_PROMPT = (
    "This is a picture from a picture game for young children in England, where a child is asked how many. "
    "Name the main object or thing the picture shows, as a noun (not a phrase about its scene), and give its plural as "
    "a British English speaker would say it when there are two or more. "
    'Set "kind" to "noun" when it is a noun with a plural, "not_a_noun" when it is not, or "unknown" when you cannot '
    'tell. Reply with JSON {"kind": "...", "noun": "...", "plural": "..."} and nothing else.'
)
LIST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "plurals": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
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
ONE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["noun", "not_a_noun", "unknown"]},
        "noun": {"type": "string"},
        "plural": {"type": "string"},
    },
    "required": ["kind", "noun", "plural"],
    "additionalProperties": False,
}
MAX_TOKENS = 4000  # room for the model's reasoning as well as the answer


def load_catalogue() -> dict[str, dict[str, Any]]:
    return {p["id"]: p for p in json.loads(CATALOGUE.read_text(encoding="utf8"))["pictures"]}


def load_rows() -> list[dict[str, Any]]:
    saved = json.loads(OUT.read_text(encoding="utf8"))["rows"]
    return align([migrate_legacy(r) for r in saved], load_catalogue().values())


def save(rows: list[dict[str, Any]]) -> None:
    """Write through a temporary file, so a stopped run never leaves half a file."""
    checked = len(rows)
    disagree = sum(1 for r in rows if not r.get("agrees", True))
    payload = {"version": 2, "checked": checked, "disagree": disagree, "rows": rows}
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    tmp.replace(OUT)


def chrome() -> str:
    """A local Chromium, so pictures are drawn with the same Noto emoji font the app uses."""
    found = os.environ.get("FLASHTAP_CHROME") or next(
        iter(sorted(glob.glob(str(Path.home() / ".cache/ms-playwright/chromium-*/chrome-linux*/chrome")))), None
    )
    if not found:
        raise SystemExit("no Chromium: set FLASHTAP_CHROME to a Chromium binary")
    return found


def picture_path(picture_id: str, emoji: str) -> Path:
    """Where a picture's render is kept. The emoji is in the name, so a changed emoji is drawn again."""
    glyph = "-".join(f"{ord(c):x}" for c in emoji)
    return PICS / (picture_id.replace(":", "_") + (f"_{glyph}" if glyph else "") + ".png")


def render(emoji: str, out: Path) -> Path:
    """The emoji drawn 256 pixels square, once. Kept in PICS, which is not in git."""
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    page = out.with_suffix(".html")
    page.write_text(
        '<html><body style="margin:0;background:#fff"><div style="width:256px;height:256px;display:flex;'
        "align-items:center;justify-content:center;font-family:'Noto Color Emoji';font-size:200px\">"
        f"{emoji}</div></body></html>",
        encoding="utf8",
    )
    # A fixed argument list with a local Chromium binary: no shell, and no input from the catalogue reaches the command.
    subprocess.run(  # noqa: S603
        [
            chrome(),
            "--headless",
            "--no-sandbox",
            "--disable-gpu",
            "--window-size=256,256",
            f"--screenshot={out}",
            page.as_uri(),
        ],
        check=True,
        capture_output=True,
        timeout=120,
    )
    return out


def run_text(
    models: Any,
    stage: Stage,
    model: str,
    rows: list[dict[str, Any]],
    names: dict[str, str],
    on_row: Callable[..., None],
) -> None:
    """One bulk batch per model: every chunk goes in at once, and each answer is recorded as it lands."""
    batches = [rows[s : s + CHUNK] for s in range(0, len(rows), CHUNK)]
    items = [
        {
            "prompt": NAME_PROMPT.format(names="\n".join(f"- {names[r['id']]}" for r in b)),
            "schema": LIST_SCHEMA,
            "max_tokens": MAX_TOKENS,
        }
        for b in batches
    ]
    jobs = models.submit_many("text", items, APP, "low", model, None, True)
    for b, job in zip(batches, jobs, strict=True):
        try:
            answer = models.wait(job)["json"]["plurals"]
            by = {norm(a["name"]): a for a in answer}
            if len(by) != len(answer):
                raise ValueError("the reply repeats a name")
        except Exception as e:  # a failed chunk is named and skipped, not written down as an answer
            print(f"{model}: chunk failed ({b[0]['id']}..{b[-1]['id']}): {e}", file=sys.stderr)
            continue
        for r in b:
            a = by.get(norm(names[r["id"]]))
            if a is not None:
                on_row(r, model, Answer(kind=a["kind"], plural=a["plural"]))


def run_vision(
    models: Any,
    stage: Stage,
    model: str,
    rows: list[dict[str, Any]],
    pictures: dict[str, Path],
    on_row: Callable[..., None],
) -> None:
    items = [
        {"prompt": PICTURE_PROMPT, "schema": ONE_SCHEMA, "max_tokens": 800, "image": str(pictures[r["id"]])}
        for r in rows
    ]
    jobs = models.submit_many("vision-language", items, APP, "low", model, None, True)
    for r, job in zip(rows, jobs, strict=True):
        try:
            a = models.wait(job)["json"]
        except Exception as e:
            print(f"{model}: {r['id']} failed: {e}", file=sys.stderr)
            continue
        on_row(r, model, Answer(kind=a["kind"], plural=a["plural"], noun=a.get("noun", "")))


def main(argv: list[str]) -> int:
    from strata_python.clients import models  # the shared client, imported here so tests of the logic need no server

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    parser.add_argument("--stage", choices=[s.name for s in STAGES], action="append", help="run only this stage")
    parser.add_argument(
        "--all",
        action="store_true",
        help="include rows the first check agreed with (accepted rows are never asked again)",
    )
    parser.add_argument("--limit", type=int, default=0, help="only the first N pictures (0: all)")
    parser.add_argument(
        "--import-answers",
        nargs=3,
        action="append",
        metavar=("STAGE", "MODEL", "JSON"),
        help='record answers a model already gave, from a JSON object {"<picture id>": {"kind", "plural", "noun"}}',
    )
    parser.add_argument(
        "--prefer",
        choices=[s.name for s in STAGES],
        help="let this stage's agreement replace an earlier acceptance (see plurals.prefer); no models are asked",
    )
    args = parser.parse_args(argv)

    catalogue = load_catalogue()
    rows = load_rows()  # always the whole file: a limit narrows what is asked, never what is saved
    for stage_name, model, path in args.import_answers or []:
        import_stage = next(s for s in STAGES if s.name == stage_name)  # an unknown stage name is an error
        given: dict[str, dict[str, str]] = json.loads(Path(path).read_text(encoding="utf8"))
        position = {r["id"]: i for i, r in enumerate(rows)}
        for picture_id, raw in given.items():
            answer = Answer.from_dict(raw)
            if answer is not None and picture_id in position:
                i = position[picture_id]
                rows[i] = decide(record(rows[i], import_stage, model, answer), STAGES)
        save(rows)
        print(f"imported {model} for stage {stage_name} from {path}", file=sys.stderr)
    if args.prefer:
        prefer_stage = next(s for s in STAGES if s.name == args.prefer)
        in_scope_prefer: Callable[[dict[str, Any]], bool] = (
            (lambda r: True) if args.all else (lambda r: not r.get("agrees", True))
        )
        rows = [prefer(r, prefer_stage) if in_scope_prefer(r) else r for r in rows]
        save(rows)
        print(f"preferred the {prefer_stage.name} stage where it agreed", file=sys.stderr)
        return 0
    stages = [s for s in STAGES if not args.stage or s.name in args.stage]
    in_scope: Callable[[dict[str, Any]], bool] = (lambda r: True) if args.all else (lambda r: not r.get("agrees", True))

    for stage in stages:
        todo = pending(rows, stage, in_scope)
        if args.limit:
            todo = todo[: args.limit]
        print(f"stage {stage.name}: {len(todo)} rows to ask {len(stage.models)} models", file=sys.stderr)
        if not todo:
            continue
        index = {r["id"]: i for i, r in enumerate(rows)}

        def on_row(
            row: dict[str, Any], model: str, answer: Answer, stage: Stage = stage, index: dict[str, int] = index
        ) -> None:
            i = index[row["id"]]
            rows[i] = decide(record(rows[i], stage, model, answer), STAGES)
            save(rows)

        for model in stage.models:
            current = {r["id"]: r for r in rows}
            wanted = [
                current[r["id"]]
                for r in todo
                if not current[r["id"]].get("accepted") and stored_answers(current[r["id"]], stage).get(model) is None
            ]
            if not wanted:
                continue
            if stage.kind == "text":
                names = {r["id"]: catalogue[r["id"]]["name"] for r in wanted}
                run_text(models, stage, model, wanted, names, on_row)
            else:
                pictures = {
                    r["id"]: render(catalogue[r["id"]]["emoji"], picture_path(r["id"], catalogue[r["id"]]["emoji"]))
                    for r in wanted
                }
                run_vision(models, stage, model, wanted, pictures, on_row)
    save(rows)
    accepted = sum(1 for r in rows if r.get("accepted"))
    print(f"{accepted} of {len(rows)} rows accepted; written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

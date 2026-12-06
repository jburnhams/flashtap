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
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOGUE = ROOT / "src/flashtap/pictures/catalogue.json"
OUT = ROOT / "src/flashtap/pictures/plural_checks.json"
APP = "flashtap-plurals"
MODEL = "claude-haiku-5-5-api"  # the cloud offer for the text role (the batch API takes this id; "claude-haiku-5-5" was refused)
SCHEMA = {
    "type": "object",
    "properties": {"plural": {"type": "string"}},
    "required": ["plural"],
    "additionalProperties": False,  # the batch API requires it
}
MAX_TOKENS = 200  # 60 ran out on a long name (japanese-dolls), so the reply came back empty
PROMPT = (
    'A picture game for young children in England shows a picture called "{name}" and asks how many. '
    'Give the plural of "{name}" as a British English speaker would say it when there are two or more. '
    'Reply with JSON {{"plural": "..."}} and nothing else.'
)


def agrees(catalogue_plural: str, model_plural: str) -> bool:
    """Equal ignoring case and surrounding space: "cherries" and " Cherries " agree; "mice" and "mouses" do not."""
    return catalogue_plural.strip().lower() == model_plural.strip().lower()


def write(rows: list[dict]) -> None:
    disagree = sum(1 for r in rows if not r["agrees"])
    OUT.write_text(
        json.dumps(
            {"version": 1, "checked": len(rows), "disagree": disagree, "rows": rows}, ensure_ascii=False, indent=1
        )
        + "\n",
        encoding="utf8",
    )


def main(argv: list[str]) -> int:
    from strata_python.clients import models

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=0, help="check only the first N pictures (0: all)")
    args = parser.parse_args(argv)
    pictures = json.loads(CATALOGUE.read_text(encoding="utf8"))["pictures"]
    if args.limit:
        pictures = pictures[: args.limit]
    # Resumable: each answer is written as it comes, so a failed call keeps the earlier ones and a rerun skips them.
    done: dict[str, dict] = {}
    if OUT.exists():
        done = {r["id"]: r for r in json.loads(OUT.read_text(encoding="utf8"))["rows"]}
    rows = list(done.values())
    for p in pictures:
        if p["id"] in done:
            continue
        answer = models.ask(
            PROMPT.format(name=p["name"]),
            APP,
            role="text",
            model=MODEL,
            priority="low",
            schema=SCHEMA,
            max_tokens=MAX_TOKENS,
        )
        model_plural = str(
            answer["json"]["plural"]
        )  # a missing key raises: the run stops, nothing is recorded as a pass
        rows.append(
            {
                "id": p["id"],
                "name": p["name"],
                "plural": p["plural"],
                "model_plural": model_plural,
                "agrees": agrees(p["plural"], model_plural),
            }
        )
        write(rows)
        print(f"{p['id']}: {p['plural']!r} vs {model_plural!r}", file=sys.stderr)
    disagree = [r for r in rows if not r["agrees"]]
    write(rows)
    print(f"{len(rows)} checked, {len(disagree)} disagree; written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

"""Compile Flashtap's picture catalogue (`src/flashtap/pictures/catalogue.json`) once, from two public data sets.

The catalogue is ours: a round picks a picture by category, singular or plural name, and tags, and the picture is
drawn by strata-react's `Picture` from the Noto icon the name points at. This script is run by hand to start the
catalogue (and to add more); its output is checked in, so the game never reads the sources at runtime.

Inputs (not in the repo; fetched once by hand):
- emojibase-data (MIT), `en/data.json`: each emoji's label, tags, group and subgroup, and whether it has skin tones or
  a gender form. Used only for the emoji's English label, tags and category.
- @iconify-json/noto (Apache-2.0), `chars.json` and `icons.json`: the code point -> Noto icon name, and the icons that
  exist. An emoji with no Noto icon is left out.

Shaped that way because: the sets give a name, not a category or a plural, so both come from emojibase; a skin tone
or gender form is left out, because a round would otherwise show two pictures that look like one; plurals are the
regular "+s" (or "+es") except for the irregulars named in IRREGULAR. Every `plural_checked` starts false: no one
has read a plural yet, so the flag is a review record, not a rule.

Usage: python3 tools/build_pictures.py <emojibase en/data.json> <noto chars.json> <noto icons.json>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# The emojibase groups we take: animals, food, travel and objects. Smileys, people, symbols and flags come later.
GROUPS = {3: "animals-nature", 4: "food-drink", 5: "travel-places", 6: "activities", 7: "objects"}


# Plurals that the "+s" rule gets wrong. A word missing here is marked `plural_checked: false`.
IRREGULAR = {
    "sheep": "sheep",
    "deer": "deer",
    "fish": "fish",
    "moose": "moose",
    "bison": "bison",
    "ox": "oxen",
    "mouse": "mice",
    "goose": "geese",
    "woman": "women",
    "man": "men",
    "child": "children",
}


# Owner-chosen names. A regenerated catalogue keeps these instead of the upstream label (2026-12-06: the 🏸 picture is
# a racquet and shuttlecock, and the owner chose "badminton set").
OVERRIDES: dict[str, tuple[str, str]] = {"noto:badminton": ("badminton set", "badminton sets")}


# Icons that are not a thing a child can count, left out by the owner (2026-12-07).
EXCLUDED = {"bell-with-slash", "nazar-amulet"}


def plural(singular: str) -> tuple[str, str]:
    """The plural and how it was made: "irregular" from the list, "regular" for +s/+es. Neither is a person's check."""
    if singular in IRREGULAR:
        return IRREGULAR[singular], "irregular"
    last = singular.split()[-1]
    if last in IRREGULAR:
        return " ".join([*singular.split()[:-1], IRREGULAR[last]]), "irregular"
    if singular.endswith(("s", "x", "ch", "sh")):
        return singular + "es", "regular"
    return singular + "s", "regular"


def keep_titles(entries: list[dict], old: list[dict]) -> None:
    """Carry the accepted titles over a rebuild: they were paid for in model calls and the owner's review. A picture
    whose name has changed starts again."""
    before = {p["id"]: p for p in old}
    for e in entries:
        p = before.get(e["id"])
        if p is not None and p["name"] == e["name"] and p.get("plural_checked"):
            e.update({k: p[k] for k in ("title_singular", "title_plural", "plural_checked")})


def main(emojibase: Path, chars_path: Path, icons_path: Path, out: Path) -> None:
    data = json.loads(emojibase.read_text(encoding="utf8"))
    chars = json.loads(chars_path.read_text(encoding="utf8"))
    icons = json.loads(icons_path.read_text(encoding="utf8"))["icons"]
    entries = []
    seen: set[str] = set()
    # Fully qualified emoji first (type 1), then the minimally qualified ones (type 0) only where no fully qualified form
    # of the same glyph exists: the same picture is listed once, however the platform spelled it.
    for e in sorted(data, key=lambda x: x.get("type") != 1):
        glyph = e["emoji"].replace("\ufe0f", "")
        if glyph in seen or "skins" in e or "gender" in e or e.get("group") not in GROUPS:
            continue  # a skin tone, a gender form, a duplicate or a non-picture is not a separate picture here
        seen.add(glyph)
        icon = chars.get(e["hexcode"].lower())
        if icon is None or icon not in icons or icon in EXCLUDED:
            continue  # no Noto icon for it: the picture would be a broken image
        name = e["label"]
        pl, rule = plural(name)
        name, pl = OVERRIDES.get(f"noto:{icon}", (name, pl))
        entries.append(
            {
                "id": f"noto:{icon}",
                "emoji": e["emoji"],
                "name": name,
                "title_singular": name,
                "title_plural": pl,
                "plural_rule": rule,
                "plural_checked": False,  # set true only when a person has read this plural
                "category": GROUPS[e["group"]],
                # Noto picture labels are exempt from the privacy patterns (owner, 2026-12-04).
                "tags": sorted(e.get("tags", [])),
            }
        )
    old = json.loads(out.read_text(encoding="utf8")) if out.exists() else {"pictures": []}
    keep_titles(entries, old["pictures"])
    # The Lucide entries are add_lucide_pictures.py's: kept here, so it finds their accepted titles when it runs next.
    entries += [p for p in old["pictures"] if p["id"].startswith("lucide:")]
    entries.sort(key=lambda x: (x["category"], x["name"]))
    data = {**old, "version": 2, "pictures": entries}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    print(f"{len(entries)} pictures written to {out}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    here = Path(__file__).resolve().parent.parent
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), here / "src/flashtap/pictures/catalogue.json")

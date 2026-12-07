"""Add a curated set of Lucide line icons to Flashtap's picture catalogue (`src/flashtap/pictures/catalogue.json`).

Why a second set and why curated: the Noto colour emoji (`build_pictures.py`) cover most picturable nouns, but a round
that shows the same kind of thing twice needs a different drawing to vary it, and Lucide (ISC licence, shipped by
strata-react's `Picture` as `lucide:<icon>`) is a plain line drawing that reads well on a tile. The Lucide set has 2,271
icons, many of them abstract ("a-arrow-up", "alarm-clock-plus"), so only nouns a child would name are listed here, by
hand, with the name the child says. An icon whose name a Noto picture already gives is left out, so a round never shows
two pictures called "cat".

The script is run by hand when the list changes. It drops every `lucide:` entry it wrote before and writes them again,
so running it twice gives the same file. It refuses an icon the pinned Lucide set does not have and a name the Noto
catalogue already holds.

Usage: python3 tools/add_lucide_pictures.py <@iconify-json/lucide icons.json>   (the pinned version is in pyproject's
strata-react peer; `npm pack @iconify-json/lucide@1.2.164` gives the file)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# (icon, name the child says, plural, category). Plurals are written out, so none is a rule guess; `plural_checked`
# stays false until someone who teaches reads them.
CURATED: tuple[tuple[str, str, str, str], ...] = (
    # animals-nature
    ("tree-pine", "pine tree", "pine trees", "animals-nature"),
    ("tree-deciduous", "tree", "trees", "animals-nature"),
    ("sprout", "sprout", "sprouts", "animals-nature"),
    ("leaf", "leaf", "leaves", "animals-nature"),
    ("flower-2", "flower", "flowers", "animals-nature"),
    ("cloud-rain", "rain cloud", "rain clouds", "animals-nature"),
    ("flame", "flame", "flames", "animals-nature"),
    ("moon", "moon", "moons", "animals-nature"),
    ("mountain-snow", "snowy mountain", "snowy mountains", "animals-nature"),
    ("paw-print", "paw print", "paw prints", "animals-nature"),
    ("footprints", "footprint", "footprints", "animals-nature"),
    ("bone", "bone", "bones", "animals-nature"),
    # food-drink
    ("cherry", "cherry", "cherries", "food-drink"),
    ("grape", "grape", "grapes", "food-drink"),
    ("citrus", "orange slice", "orange slices", "food-drink"),
    ("cake-slice", "slice of cake", "slices of cake", "food-drink"),
    ("cup-soda", "fizzy drink", "fizzy drinks", "food-drink"),
    ("milk", "carton of milk", "cartons of milk", "food-drink"),
    ("salad", "salad", "salads", "food-drink"),
    ("beef", "joint of meat", "joints of meat", "food-drink"),
    ("ham", "ham", "hams", "food-drink"),
    # travel-places
    ("plane", "aeroplane", "aeroplanes", "travel-places"),
    ("truck", "lorry", "lorries", "travel-places"),
    ("bridge", "bridge", "bridges", "travel-places"),
    ("map", "map", "maps", "travel-places"),
    ("flag", "flag", "flags", "travel-places"),
    # objects
    ("lamp", "lamp", "lamps", "objects"),
    ("clock", "clock", "clocks", "objects"),
    ("gift", "present", "presents", "objects"),
    ("shirt", "shirt", "shirts", "objects"),
    ("palette", "paint palette", "paint palettes", "objects"),
    ("sofa", "sofa", "sofas", "objects"),
    ("armchair", "armchair", "armchairs", "objects"),
    ("door-open", "open door", "open doors", "objects"),
    ("ruler", "ruler", "rulers", "objects"),
    ("calculator", "calculator", "calculators", "objects"),
    ("puzzle", "jigsaw piece", "jigsaw pieces", "objects"),
    # activities
    ("dumbbell", "dumbbell", "dumbbells", "activities"),
    ("medal", "medal", "medals", "activities"),
)


def main(catalogue: Path, icons_path: Path) -> None:
    icons = json.loads(icons_path.read_text(encoding="utf8"))["icons"]
    data = json.loads(catalogue.read_text(encoding="utf8"))
    noto_names = {p["name"].lower() for p in data["pictures"] if p["id"].startswith("noto:")}
    entries = []
    errors = [f"lucide has no icon {i!r}" for i, *_ in CURATED if i not in icons]
    errors += [
        f"{n!r} is already a Noto picture; leave it out so a round never shows two of one"
        for _, n, _, _ in CURATED
        if n in noto_names
    ]
    if errors:
        raise SystemExit("\n".join(errors))
    for icon, name, plural, category in CURATED:
        entries.append(
            {
                "id": f"lucide:{icon}",
                "emoji": "",  # no emoji for a line icon: a screen reader and a fallback read the name
                "name": name,
                "title_singular": name,
                "title_plural": plural,
                "plural_rule": "curated",
                "plural_checked": False,
                "category": category,
                "tags": [],
            }
        )
    before = {p["id"]: p for p in data["pictures"]}
    for e in entries:  # accepted titles survive a rerun, while the name they were accepted for is unchanged
        p = before.get(e["id"])
        if p is not None and p["name"] == e["name"] and p["plural_checked"]:
            e.update({k: p[k] for k in ("title_singular", "title_plural", "plural_checked")})
    kept = [p for p in data["pictures"] if not p["id"].startswith("lucide:")]
    data["pictures"] = sorted(kept + entries, key=lambda x: (x["category"], x["name"]))
    data["sources"] = {
        "noto": "Noto Color Emoji icons (Apache-2.0), via @iconify-json/noto; names from emojibase-data (MIT)",
        "lucide": "Lucide icons (ISC), via @iconify-json/lucide 1.2.164; curated by tools/add_lucide_pictures.py",
    }
    catalogue.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf8")
    print(f"{len(entries)} Lucide pictures; {len(data['pictures'])} in all, written to {catalogue}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    here = Path(__file__).resolve().parent.parent
    main(here / "src/flashtap/pictures/catalogue.json", Path(sys.argv[1]))

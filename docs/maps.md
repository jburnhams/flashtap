# Find it on the map

Added in 0.98.0 (utility@49). Maps are the first exercise outside maths and English built on strata-react's `Hotspots`, and the pattern the other subject kinds (history, science, RE) can follow.

## How a map round works

- A pack declares `[[maps]]` (`packs/geography.toml`): an id, a title, the picture's `aspect` (width over height) and `[[maps.regions]]`, each an id, a label and polygon `points` in a 0..1 unit square. `flashtap content check` holds them: the skill exists, ids and labels are unique, every corner is inside the picture and no region is too small to tap.
- The regions are drawn schematically by hand. They are shapes to find, not survey outlines; they are for learning where the big pieces sit, and a better drawing replaces a pack's points without touching anything else (raise the pack `version`).
- `kinds/maps.py` builds a choose round (`Mechanic.SELECT_ONE`) with one option per region and `Round.map` carrying the polygons. `mechanics.check` requires the map's regions and the options to match one for one. Judging, tries, the miss reveal and attempt reports are the tiles' own.
- The web board (`web/play/Board.tsx` `MapView`) draws the polygons as one picture and lays `Hotspots` over them: each region is a real button named for a screen reader and the name is never drawn on the map, which would give the answer away. The wrong tap says which place it was.

## Maps from strata-etch

Templates (`flashtap.hotspot_map`) read their maps from strata-etch when `FLASHTAP_ETCH_URL` is set (`etchmaps.py`): `uk`, `world`, `oceans`, `uk-seas`. Etch gives the size and tap regions, and the board shows its picture, asked through `FLASHTAP_ETCH_BROWSER_URL`. To add one, add its Etch name to `etchmaps.MAPS`.

## Kinds

| Kind | Skill | What |
|---|---|---|
| `find_country` | `geography.location.uk_countries` | Find England, Scotland, Wales or Northern Ireland on a map of the UK |
| `find_continent` | `geography.location.continents` | Find a continent on a map of the world |
| `which_country`, `which_continent` | the same | Held out: the same knowledge as a word sort with no map (a transfer check) |

## A plan with a compass

`flashtap.hotspot_map` with `variant="compass"` needs no map: it draws a north-up plan, a school in the middle and a
place in each direction from it, chosen from the seed. `ask="place"` ("Which place is north of the school?") is
answered by tapping the place; `ask="direction"` ("Which way is the church from the school?") by picking the word.
It has no built-in kind, so it is played once a template using it is published.

## Adding a map

Add the skill to a pack under its research id (after a fresh `flashtap content sync` if it is new), a `[[maps]]` entry, a template pair (practice and held-out) and the usual new-policy-version steps in `docs/progress.md`.

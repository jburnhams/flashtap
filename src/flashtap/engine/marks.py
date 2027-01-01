"""The marks the night job and the picker read on a round (learning-research `design/flashtap-way-forward.md`, phase 1
step 6, phase 2 night job steps 2 and 9, phase 3 step 1).

- **Negative**: a round that asks for the one that is not, is different or is wrong. Welcome, but a minority (the
  owner, 2026-12-31): the night job makes them at most a tenth of a set and the picker keeps them apart. A template
  carries the mark as `extensions.negative`: `true` for every step, or the list of steps (counted from 0) it holds
  at. A built-in kind carries it in `NATIVE_NEGATIVE`.
- **Ready**: a draft whose latest review found nothing, or minor points only on a version revised since an earlier
  review (the rule of 27 December, which `templates/reviews.py` applies when it keeps a review). Such a draft may be
  made by the night job, **on watch**, with no trial slot and no approval.
- **Held**: the hold list, a setting (`made_hold`), names templates, kinds and groups the night job never makes and
  the engine never plays, whatever their review says. It is the one gate the owner keeps.
"""

from collections.abc import Collection, Mapping, Sequence
from fnmatch import fnmatchcase
from typing import TYPE_CHECKING, Any, cast

from strata_python.templates.runtime import split_candidate_key
from strata_python.templates.trial import is_perfect_review

from flashtap.mechanics import Mode

if TYPE_CHECKING:
    from flashtap.templates.runtime import RuntimeTemplate

MARK = "negative"  # the key in a template's `extensions`: Flashtap's, and no generator's
FOUND = "negative_steps"  # the key a review\'s own list of them is kept under, in the version\'s review summary
# Built-in kinds that ask a negative question at every step.
NATIVE_NEGATIVE = frozenset({"odd_start", "odd_rhyme", "story_fix", "story_notin"})
NEGATIVE_TILES = 3  # a negative question needs at least three things to choose from
# The statuses a template that may go on watch has. `trial` is what the retired two-stage trial left some in: the
# night job takes those back to draft before it settles (`watch.release_trials`), and until it has they count.
NEVER_LIVE = ("draft", "reviewed", "trial")

# The hold list's groups, by what a template or kind is made by or named. Anything else on the list is a name, with
# `*` for any run of letters.
GROUPS: Mapping[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # group: (id prefixes, generator prefixes)
    "stories": (("story_",), ("flashtap.story_overlay@",)),
    "lessons": (("lesson_",), ("flashtap.lesson_overlay@",)),
}
DEFAULT_HOLD = "stories,lessons"
NONE = "none"  # the list that holds nothing, since a setting cannot be empty


def negative_steps(extensions: Mapping[str, Any] | None) -> frozenset[int] | bool:
    """What a template's `extensions.negative` says: True for every step, the steps it names, or False. Raises
    ValueError, in words, for anything else."""
    raw: Any = (extensions or {}).get(MARK)
    if raw is None or isinstance(raw, bool):
        return bool(raw)
    if isinstance(raw, list) and all(
        isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in cast("list[Any]", raw)
    ):
        return frozenset(cast("list[int]", raw))
    raise ValueError(
        f"extensions.{MARK} is true (every step asks a negative question) or a list of steps counted from 0, "
        f"not {raw!r}."
    )


def negative(
    mode: str, level: int | None, extensions: Mapping[str, Any] | None = None, found: Collection[int] = ()
) -> bool:
    """Whether a round of `mode` at `level` asks a negative question. `mode` is a kind or a `template:skill` key, and
    `found` the steps a review of this version named (`found_negative`), for a writer who left the mark out. A mark that
    cannot be read counts as negative: the limits are the careful side."""
    if split_candidate_key(mode)[0] in NATIVE_NEGATIVE or level in found:
        return True
    try:
        steps = negative_steps(extensions)
    except ValueError:
        return True
    return steps if isinstance(steps, bool) else level in steps


def found_negative(review_summary: Mapping[str, Any] | None) -> frozenset[int]:
    """The steps, counted from 0, a round review said ask a negative question (`templates.reviews.record_review`)."""
    raw: Any = (review_summary or {}).get(FOUND)
    steps = cast("list[Any]", raw) if isinstance(raw, list) else []
    return frozenset(x for x in steps if isinstance(x, int) and not isinstance(x, bool) and x >= 0)


def ready(status: str, live_version: int | None, review_summary: Mapping[str, Any] | None) -> bool:
    """Whether a template that has never been live may be made on watch: its latest version's review is clean."""
    return status in NEVER_LIVE and live_version is None and is_perfect_review(review_summary)


def parse_hold(text: str) -> tuple[str, ...]:
    """The hold list as its entries: group names (`GROUPS`) and names of templates or kinds, `*` standing for any
    run of letters. Commas or spaces between; `none` holds nothing."""
    out = tuple(dict.fromkeys(p for p in text.replace(",", " ").split() if p and p != NONE))
    for p in out:
        if not all(ch.isalnum() or ch in "_*:.-" for ch in p):
            raise ValueError(
                f"The hold list names templates, kinds or the groups {', '.join(sorted(GROUPS))}, with commas "
                f"between: {p!r}."
            )
    return out


def held(hold: Sequence[str], mode: str, template_id: str | None = None, generator: str | None = None) -> bool:
    """Whether the hold list keeps a kind or template out of the night's set and out of play."""
    names = {mode, split_candidate_key(mode)[0], *([template_id] if template_id else [])}
    for entry in hold:
        if entry in GROUPS:
            ids, generators = GROUPS[entry]
            if any(n.startswith(ids) for n in names) or (generator is not None and generator.startswith(generators)):
                return True
        elif any(fnmatchcase(n, entry) for n in names):
            return True
    return False


def held_now(hold: Sequence[str], templates: Mapping[str, "RuntimeTemplate"]) -> list[str]:
    """Every template, one skill of a template (`template:skill`) and built-in kind the hold list names, by id: what the engine leaves out of a session
    (`sessions.next_decision`), so a held kind is not played in the set's place either (the owner, 2027-01-01: "hold
    all with issues now and future until fixed")."""
    if not hold:
        return []
    from flashtap.templates.runtime import expand_candidates  # here: it imports this package

    made_by = {i: t.spec.generator.ref for t in expand_candidates(templates) for i in (t.id, t.key)}
    return sorted(i for i in {*made_by, *(x.value for x in Mode)} if held(hold, i, None, made_by.get(i)))

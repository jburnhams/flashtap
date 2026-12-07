"""A picture's title: what a round calls one of it and two or more, accepted as a pair.

Why: the plural checks (plurals.py) could replace a picture's plural with a better noun ("dice" for "game die") and
leave the singular behind, so the two did not belong together. So every picture has a title pair. Where the accepted
plural is the one the "+s" rule makes from the name, the singular is the name. Where it is not, models are asked for the
singular of the plural. Where the name is not a noun at all, models look at the picture and give both. As with the
plurals, an answer is taken only where at least two models give it. The calls are in tools/run_title_checks.py.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from flashtap.pictures.plurals import Answer, Row, agree, norm

Pair = tuple[str, str]  # (singular, plural)


def noun_plural(row: Row) -> str | None:
    """The row's plural if its name is a noun, else None: the accepted one, or one two models' name answers share.

    Why the second: the first check left some rows accepted with no plural although two of its models gave one
    ("slice of cake"), so a missing plural there does not mean the name is not a noun.
    """
    if row.get("accepted") and row.get("accepted_kind") == "noun":
        return str(row["accepted_plural"])
    answers = cast("dict[str, dict[str, dict[str, Any]]]", row.get("answers") or {}).get("name", {})
    winner = agree({model: Answer.from_dict(a) for model, a in answers.items()})
    return winner.plural if winner is not None and winner.kind == "noun" else None


def agree_pair(answers: Mapping[str, Pair], min_agree: int = 2) -> Pair | None:
    """The (singular, plural) that at least `min_agree` models give alike, ignoring case, or None. A blank word is no
    answer, and a tie between two pairs with enough support is no agreement: a person reads it."""
    groups: dict[Pair, list[Pair]] = {}
    for singular, plural in answers.values():
        if singular.strip() and plural.strip():
            groups.setdefault((norm(singular), norm(plural)), []).append((singular.strip(), plural.strip()))
    ranked = sorted(groups.values(), key=len, reverse=True)
    if not ranked or len(ranked[0]) < min_agree or (len(ranked) > 1 and len(ranked[1]) == len(ranked[0])):
        return None
    return ranked[0][0]


def singular_votes(row: Row, plural: str) -> dict[str, Pair]:
    """The row's singular answers that were given for `plural`: an answer about an earlier plural does not count."""
    answers = cast("dict[str, dict[str, dict[str, str]]]", row.get("answers") or {}).get("singular", {})
    return {m: (a["singular"], a["plural"]) for m, a in answers.items() if norm(a["plural"]) == norm(plural)}


def with_title(row: Row, pair: Pair, by: str) -> Row:
    """The row with its accepted title and where it came from. The two words are typed with one apostrophe."""
    singular, plural = pair
    if not singular.strip() or not plural.strip():
        raise ValueError(f"a title needs both words, not {pair!r}")
    if chr(0x2019) in plural:
        singular = singular.replace("'", chr(0x2019))
    return {**row, "title_singular": singular, "title_plural": plural, "title_by": by}

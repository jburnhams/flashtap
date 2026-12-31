"""The forms of a picture word a spoken line needs (its article and plural), in one place so every generator and check
says the same thing. A word list's own article and plural win; these are the rules for the gaps."""

from __future__ import annotations

# Vowel letters that start with a consonant sound ("a unicorn", "a one-way sign"), and the reverse.
_A_BEFORE = ("uni", "unicycle", "use", "usual", "utensil", "ukulele", "euro", "ewe", "one-", "one ")
_AN_BEFORE = ("hour", "honest", "honour", "heir")
# Things there is only one of where a learner is: "that's the sun", never "a sun", whatever the list's own article.
_ONE_OF_A_KIND = frozenset({"sun", "moon", "sky"})


def with_article(word: str, article: str = "") -> str:
    """`word` as a line names it: "a cat", "an owl", "some grapes", and "milk" bare.

    A list marks mass nouns and plural-only ones alike as "some". Only the plural-only keep it: "No, that's some
    weather." and "No, that's some thread." are not what a teacher says of a picture."""
    lower = word.lower()
    if lower in _ONE_OF_A_KIND:
        return f"the {word}"
    if article == "some":
        return f"some {word}" if lower.endswith("s") else word
    if not article:
        vowel = lower.startswith(_AN_BEFORE) or (lower[:1] in "aeiou" and not lower.startswith(_A_BEFORE))
        article = "an" if vowel else "a"
    return f"{article} {word}"


def plural_of(word: str, plural: str = "") -> str:
    """`plural` if the list gives one, else the regular one: "teddies", "foxes", "keys", "cats"."""
    if plural:
        return plural
    if word.endswith("y") and word[-2:-1] not in ("a", "e", "i", "o", "u", ""):
        return f"{word[:-1]}ies"
    return f"{word}es" if word.endswith(("s", "x", "ch", "sh")) else f"{word}s"

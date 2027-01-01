"""Letters and Sounds Phase 4 (0.69.0): words with a cluster of consonants (frog, nest) and words of two or more
syllables (basket, chicken). Phase 4 teaches no new letters; the new thing is reading and counting the sounds of words
whose consonants run together, each still said, and joining the syllables of a longer word.

The words are the pack's segmented pictures, later words too (`Lexicon.segmented`: a level 1 to 3 word may give
`segments` in place of its onset), so no other kind changes: every kind in phonics.py draws only from level 0.

- **Read a cluster word** (`literacy.decoding.clusters`, practice): the word is written and never said, and the learner
  finds its picture. Wrong pictures include the word with a cluster letter missing (ten for tent), a rhyme and a word
  that starts with the same letter.
- **Count the cluster sounds** (`literacy.phonemic.segment_clusters_oral`, practice): "How many sounds in frog?" The
  slip is the cluster counted as one sound.
- **Read a long word** (`literacy.decoding.polysyllabic`, practice): a word of two syllables, first with a dot between
  them (bas·ket), then plain, and the learner finds its picture.
- Transfer kinds, held out: the picture given and its written word found (clusters, long words), and the number of
  sounds given and the picture found (clusters).
"""

import itertools
import random
from functools import cache

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.content.model import GPC
from flashtap.kinds import Body
from flashtap.lexicon import Thing
from flashtap.mechanics import InvalidRound, Option
from flashtap.templates.domains.phonics import (
    MOST,
    VOWEL_LETTERS,
    counted,
    letters,
    nearest,
    picture_options,
    rime,
    said,
)

# `top` for the cluster kinds: 0 a cluster at the start of the word (frog, star); 1 at the end too (nest, milk).
AT_START, AT_START_OR_END = 0, 1
# `top` for Read a long word: 0 the syllables are shown apart; 1 the word is plain. 2 and 3 are the same two with words
# whose every vowel is one letter (rocket, sunset), for the steps before 0 and 1.
APART, PLAIN, APART_EASY, PLAIN_EASY = 0, 1, 2, 3
# `top` for Long word for the picture: 0 words whose every vowel is one letter (rocket, sunset); 1 any (lightning, artist).
ONE_LETTER_VOWELS, ANY_VOWELS = 0, 1


@cache
def _segmented() -> tuple[Thing, ...]:
    return lexicon.words().segmented


def _consonant(g: GPC) -> bool:
    return g.grapheme[0] not in VOWEL_LETTERS


def _vowels(t: Thing) -> int:
    return sum(1 for g in t.sounds if not _consonant(g))


def _run(t: Thing, end: bool) -> bool:
    """Two single-letter consonants side by side at the start (or end) of the word: fr in frog, st in nest."""
    pair = t.sounds[-2:] if end else t.sounds[:2]
    # A last s is a plural, not a cluster (chips: ps).
    return (
        len(pair) == 2
        and all(len(g.grapheme) == 1 and _consonant(g) for g in pair)
        and not (end and pair[1].grapheme == "s")
    )


# Never asked: the picture is of something else to anyone who does not know the word ("stand" is a boy, and a shelf is
# lost among its books, ball and plant).
UNCLEAR_PICTURES = frozenset({"shelf", "stand"})


@cache
def clusters(top: int) -> tuple[Thing, ...]:
    """One-syllable words with a cluster at the start, and from the second step at the end too. A word with one at each
    end (stamp, frost) is two clusters to read, so the first step leaves it out."""
    return tuple(
        t
        for t in _segmented()
        if _vowels(t) == 1
        and t.word not in UNCLEAR_PICTURES
        and (_run(t, False) or _run(t, True) if top >= AT_START_OR_END else _run(t, False) and not _run(t, True))
    )


@cache
def long_words() -> tuple[Thing, ...]:
    """Words of two syllables or more: those with two vowel sounds or more."""
    return tuple(t for t in _segmented() if _vowels(t) >= 2)


def _one_letter_vowels(t: Thing) -> bool:
    """No igh, ar or er: letters that say one vowel together are met after the first long words are."""
    return all(len(g.grapheme) == 1 for g in t.sounds if not _consonant(g))


def _cluster_word(rng: random.Random, top: int) -> Thing:
    """A word for a cluster round. Most words have theirs at the start, so a step that has the end too picks which end
    first: from the whole list a learner hardly met one (nest, milk)."""
    words = clusters(top)
    ending = [t for t in words if _run(t, True)] if top >= AT_START_OR_END else []
    return rng.choice(ending if ending and rng.random() < 0.5 else words)


def _cuts(t: Thing) -> list[int]:
    """Where each syllable ends, as an index into the sounds: after the lone consonant between two vowels (rock·et,
    chick·en), else before the last of them (bas·ket, trum·pet)."""
    vs = [i for i, g in enumerate(t.sounds) if not _consonant(g)]
    return [_cut(t, a, b) for a, b in itertools.pairwise(vs)]


@cache
def _starts() -> frozenset[tuple[str, str]]:
    """The pairs of consonants a word of the pack may start with (fr, st, tr): they stay together after a cut."""
    return frozenset(
        (t.sounds[0].grapheme, t.sounds[1].grapheme)
        for t in _segmented()
        if _consonant(t.sounds[0])
        and _consonant(t.sounds[1])
        and len(t.sounds[0].grapheme) == len(t.sounds[1].grapheme) == 1
    )


def _cut(t: Thing, a: int, b: int) -> int:
    """Where the syllable between the vowels at `a` and `b` ends: after a lone consonant (rock·et), between two (bas·ket),
    and from three on before the last two when they open a word (ham·ster, lob·ster), else before the last (hand·bag)."""
    between = b - a - 1
    if between == 1:
        return b
    if between >= 3 and (t.sounds[b - 2].grapheme, t.sounds[b - 1].grapheme) in _starts():
        return b - 2
    return b - 1


def apart(t: Thing) -> str:
    """The word with a dot between its syllables: bas·ket."""
    parts: list[str] = []
    start = 0
    carry = ""
    for end in [*_cuts(t), len(t.sounds)]:
        part = carry + "".join(g.grapheme for g in t.sounds[start:end])
        carry = ""
        last = t.sounds[end - 1].grapheme
        if end < len(t.sounds) and len(last) == 2 and last[0] == last[1]:  # a double letter is shared: but·ter
            part, carry = part[:-1], last[1]
        parts.append(part)
        start = end
    return "·".join(parts)


def _less_a_letter(t: Thing) -> set[str]:
    return {t.word[:i] + t.word[i + 1 :] for i in range(len(t.word))}


def _look_alikes(rng: random.Random, answer: Thing, choices: int, pool: tuple[Thing, ...]) -> list[tuple[Thing, str]]:
    """The answer and its wrong pictures, shuffled: the word less a cluster letter (ten for tent) first, then one that
    rhymes (hat for cat) and one that starts with the same letter, so the first letter and the end are not enough."""
    dropped = [(t, dx.DROPPED_SOUND) for t in pool if t.word in _less_a_letter(answer)]
    rhymes = [(t, dx.SAME_RIME) for t in pool if t.id != answer.id and rime(t) == rime(answer)]
    starts = [(t, dx.SAME_START) for t in pool if t.id != answer.id and t.word[0] == answer.word[0]]
    rng.shuffle(rhymes)
    rng.shuffle(starts)
    mixed = (
        [x for two in zip(rhymes, starts, strict=False) for x in two] + rhymes[len(starts) :] + starts[len(rhymes) :]
    )
    sounds = tuple(g.phoneme for g in answer.sounds)
    same = {t for t in pool if t.id == answer.id or tuple(g.phoneme for g in t.sounds) == sounds}
    wrong = dx.fill(rng, min(choices, MOST) - 1, dropped + mixed, pool, same)
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return shown


def read_cluster(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = AT_START_OR_END if top is None else top
    answer = _cluster_word(rng, top)
    return Body(
        prompt="Read the word, then tap its picture.",  # the word is printed and never said: reading it is the skill
        show=answer.word,
        options=picture_options(_look_alikes(rng, answer, choices, _segmented()), answer, f"Yes! {answer.word}."),
        answer=answer.id,
    )


def cluster_word_for_picture(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Read a cluster word the other way round: the picture is given and its word found among written ones, those spelt
    most like it: beside a word that only starts the same (sister for skin) the cluster need not be read. Every option has
    to be read, so the first step's wrong words have no cluster at the end either (stamp, nest)."""
    top = AT_START_OR_END if top is None else top
    answer = _cluster_word(rng, top)
    short = [t for t in _segmented() if _vowels(t) == 1 and (top >= AT_START_OR_END or not _run(t, True))]
    wrong = dx.fill(rng, min(choices, MOST) - 1, nearest(rng, answer, short), short, {answer})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return _word_for_picture(answer, shown)


def _word_for_picture(answer: Thing, shown: list[tuple[Thing, str]]) -> Body:
    return Body(
        prompt="Which word is it?",
        say="Which word goes with the picture?",
        show=answer.picture,
        options=[
            Option(
                id=t.id,
                picture=t.word,
                word=t.word,
                correct=t is answer,
                feedback=f"Yes! {answer.word}." if t is answer else f"No, that says {t.word}.",
                distractor=why,
            )
            for t, why in shown
        ],
        answer=answer.id,
    )


def count_cluster_sounds(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """ "How many sounds in frog?": each consonant of a cluster is its own sound (f-r-o-g is four). The slip is the
    cluster counted as one (three), and from words with two letters for a sound, the letters counted."""
    top = AT_START_OR_END if top is None else top
    answer = _cluster_word(rng, top)  # the step with end clusters asks for them half the time
    n = len(answer.sounds)
    preferred: list[tuple[int, str]] = [(n - 1, dx.CLUSTER_AS_ONE)]
    if letters(answer) != n:
        preferred.append((letters(answer), dx.LETTERS_COUNTED))
    preferred.append((n + 1, dx.NEAR_NUMBER))
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, range(1, 7), {n})
    shown = [(n, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt="How many sounds can you hear?",
        say=f"How many sounds in {answer.word}?",
        hear=answer.word,
        show=answer.picture,
        options=[
            Option(
                id=f"n{k}",
                picture=str(k),
                word=str(k),
                correct=k == n,
                feedback=f"Yes! {said(answer)}, {n} sounds." if k == n else f"No, that's {k}.",
                distractor=why,
            )
            for k, why in shown
        ],
        answer=f"n{n}",
    )


def cluster_sounds_picture(rng: random.Random, choices: int) -> Body:
    """Count the cluster sounds the other way round: the number is given and the learner finds the picture with that
    many sounds, beside words whose letters (or clusters counted as one) would give the same number."""
    pool = _segmented()
    counts = sorted(
        {len(t.sounds) for t in clusters(AT_START_OR_END)}
        & {len(t.sounds) for t in pool if t not in clusters(AT_START_OR_END)}
    )
    if not counts:
        raise InvalidRound("no cluster word has a count a plain word lacks")
    n = rng.choice(counts)
    answer = rng.choice([t for t in clusters(AT_START_OR_END) if len(t.sounds) == n])
    traps = [(t, dx.CLUSTER_AS_ONE) for t in clusters(AT_START_OR_END) if len(t.sounds) == n + 1]
    traps += [(t, dx.LETTERS_COUNTED) for t in pool if len(t.sounds) != n and letters(t) == n]
    rng.shuffle(traps)
    wrong = dx.fill(rng, min(choices, MOST) - 1, traps, [t for t in pool if len(t.sounds) != n], set())
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt=f"Which picture has {n} sounds?",
        say=f"Which picture has {n} sounds?",
        show=str(n),
        options=picture_options(shown, answer, f"Yes! {said(answer)}, {answer.word}.", counted),
        answer=answer.id,
        read_aloud=True,  # the words are heard to count their sounds; they are never written
        say_on_hover=True,
    )


def _long_choices(
    rng: random.Random, answer: Thing, choices: int, pool: tuple[Thing, ...] | None = None
) -> list[tuple[Thing, str]]:
    """The answer and its wrong words, shuffled: the long words spelt most like it first (length is no clue, and a word
    with nothing in common is ruled out by one letter), with one that starts the same after the first."""
    pool = _segmented() if pool is None else pool
    longs = nearest(rng, answer, [t for t in long_words() if t in pool])
    starts = [(t, dx.SAME_START) for t in pool if t.id != answer.id and t.word[0] == answer.word[0]]
    rng.shuffle(starts)
    wrong = dx.fill(rng, min(choices, MOST) - 1, longs[:1] + starts[:1] + longs[1:], pool, {answer})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return shown


def read_long_word(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """A word of two syllables, written and never said: first with a dot between its syllables, then plain."""
    top = PLAIN if top is None else top
    easy = top in (APART_EASY, PLAIN_EASY)
    answer = rng.choice([t for t in long_words() if not easy or _one_letter_vowels(t)])
    shown = _long_choices(rng, answer, choices)  # pictures, which are not read
    return Body(
        prompt="Read the word, then tap its picture.",
        show=apart(answer) if top in (APART, APART_EASY) else answer.word,
        options=picture_options(shown, answer, f"Yes! {answer.word}."),
        answer=answer.id,
    )


def long_word_for_picture(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Read a long word the other way round: the picture is given and its word found among written ones. Every word
    is read unaided, so the first step's are all ones a learner can sound out a letter or two at a time."""
    pool = _segmented()
    if top is not None and top < ANY_VOWELS:
        pool = tuple(t for t in pool if _one_letter_vowels(t))
    answer = rng.choice([t for t in long_words() if t in pool])
    shown = _long_choices(rng, answer, choices, pool)
    return _word_for_picture(answer, shown)

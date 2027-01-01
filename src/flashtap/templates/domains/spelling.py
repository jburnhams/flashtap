"""Spelling a word from its sounds (0.70.0): the skill `literacy.spelling.build_words` ("hear a word, split it into
sounds and choose a grapheme for each, in order: selecting, not handwriting"), which had no round. Spelling is the
reverse of reading, so it has its own kind and is never credited by one that reads.

- **Spell the word** (`sequence`, practice): the picture is shown and the word said, and the learner puts the word's
  letters in order, one place for each sound ("first", "second"...). A tile is a grapheme, never a single letter where
  the word has a digraph (ch, ck, sh), so the round tests the sounds-to-letters choice, not copying a printed word. The
  tiles are exactly the word's graphemes: a place board takes every tile, so there is no spare tile to be tempted by.
  Steps: three sounds, four, five or more (basket, chicken); the last steps say the word and show no picture, as the
  skill is spelling a word heard (`Level.heard`).
- **Spelled right** (held out): one picture and the spellings that could be its word, and the learner taps the right
  one. The wrong spellings are the word with two sounds swapped, one letter missing, or a vowel changed, and are
  never real words, so a known word cannot be taken for the answer by what it means.

The words are the pack's segmented pictures (`Lexicon.segmented`), as Phase 4's kinds draw from.
"""

import random

from flashtap import distractors as dx
from flashtap import lexicon
from flashtap.kinds import Body
from flashtap.lexicon import Thing
from flashtap.mechanics import InvalidRound, Option, Piece, Place
from flashtap.templates.domains.phonics import MOST

ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh")
SOUNDS_3, SOUNDS_4, SOUNDS_5 = 3, 4, 5  # `top`: how many sounds the word has (from five: five to seven)
VOWELS = "aeiou"


def _with_sounds(top: int) -> list[Thing]:
    """The words with `top` sounds (from five, five to seven), in a fixed order so a seed always draws the same word."""
    return sorted(
        (
            t
            for t in lexicon.words().segmented
            if (len(t.sounds) >= SOUNDS_5 if top >= SOUNDS_5 else len(t.sounds) == top)
        ),
        key=lambda t: t.id,
    )


def spellable(top: int) -> list[Thing]:
    """Those to spell by placing tiles. A word that repeats a grapheme (tent, sunset) is left out: its two equal tiles
    belong to two places and a tile may belong to one (`mechanics.check`), so either tile in either place could not be
    judged. Spelled right, which places no tiles, keeps them."""
    return [t for t in _with_sounds(top) if len({g.grapheme for g in t.sounds}) == len(t.sounds)]


def _spares(rng: random.Random, sounds: list[tuple[str, str]], count: int, single_letters: bool) -> list[str]:
    """Letters that are not in the word, each for a sound next to one that is, so a tile has to be chosen and not only
    put in order. Never one for a sound the word has: "k" beside the "c" of cat would sound right."""
    used = {g for g, _ in sounds}
    heard_ = {p for _, p in sounds}
    near = {n for p in heard_ for n in dx.phonological_neighbours(p)} - heard_
    fits = [g for g in lexicon.words().gpcs if g.grapheme not in used and (not single_letters or len(g.grapheme) == 1)]
    pool = sorted({g.grapheme for g in fits if g.phoneme in near})
    if len(pool) < count:
        pool = sorted({g.grapheme for g in fits if g.phoneme not in heard_})
    return rng.sample(pool, min(count, len(pool)))


def words_to_spell(top: int | None, single_letters: bool = False) -> list[Thing]:
    """What fills a Spell the word round, and so what the voice has to say."""
    words = spellable(SOUNDS_5 if top is None else top)
    return [t for t in words if all(len(g.grapheme) == 1 for g in t.sounds)] if single_letters else words


def spell_word(
    rng: random.Random,
    choices: int,
    top: int | None = None,
    *,
    single_letters: bool = False,
    spare_tiles: int = 0,
    own: tuple[tuple[Thing, tuple[str, ...]], ...] = (),
    word: Thing | None = None,
) -> Body:
    """`own` is a template's words, each with its tiles, asked in place of the pool (then `top` has no say)."""
    del choices  # the tiles are the word's own sounds: how many is the step's `top`
    if own:
        answer, tiles = rng.choice(own)
        graphemes = list(tiles)
        sounds = {g.grapheme: g.phoneme for g in reversed(lexicon.words().gpcs)}
        heard_ = [(g, sounds.get(g, "")) for g in graphemes]  # "tion" is no one sound: nothing is near it
        if [g.grapheme for g in answer.sounds] == graphemes:  # a known word: its own sounds ("o" in mother is /ʌ/)
            heard_ = [(g.grapheme, g.phoneme) for g in answer.sounds]
    else:
        answer = rng.choice(words_to_spell(top, single_letters)) if word is None else word
        graphemes = [g.grapheme for g in answer.sounds]
        heard_ = [(g.grapheme, g.phoneme) for g in answer.sounds]
    pieces = [Piece(id=f"t{i}", picture=g, word=g) for i, g in enumerate(graphemes)]
    if spare_tiles:  # drawn only when asked for, so a round without them is the one its seed always made
        spares = _spares(rng, heard_, spare_tiles, single_letters)
        pieces += [Piece(id=f"x{i}", picture=g, word=g) for i, g in enumerate(spares)]
    rng.shuffle(pieces)
    return Body(
        prompt="Put the letters in order to spell the word.",  # the word is said and shown as a picture, never printed
        say=f"Spell {answer.word}. Tap its letters in order.",
        hear=answer.word,
        listen="letters in order",  # a heard step reads "Listen, then tap the letters in order."
        show=answer.picture,
        pieces=pieces,
        places=[Place(id=ORDINALS[i], picture="", word=ORDINALS[i], takes=[f"t{i}"], holds=1) for i in range(len(graphemes))],
        done_feedback=f"Yes! {answer.word} is spelt {'-'.join(graphemes)}.",
    )  # fmt: skip


# Real words that a slip can land on (cat with its vowel changed is cut, cot, act), read off every spelling slip of every
# word in the pack (`_misspellings`) by eye. A wrong spelling is never one of them nor a pack word: a real word taken
# for the answer would be a word read, not a spelling slip. The slips are a closed list, so the list is complete for
# today's words; a word added to the pack with `segments` goes through the test that lists its slips (test_spelling).
REAL_WORDS = frozenset(
    ["act", "arc", "art", "bad", "bas", "buss", "carr", "beat", "bel", "bet", "bid", "bill", "bit", "bod", "bos", "bud", "bull", "but", "cab", "cain", "carb", "caw", "cep", "chaps", "chip", "chips", "chops", "cirn", "click", "cluck", "cock", "con", "coon", "cop", "cot", "cup", "cut", "dag", "deck", "dick", "dig", "dock", "dram", "dross", "dug", "dum", "ell", "ent", "est", "fash", "fax", "fix", "for", "fro", "frig", "het", "hip", "hips", "hit", "hot", "ilk", "ing", "ish", "lag", "leg", "lig", "lock", "lug", "mil", "mop", "moan", "mon", "moo", "moun", "nail", "nat", "net", "nets", "nit", "not", "oat", "ork", "orn", "pag", "pan", "peg", "pin", "pug", "pun", "racket", "rab", "ran", "rang", "reng", "rein", "rig", "rot", "ruck", "ruin", "rum", "rung", "rut", "sack", "sail", "san", "sar", "sart", "seep", "sen", "sick", "sin", "sip", "son", "soon", "str", "suck", "tan", "tar", "tee", "tin", "tint", "ton", "track", "trick", "true", "tsar", "tuck", "tun", "unset", "ven", "vin", "slot", "toot", "wether", "father", "bead", "sac", "tic", "bac", "roc", "doc", "duc", "pal", "sea", "be", "wok", "peal", "lit", "clack", "actus", "tucket", "tacket", "tactor"]
)  # fmt: skip


# Letters a learner writes for the same sound, and those no word starts with.
_SAME_SOUND = {
    "c": ("k",), "k": ("c", "ck"), "ck": ("k", "c"), "f": ("ff",), "l": ("ll",), "ll": ("l",), "s": ("ss",), "ss": ("s",),
    "ff": ("f",), "j": ("g",), "tt": ("t",), "mm": ("m",), "dd": ("d",), "ee": ("ea",), "ea": ("e",), "ai": ("ay",),
    "ow": ("ou",), "or": ("aw",), "er": ("ur", "a"), "ur": ("er",), "oa": ("ow",), "igh": ("ie",), "oi": ("oy",),
}  # fmt: skip
_NEVER_FIRST = frozenset({"ck", "ff", "ll", "ss"})


def _misspellings(word: str, graphemes: list[str]) -> list[tuple[str, str]]:
    """Wrong spellings of a word, each with the slip that made it: other letters for one of its sounds, two sounds swapped,
    a letter missing, a letter written twice, a vowel changed."""
    out: list[tuple[str, str]] = []
    for i, g in enumerate(graphemes):  # the slip a learner who hears every sound makes
        for other in _SAME_SOUND.get(g, ()):
            if i or other not in _NEVER_FIRST:
                out.append(("".join([*graphemes[:i], other, *graphemes[i + 1 :]]), dx.SOUNDS_RIGHT))
    for i in range(len(graphemes) - 1):
        if graphemes[i] != graphemes[i + 1]:
            swapped = [*graphemes[:i], graphemes[i + 1], graphemes[i], *graphemes[i + 2 :]]
            out.append(("".join(swapped), dx.SWAPPED_SOUNDS))
    if len(word) > 3:
        out.extend((word[:i] + word[i + 1 :], dx.LETTER_MISSING) for i in range(len(word)))
    out.extend((word[: i + 1] + word[i:], dx.LETTER_DOUBLED) for i in range(1, len(word)) if word[i] not in VOWELS)
    for i, ch in enumerate(word):
        if ch in VOWELS:
            out.extend((word[:i] + v + word[i + 1 :], dx.WRONG_VOWEL) for v in VOWELS if v != ch)
    return out


def _wrong_spellings(rng: random.Random, answer: Thing, known: set[str]) -> list[tuple[str, str]]:
    """The slips in `answer`'s spelling that are not words, each once, in a random order."""
    # Two slips can give one spelling (cloc): the first listed names it, so a tile always says the same line.
    picked: dict[str, str] = {}
    for w, why in _misspellings(answer.word, [g.grapheme for g in answer.sounds]):
        if w not in known:
            picked.setdefault(w, why)
    wrong = list(picked.items())
    rng.shuffle(wrong)
    # One that sounds right first: beside only rfog and frg, the right spelling is the one that can be said.
    said = [x for x in wrong if x[1] == dx.SOUNDS_RIGHT]
    return [*said[:1], *(x for x in wrong if x[1] != dx.SOUNDS_RIGHT), *said[1:]]


def words_to_recognise(top: int | None = None) -> list[Thing]:
    """What fills a Spelled right round: every word, or those of `top` sounds (from five, five to seven)."""
    return [t for n in (SOUNDS_3, SOUNDS_4, SOUNDS_5) if top is None or n == top for t in _with_sounds(n)]


def _known_words() -> set[str]:
    words = lexicon.words()
    return {t.word for t in (*words.everything, *words.later)} | REAL_WORDS  # a real word is not a spelling slip


def spelled_right(rng: random.Random, choices: int, top: int | None = None) -> Body:
    n = min(choices, MOST) - 1
    pool = words_to_recognise(top)
    known = _known_words()
    answer = rng.choice(pool)
    picked = _wrong_spellings(rng, answer, known)
    for _ in range(20):  # a short word may have too few slips that are not words: draw another
        if len(picked) >= n:
            break
        answer = rng.choice(pool)
        picked = _wrong_spellings(rng, answer, known)
    if len(picked) < n:
        raise InvalidRound(f"only {len(picked)} wrong spellings of {answer.word}, need {n}")
    shown = [(answer.word, ""), *picked[:n]]
    rng.shuffle(shown)
    return _spelled_body(answer, shown)


def every_spelled_right(rng: random.Random) -> list[Body]:
    """One round for each word with all its wrong spellings at once, so everything this kind can say is listed without
    drawing rounds until no new line turns up."""
    known = _known_words()
    return [
        _spelled_body(t, [(t.word, ""), *wrong])
        for t in words_to_recognise()
        if (wrong := _wrong_spellings(rng, t, known))
    ]


def _spelled_body(answer: Thing, shown: list[tuple[str, str]]) -> Body:
    return Body(
        prompt="Which is spelt right?",
        say=f"Which is the right way to spell {answer.word}?",
        hear=answer.word,
        show=answer.picture,
        options=[
            Option(
                id=f"w_{w}",
                picture=w,
                word=w,
                correct=w == answer.word,
                feedback=f"Yes! {answer.word}."
                if w == answer.word
                else f"Not that one. {w} sounds right, but {answer.word} has other letters."
                if why == dx.SOUNDS_RIGHT
                else f"No, that says {w}.",
                distractor=why,
            )
            for w, why in shown
        ],
        answer=f"w_{answer.word}",
    )

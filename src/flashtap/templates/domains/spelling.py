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


def spell_word(rng: random.Random, choices: int, top: int | None = None, *, single_letters: bool = False) -> Body:
    del choices  # the tiles are the word's own sounds: how many is the step's `top`
    words = spellable(SOUNDS_5 if top is None else top)
    if single_letters:
        words = [t for t in words if all(len(g.grapheme) == 1 for g in t.sounds)]
    answer = rng.choice(words)
    graphemes = [g.grapheme for g in answer.sounds]
    pieces = [Piece(id=f"t{i}", picture=g, word=g) for i, g in enumerate(graphemes)]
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
    ["act", "arc", "art", "bad", "bas", "buss", "carr", "beat", "bel", "bet", "bid", "bill", "bit", "bod", "bos", "bud", "bull", "but", "cab", "cain", "carb", "caw", "cep", "chaps", "chip", "chips", "chops", "cirn", "click", "cluck", "cock", "con", "coon", "cop", "cot", "cup", "cut", "dag", "deck", "dick", "dig", "dock", "dram", "dross", "dug", "dum", "ell", "ent", "est", "fash", "fax", "fix", "for", "fro", "frig", "het", "hip", "hips", "hit", "hot", "ilk", "ing", "ish", "lag", "leg", "lig", "lock", "lug", "mil", "mop", "moan", "mon", "moo", "moun", "nail", "nat", "net", "nets", "nit", "not", "oat", "ork", "orn", "pag", "pan", "peg", "pin", "pug", "pun", "racket", "rab", "ran", "rang", "reng", "rein", "rig", "rot", "ruck", "ruin", "rum", "rung", "rut", "sack", "sail", "san", "sar", "sart", "seep", "sen", "sick", "sin", "sip", "son", "soon", "str", "suck", "tan", "tar", "tee", "tin", "tint", "ton", "track", "trick", "true", "tsar", "tuck", "tun", "unset", "ven", "vin", "slot", "toot", "wether", "father", "clack", "actus", "tucket", "tacket", "tactor"]
)  # fmt: skip


def _misspellings(word: str, graphemes: list[str]) -> list[tuple[str, str]]:
    """Wrong spellings of a word, each with the slip that made it: two sounds swapped, a letter missing, a letter written twice, a vowel changed."""
    out: list[tuple[str, str]] = []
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


def spelled_right(rng: random.Random, choices: int) -> Body:
    answer = rng.choice([t for top in (SOUNDS_3, SOUNDS_4, SOUNDS_5) for t in _with_sounds(top)])
    words = lexicon.words()
    known = {t.word for t in (*words.everything, *words.later)} | REAL_WORDS  # a real word is not a spelling slip
    wrong = [(w, why) for w, why in _misspellings(answer.word, [g.grapheme for g in answer.sounds]) if w not in known]
    rng.shuffle(wrong)
    seen: set[str] = set()
    picked: list[tuple[str, str]] = []
    for w, why in wrong:
        if w not in seen:
            seen.add(w)
            picked.append((w, why))
    n = min(choices, MOST) - 1
    if len(picked) < n:
        raise InvalidRound(f"only {len(picked)} wrong spellings of {answer.word}, need {n}")
    shown = [(answer.word, ""), *picked[:n]]
    rng.shuffle(shown)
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
                feedback=f"Yes! {answer.word}." if w == answer.word else f"No, that says {w}.",
                distractor=why,
            )
            for w, why in shown
        ],
        answer=f"w_{answer.word}",
    )

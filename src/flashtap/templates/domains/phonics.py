"""Hearing and reading words (0.42.0): the fourth Year 1 strand of docs/curriculum-year1.md. The skills were already
in packs/literacy-early.toml with no round of their own; version 2 of that pack orders them with strong edges (read by
engine/policy.py `needs`): rhyme after the first words; sound talk after the first sound of a word; counting the
sounds after sound talk; reading a word after sound talk and a letter's sound; tricky words after a letter's sound.
The words are the pack's decodable pictures (packs/words.toml `segments`), so no new picture is drawn and no other kind
changes; the tricky words and the sentences they are heard in are below, from Letters and Sounds (2007) and the
national curriculum's Year 1 list, drafts like the packs until someone who teaches them has checked them.

- **Sound talk** (`audio_respond`, `literacy.phonemic.blend_oral`): "/k/ /æ/ /t/", and the learner finds the cat.
  Steps: three-sound words whose first sounds all differ (the first sound is enough); then a picture with the same
  first sound beside it (cap for cat), so the rest must be heard; then words with two letters for a sound (sh, ee,
  ar); then any word, the longer ones (tree, chips, rocket) too, beside one that rhymes.
- **Rhyme** (`select_one`, `literacy.phonological.rhyme`): "Which one rhymes with cat?" Steps: two pictures, then
  three; then a picture that starts like the word (car for cat), the trap
  `literacy.misconception.rhyme_alliteration`; then four, with one that has its vowel but not its end (map for cat).
- **Count the sounds** (`select_one`, `literacy.phonemic.segment_oral`): "How many sounds in fish?" Steps: words of
  two and three sounds; then words with two letters for a sound (fish, moon), where the letters counted is offered,
  the trap `literacy.misconception.letters_for_sounds`; then longer words up to five sounds. Words with x are left
  out: x writes two sounds, /ks/, with one letter.
- **Read the word** (`select_one`, `literacy.decoding.blend_words`): a word written ("cat") and never said, and the
  learner finds its picture. Steps as Sound talk: from the step after the first a picture whose word starts with the
  same letter is there (cap, chips for cat), the trap `literacy.misconception.first_letter_guess`.
- **Tricky words** (`audio_respond`, `literacy.word_recognition.exception_words`): a word said ("was"), found among
  written words. Steps: Letters and Sounds' Phase 2 words, then Phase 3, then Phase 4, then the Year 1 list too, beside
  words spelt alike (she for the, come for some).

Transfer kinds (held out of practice): **Robot talk** (a picture and a robot saying its sounds, right or with one
changed: is the robot right?); **Odd one out** (three pictures, two of them rhyme); **Sounds to picture** ("Which
picture has 3 sounds?"); **Word for the picture** (a picture, its word found among written ones); **Missing word** (a
sentence heard in full and shown with a tricky word missing).
"""

import math
import random
from collections.abc import Callable, Sequence
from difflib import SequenceMatcher
from functools import cache
from itertools import pairwise

from flashtap import blend, lexicon
from flashtap import distractors as dx
from flashtap.content.model import GPC
from flashtap.kinds import Body
from flashtap.lexicon import Thing, enough_words
from flashtap.mechanics import InvalidRound, Option, SentenceDisplay
from flashtap.templates.domains.choose import sound_token

MOST = 4  # options to pick from at most
ODD_MOST = 3  # Odd one out: a pair that rhymes and the odd one
VOWEL_LETTERS = frozenset("aeiou")

# `top` for Sound talk and Read the word: 0 three sounds, first sounds apart; 1 three sounds, one starting the same;
# 2 a sound with two letters; 3 any word, longer ones too (None, a round by hand, as 3).
APART, SAME_START, DIGRAPHS, ANY_WORD = 0, 1, 2, 3
# `top` for Rhyme: 0 nothing that starts the same; 1 one that starts the same; 2 and one with the same vowel.
RHYME_APART, RHYME_START, RHYME_VOWEL = 0, 1, 2
# `top` for Count the sounds: 0 two and three sounds, a letter each; 1 two letters for a sound; 2 up to five sounds.
ONE_LETTER_EACH, TWO_LETTER_SOUNDS, LONGER = 0, 1, 2
# `top` for Tricky words: how many of `TRICKY`'s lists it draws from, and from 3 words spelt alike first.
PHASE_2, PHASE_3, PHASE_4, YEAR_1 = 0, 1, 2, 3

# Tricky words, in the order taught: Letters and Sounds' Phases 2, 3 and 4 (the "tricky words" of each phase), then the
# rest of the national curriculum's Year 1 common exception words (English Appendix 1). "a" is left out: one letter
# reads as itself. "I" keeps its capital.
TRICKY: tuple[tuple[str, ...], ...] = (
    ("the", "to", "I", "no", "go", "into"),
    ("he", "she", "we", "me", "be", "was", "you", "they", "all", "are", "my", "her"),
    ("said", "have", "like", "so", "do", "some", "come", "were", "there", "little", "one", "when", "out", "what"),
    ("of", "says", "is", "his", "has", "your", "by", "here", "where", "love", "once", "ask", "friend", "school", "put",
     "push", "pull", "full", "house", "our", "today"),
)  # fmt: skip
ALL_TRICKY = tuple(w for ws in TRICKY for w in ws)

# Short sentences for Missing word, each with tricky words to take out and the rest decodable at Phase 2 to 4 (a draft:
# the pack's sentences skill, `literacy.decoding.sentences`, will want them in a pack once they are checked).
SENTENCES = (
    "I can see the cat.",
    "The dog is in the box.",
    "We have a red hat.",
    "She said no.",
    "Do you like my hat?",
    "Come and see the fish.",
    "They are all in bed.",
    "Here is my little dog.",
    "Where is your sock?",
    "There was one bee.",
    "He put the map in the box.",
    "What is in the pot?",
    "Some of the chips are hot.",
    "When can we go out?",
    "My friend has a pet rat.",
    "Our house has a red door.",
    "Pull the cart to school.",
    "His hat is on the bed.",
    "I love you.",
    "Once a fox sat on a log.",
    "Ask her to come in.",
    "Today we can go to the park.",
    "The cat ran into the box.",
    "Were you at school?",
    "She says it is hot.",
    "Push the van up the hill.",
    "The cup is full.",
    "Go to bed.",
    "Me and you!",
    "Be quick!",
)
GAP = "___"


def said(t: Thing) -> str:
    """A word's sounds as said in sound talk: "/k/ /æ/ /t/", each played from its recording (`flashtap.voice`)."""
    return " ".join(sound_token(g.phoneme) for g in t.sounds)


def letters(t: Thing) -> int:
    return len(t.word.replace(" ", ""))


def _vowel(t: Thing) -> int:
    """Where the word's first vowel sound is: its first grapheme that starts with a vowel letter (a, ee, igh, ow, ar)."""
    return next((i for i, g in enumerate(t.sounds) if g.grapheme[0] in VOWEL_LETTERS), len(t.sounds))


@cache  # the sweep of every line (flashtap.voice) builds tens of thousands of rounds
def rime(t: Thing) -> tuple[str, ...]:
    """The sounds from the first vowel to the end: what two words that rhyme share (cat and hat: /æ/ /t/)."""
    return tuple(g.phoneme for g in t.sounds[_vowel(t) :])


def _first(t: Thing) -> str:
    return t.sounds[0].phoneme


def _two_letters(t: Thing) -> bool:
    """A sound written with two letters or more (sh, ee, igh)."""
    return any(len(g.grapheme) > 1 for g in t.sounds)


def _phonemes(t: Thing) -> tuple[str, ...]:
    return tuple(g.phoneme for g in t.sounds)


# The oldest age of a sound word at each step, easiest first: a learner further on meets later words.
AGES = (5.0, 6.0, 7.0, 8.0)


@cache
def _things(step: int = 1) -> tuple[Thing, ...]:
    """The words with sounds that a step may ask about. With no step (a kind without steps, and the wrong options of
    every kind) it is age 6, on purpose: only the word asked about gets older as the steps do, never the words beside it."""
    oldest = AGES[min(step, len(AGES) - 1)]
    return tuple(t for t in lexicon.words().decodable if t.age <= oldest)


@cache
def _heard(step: int = 1) -> tuple[Thing, ...]:
    """`_things`, and the split digraph words (cake): for asking by ear and picture, never for showing letters."""
    oldest = AGES[min(step, len(AGES) - 1)]
    return _things(step) + tuple(t for t in lexicon.words().split if t.age <= oldest)


def picture_options(
    shown: list[tuple[Thing, str]], answer: Thing, success: str, wrong: Callable[[Thing], str] | None = None
) -> list[Option]:
    return [
        Option(
            id=t.id,
            picture=t.picture,
            word=t.word,
            correct=t is answer,
            feedback=success if t is answer else wrong(t) if wrong else f"No, that's {t.a}.",
            distractor="" if t is answer else why,
        )
        for t, why in shown
    ]


@cache
def _word_pool(top: int, by_ear: bool = False) -> tuple[Thing, ...]:
    """The words Sound talk and Read the word ask about at a step; `by_ear` when the word is never shown."""
    things = _heard(top) if by_ear else _things(top)
    plain = tuple(t for t in things if len(t.sounds) == 3 and not _two_letters(t))  # cat, dog, fox
    if top == APART:
        return plain
    if top == SAME_START:
        return tuple(t for t in plain if _start_mates(t))
    if top == DIGRAPHS:
        return tuple(t for t in things if _two_letters(t) and len(t.sounds) <= 3)
    return things


@cache
def _start_mates(t: Thing) -> tuple[Thing, ...]:
    """The words that start with the same sound and are not the same word after it (cap, coin for cat)."""
    return tuple(o for o in _things() if o.id != t.id and _first(o) == _first(t) and _phonemes(o) != _phonemes(t))


@cache
def _letter_mates(t: Thing) -> tuple[Thing, ...]:
    """The words that start with the same letter (cap, chips for cat): what a learner guessing from the first letter
    would tap."""
    return tuple(o for o in _things() if o.id != t.id and o.word[0] == t.word[0])


@cache
def _rhymes(t: Thing) -> tuple[Thing, ...]:
    return tuple(o for o in _things() if o.id != t.id and rime(o) == rime(t))


@cache
def _heard_rhymes(t: Thing) -> tuple[Thing, ...]:
    """`_rhymes` with the split digraph words, for Rhyme, which is all ear and pictures."""
    return tuple(o for o in _heard() if o.id != t.id and rime(o) == rime(t))


@cache
def _spelling_gap(a: str, b: str) -> float:
    """How unlike two spellings are, 0 for the same: the letters they do not share in order, less for a shared start or end."""
    return 1 - SequenceMatcher(None, a, b, autojunk=False).ratio() - 0.1 * ((a[0] == b[0]) + (a[-1] == b[-1]))


NEAREST = 5  # how many of the nearest spellings a wrong word is drawn from, so a word does not always meet the same one


def nearest(
    rng: random.Random, answer: Thing, pool: Sequence[Thing], why: str = dx.SPELT_ALIKE
) -> list[tuple[Thing, str]]:
    """The pool's words spelt most like the answer, shuffled: a wrong word nothing like it (trumpet beside ladder) is
    ruled out by its first letter, and reading the rest shows nothing."""
    near = sorted((t for t in pool if t.word != answer.word), key=lambda t: (_spelling_gap(answer.word, t.word), t.id))
    near = near[:NEAREST]
    rng.shuffle(near)
    return [(t, why) for t in near]


def _pictures(
    rng: random.Random, answer: Thing, choices: int, top: int, mates: tuple[Thing, ...], start_why: str
) -> list[tuple[Thing, str]]:
    """The answer and wrong pictures for Sound talk and Read the word: none that starts the same at the first step
    (the first sound or letter is enough there), one that does from the next, and one that rhymes at the last."""
    things = _things()
    starts = {o.id for o in mates}
    preferred: list[tuple[Thing, str]] = []
    if top >= SAME_START:
        preferred += [(rng.choice(mates), start_why)] if mates else []
    if top >= ANY_WORD:
        rhymes = _rhymes(answer)
        preferred += [(rng.choice(rhymes), dx.SAME_RIME)] if rhymes else []
    pool = [o for o in things if top >= SAME_START or o.id not in starts]
    # Words that sound the same are never both laid out; none in the pack does, but a word added later might.
    same = {o for o in things if _phonemes(o) == _phonemes(answer)}
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, pool, same)
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return shown


# Sound talk


def sound_talk(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = ANY_WORD if top is None else top
    answer = rng.choice(_word_pool(top, by_ear=True))
    sounds = said(answer)
    shown = _pictures(rng, answer, choices, top, _start_mates(answer), dx.SAME_START)
    return Body(
        prompt="Listen to the sounds, then tap the picture.",
        # The sounds alone, then the question (Letters and Sounds' "sound talk"): the word is never said or shown, so
        # finding it is blending the sounds heard. The big speaker says the sounds again.
        say=f"{sounds}. Which picture is {sounds}?",
        hear=sounds,
        show="\U0001f50a",  # speaker
        options=picture_options(shown, answer, f"Yes! {sounds}, {answer.word}."),
        answer=answer.id,
    )


# Blend continuous

# `top` for Blend continuous is the overlap in percent (`flashtap.blend`): each sound starts when this much of the one
# before it has played. 60 and 70 run the sounds together, 85 and 100 let them be heard one by one, 120 leaves a gap
# like Sound talk's. The owner (2026-12-09) found 70 about right to begin and asked for it to rise with success.
BLEND_RUN, BLEND_EASY, BLEND_LOOSE, BLEND_JOINED, BLEND_APART = 60, 70, 85, 100, 120
_BLEND_POOL = {
    BLEND_RUN: APART,
    BLEND_EASY: APART,
    BLEND_LOOSE: SAME_START,
    BLEND_JOINED: DIGRAPHS,
    BLEND_APART: ANY_WORD,
}


def blend_continuous(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Hear a word's sounds run together ("sssaaat") and find its picture: the step before Sound talk's separate
    sounds, as the sounds' overlap grows from 60% to a gap (Letters and Sounds' oral blending)."""
    top = BLEND_APART if top is None else top
    step = _BLEND_POOL[top]
    answer = rng.choice(_word_pool(step, by_ear=True))
    heard = blend.line_of(_phonemes(answer), top)
    shown = _pictures(rng, answer, choices, step, _start_mates(answer), dx.SAME_START)
    return Body(
        prompt="Listen to the sounds run together, then tap the picture.",
        say=f"{heard}. Which picture is {heard}?",
        hear=heard,
        show="\U0001f50a",  # speaker
        options=picture_options(shown, answer, f"Yes! {said(answer)}, {answer.word}."),
        answer=answer.id,
    )


# Two bits (onset and rime)

# `top` for Two bits: 0 none of the other pictures starts the same or rhymes; 1 one of them rhymes (hat for cat), so the
# first sound must be heard; 2 and one starts the same (cap for cat), so the end must be heard too.
BITS_APART, BITS_RHYME, BITS_BOTH = 0, 1, 2


@cache
def _bit_words(top: int) -> tuple[Thing, ...]:
    """Words of three sounds with a single-sound start, and (from the second step) a word that rhymes with them."""
    plain = tuple(t for t in _things() if len(t.sounds) == 3 and _vowel(t) == 1)  # a lone first sound, then the rime
    if top == BITS_APART:
        return plain
    return tuple(t for t in plain if any(_vowel(o) == 1 and len(o.sounds) == 3 for o in _rhymes(t)))


def _rime_token(t: Thing) -> str:
    """The sounds after the first as one clip, run together at `BLEND_EASY` (`/æ.t@70/`, `flashtap.blend`), so the end of
    the word is heard as a single bit and not as sounds one by one; a single sound is its own clip."""
    rest = [g.phoneme for g in t.sounds[1:]]
    return blend.line_of(rest, BLEND_EASY) if len(rest) > 1 else sound_token(rest[0])


def onset_rime(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Hear a word in two bits, the first sound and then the rest (/k/ ... /æ/ /t/), and find it: the step before
    Sound talk's three separate sounds (Letters and Sounds' oral blending; PhonicsFun's "blend it bit by bit")."""
    top = BITS_BOTH if top is None else top
    answer = rng.choice(_bit_words(top))
    onset = sound_token(answer.sounds[0].phoneme)
    end = _rime_token(answer)
    things = _things()
    preferred: list[tuple[Thing, str]] = []
    if top >= BITS_RHYME:
        mates = [o for o in _rhymes(answer) if _vowel(o) == 1 and len(o.sounds) == 3]
        preferred += [(rng.choice(mates), dx.SAME_RIME)]
    if top >= BITS_BOTH:
        starts = _start_mates(answer)
        preferred += [(rng.choice(starts), dx.SAME_START)] if starts else []
    starts_or_rhymes = {o.id for o in _start_mates(answer)} | {o.id for o in _rhymes(answer)}
    pool = [o for o in things if top >= BITS_RHYME or o.id not in starts_or_rhymes]
    same = {o for o in things if _phonemes(o) == _phonemes(answer)}
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, pool, same)
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    sounds = f"{onset}, then {end}"
    return Body(
        prompt="Listen to the two bits, then tap the picture.",
        say=f"{sounds}. Which picture is {sounds}?",
        hear=sounds,
        show="\U0001f50a",  # speaker
        options=picture_options(shown, answer, f"Yes! {sounds}, {answer.word}."),
        answer=answer.id,
    )


# Which word (minimal pairs)

# `top` for Which word: 0 the pair differs in its first sound (cat, hat); 1 in any sound (cat, cap, cot).
FIRST_SOUND, ANY_SOUND = 0, 1


@cache
def _near(t: Thing, anywhere: bool) -> tuple[Thing, ...]:
    """Words that differ from `t` in exactly one sound, at the first only unless `anywhere` (cat: hat, bat; cap, cot)."""
    me = _phonemes(t)

    def one_apart(o: Thing) -> bool:
        them = _phonemes(o)
        diff = [i for i, (a, b) in enumerate(zip(me, them, strict=False)) if a != b]
        return len(them) == len(me) and len(diff) == 1 and (anywhere or diff[0] == 0)

    return tuple(o for o in _things() if o.id != t.id and one_apart(o))


def which_word(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """A word said once and found among pictures whose words are one sound apart from it: only the heard difference
    (cat or cap) tells them apart (`literacy.phonemic.minimal_pairs`, Letters and Sounds Phase 1 "discriminating
    sounds"). The word is said whole, so it needs no recorded sound."""
    top = ANY_SOUND if top is None else top
    anywhere = top >= ANY_SOUND
    answer = rng.choice([t for t in _things() if _near(t, anywhere)])
    near = list(_near(answer, anywhere))
    rng.shuffle(near)
    same = {o for o in _things() if _phonemes(o) == _phonemes(answer)}
    preferred = [(o, dx.PHONOLOGICAL_NEIGHBOUR) for o in near[: max(1, min(choices, MOST) - 1)]]
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, list(_things()), same)
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt="Listen, then tap the picture.",
        say=f"Listen. {answer.word}. Which picture is {answer.a}?",
        hear=answer.word,
        show="\U0001f50a",  # speaker
        options=picture_options(shown, answer, f"Yes! {answer.word}."),
        answer=answer.id,
    )


# Rhyme


def rhyme(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = RHYME_VOWEL if top is None else top
    things = _heard(top)
    # A word that rhymes with another, and from the second step one that has a word starting like it that does not.
    asked = tuple(
        t for t in _rhyme_words(top >= RHYME_START) if t in things and any(r in things for r in _heard_rhymes(t))
    )
    word = rng.choice(asked)
    answer = rng.choice([t for t in _heard_rhymes(word) if t in things])
    rhymers = {o for o in things if rime(o) == rime(word)}  # never a second right answer, nor the word itself
    preferred: list[tuple[Thing, str]] = []
    if top >= RHYME_START:
        preferred.append((rng.choice(_start_traps(word)), dx.SAME_START))
    if top >= RHYME_VOWEL:
        vowels = [o for o in things if o not in rhymers and rime(o)[:1] == rime(word)[:1]]
        preferred += [(rng.choice(vowels), dx.SAME_VOWEL)] if vowels else []
    pool = [o for o in things if top >= RHYME_START or _first(o) != _first(word)]
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, pool, rhymers)
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt=f"Which one rhymes with {word.word}?",
        say=f"Which one rhymes with {word.word}? {word.word}.",
        show=word.picture,
        options=picture_options(shown, answer, f"Yes! {word.word}, {answer.word}."),
        answer=answer.id,
        # The pictures are named in turn and on hover: hearing their words is the round, and a picture named wrongly
        # ("cap" for a hat) is not the slip it tests (as kinds.words)
        read_aloud=True,
        say_on_hover=True,
    )


@cache
def _rhyme_words(trapped: bool) -> tuple[Thing, ...]:
    """The words Rhyme asks about: each has a rhyme, and when `trapped` a word that starts like it and does not."""
    things = _heard()
    return tuple(t for t in things if _heard_rhymes(t) and (not trapped or _start_traps(t)))


@cache
def _start_traps(t: Thing) -> tuple[Thing, ...]:
    """Words that start like `t` and do not rhyme with it: car for cat, what a learner hearing the start would tap."""
    return tuple(o for o in _things() if o.id != t.id and _first(o) == _first(t) and rime(o) != rime(t))


# Count the sounds


MOST_COUNTED = 5  # the most sounds in a word to count


@cache
def _countable(top: int) -> tuple[Thing, ...]:
    # x is two sounds, and a word of one (ear, eye) leaves nothing to count
    things = tuple(t for t in _heard(top) if len(t.sounds) > 1 and not any(g.grapheme == "x" for g in t.sounds))
    if top == ONE_LETTER_EACH:
        return tuple(
            t
            for t in things
            # two sounds may take three letters (cow, bee), or hardly a word has two; not four (hair, bear)
            if len(t.sounds) <= 3
            and (letters(t) == len(t.sounds) or (len(t.sounds) == 2 and letters(t) <= 3 and t in _things(top)))
        )
    if top == TWO_LETTER_SOUNDS:
        return tuple(t for t in things if _two_letters(t) and len(t.sounds) <= 3)
    # every one with more letters than sounds; six ("monster") is past what the step says and the numbers it offers
    return tuple(t for t in things if _two_letters(t) and len(t.sounds) <= MOST_COUNTED)


def count_sounds(rng: random.Random, choices: int, top: int | None = None) -> Body:
    top = LONGER if top is None else top
    # how many sounds first, then a word that has them: most words have three, so a word first made three the safe guess
    words = _countable(top)
    n = rng.choice(sorted({len(t.sounds) for t in words}))
    answer = rng.choice([t for t in words if len(t.sounds) == n])
    preferred: list[tuple[int, str]] = []
    if letters(answer) != n and top >= TWO_LETTER_SOUNDS:
        preferred.append((letters(answer), dx.LETTERS_COUNTED))
    beside = [k for k in (n + 1, n - 1) if k >= 1]
    rng.shuffle(beside)  # one more first every time made the smaller of two numbers always right
    preferred += [(k, dx.NEAR_NUMBER) for k in beside]
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, range(1, 7), {n})
    shown = [(n, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt="How many sounds can you hear?",  # the printed word would let letters be counted
        say=f"How many sounds in {answer.word}?",
        hear=answer.word,
        show=answer.picture,
        options=[
            Option(
                id=f"n{k}",
                picture=str(k),
                word=str(k),
                correct=k == n,
                feedback=f"Yes! {said(answer)}, {n} sounds." if k == n else f"No, not {k}.",
                distractor=why,
            )
            for k, why in shown
        ],
        answer=f"n{n}",
    )


# Read the word


def read_word(rng: random.Random, choices: int, top: int | None = None, own: tuple[Thing, ...] = ()) -> Body:
    top = ANY_WORD if top is None else top
    if own:  # the list is the pool; `top` only says whether one that starts the same is laid beside it
        answer, mates = _own_draw(rng, choices, own)
        preferred = [(rng.choice(mates), dx.SAME_START)] if mates and top >= SAME_START else []
        shown = [(answer, ""), *dx.fill(rng, min(choices, MOST) - 1, preferred, own, {answer})]
        rng.shuffle(shown)
    else:
        pool = _word_pool(top)
        if top >= SAME_START:  # a word some other picture starts like, so the first letter is never enough
            pool = tuple(t for t in pool if _letter_mates(t))
        answer = rng.choice(pool)
        shown = _pictures(rng, answer, choices, top, _letter_mates(answer), dx.SAME_START)
    return Body(
        prompt="Read the word, then tap its picture.",  # the word is printed and never said: reading it is the skill
        show=answer.word,
        options=picture_options(shown, answer, f"Yes! {answer.word}."),
        answer=answer.id,
    )


# Tricky words


def _spelt_alike(word: str, pool: tuple[str, ...]) -> list[str]:
    """Tricky words that start or end with the same two letters: she and the, some and come, put and push."""
    w = word.lower()
    return [o for o in pool if o != word and len(w) > 1 and (o.lower()[:2] == w[:2] or o.lower()[-2:] == w[-2:])]


def _tricky(rng: random.Random, word: str, choices: int, pool: tuple[str, ...], alike: bool) -> list[tuple[str, str]]:
    preferred = [(o, dx.SPELT_ALIKE) for o in rng.sample(_spelt_alike(word, pool), len(_spelt_alike(word, pool)))]
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred if alike else [], pool, {word})
    shown = [(word, ""), *wrong]
    rng.shuffle(shown)
    return shown


def _word_options(shown: list[tuple[str, str]], word: str, success: str, capital: bool = False) -> list[Option]:
    def look(w: str) -> str:
        return w[0].upper() + w[1:] if capital else w

    return [
        Option(
            id=f"w_{w.lower()}",
            picture=look(w),
            word=w,
            correct=w == word,
            feedback=success if w == word else f"No, that says {w}.",
            distractor=why,
        )
        for w, why in shown
    ]


def tricky_words(rng: random.Random, choices: int, top: int | None = None, own: tuple[str, ...] = ()) -> Body:
    top = YEAR_1 if top is None else min(top, len(TRICKY) - 1)  # a stored step may ask past the last list
    if own:
        enough_words(len(own), min(choices, MOST))
        pool, word = own, rng.choice(own)
    else:
        pool = tuple(w for ws in TRICKY[: top + 1] for w in ws)
        # The newest list first, half the time: a step's own words are what it adds, and the earlier ones are met often.
        word = rng.choice(TRICKY[top] if rng.random() < 0.5 else pool)
    shown = _tricky(rng, word, choices, pool, bool(own) or top >= YEAR_1)
    return Body(
        prompt="Listen, then tap the word.",
        say=f"Find the word {word}. {word}.",
        hear=word,
        show="\U0001f50a",  # speaker: the word is heard, and found by its letters
        options=_word_options(shown, word, f"Yes! That says {word}."),
        answer=f"w_{word.lower()}",
    )


# Transfer kinds (held out of practice): each the same skill in another form.


def robot_talk(rng: random.Random, choices: int, unseen: bool = False) -> Body:
    """Sound talk the other way round: the word is known from its picture and the sounds are to be checked. Half the
    time the robot changes one sound (d-o-t for dog), so "yes" is right only when the sounds blend to the word. `unseen`
    keeps the word off the screen, printed and pictured: it is only said, so the sounds have to be blended."""
    words = lexicon.words()
    answer = rng.choice(_things())
    right = rng.random() < 0.5
    sounds = [g.phoneme for g in answer.sounds]
    if not right:
        at = rng.randrange(len(sounds))
        inventory = sorted({g.phoneme for g in words.gpcs} - {sounds[at]})
        near = [p for p in dx.phonological_neighbours(sounds[at]) if p in inventory]
        sounds[at] = rng.choice(near or inventory)
    robot = " ".join(sound_token(p) for p in sounds)
    if not right and tuple(sounds) == _phonemes(answer):  # cannot happen: the changed sound differs
        raise InvalidRound(f"robot_talk: {answer.id} unchanged")
    yes = Option(
        id="yes",
        picture="\U0001f44d",  # thumbs up
        word="yes",
        correct=right,
        feedback="Yes! The robot got it right." if right else f"No, the robot said {robot}. That's not {answer.a}.",
        distractor="" if right else dx.WRONG_SOUND,
    )
    no = Option(
        id="no",
        picture="\U0001f44e",  # thumbs down
        word="no",
        correct=not right,
        feedback=f"Yes! The robot got it wrong. {answer.word.capitalize()} is {said(answer)}."
        if not right
        else f"Not quite, the robot got it right: {robot}, {answer.word}.",
        distractor=dx.RANDOM if right else "",
    )
    del choices  # always two: yes and no
    return Body(
        names={"word": answer.word},
        prompt="Is the robot right? Listen." if unseen else f"Is the robot right? Is it {answer.a}?",
        say=f"The robot says {robot}. Is that {answer.a}?",
        hear=robot,
        show="\U0001f50a" if unseen else answer.picture,
        options=[yes, no],
        answer="yes" if right else "no",
    )


def robot_bits(rng: random.Random, choices: int) -> Body:
    """Two bits the other way round: a picture, and a robot saying its first sound and then the rest; half the time the
    robot changes one bit, the rest (cap for cat) three times in four and the first sound (hat for cat) else, so "yes"
    is right only when both bits blend to the word and a learner who hears only the first sound is mostly caught out."""
    answer = rng.choice([t for t in _things() if len(t.sounds) == 3 and _vowel(t) == 1])
    right = rng.random() < 0.5
    onset = answer.sounds[0].phoneme
    end = said_end = _rime_token(answer)
    # Another word's end, so its clip is one Two bits already needs; no end is made up.
    ends = sorted({_rime_token(o) for o in _start_mates(answer) if len(o.sounds) == 3 and _vowel(o) == 1} - {end})
    if not right and ends and rng.random() < 0.75:
        said_end = rng.choice(ends)
    elif not right:
        inventory = sorted({g.phoneme for g in lexicon.words().gpcs} - {onset})
        near = [p for p in dx.phonological_neighbours(onset) if p in inventory]
        onset = rng.choice(near or inventory)
    robot = f"{sound_token(onset)}, then {said_end}"
    bits = f"{sound_token(answer.sounds[0].phoneme)}, then {end}"
    # One line for either wrong tap: the word's own sounds to compare by, never which way to answer.
    again = f"Not yet. {answer.word.capitalize()} is {bits}. Listen to the robot again. Is it the same?"
    yes = Option(
        id="yes", picture="\U0001f44d", word="yes", correct=right,
        feedback="Yes! The robot got it right." if right else again,
        distractor="" if right else dx.WRONG_SOUND,
    )  # fmt: skip
    no = Option(
        id="no", picture="\U0001f44e", word="no", correct=not right,
        feedback=f"Yes! The robot got it wrong. {answer.word.capitalize()} is {bits}." if not right else again,
        distractor=dx.RANDOM if right else "",
    )  # fmt: skip
    del choices  # always two: yes and no
    return Body(
        prompt="Is the robot right about this picture?",  # "Is it a cat?" beside a cat asks nothing of the sounds
        say=f"The robot says {robot}. Is that {answer.a}?",
        hear=robot,
        show=answer.picture,
        options=[yes, no],
        answer="yes" if right else "no",
    )


def same_different(rng: random.Random, choices: int) -> Body:
    """Which word the other way round: two words said, the same word twice or two a sound apart, and the learner says
    which. Half the time they are the same, so "different" is right only when a sound changed."""
    first = rng.choice([t for t in _things() if _near(t, True)])
    alike = rng.random() < 0.5
    second = first if alike else rng.choice(_near(first, True))
    del choices  # always two: same and different
    same = Option(
        id="same", picture="=", word="same", correct=alike,
        feedback="Yes! They are the same." if alike else f"No, {first.word} and {second.word} are different.",
        distractor="" if alike else dx.PHONOLOGICAL_NEIGHBOUR,
    )  # fmt: skip
    different = Option(
        id="different", picture="\u2260", word="different", correct=not alike,
        feedback=f"Yes! {first.word} and {second.word} are different." if not alike else f"No, both were {first.word}.",
        distractor=dx.RANDOM if alike else "",
    )  # fmt: skip
    return Body(
        prompt="Are the two words the same or different?",
        say=f"Listen. {first.word}. {second.word}. Are they the same or different?",
        hear=f"{first.word}. {second.word}.",
        show="\U0001f50a",
        options=[same, different],
        answer="same" if alike else "different",
    )


def robot_blend(rng: random.Random, choices: int) -> Body:
    """Blend continuous the other way round: a picture, and a robot saying its sounds run together; half the time one
    sound is changed, so "yes" is right only when what runs together is the word. The changed sound is the first
    neighbour of the right one, never a random one: every blend is a clip of its own to make, and a word with a sound
    changed at random is hundreds of them."""
    answer = rng.choice(_things())
    right = rng.random() < 0.5
    sounds = [g.phoneme for g in answer.sounds]
    if not right:
        at = rng.randrange(len(sounds))
        inventory = sorted({g.phoneme for g in lexicon.words().gpcs} - {sounds[at]})
        near = [p for p in dx.phonological_neighbours(sounds[at]) if p in inventory]
        sounds[at] = (near or inventory)[0]  # the first, always: each wrong blend is a clip of its own, so few
    robot = blend.line_of(sounds, BLEND_EASY)
    yes = Option(
        id="yes", picture="\U0001f44d", word="yes", correct=right,
        feedback="Yes! The robot got it right." if right else f"No, the robot did not say {answer.word}. {answer.word.capitalize()} is {said(answer)}.",
        distractor="" if right else dx.WRONG_SOUND,
    )  # fmt: skip
    no = Option(
        id="no", picture="\U0001f44e", word="no", correct=not right,
        feedback=f"Yes! The robot got it wrong. {answer.word.capitalize()} is {said(answer)}." if not right else f"Not quite, the robot got it right, {answer.word}.",
        distractor=dx.RANDOM if right else "",
    )  # fmt: skip
    del choices  # always two: yes and no
    return Body(
        prompt="Is the robot right about this picture?",  # "Is it a cat?" beside a cat asks nothing of the sounds
        say=f"The robot says {robot}. Is that {answer.a}?",
        hear=robot,
        show=answer.picture,
        options=[yes, no],
        answer="yes" if right else "no",
    )


def odd_rhyme(rng: random.Random, choices: int) -> Body:
    """Rhyme the other way round: the learner finds the one that does not rhyme. Three pictures, two of them rhyming;
    with two to pick from, one of the pair is shown big as the word to rhyme with and the other is a tile."""
    things = _things()
    pair = rng.sample(rng.choice(_families()), 2)
    traps = [o for o in things if rime(o) != rime(pair[0]) and _first(o) in {_first(p) for p in pair}]
    others = [o for o in things if rime(o) != rime(pair[0])]
    answer = rng.choice(traps or others)  # one that starts like a rhyming word, when there is one: car beside cat
    given = pair[0] if choices < ODD_MOST else None
    shown = [(answer, ""), *((p, dx.SAME_RIME) for p in pair if p is not given)]
    rng.shuffle(shown)
    word = pair[0].word
    return Body(
        prompt=f"Which one does not rhyme with {word}?" if given else "Which one does not rhyme?",
        say=f"Which one does not rhyme with {word}? {word}."
        if given
        else "Two of these rhyme. Which one does not rhyme?",
        show=given.picture if given else "\U0001f3b5",  # the word to rhyme with, or a musical note
        options=picture_options(shown, answer, f"Yes! {answer.word} does not rhyme with {word}."),
        answer=answer.id,
        read_aloud=True,  # the pictures are named in turn: the round is about hearing their words
        say_on_hover=True,
    )


@cache
def _families() -> tuple[tuple[Thing, ...], ...]:
    """The words that rhyme, in groups of two or more (cat, hat, bat, rat; map, cap)."""
    families: dict[tuple[str, ...], list[Thing]] = {}
    for t in _things():
        families.setdefault(rime(t), []).append(t)
    return tuple(sorted((tuple(f) for f in families.values() if len(f) >= 2), key=lambda f: f[0].id))


def counted(t: Thing) -> str:
    """A wrong tap in a count-the-sounds round names the word that was counted and its count: "No, that's a light."
    over a light bulb teaches nothing about sounds, and no article suits every picture."""
    n = len(t.sounds)
    return f"No, {t.word} has {n} {'sound' if n == 1 else 'sounds'}."


def sounds_picture(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Count the sounds the other way round: the number is given, and the learner finds the word with that many."""
    things = tuple(t for t in _things() if not any(g.grapheme == "x" for g in t.sounds))
    counts = sorted({len(t.sounds) for t in things})
    n = rng.choice([c for c in counts if top is None or c <= top] or counts[:1])
    answer = rng.choice([t for t in things if len(t.sounds) == n])
    traps = [(t, dx.LETTERS_COUNTED) for t in things if len(t.sounds) != n and letters(t) == n]
    rng.shuffle(traps)
    pool = [t for t in things if len(t.sounds) != n]
    wrong = dx.fill(rng, min(choices, MOST) - 1, traps, pool, set())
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


def _own_draw(rng: random.Random, choices: int, own: tuple[Thing, ...]) -> tuple[Thing, list[Thing]]:
    """The answer from a template's own words, and the others of them that start with its letter."""
    enough_words(len(own), min(choices, MOST))
    answer = rng.choice(own)
    return answer, [o for o in own if o is not answer and o.word[0] == answer.word[0]]


@cache
def _short_words() -> tuple[Thing, ...]:
    """Three letters, three sounds (cat, pen): the first words a learner reads. Not box: its x is two sounds."""
    return tuple(t for t in _things() if len(t.sounds) == len(t.word) == 3 and "x" not in t.word)


@cache
def _plain_words() -> tuple[Thing, ...]:
    """One vowel sound and no two consonant sounds together, a letter pair being one sound (cat, ship, duck; not frog,
    nest or fox, whose x says two): every word a learner who has met no cluster can read."""
    return tuple(
        t
        for t in _things()
        if sum(g.grapheme[0] in VOWEL_LETTERS for g in t.sounds) == 1
        and "x" not in t.word
        and not any(
            a.grapheme[0] not in VOWEL_LETTERS and b.grapheme[0] not in VOWEL_LETTERS for a, b in pairwise(t.sounds)
        )
    )


def word_for_picture(rng: random.Random, choices: int, own: tuple[Thing, ...] = (), top: int | None = None) -> Body:
    """Read the word the other way round: the picture is given, and its word is found among written ones that start
    the same or rhyme with it. `top` 0 keeps to three-letter words, right and wrong: a first step that asked "picnic"
    beside "paint" was not one. 1 is words with no cluster in them ("frog" is another skill's). Anything else is every
    word, as before."""
    if own:
        things = own
        answer, mates = _own_draw(rng, choices, own)
        alike = tuple(o for o in own if o is not answer and o.word[-2:] == answer.word[-2:] and o not in mates)
    else:
        things = _short_words() if top == 0 else _plain_words() if top == 1 else _things()
        answer = rng.choice(things)
        mates = [t for t in _letter_mates(answer) if t in things]
        alike = tuple(t for t in _rhymes(answer) if t in things)
    preferred = [(t, dx.SAME_START) for t in mates]
    rng.shuffle(preferred)
    rhymes = [(t, dx.SPELT_ALIKE if own else dx.SAME_RIME) for t in alike]
    rng.shuffle(rhymes)
    # One that starts the same and one that rhymes, in turn, so four tiles have both
    mixed = [x for two in zip(preferred, rhymes, strict=False) for x in two]
    mixed += preferred[len(rhymes) :] + rhymes[len(preferred) :]
    mixed += nearest(rng, answer, things)  # a word with no such neighbour still meets one spelt like it
    wrong = dx.fill(rng, min(choices, MOST) - 1, mixed, things, {answer})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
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


def missing_word(rng: random.Random, choices: int) -> Body:
    """Tricky words the other way round: a sentence is heard in full and shown with one tricky word taken out."""
    sentence = rng.choice(SENTENCES)
    words = sentence.split(" ")
    bare = [w.strip(".?!,") for w in words]
    at = rng.choice([i for i, w in enumerate(bare) if w in ALL_TRICKY or (i == 0 and w.lower() in ALL_TRICKY)])
    word = bare[at] if bare[at] in ALL_TRICKY else bare[at].lower()
    in_sentence = {w if w in ALL_TRICKY else w.lower() for w in bare}
    pool = tuple(w for w in ALL_TRICKY if w not in in_sentence or w == word)  # never a word the sentence also has
    shown = _tricky(rng, word, choices, pool, alike=True)
    capital = at == 0 and word != "I"
    gapped = " ".join(GAP + w[len(bare[i]) :] if i == at else w for i, w in enumerate(words))
    return Body(
        prompt="Listen, then tap the missing word.",
        say=sentence,
        show=gapped,
        display=SentenceDisplay(text=gapped),
        options=_word_options(shown, word, f"Yes! {sentence}", capital),
        answer=f"w_{word.lower()}",
    )


# Phase 1 completes (0.63.0): the last and middle sound, the beats in a word, changing a sound. All are heard and
# answered by a picture or a number, so none needs a recording of the child.

# `top` for Last and middle sound: 0 the last sound; 1 the last, one picture starting with it; 2 the middle; 3 either.
LAST, LAST_TRAP, MIDDLE, EITHER = 0, 1, 2, 3


@cache
def _three_sounds() -> tuple[Thing, ...]:
    """Consonant, vowel, consonant words of three spoken sounds (cat, ship; not tree, which is two consonants and a
    vowel, nor fox, whose x says two sounds)."""
    return tuple(
        t
        for t in _things()
        if len(t.sounds) == 3
        and _vowel(t) == 1
        and t.sounds[2].grapheme[0] not in "aeiou"
        and "ks" not in t.sounds[2].phoneme
    )


@cache
def _ending(phoneme: str) -> tuple[Thing, ...]:
    return tuple(t for t in _three_sounds() if t.sounds[-1].phoneme == phoneme)


@cache
def _centre(phoneme: str) -> tuple[Thing, ...]:
    return tuple(t for t in _three_sounds() if t.sounds[1].phoneme == phoneme)


def sound_position(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """ "Which word ends with /t/?" or "has /æ/ in the middle?": the sound is said alone and the learner finds the
    picture whose word has it at that place (`literacy.phonemic.sound_positions`, Letters and Sounds Phase 1: sounds
    in the middle and at the end). The trap is a word that starts with the sound, hearing the first sound being the
    easier habit; both places are asked of three-sound words only (the skill's cvc shape), so the middle is the one in between."""
    top = EITHER if top is None else top
    middle = top == MIDDLE or (top == EITHER and rng.random() < 0.5)
    if middle:
        sound = rng.choice(
            sorted({t.sounds[1].phoneme for t in _three_sounds() if len(_centre(t.sounds[1].phoneme)) >= 1})
        )
        answer = rng.choice(_centre(sound))
        pool = [t for t in _three_sounds() if t.sounds[1].phoneme != sound]
        mates = [t for t in pool if _first(t) == _first(answer)]
        place = "in the middle"
    else:
        sound = rng.choice(sorted({t.sounds[-1].phoneme for t in _three_sounds()}))
        answer = rng.choice(_ending(sound))
        pool = [t for t in _three_sounds() if t.sounds[-1].phoneme != sound]
        mates = [t for t in pool if _first(t) == sound]
        place = "at the end"
    if top == LAST:  # nothing that starts with it: the end alone settles the answer
        pool = [t for t in pool if _first(t) != sound]
        mates = []
    preferred = [(rng.choice(mates), dx.SAME_START)] if mates and top != LAST else []
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, pool, {answer})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    token = sound_token(sound)
    verb = "has" if middle else "ends with"
    return Body(
        prompt=f"Which word {verb} the sound you hear {place}?"
        if middle
        else "Which word ends with the sound you hear?",
        say=f"Which word has {token} in the middle?" if middle else f"Which word ends with {token}?",
        hear=token,
        show="\U0001f50a",  # speaker
        options=picture_options(
            shown,
            answer,
            f"Yes! {answer.word}: {said(answer)}.",
            # the tapped word's own sound at that place, so the two can be compared
            lambda t: (
                f"No, {t.word} has {sound_token(t.sounds[1].phoneme)} in the middle."
                if middle
                else f"No, {t.word} ends with {sound_token(t.sounds[-1].phoneme)}."
            ),
        ),
        answer=answer.id,
    )


# BEATS also holds words of later levels, written ahead of the lexicon.
# How many beats a word has when clapped: its syllables, said as "beats". Written by hand because a spelling rule for
# syllables is wrong often enough (police car, flower, lion, fire engine) to teach the wrong count.
BEATS: dict[str, int] = {
    **dict.fromkeys(
        [
            "ant",
            "ball",
            "bank",
            "bat",
            "bear",
            "bed",
            "bee",
            "bell",
            "boat",
            "book",
            "boot",
            "bowl",
            "box",
            "bread",
            "bridge",
            "bus",
            "cake",
            "cap",
            "car",
            "cat",
            "chair",
            "cheese",
            "chick",
            "chips",
            "church",
            "clock",
            "cloud",
            "coat",
            "coin",
            "corn",
            "cow",
            "crab",
            "crown",
            "deer",
            "dog",
            "door",
            "dress",
            "drum",
            "duck",
            "egg",
            "fish",
            "flute",
            "fog",
            "fork",
            "fox",
            "frog",
            "goat",
            "grapes",
            "hat",
            "horse",
            "house",
            "hut",
            "jar",
            "key",
            "kite",
            "leaf",
            "light",
            "log",
            "map",
            "milk",
            "moon",
            "mouse",
            "nest",
            "nut",
            "owl",
            "pear",
            "pen",
            "pie",
            "pig",
            "rain",
            "rat",
            "ring",
            "rock",
            "scarf",
            "school",
            "sheep",
            "shell",
            "ship",
            "shirt",
            "shoe",
            "shorts",
            "snail",
            "snake",
            "soap",
            "sock",
            "spoon",
            "star",
            "sun",
            "ten",
            "tent",
            "train",
            "tree",
            "truck",
            "van",
            "web",
            "wolf",
            "worm",
        ],
        1,
    ),
    **dict.fromkeys(
        [
            "apple",
            "badger",
            "bagel",
            "basket",
            "bottle",
            "bucket",
            "butter",
            "cactus",
            "camel",
            "candle",
            "carrot",
            "castle",
            "chicken",
            "crayon",
            "desert",
            "dolphin",
            "donkey",
            "feather",
            "flower",
            "hammer",
            "honey",
            "ladder",
            "laptop",
            "lemon",
            "lion",
            "lizard",
            "lobster",
            "monkey",
            "mirror",
            "mountain",
            "panda",
            "parrot",
            "pencil",
            "pepper",
            "rabbit",
            "rainbow",
            "ribbon",
            "rocket",
            "sandwich",
            "spider",
            "station",
            "sunset",
            "taxi",
            "teddy",
            "tiger",
            "trumpet",
            "turkey",
            "window",
            "zebra",
            "leopard",
        ],
        2,
    ),
    **dict.fromkeys(
        [
            "aeroplane",
            "ambulance",
            "banana",
            "bicycle",
            "camera",
            "crocodile",
            "elephant",
            "envelope",
            "hospital",
            "telephone",
            "umbrella",
        ],
        3,
    ),
    **dict.fromkeys(["police car", "fire engine"], 3),
    **dict.fromkeys(["watermelon", "television"], 4),
}
# `top` for Beats: the most beats a word asked about has.
ONE_OR_TWO, UP_TO_THREE, UP_TO_FOUR = 2, 3, 4


# Never asked: "web" is drawn as a spider web (one beat or three), "fire" in "fire engine" is one beat or two,
# "van" is drawn as a minibus, "fork" as a knife and fork, "nut" as peanuts and "ten" as a button with 10 on it.
UNCLEAR_BEATS = frozenset({"web", "fire engine", "van", "fork", "nut", "ten"})


@cache
def _beaten(top: int) -> tuple[Thing, ...]:
    return tuple(
        t for t in lexicon.words().everything if t.word not in UNCLEAR_BEATS and 1 <= BEATS.get(t.word, 0) <= top
    )


def beats(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """ "How many beats?": the word is said and the learner taps how many claps it takes
    (`literacy.phonological.syllables`; Letters and Sounds Phase 1 "syllables"). Beats, not syllables: the word the
    learner hears in a classroom. A wrong number is one beat out."""
    top = UP_TO_FOUR if top is None else top
    # a number of beats first, then a word that has it: most words have one beat, so a word first gave mostly ones
    words = _beaten(top)
    n = rng.choice(sorted({BEATS[t.word] for t in words}))
    answer = rng.choice(tuple(t for t in words if BEATS[t.word] == n))
    preferred = [(k, dx.NEAR_NUMBER) for k in (n + 1, n - 1) if 1 <= k <= top]
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, range(1, top + 1), {n})
    shown = [(n, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt="How many beats?",  # the word is said, not printed: its letters gave the count away
        say=f"Clap the beats. {answer.word}. How many beats in {answer.word}?",
        hear=answer.word,
        show=answer.picture,
        options=[
            Option(
                id=f"n{k}",
                picture=str(k),
                word=str(k),
                correct=k == n,
                feedback=f"Yes! {answer.word} has {n} {'beat' if n == 1 else 'beats'}." if k == n else f"No, not {k}.",
                distractor=why,
            )
            for k, why in shown
        ],
        answer=f"n{n}",
    )


# `top` for Change a sound: 0 the first sound changes; 1 any one sound does.
CHANGE_FIRST, CHANGE_ANY = 0, 1


@cache
def _near_three(t: Thing, anywhere: bool) -> tuple[Thing, ...]:
    """`_near` among the three-sound words, the word shape the skill declares (cvc): cow and car are two sounds."""
    return tuple(o for o in _near(t, anywhere) if len(o.sounds) == 3)


@cache
def _changes() -> dict[int, tuple[tuple[Thing, Thing], ...]]:
    """The pairs of words a sound apart, by which sound it is (0 the first, 1 the middle, 2 the last)."""
    found: dict[int, list[tuple[Thing, Thing]]] = {}
    for t in _three_sounds():
        for o in _near_three(t, True):
            at = next(i for i, (a, b) in enumerate(zip(_phonemes(t), _phonemes(o), strict=True)) if a != b)
            found.setdefault(at, []).append((t, o))
    return {at: tuple(pairs) for at, pairs in found.items()}


def change_sound(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """ "Say cat. Now change the /k/ to /h/": the new word is found among pictures, one of them the word as it was
    (`literacy.phonemic.phoneme_manipulation`, substituting a sound; Letters and Sounds Phase 1 and Phase 2 sound
    games). Only the sound that changed tells the answer from the neighbours."""
    top = CHANGE_ANY if top is None else top
    anywhere = top >= CHANGE_ANY
    # Which sound changes first, then a word for it: most near words differ in the first sound, so a word first hardly
    # ever changed the middle or the end.
    changes = _changes()
    at = rng.choice(sorted(changes)) if anywhere else 0
    start, answer = rng.choice(changes[at])
    near = list(_near_three(start, anywhere))
    others = [o for o in near if o is not answer]
    rng.shuffle(others)
    given, neighbours = [(start, dx.GIVEN)], [(o, dx.PHONOLOGICAL_NEIGHBOUR) for o in others]
    # With two pictures the other one is never the word as it was: the picture that differs would be found unheard.
    preferred = neighbours if choices == 2 else given + neighbours
    same = {o for o in _things() if _phonemes(o) == _phonemes(answer)}
    if choices == 2:  # nor may it be drawn to make up the number
        same.add(start)
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, list(_things()), same)
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    old, new = sound_token(_phonemes(start)[at]), sound_token(_phonemes(answer)[at])
    return Body(
        prompt=f"Say {start.word}. Change the sound, then tap the picture.",
        say=f"Say {start.word}. Now change the {old} to {new}. Which picture is it?",
        hear=f"Change the {old} to {new}.",
        show=start.picture,
        options=picture_options(shown, answer, f"Yes! {answer.word}."),
        answer=answer.id,
    )


# Transfer kinds of the three above, held out of practice (`rounds.HELD_OUT`): the same skill in another form.


def robot_end(rng: random.Random, choices: int, position: str = "last") -> Body:
    """Last and middle sound the other way round: a picture, and a robot says its word ends with a sound; right, or a
    different last sound next to the right one."""
    middle = position == "middle" or (position == "both" and rng.random() < 0.5)
    pool_ = _three_sounds() if middle else tuple(t for t in _things() if len(t.sounds) >= 2)
    answer = rng.choice(pool_)
    right = rng.random() < 0.5
    last = answer.sounds[1 if middle else -1].phoneme
    where = "has" if middle else "ends with"
    lacks = "does not have" if middle else "does not end with"
    after = " in the middle" if middle else ""
    said_sound = last
    if not right:
        pool = sorted({g.phoneme for g in lexicon.words().gpcs} - {last})
        near = [p for p in dx.phonological_neighbours(last) if p in pool]
        said_sound = (near or pool)[0]
    token = sound_token(said_sound)
    yes = Option(
        id="yes", picture="\U0001f44d", word="yes", correct=right,
        feedback="Yes! The robot got it right." if right else f"No, {answer.word} {lacks} {token}{after}.",
        distractor="" if right else dx.WRONG_SOUND,
    )  # fmt: skip
    no = Option(
        id="no", picture="\U0001f44e", word="no", correct=not right,
        feedback=f"Yes! The robot got it wrong. {answer.word.capitalize()} {where} {sound_token(last)}{after}." if not right else f"Not quite, the robot got it right, {answer.word} {where} {token}{after}.",
        distractor=dx.RANDOM if right else "",
    )  # fmt: skip
    del choices  # always two: yes and no
    return Body(
        names={"word": answer.word, "sound": token},
        prompt="Is the robot right about this picture?",  # the word printed would give its last letter to a reader
        say=f"The robot says {answer.word} {where} {token}{after}. Is the robot right?",
        hear=token,
        show=answer.picture,
        options=[yes, no],
        answer="yes" if right else "no",
    )


def beats_picture(rng: random.Random, choices: int) -> Body:
    """Beats the other way round: "Which picture has 3 beats?" and the learner finds a word that claps that many."""
    n = rng.choice((1, 2, 3))
    answer = rng.choice([t for t in _beaten(UP_TO_FOUR) if BEATS[t.word] == n])
    pool = [t for t in _beaten(UP_TO_FOUR) if BEATS[t.word] != n]
    near = [t for t in pool if abs(BEATS[t.word] - n) == 1]
    preferred = [(t, dx.NEAR_NUMBER) for t in rng.sample(near, min(len(near), 1))]
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, pool, {answer})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    beat = "beat" if n == 1 else "beats"
    return Body(
        prompt=f"Which picture has {n} {beat}?",
        say=f"Which picture has {n} {beat}?",
        hear=f"Which picture has {n} {beat}?",
        show="\U0001f44f",  # clapping hands
        options=picture_options(
            shown,
            answer,
            f"Yes! {answer.word} has {n} {beat}.",
            lambda t: f"No, {t.word} has {BEATS[t.word]} {'beat' if BEATS[t.word] == 1 else 'beats'}.",
        ),
        answer=answer.id,
        read_aloud=True,  # the words are named: a cap someone calls a baseball cap has another number of beats
        say_on_hover=True,
    )


def robot_change(rng: random.Random, choices: int) -> Body:
    """Change a sound the other way round: a robot changes one sound of a word and says what it made; right, or another
    word a sound apart from the first."""
    start = rng.choice([t for t in _three_sounds() if len(_near_three(t, True)) >= 2])
    near = list(_near_three(start, True))
    made = rng.choice(near)
    right = rng.random() < 0.5
    said_word = made if right else rng.choice([o for o in near if o is not made])
    at = next(i for i, (a, b) in enumerate(zip(_phonemes(start), _phonemes(made), strict=False)) if a != b)
    old, new = sound_token(_phonemes(start)[at]), sound_token(_phonemes(made)[at])
    yes = Option(
        id="yes", picture="\U0001f44d", word="yes", correct=right,
        feedback="Yes! The robot got it right." if right else f"No, that makes {made.word}, not {said_word.word}.",
        distractor="" if right else dx.PHONOLOGICAL_NEIGHBOUR,
    )  # fmt: skip
    no = Option(
        id="no", picture="\U0001f44e", word="no", correct=not right,
        feedback=f"Yes! The robot got it wrong. That makes {made.word}." if not right else f"Not quite, the robot got it right, {made.word}.",
        distractor=dx.RANDOM if right else "",
    )  # fmt: skip
    del choices  # always two: yes and no
    return Body(
        prompt=f"Is the robot right about {start.word}?",
        say=f"The robot says {start.word}, change the {old} to {new}, makes {said_word.word}. Is the robot right?",
        hear=f"Change the {old} to {new}.",
        show=start.picture,
        options=[yes, no],
        answer="yes" if right else "no",
    )


# Phase 2 completes (0.64.0): the sound of a capital letter, and the double letters read as one sound. The first is
# heard and answered with a capital, the second with the two letters; both have a held-out form.

# Capitals that look alike, so the near ones are the hard wrong answers from the second step (`CAPITAL_LOOKS`).
_CAPITAL_LOOKALIKES = ("BDPR", "CGOQ", "EF", "IJLT", "MNW", "UV", "KX", "S", "A", "H", "Y", "Z")
CAPITAL_ANY, CAPITAL_LOOKS = 0, 1  # `top` for Capital sound: any other capital; the capitals that look alike first


@cache
def _single_letters() -> tuple[GPC, ...]:
    """The one-letter graphemes the pack teaches, a capital for each (c and k are both /k/, x is /ks/)."""
    return lexicon.words().letters  # one GPC a letter (o is /ɒ/ here, never also /ʌ/ as in mother)


def _looks_like(letter: str) -> set[str]:
    return {c for group in _CAPITAL_LOOKALIKES if letter in group for c in group} - {letter}


def capital_sound(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """The sound is heard and the learner taps its capital letter (`literacy.gpc.sound_from_capital`, Letters and
    Sounds Phase 2 with a capital: the sound already known from the small letter, now on the other form). The hard wrong
    answers are the capitals that look like it (B for D), then the sounds that sound like it."""
    top = CAPITAL_ANY if top is None else top
    gpcs = _single_letters()
    answer = rng.choice(gpcs)
    same = {g.grapheme.upper() for g in gpcs if g.phoneme == answer.phoneme}  # C and K are both /k/: either is right
    capitals = sorted({g.grapheme.upper() for g in gpcs})
    by_sound: dict[str, list[str]] = {}
    for g in gpcs:
        by_sound.setdefault(g.phoneme, []).append(g.grapheme.upper())
    right = answer.grapheme.upper()
    preferred: list[tuple[str, str]] = []
    if top >= CAPITAL_LOOKS:
        preferred += [(c, dx.CONFUSABLE_GRAPHEME) for c in sorted(_looks_like(right)) if c in capitals]
    preferred += [
        (c, dx.PHONOLOGICAL_NEIGHBOUR) for p in dx.phonological_neighbours(answer.phoneme) for c in by_sound.get(p, [])
    ]
    wanted = min(choices, MOST) - 1
    wrong = dx.fill(rng, math.ceil(wanted / 2), preferred, [], same)
    wrong += dx.fill(rng, wanted - len(wrong), [], capitals, same | {c for c, _ in wrong})
    shown = [(right, ""), *wrong]
    rng.shuffle(shown)
    token = sound_token(answer.phoneme)
    return Body(
        prompt="Listen, then tap the capital letter that makes the sound.",
        say=f"Find the capital letter for the sound {token} {token}. Tap the capital letter that says {token}.",
        hear=token,
        show="\U0001f50a",  # speaker
        options=[
            Option(
                id=f"c_{c}", picture=c, word=c, correct=c == right,
                feedback=f"Yes! {c} makes that sound." if c == right else f"No, that's {c}.",
                distractor=why,
            )
            for c, why in shown
        ],
        answer=f"c_{right}",
    )  # fmt: skip


DOUBLES = ("ff", "ll", "ss", "zz", "ck")
DOUBLES_ONLY, DOUBLES_AND_DIGRAPHS = 0, 1  # `top` for Double letters: other doubles as wrong answers; sh, ch, th next


def _grapheme(letters: str) -> GPC:
    return next(g for g in lexicon.words().gpcs if g.grapheme == letters)


def double_letters(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """The sound is heard and the learner taps the two letters that make it, one sound for two letters
    (`literacy.gpc.double_letters`: ff, ll, ss, zz and ck, Letters and Sounds Phase 2). The wrong answers are the other
    doubles, then the digraphs that are also two letters (sh, ch, th, ng), so the cue is the sound and not the pair."""
    top = DOUBLES_ONLY if top is None else top
    answer = _grapheme(rng.choice(DOUBLES))
    pool = [d for d in DOUBLES if _grapheme(d).phoneme != answer.phoneme]
    if top >= DOUBLES_AND_DIGRAPHS:
        pool += [d for d in ("sh", "ch", "th", "ng") if _grapheme(d).phoneme != answer.phoneme]
    wrong = dx.fill(rng, min(choices, MOST) - 1, [], sorted(set(pool)), {answer.grapheme})
    shown = [(answer.grapheme, ""), *wrong]
    rng.shuffle(shown)
    token = sound_token(answer.phoneme)
    *some, last = answer.words or ("",)
    heard_in = f", as in {', '.join(some)} and {last}" if some else f", as in {last}" if last else ""
    return Body(
        prompt="Listen, then tap the two letters that make the sound.",
        say=f"Find the sound {token} {token}{heard_in}. Tap the two letters that make {token}.",
        hear=token,
        show="\U0001f50a",  # speaker
        options=[
            Option(
                id=f"g_{g}", picture=g, word=g, correct=g == answer.grapheme,
                feedback=f"Yes! {g} makes that sound, one sound for two letters." if g == answer.grapheme else f"No, that's {g}.",
                distractor=why,
            )
            for g, why in shown
        ],
        answer=f"g_{answer.grapheme}",
    )  # fmt: skip


def robot_capital(rng: random.Random, choices: int) -> Body:
    """Capital sound the other way round: a capital letter, and a robot says what sound it makes; right, or the sound
    of a letter that sounds like it."""
    answer = rng.choice(_single_letters())
    right = rng.random() < 0.5
    said_sound = answer.phoneme
    if not right:
        pool = sorted({g.phoneme for g in _single_letters()} - {answer.phoneme})
        near = [p for p in dx.phonological_neighbours(answer.phoneme) if p in pool]
        said_sound = rng.choice(near or pool)
    capital = answer.grapheme.upper()
    token = sound_token(said_sound)
    yes = Option(
        id="yes", picture="\U0001f44d", word="yes", correct=right,
        feedback="Yes! The robot got it right." if right else f"No, {capital} does not make {token}.",
        distractor="" if right else dx.WRONG_SOUND,
    )  # fmt: skip
    no = Option(
        id="no", picture="\U0001f44e", word="no", correct=not right,
        feedback=f"Yes! The robot got it wrong. {capital} makes {sound_token(answer.phoneme)}." if not right else f"Not quite, the robot got it right, {capital} makes {token}.",
        distractor=dx.RANDOM if right else "",
    )  # fmt: skip
    del choices  # always two: yes and no
    return Body(
        prompt=f"Is the robot right about {capital}?",
        say=f"The robot says the capital letter {capital} makes the sound {token}. Is the robot right?",
        hear=token,
        show=capital,
        options=[yes, no],
        answer="yes" if right else "no",
    )


# Two letters that each keep their own sound, beside the doubles: without them "one" was always right.
PAIRS = ("st", "sp", "fr", "tr", "nd", "mp")


def double_count(rng: random.Random, choices: int) -> Body:
    """Double letters in a form that does not play the sound: two letters are shown and the learner says how many
    sounds they make. A double makes one (the slip is counting the letters); half the time the letters are a pair that
    makes two (st), so the answer has to come from the letters."""
    double = rng.random() < 0.5
    letters_ = rng.choice(DOUBLES if double else PAIRS)
    del choices  # always two: one and two
    made = " ".join(sound_token(_grapheme(g).phoneme) for g in ((letters_,) if double else letters_))
    count = "one sound" if double else "two sounds"
    options = [
        Option(
            id=f"n{k}", picture=str(k), word=str(k), correct=(k == 1) == double,
            feedback=f"{'Yes!' if (k == 1) == double else 'No,'} {letters_} makes {count}, {made}.",
            distractor="" if (k == 1) == double else dx.LETTERS_COUNTED if double else dx.CLUSTER_AS_ONE,
        )
        for k in (1, 2)
    ]  # fmt: skip
    rng.shuffle(options)
    return Body(
        prompt="How many sounds do these letters make?",
        show=letters_,
        options=options,
        answer="n1" if double else "n2",
    )


# Phase 3 as skills (0.64.0): the sounds of the two-letter and three-letter graphemes, one kind for each of Letters and
# Sounds' groups so that what a learner shows is shown for that group (`literacy.gpc.*`), plus the letters in a word
# and the two sounds one letter makes. Each group's kind asks the Sounds question over its own graphemes.
GROUPS: dict[str, tuple[str, ...]] = {
    "consonant": ("ch", "sh", "th", "ng"),
    "long_vowel": ("ai", "ee", "igh", "oa", "oo"),
    "r_vowel": ("ar", "or", "ur"),
    "diphthong": ("ow", "oi"),
    "centring": ("ear", "air", "ure"),
}
PHASE3_GRAPHEMES = tuple(g for group in GROUPS.values() for g in group)
GROUP_APART, GROUP_OWN = (
    0,
    1,
)  # `top` for a group's sounds: wrong letters from the other groups; from its own group first


@cache
def _phase3_gpcs() -> tuple[GPC, ...]:
    return tuple(g for g in lexicon.words().gpcs if g.grapheme in PHASE3_GRAPHEMES)


def askable(group: str) -> list[GPC]:
    """The group's letters a round can ask for: "oo" is long in moon and short in book, and only the long one belongs
    to the long vowels."""
    return [
        g for g in _phase3_gpcs() if g.grapheme in GROUPS[group] and not (group == "long_vowel" and g.phoneme == "ʊ")
    ]


# Said alike by many speakers (sure and shore), so neither is a wrong answer to the other.
_SAID_ALIKE: dict[str, set[str]] = {"or": {"ure"}, "ure": {"or"}}


def group_sound(
    group: str,
    rng: random.Random,
    choices: int,
    top: int | None = None,
    only: tuple[str, ...] = (),
    wrong_from: tuple[str, ...] = (),
) -> Body:
    """Hear a sound and tap the letters that make it, over one group's graphemes (the group names the skill). Wrong
    answers are other Phase 3 letters: from the other groups, and from step 1 the group's own first, the letters
    nearest in sound (ow for oi), never ones that make the same sound. `only` asks just those letters of the
    group. `wrong_from` draws the wrong tiles from those letters of the inventory alone."""
    top = GROUP_APART if top is None else top
    mine = GROUPS[group]
    answer = rng.choice([g for g in askable(group) if not only or g.grapheme in only])
    same_sound = {g.grapheme for g in _phase3_gpcs() if g.phoneme == answer.phoneme} | {answer.grapheme}
    same_sound |= _SAID_ALIKE.get(answer.grapheme, set())
    # or and ear make the sound of ur too, in word and learn: a right answer to a learner who has met them.
    also = {g for g, sounds in dx.ALSO_SAYS.items() if answer.phoneme in sounds}
    same_sound |= also
    own = [g for g in mine if g not in same_sound]
    others = [g for g in PHASE3_GRAPHEMES if g not in mine and g not in same_sound]
    by_sound: dict[str, list[str]] = {}
    for g in _phase3_gpcs():
        by_sound.setdefault(g.phoneme, []).append(g.grapheme)
    barred = same_sound if top >= GROUP_OWN else same_sound | set(mine)  # the first step: other groups' letters only
    near = [g for p in dx.phonological_neighbours(answer.phoneme) for g in by_sound.get(p, []) if g not in barred]
    preferred = [(g, dx.PHONOLOGICAL_NEIGHBOUR) for g in near]
    if "r" in answer.grapheme:  # one wrong tile with an r too, or the only letters with an r in them are the answer
        with_r = [g for g in PHASE3_GRAPHEMES if "r" in g and g not in barred]
        rng.shuffle(with_r)
        preferred = [(g, dx.CONFUSABLE_GRAPHEME) for g in with_r[:1]] + preferred
    if top >= GROUP_OWN:
        preferred += [(g, dx.RANDOM) for g in own]
    wanted = min(choices, MOST) - 1
    pool = [*others, *own] if top >= GROUP_OWN else others
    if wrong_from:
        # Any letter of the inventory may be listed, so one that makes the sound is looked for in all of it.
        same_sound = {g.grapheme for g in lexicon.words().gpcs if g.phoneme == answer.phoneme} | {answer.grapheme}
        same_sound |= _SAID_ALIKE.get(answer.grapheme, set()) | also
        pool = [g for g in dict.fromkeys(wrong_from) if g not in same_sound]
        if len(pool) < wanted:
            raise ValueError(
                f"wrong_graphemes: too few for {wanted + 1} choices when the answer is {answer.grapheme!r}."
            )
        preferred = [(g, why) for g, why in preferred if g in pool]
    wrong = dx.fill(rng, wanted, preferred, pool, same_sound)
    shown = [(answer.grapheme, ""), *wrong]
    rng.shuffle(shown)
    token = sound_token(answer.phoneme)
    *some, last = answer.words or ("",)
    heard_in = f", as in {', '.join(some)} and {last}" if some else f", as in {last}" if last else ""
    return Body(
        prompt="Listen, then tap the letters that make the sound.",
        say=f"Find the sound {token} {token} {token}{heard_in}. Tap the letters that make {token}.",
        hear=token,
        show="\U0001f50a",  # speaker
        options=[
            Option(
                id=f"g_{g}", picture=g, word=g, correct=g == answer.grapheme,
                feedback=f"Yes! {g} makes that sound." if g == answer.grapheme else f"No, that's {g}.",
                distractor=why,
            )
            for g, why in shown
        ],
        answer=f"g_{answer.grapheme}",
    )  # fmt: skip


def robot_group(group_names: tuple[str, ...], rng: random.Random, choices: int) -> Body:
    """The group's sounds the other way round: letters are shown, a robot says what sound they make; right, or the
    sound of letters that sound like them."""
    graphemes = tuple(g for name in group_names for g in GROUPS[name])
    answer = rng.choice([g for g in _phase3_gpcs() if g.grapheme in graphemes])
    right = rng.random() < 0.5
    said_sound = answer.phoneme
    if not right:
        # th is /θ/ and /ð/, oo is /uː/ and /ʊ/: every sound the shown letters make is right, so none is a wrong one
        makes = {g.phoneme for g in _phase3_gpcs() if g.grapheme == answer.grapheme}
        pool = sorted({g.phoneme for g in _phase3_gpcs()} - makes)
        if answer.grapheme[0] in "aeiou":  # vowel letters are never heard as a consonant: offer another vowel
            pool = [p for p in pool if p in {g.phoneme for g in _phase3_gpcs() if g.grapheme[0] in "aeiou"}]
        near = [p for p in dx.phonological_neighbours(answer.phoneme) if p in pool]
        said_sound = rng.choice(near or pool)
    token = sound_token(said_sound)
    yes = Option(
        id="yes", picture="\U0001f44d", word="yes", correct=right,
        feedback="Yes! The robot got it right." if right else f"No, these letters, {answer.grapheme}, do not make {token}.",
        distractor="" if right else dx.WRONG_SOUND,
    )  # fmt: skip
    no = Option(
        id="no", picture="\U0001f44e", word="no", correct=not right,
        feedback=f"Yes! The robot got it wrong. {answer.grapheme} makes {sound_token(answer.phoneme)}." if not right else f"Not quite, the robot got it right, {answer.grapheme} makes {token}.",
        distractor=dx.RANDOM if right else "",
    )  # fmt: skip
    del choices  # always two: yes and no
    return Body(
        names={"letters": answer.grapheme, "sound": sound_token(answer.phoneme)},
        prompt=f"Is the robot right about {answer.grapheme}?",
        say=f"The robot says these letters make the sound {token}. Is the robot right?",
        hear=token,
        show=answer.grapheme,
        options=[yes, no],
        answer="yes" if right else "no",
    )


@cache
def _with_letters() -> dict[str, tuple[Thing, ...]]:
    """The picture words each Phase 3 grapheme is in (its letters read as that one sound), for the graphemes some
    word has."""
    found: dict[str, list[Thing]] = {}
    for t in _things():
        for g in t.sounds:
            if g.grapheme in PHASE3_GRAPHEMES and t not in found.get(g.grapheme, []):
                found.setdefault(g.grapheme, []).append(t)
    return {g: tuple(ts) for g, ts in found.items()}


def word_with_letters(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """The letters are shown and the learner finds the picture whose word has them in it (`literacy.gpc.word_with_grapheme`:
    the grapheme anywhere in the word, not only at its start). The wrong pictures do not have the letters in their
    spelling either, so only the letters decide."""
    del top
    letters_ = rng.choice(sorted(_with_letters()))
    answer = rng.choice(_with_letters()[letters_])
    pool = [t for t in _things() if letters_ not in t.word and t != answer]
    wrong = dx.fill(rng, min(choices, MOST) - 1, [], pool, {answer})
    shown = [(answer, ""), *wrong]
    rng.shuffle(shown)
    return Body(
        prompt="Which picture's word has these letters in it?",
        say="Which picture's word has these letters in it?",
        show=letters_,
        options=picture_options(shown, answer, f"Yes! {answer.word} has {letters_} in it."),
        answer=answer.id,
    )


TWO_SOUNDS = {"x": ("k", "s"), "qu": ("k", "w")}


def two_sounds_letters(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """Two sounds are heard one after the other and the learner taps the one letter, or the letter pair, that makes them
    both (`literacy.gpc.x_qu_two_sounds`: x is /k/ /s/ and qu is /k/ /w/). The wrong answers are the letters that make
    just one of the two sounds, so the slip is hearing one sound."""
    del top
    letters_ = rng.choice(sorted(TWO_SOUNDS))
    first, second = TWO_SOUNDS[letters_]
    singles = {"k": ("c", "k"), "s": ("s",), "w": ("w",)}
    pool = [*singles[first], *singles[second]]
    pool += [other for other in sorted(TWO_SOUNDS) if other != letters_]
    wrong = dx.fill(rng, min(choices, MOST) - 1, [], sorted(set(pool)), {letters_})
    shown = [(letters_, ""), *wrong]
    rng.shuffle(shown)
    a, b = sound_token(first), sound_token(second)

    def only(g: str) -> str:
        """What the tapped letters do make, since c and s are right for one of the two sounds."""
        if g in TWO_SOUNDS:
            one, two = TWO_SOUNDS[g]
            return f"No, {g} makes {sound_token(one)} then {sound_token(two)}."
        one = next(p for p, letters in singles.items() if g in letters)
        return f"Not yet. {g} makes only {sound_token(one)}. Find the letters that make both sounds."

    return Body(
        prompt="Listen, then tap the letters that make both sounds.",
        say=f"Find the letters that make the two sounds {a} then {b}. Tap the letters that make {a} {b}.",
        hear=f"{a} {b}",
        show="\U0001f50a",  # speaker
        options=[
            Option(
                id=f"g_{g}", picture=g, word=g, correct=g == letters_,
                feedback=f"Yes! {g} makes both sounds, {a} then {b}." if g == letters_ else only(g),
                distractor=why,
            )
            for g, why in shown
        ],
        answer=f"g_{letters_}",
    )  # fmt: skip


def robot_word_with(rng: random.Random, choices: int) -> Body:
    """Letters in a word the other way round: letters and a picture, and a robot says the word has those letters in it;
    right, or a word that does not."""
    letters_ = rng.choice(sorted(_with_letters()))
    has = rng.choice(_with_letters()[letters_])
    lacks = rng.choice([t for t in _things() if letters_ not in t.word])
    right = rng.random() < 0.5
    shown = has if right else lacks
    del choices  # always two: yes and no
    yes = Option(
        id="yes", picture="\U0001f44d", word="yes", correct=right,
        feedback="Yes! The robot got it right." if right else f"No, {shown.word} does not have {letters_} in it.",
        distractor="" if right else dx.RANDOM,
    )  # fmt: skip
    no = Option(
        id="no", picture="\U0001f44e", word="no", correct=not right,
        feedback=f"Yes! The robot got it wrong. {shown.word.capitalize()} does not have {letters_} in it." if not right else f"Not quite, the robot got it right, {shown.word} has {letters_} in it.",
        distractor="" if not right else dx.RANDOM,
    )  # fmt: skip
    return Body(
        names={"word": shown.word, "letters": letters_},
        prompt=f"Does this word have {letters_} in it?",
        say=f"The robot says {shown.word} has these letters in it. Is the robot right?",
        show=shown.picture,
        options=[yes, no],
        answer="yes" if right else "no",
    )


def robot_two_sounds(rng: random.Random, choices: int) -> Body:
    """x and qu the other way round: the letters are shown and a robot says the two sounds they make, in order; right,
    or the two sounds with the second one changed."""
    letters_ = rng.choice(sorted(TWO_SOUNDS))
    first, second = TWO_SOUNDS[letters_]
    right = rng.random() < 0.5
    said_second = second if right else next(s for s in ("s", "w", "t") if s != second)
    a, b = sound_token(first), sound_token(said_second)
    del choices  # always two: yes and no
    yes = Option(
        id="yes", picture="\U0001f44d", word="yes", correct=right,
        feedback="Yes! The robot got it right." if right else f"No, {letters_} does not make {a} then {b}.",
        distractor="" if right else dx.WRONG_SOUND,
    )  # fmt: skip
    no = Option(
        id="no", picture="\U0001f44e", word="no", correct=not right,
        feedback=f"Yes! The robot got it wrong. {letters_} makes {a} then {sound_token(second)}." if not right else f"Not quite, the robot got it right, {letters_} makes {a} then {b}.",
        distractor=dx.RANDOM if right else "",
    )  # fmt: skip
    return Body(
        prompt=f"Is the robot right about {letters_}?",
        say=f"The robot says these letters make the two sounds {a} then {b}. Is the robot right?",
        hear=f"{a} {b}",
        show=letters_,
        options=[yes, no],
        answer="yes" if right else "no",
    )


# --- Letter names and the alphabet (the Phase 1 neighbours of Letters and Sounds, `literacy.letters.*`) ---------------
# A letter's name is not its sound: the name is what a grown-up says to spell, the sound is what it does in a word.
# Both rounds say only the name (written alone before a full stop so the voice reads "a" as "ay", as Same letter does).

ALPHABET = "abcdefghijklmnopqrstuvwxyz"
NAME_SMALL, NAME_CAPITAL, NAME_LOOKS = (
    0,
    1,
    2,
)  # `top` for Letter name: small letters; capitals; letters that look alike
_LOOKALIKE_SETS = ("bdpq", "mnw", "uv", "ij", "ceo", "ft", "hn", "gq", "ky")


def _like(letter: str) -> list[str]:
    return sorted({c for s in _LOOKALIKE_SETS if letter in s for c in s} - {letter})


def letter_name(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """The letter's name is said and the learner taps the letter (`literacy.letters.names`). From the second step the
    answers are capitals, and from the third the wrong ones are the letters that look like it (b for d)."""
    top = NAME_SMALL if top is None else top
    letter = rng.choice(ALPHABET)
    capitals = top >= NAME_CAPITAL
    preferred = [(c, dx.CONFUSABLE_GRAPHEME) for c in _like(letter)] if top >= NAME_LOOKS else []
    wrong = dx.fill(rng, min(choices, MOST) - 1, preferred, sorted(ALPHABET), {letter})
    chosen = [(letter, ""), *wrong]
    rng.shuffle(chosen)
    return Body(
        prompt="Listen, then tap the letter.",
        say=f"Find the letter {letter}. Tap the letter {letter}.",
        show="\U0001f50a",  # speaker
        options=[
            Option(
                id=f"n_{c}", picture=c.upper() if capitals else c, word=c.upper() if capitals else c, correct=c == letter,
                feedback=f"Yes! That's {c}." if c == letter else f"No, that's {c}.",
                distractor=why,
            )
            for c, why in chosen
        ],
        answer=f"n_{letter}",
    )  # fmt: skip


ALPHA_AFTER, ALPHA_BEFORE, ALPHA_BETWEEN = 0, 1, 2  # `top` for Next letter: after; before; the gap in the middle


def next_letter(rng: random.Random, choices: int, top: int | None = None) -> Body:
    """A run of the alphabet with one letter missing and the learner taps it (`literacy.letters.alphabet_order`): the
    one after, the one before, then the one in the gap. The wrong answers are the letters one or two places away, so the
    order is the cue and not the shape."""
    top = ALPHA_AFTER if top is None else top
    kind = rng.choice((ALPHA_AFTER, ALPHA_BEFORE, ALPHA_BETWEEN)[: top + 1])
    i = rng.randrange(1, 24)  # a letter with a neighbour each side
    answer = ALPHABET[i + 1] if kind == ALPHA_AFTER else ALPHABET[i - 1] if kind == ALPHA_BEFORE else ALPHABET[i]
    run = {ALPHA_AFTER: f"{ALPHABET[i - 1]} {ALPHABET[i]} _", ALPHA_BEFORE: f"_ {ALPHABET[i]} {ALPHABET[i + 1]}",
           ALPHA_BETWEEN: f"{ALPHABET[i - 1]} _ {ALPHABET[i + 1]}"}[kind]  # fmt: skip
    ask = {ALPHA_AFTER: "Which letter comes next?", ALPHA_BEFORE: "Which letter comes first?",
           ALPHA_BETWEEN: "Which letter is in the middle?"}[kind]  # fmt: skip
    k = ALPHABET.index(answer)
    taken: set[str] = {answer, *run.split()}  # a letter already shown is no answer to "which comes next"
    near = [ALPHABET[j] for d in (1, 2, 3) for j in (k - d, k + d) if 0 <= j < 26 and ALPHABET[j] not in taken]
    wrong = dx.fill(rng, min(choices, MOST) - 1, [(c, dx.NEAR_IN_ORDER) for c in near[:4]], sorted(ALPHABET), taken)
    chosen = [(answer, ""), *wrong]
    rng.shuffle(chosen)
    return Body(
        prompt=ask,
        say=f"{ask} " + " ".join(f"{c}." if c != "_" else "what?" for c in run.split()),
        show=run,
        options=[
            Option(
                id=f"a_{c}", picture=c, word=c, correct=c == answer,
                feedback=f"Yes! {c}." if c == answer else f"No, that's {c}.",
                distractor=why,
            )
            for c, why in chosen
        ],
        answer=f"a_{answer}",
    )  # fmt: skip


def robot_alphabet(rng: random.Random, choices: int) -> Body:
    """Alphabet order the other way round: a robot says which letter comes after another, right or one place out."""
    i = rng.randrange(0, 25)
    right = rng.random() < 0.5
    said = ALPHABET[i + 1] if right else ALPHABET[min(25, max(0, i + rng.choice((-1, 2))))]
    if said == ALPHABET[i + 1]:
        right = True
    after, then = ALPHABET[i], ALPHABET[i + 1]
    del choices  # always two: yes and no
    return Body(
        prompt=f"Is the robot right about {after}?",
        say=f"The robot says that after {after}. comes {said}. Is the robot right?",
        show=f"{after} {said}",
        options=[
            Option(
                id="yes", picture="\U0001f44d", word="yes", correct=right,
                feedback="Yes! The robot got it right." if right else f"No, after {after} comes {then}.",
                distractor="" if right else dx.NEAR_IN_ORDER,
            ),
            Option(
                id="no", picture="\U0001f44e", word="no", correct=not right,
                feedback=f"Yes! The robot got it wrong. After {after} comes {then}." if not right
                else f"Not quite, the robot got it right, {then} comes after {after}.",
                distractor=dx.RANDOM if right else "",
            ),
        ],
        answer="yes" if right else "no",
    )  # fmt: skip


def robot_letter_name(rng: random.Random, choices: int) -> Body:
    """Letter name the other way round: a letter is shown and a robot says a name, right or a look-alike's."""
    letter = rng.choice(ALPHABET)
    right = rng.random() < 0.5
    said = letter if right else rng.choice(_like(letter) or [c for c in ALPHABET if c != letter])
    del choices  # always two: yes and no
    return Body(
        prompt="Is the robot right about this letter?",
        say=f"The robot says this letter is called {said}. Is the robot right?",
        show=letter,
        options=[
            Option(
                id="yes", picture="\U0001f44d", word="yes", correct=right,
                feedback="Yes! The robot got it right." if right else f"No, this letter is {letter}.",
                distractor="" if right else dx.CONFUSABLE_GRAPHEME,
            ),
            Option(
                id="no", picture="\U0001f44e", word="no", correct=not right,
                feedback=f"Yes! The robot got it wrong. This is {letter}." if not right
                else f"Not quite, the robot got it right, this is {letter}.",
                distractor=dx.RANDOM if right else "",
            ),
        ],
        answer="yes" if right else "no",
    )  # fmt: skip

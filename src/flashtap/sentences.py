"""Sentences for the words: a short sentence that uses a word, said before Hear and find asks for it.

The owner asked (2026-12-08) for strata-models' language model to write sentences that use the target words, so a word
is heard in a context and not alone. They are said in front of the question: "The bear is very sleepy. Find the bear."
and are the only thing the model adds to the round.

- **Why in a pack, not a store beside the clips** like the talk lines (`talk.py`): a round must rebuild from its seed
  and the pack versions it records, and a pool that grows between two reads would give another round for the same
  seed. So `flashtap words sentences` writes `packs/sentences.toml` and raises its version; a later run adds sentences
  for words with too few and leaves the rest alone.
- **Checking** (`check`): a sentence is kept only if it is short, plain letters, ends with a full stop, says the word,
  and says **no other word of the lexicon**: another picture word in the sentence could be one of the tiles, and would
  give the answer away or put two right answers on the screen. The check runs again on every pack read.
- **Writing** (`write`): the write role through one call for a batch of words with a JSON schema, as `talk.write` does;
  the learner's name is never involved. Asked at high priority: a person is waiting on the command, and a lower one
  sends a Claude model's calls through its batch queue, minutes each.
"""

import re
import tomllib
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from flashtap import talk

PER_WORD = 3  # sentences a word aims for: a round picks one by seed, so the same word is not always said the same way
BATCH = 12  # words per call
# 36 sentences as JSON overran the service's default answer length, losing the batch (seen on the first run).
MAX_TOKENS = 4000
MAX_WORDS = 10
# What a sentence for a young learner does not say: harm, fear, death and the like (a person reads the pack before it is
# adopted; this is the net under that).
_UNSUITABLE = frozenset(
    {
        "dead",
        "die",
        "dies",
        "died",
        "death",
        "kill",
        "kills",
        "killed",
        "hurt",
        "hurts",
        "blood",
        "fight",
        "fights",
        "fighting",
        "gun",
        "guns",
        "knife",
        "angry",
        "hate",
        "hates",
        "scary",
        "scared",
        "afraid",
        "cry",
        "cries",
        "cried",
        "crying",
        "sad",
        "stupid",
        "silly",
        "dumb",
        "ugly",
        "bad",
        "naughty",
        "alone",
        "lost",
    }
)
_ALLOWED = re.compile(r"^[A-Za-z][A-Za-z ,'’-]*\.$")


def check(word: str, many: str, text: str, others: Iterable[str]) -> str | None:
    """Why `text` cannot be said before "Find the <word>.", or None when it can. `others` are every other word of the
    lexicon (singular and plural); one that is part of `word` itself ("car" in "police car") is not counted."""
    s = text.strip()
    if not _ALLOWED.match(s):
        return "not plain letters and commas ending with one full stop (numbers or a question would say too much)"
    tokens = re.findall(r"[a-z]+(?:['’-][a-z]+)*", re.sub(r"['’]s\b", "", s.lower()))  # "the cat's purr" says cat
    if len(tokens) > MAX_WORDS:
        return f"more than {MAX_WORDS} words"
    padded = f" {' '.join(tokens)} "
    if not any(f" {w} " in padded for w in (word, many)):
        return f"does not say {word!r}"
    # The target's own phrase is not another word, but a word inside it standing alone is: "The car is by the police
    # car." says "car" as a picture word of its own.
    rest = padded
    for t in sorted({word, many}, key=len, reverse=True):
        rest = re.sub(rf"(?<= ){re.escape(t)}(?= )", "", rest)
    rest = f" {rest.strip()} "
    for o in others:
        if o not in (word, many) and f" {o} " in rest:
            return f"says another picture word, {o!r}"
    hit = next((t for t in tokens if t in _UNSUITABLE), None)
    return f"the word {hit!r}" if hit else None


SYSTEM = (
    "You write short sentences spoken aloud by a calm, warm British voice in a picture game for early learners, who"
    " hear a word and tap its picture. British English. Each sentence is one plain statement of at most"
    f" {MAX_WORDS} words that uses the given word naturally, so its meaning is clear from what is said about it, in"
    " words a young learner knows. No names, numbers, questions, emoji or slang. Do not use any other thing that could"
    " be pictured as a noun, such as animals, food, vehicles, clothes or furniture, besides the given word: a word like"
    " 'garden', 'day', 'morning' or 'water' is fine. Each sentence ends with a full stop."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"word": {"type": "string"}, "text": {"type": "string"}},
                "required": ["word", "text"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["sentences"],
    "additionalProperties": False,
}


class Item(BaseModel):
    word: str
    text: str


class Answer(BaseModel):
    sentences: list[Item]


class Wrote(BaseModel):
    added: dict[str, int] = {}
    refused: list[str] = []
    failed: dict[str, str] = {}  # first word of a batch -> why


def prompt_for(batch: Mapping[str, tuple[str, int]], kinds: Mapping[str, str] | None = None) -> str:
    """`batch` maps a word to (how it is said, how many more sentences it needs). `kinds` says what the picture of a
    word is one of: told nothing, the model wrote about a cricket bat for the picture of the animal."""
    told = kinds or {}
    asks = "; ".join(
        f"{need} for {word!r}" + (f" (in {told[word]})" if word in told else "") for word, (_, need) in batch.items()
    )
    return f"Write sentences, {asks}. Answer with each in `sentences` as its word and text, the word exactly as given."


def write(
    existing: Mapping[str, list[str]],
    words: Mapping[str, tuple[str, str]],
    others: Iterable[str],
    *,
    ask: talk.Ask = talk.ask_default,
    per_word: int = PER_WORD,
    kinds: Mapping[str, str] | None = None,
    say: Callable[[str], None] = lambda _: None,
) -> tuple[dict[str, list[str]], Wrote]:
    """`existing` plus new sentences for each word in `words` (id -> (word, plural)) that has fewer than `per_word`.
    Returns the whole table and what happened; a batch the model answers badly keeps what passed."""
    out = {k: list(v) for k, v in existing.items()}
    wrote = Wrote()
    others = list(others)
    todo = [(i, w, p) for i, (w, p) in words.items() if len(out.get(i, [])) < per_word]
    for start in range(0, len(todo), BATCH):
        chunk = todo[start : start + BATCH]
        batch = {w: (p, per_word - len(out.get(i, []))) for i, w, p in chunk}
        try:
            params = {"system": SYSTEM, "schema": SCHEMA, "max_tokens": MAX_TOKENS, "priority": "high"}
            got = Answer.model_validate(ask(prompt_for(batch, kinds), params).get("json"))
        except Exception as e:  # a batch failing (the service away, a refused call) must not lose the rest
            wrote.failed[chunk[0][1]] = str(e) or type(e).__name__
            say(f"FAILED {chunk[0][1]}: {wrote.failed[chunk[0][1]]}")
            continue
        for i, w, p in chunk:
            pool = out.setdefault(i, [])
            for item in got.sentences:
                if item.word != w or len(pool) >= per_word:
                    continue
                text = " ".join(item.text.split())
                why = check(w, p, text, others) or ("said already" if text in pool else None)
                if why:
                    wrote.refused.append(f"{w}: {text}: {why}")
                    continue
                pool.append(text)
                wrote.added[w] = wrote.added.get(w, 0) + 1
        say(f"wrote for {', '.join(w for _, w, _ in chunk)}")
    return out, wrote


def render(table: Mapping[str, list[str]], version: int) -> str:
    """The pack file: `sentences.toml`, words in order, one sentence per row."""
    rows = [f'  {{ word = "{i}", text = "{t.replace(chr(34), chr(39))}" }},' for i in sorted(table) for t in table[i]]
    return (
        "# Sentences that use a word, said before Hear and find asks for it (src/flashtap/sentences.py).\n"
        "# Written by `flashtap words sentences` (strata-models, role write); each is checked on every read.\n"
        "# Raise `version` with every change: a round records it, and only the current one rebuilds.\n\n"
        f'pack = "words.sentences"\nversion = {version}\ntitle = "Sentences for words"\nstatus = "draft"\n\n'
        "sentences = [\n" + "\n".join(rows) + "\n]\n"
        if rows
        else f'pack = "words.sentences"\nversion = {version}\ntitle = "Sentences for words"\nstatus = "draft"\n'
    )


def read(path: Path) -> tuple[dict[str, list[str]], int]:
    """The sentences already in a pack file and its version (none, 1: no file yet)."""
    if not path.exists():
        return {}, 1
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    table: dict[str, list[str]] = {}
    for row in data.get("sentences", []):
        table.setdefault(row["word"], []).append(row["text"])
    return table, int(data.get("version", 1))

"""Story requirements from gaps (script), then a spec-writer call for the creative part only (LLM), then a spec the existing writer takes.

  specgen.py plan  [-k N]            print the N most needed requirements (deterministic; no model)
  specgen.py make  [-k N] [-o DIR]   plan, ask the spec writer for each, validate, write DIR/<id>.json
  specgen.py repair [-o DIR]         shorten the key facts that are longer than their spec's sentence limit, in every spec file of DIR
                                     (-o is the directory of existing specs here; each rewritten file keeps its first original as .json.orig)

The script owns: which slot is short of stories (subject, hook, band, level), the structure each story must carry
(relations the round kinds need), limits, the reading level, item types, British English and fictional-only rules,
the characters and settings that must be new. The model owns only: the premise (3 to 5 plain sentences), the key facts
with required words, and the question mix wording. Code checks the answer and refuses a spec that breaks the rules."""

import argparse
import json
import pathlib
import random
import re

import make_specs_lib as L  # LEVELS, BASE, CLOSE and clauses shared with the hand-written briefs

OUT_DEFAULT = pathlib.Path("specs-gen")  # run from a scratch directory; specs are written here unless -o says otherwise

# (subject, hook, skill id, band, level, structure clauses the story must carry, round kinds it should feed)
HOOKS = [
    (
        "maths",
        "counting objects up to 10",
        "maths.count.within10",
        L.B3,
        "R",
        ["count", "where"],
        ("count", "compare", "scene"),
    ),
    ("maths", "more and fewer", "maths.compare.number", L.B3, "R", ["count"], ("compare", "count")),
    ("maths", "adding two groups", "maths.add.within10", L.B3, "R", ["count", "cause"], ("count", "cause")),
    ("maths", "take away", "maths.subtract.within10", L.B3, "R", ["count", "cause"], ("count", "cause")),
    ("maths", "sharing equally (halving)", "maths.share.equal", L.B4, "1", ["count", "where"], ("count", "scene")),
    (
        "maths",
        "coins in a shop (1p, 2p, 5p, 10p)",
        "maths.money.coins",
        L.B5,
        "1",
        ["count", "cause"],
        ("count", "cause"),
    ),
    ("maths", "o'clock times in a day", "maths.time.oclock", L.B6, "1", ["order4"], ("order", "first")),
    (
        "maths",
        "long, short and heavy, light",
        "maths.measure.length",
        L.B4,
        "1",
        ["count", "cause"],
        ("compare", "cause"),
    ),
    ("maths", "naming shapes", "maths.shape.2d", L.B4, "R", ["where", "cause"], ("scene", "cause")),
    ("maths", "first, second, third (ordinals)", "maths.order.ordinal", L.B3, "R", ["order4"], ("order", "first")),
    ("science", "floating and sinking", "science.materials.float", L.B4, "1", ["where", "cause"], ("cause", "scene")),
    ("science", "melting and freezing", "science.materials.melt", L.B4, "1", ["where", "cause"], ("cause", "order")),
    (
        "science",
        "what plants need",
        "science.plants.needs",
        L.B4,
        "1",
        ["where", "count", "cause"],
        ("cause", "compare"),
    ),
    ("science", "life cycles", "science.living.lifecycle", L.B4, "1", ["order4", "cause"], ("order", "cause")),
    (
        "science",
        "waterproof and absorbent materials",
        "science.materials.waterproof",
        L.B4,
        "1",
        ["where", "cause"],
        ("cause", "scene"),
    ),
    ("science", "seasons and weather", "science.weather.seasons", L.B4, "1", ["where", "cause"], ("cause", "scene")),
    (
        "science",
        "push and pull, fast and slow",
        "science.forces.pushpull",
        L.B4,
        "1",
        ["cause", "where"],
        ("cause", "scene"),
    ),
    ("science", "light and dark, shadows", "science.light.shadow", L.B4, "2", ["cause", "where"], ("cause", "scene")),
    ("science", "living and not living", "science.living.sort", L.B3, "R", ["where", "count"], ("scene", "compare")),
    ("humanities", "jobs people do", "humanities.people.jobs", L.B4, "1", ["where", "cause"], ("who", "cause")),
    ("humanities", "then and now", "humanities.time.thennow", L.B4, "1", ["cause", "order4"], ("cause", "order")),
    ("humanities", "a journey on a map", "humanities.place.route", L.B4, "1", ["route", "where"], ("route", "scene")),
    (
        "humanities",
        "homes and places near us",
        "humanities.place.near",
        L.B3,
        "R",
        ["where", "count"],
        ("scene", "count"),
    ),
    ("psed", "taking turns and sharing", "psed.fairness.turns", L.B3, "R", ["cause"], ("cause", "who")),
    ("psed", "feelings and kindness", "psed.feelings.kind", L.B4, "1", ["cause", "feeling"], ("cause", "feelings")),
    (
        "english",
        "a problem and how it is solved",
        "language.listening.story",
        L.B5,
        "1",
        ["where", "cause"],
        ("cause", "scene"),
    ),
    (
        "english",
        "a longer story with a turning point",
        "language.listening.story",
        L.B5,
        "2",
        ["where", "cause", "order4"],
        ("cause", "order", "scene"),
    ),
]
CLAUSE = {
    "where": "at least two different things placed in, on, under or beside different places (for a 'where was it' question)",
    "count": "at least two different things counted, with different totals, said as numbers ('two eggs', 'three socks')",
    "cause": "at least two clear cause-and-effect pairs with different causes and different effects, each said with 'because' or 'so'",
    "order4": "four events in a clear time order, each in its own sentence, with a sequence word (first, then, next, at last)",
    "route": "a journey through at least three different places, each reached in turn and named",
    "feeling": "a character's feeling named in a sentence, with the reason for it stated outright",
}
SPECIES = [
    "fox",
    "hen",
    "duck",
    "mouse",
    "hedgehog",
    "owl",
    "frog",
    "rabbit",
    "pig",
    "bear",
    "squirrel",
    "goat",
    "badger",
    "snail",
    "tortoise",
    "otter",
    "robin",
    "mole",
    "sheep",
    "goose",
    "cat",
    "dog",
    "crow",
    "newt",
    "bee",
    "deer",
]
PLACES = [
    "a barn",
    "a pond",
    "a hill",
    "a kitchen",
    "a shop",
    "a garden",
    "a wood",
    "a farm",
    "a school hall",
    "a beach",
    "a market",
    "a library",
    "a lane",
    "a station",
    "a park",
    "a river bank",
    "a workshop",
    "an attic",
    "a bakery",
    "a field",
]
TARGET = 3  # stories wanted per (subject, hook, level)


def names_in(text):
    """Character names in a text: a capitalised word that is not just the start of a sentence, or one introduced as 'Pip the mole'."""
    out = set()
    for m in re.finditer(r"\b[A-Z][a-z]{2,}\b", text):
        start = text[: m.start()].rstrip()
        sentence_start = not start or start[-1] in ".!?:\"'"
        if not sentence_start or re.match(r" the [a-z]+", text[m.end() :]):
            out.add(m.group())
    return out


def has_word(text, word):
    """Whether `word` (a whole word or the stem of one, as 'swims' for 'swimming') is said in `text`."""
    base = re.sub(r"(ing|ed|es|s)$", "", word.lower()) if len(word) > 4 else word.lower()
    last = re.escape(base[-1:])  # swim -> swimming
    return re.search(rf"\b{re.escape(base)}{last}?(?:s|es|ed|d|ing|ly|er)?\b", text.lower()) is not None


def have(rows):
    """rows: (id, status, spec) of every story not retired -> Counter of (hook, level) and the names used."""
    from collections import Counter

    c, names = Counter(), set()
    for _sid, status, spec in rows:
        if status == "retired":
            continue
        for sk in spec.get("_skills") or []:
            c[sk] += 1
        brief = spec.get("brief", "")
        names |= names_in(brief)
    return c, names


def plan(rows, k, seed=0):
    rnd = random.Random(seed)  # noqa: S311 (a choice of stories, not security)
    c, names = have(rows)
    short = sorted(HOOKS, key=lambda h: (c[h[2]], rnd.random()))
    out = []
    for subject, hook, skill, band, level, struct, kinds in short:
        if c[skill] >= TARGET or len(out) >= k:
            continue
        c[skill] += 1  # counted now: a skill that two hooks share must not go past the target
        n = c[skill]
        out.append(
            {
                "id": re.sub(r"[^a-z0-9]+", "-", hook.lower()).strip("-")[:28] + f"-{level}{n}-v2",
                "subject": subject,
                "hook": hook,
                "skill": skill,
                "band": band,
                "level": level,
                "structure": struct,
                "kinds": kinds,
                "species": rnd.sample(SPECIES, 2),
                "place": rnd.choice(PLACES),
                "avoid_names": sorted(names),
                "have": n - 1,
            }
        )
    return out


ASK = """You design the idea for one short read-aloud story for children (England, listening only). A fixed process will write it, check it and turn it into learning-game rounds, so you only supply the creative part and must follow the rules.
Requirement (fixed by a script, do not change it):
- subject: %(subject)s; teach or exercise this, woven into the story so it is natural: %(hook)s
- reading level: %(lv)s
- the story must carry, stated outright in plain sentences: %(clauses)s
- use these animals as the characters (fictional, each named): %(species)s; setting: %(place)s
- names already used by other stories, do not reuse: %(avoid)s
Return JSON only: {"brief": 3 to 5 plain sentences, the premise with the exact events, numbers and places, in time order; "key_facts": 4 to 5 items {"text": one short sentence stating the fact, within the reading level's sentence word limit, "must_say": 1 to 2 lowercase words or stems that story sentence must contain}; "question_mix": one line, e.g. "5 questions: detail, cause, gap, order, sequence of 3 cards", naming a question for each clause above}.
Rules: all facts must be true in the real world; numbers and sums must be exactly right; nothing frightening, unkind or unresolved; no real people, brands, places or children; no ages or names of children; British English; make it fresh and charming, not a copy of a well-known tale."""
SCHEMA = {
    "type": "object",
    "required": ["brief", "key_facts", "question_mix"],
    "properties": {
        "brief": {"type": "string"},
        "question_mix": {"type": "string"},
        "key_facts": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["text", "must_say"],
                "properties": {"text": {"type": "string"}, "must_say": {"type": "array", "items": {"type": "string"}}},
            },
        },
    },
}


def build(req, got):
    """The full spec, from the script's requirement and the model's creative part; ValueError names what is wrong."""
    brief, facts = str(got["brief"]).strip(), got["key_facts"]
    if not 3 <= len(facts) <= 6:
        raise ValueError("key facts must be 3 to 6")
    low = brief.lower()
    for f in facts:
        if not f["must_say"] or not all(isinstance(w, str) and w.strip() for w in f["must_say"]):
            raise ValueError("a key fact has no required words")
    for f in facts:
        missing = [w for w in f["must_say"] if not has_word(brief, w)]
        if missing:
            raise ValueError(f"the brief never says {', '.join(missing)}, which a key fact requires")
    cap = L.LEVELS[req["level"]][1]["max_words_per_sentence"]
    for f in facts:  # a key fact is stated outright in one sentence, so it must fit the sentence limit
        if len(str(f["text"]).split()) > cap:
            raise ValueError(f"key fact over the {cap}-word sentence limit: {f['text']}")
    if re.search(r"\b(\d+ ?years?|aged? \d+|year \d)\b", low):
        raise ValueError("the brief names an age")
    if names_in(brief) & set(req["avoid_names"]):
        raise ValueError("reuses a name")
    lv, lim, tgt = L.LEVELS[req["level"]]
    clauses = "; ".join(f"({i}) {CLAUSE[s]}" for i, s in enumerate(req["structure"], 1))
    spec = dict(L.BASE)
    spec["brief"] = brief + " Make the story carry, stated outright in plain sentences: " + clauses + "." + L.CLOSE
    spec["key_facts"] = [
        {"id": f"k{i}", "must_say": [w.lower() for w in f["must_say"]], "text": f["text"]}
        for i, f in enumerate(facts, 1)
    ]
    hint = str(got["question_mix"]).strip()
    spec["question_mix"] = (
        "5 or 6 questions: at least one detail, one gap, one order question (which happened first), one sequence (3 or 4 cards) and one cause question; ideas from the designer: "
        + hint
    )
    spec["limits"], spec["reading_level"] = lim, lv
    spec["required_skills"] = ["cause" if req["subject"] != "english" else "inference"]
    spec["_word_score_target"] = tgt
    spec.update(
        _subject=req["subject"],
        _hook=req["hook"],
        _skills=[req["skill"]],
        _rounds=list(req["kinds"]),
        _band=req["band"],
        _generated=True,
    )
    return spec


def make(req):
    from strata_python.clients import models as m

    lv = L.LEVELS[req["level"]][0]
    prompt = ASK % {
        "subject": req["subject"],
        "hook": req["hook"],
        "lv": lv,
        "clauses": "; ".join(CLAUSE[s] for s in req["structure"]),
        "species": ", ".join(req["species"]),
        "place": req["place"],
        "avoid": ", ".join(req["avoid_names"]) or "none",
    }
    last, ask = None, prompt
    for _ in range(3):
        r = m.ask(
            ask,
            "flashtap",
            role="text",
            model="free:muse-ember-1.1-api",
            priority="low",
            schema=SCHEMA,
            max_tokens=900,
            temperature=0.9,
        )
        try:
            return build(req, r.get("json") or json.loads(r["text"]))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            last = e
            ask = (
                prompt + f"\nYour last answer was refused: {e}. Fix exactly that and answer again."
            )  # feed the refusal back
    raise ValueError(f"{req['id']}: {last}")


def over_limit(spec):
    """Key facts longer than the spec's own words-per-sentence limit (a fact is stated unchanged in one sentence, so these cannot be met)."""
    cap = spec["limits"]["max_words_per_sentence"]
    return [f for f in spec["key_facts"] if len(str(f["text"]).split()) > cap]


SHORTEN = """Rewrite each sentence below so it has at most %(cap)d words, keeping its meaning, its names and numbers, and every word listed in must_say (as written or with the same stem). Each must be one complete, natural sentence with a subject and a verb and a full stop (no semicolons, no note-style fragments, no dropped small words like 'the' or 'in'); drop detail rather than grammar, e.g. keep one idea, and shorten names to the first name only.
Return JSON only: {"facts": [{"id": same id, "text": the shorter sentence}]}.
%(items)s"""
SHORT_SCHEMA = {
    "type": "object",
    "required": ["facts"],
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "text"],
                "properties": {"id": {"type": "string"}, "text": {"type": "string"}},
            },
        }
    },
}


def refusal(text, cap, must_say):
    """Why a rewritten key fact is not taken, or an empty string when it is."""
    if not text:
        return "no sentence was given"
    if len(text.split()) > cap:
        return f"{len(text.split())} words; at most {cap}"
    if not text.endswith(".") or ";" in text:
        return "it must be one complete sentence ending with a full stop, with no semicolon"
    missing = [w for w in must_say if not has_word(text, w)]
    if missing:
        return f"it must say {', '.join(missing)}"
    return ""


def repair(spec, tries=3):
    """Shorten the over-long key facts of a spec in place; ValueError if they still do not fit."""
    from strata_python.clients import models as m

    cap = spec["limits"]["max_words_per_sentence"]
    err = ""
    for _ in range(tries):
        bad = over_limit(spec)
        if not bad:
            return spec
        items = "\n".join(json.dumps({"id": f["id"], "text": f["text"], "must_say": f["must_say"]}) for f in bad)
        r = m.ask(
            SHORTEN % {"cap": cap, "items": items} + err,
            "flashtap",
            role="text",
            model="free:muse-ember-1.1-api",
            priority="low",
            schema=SHORT_SCHEMA,
            max_tokens=700,
            temperature=0.3,
        )
        got = {str(f["id"]): str(f["text"]).strip() for f in (r.get("json") or json.loads(r["text"]))["facts"]}
        why = []
        for f in bad:
            t = got.get(f["id"], "")
            reason = refusal(t, cap, f["must_say"])
            if reason:
                why.append(f"{f['id']}: {reason}")
            else:
                f["text"] = t
        err = "\nYour last answer was refused: " + "; ".join(why) + "." if why else ""
    if over_limit(spec):
        raise ValueError(f"still over {cap} words: " + "; ".join(f["id"] for f in over_limit(spec)))
    return spec


def repair_dir(directory):
    """Shorten the over-long key facts of every spec file in `directory` (a file within its limits is left alone, one that cannot be
    fixed is reported and left as it is; the first original of a rewritten file stays as .json.orig). Returns a line per file touched."""
    lines = []
    for p in sorted(directory.glob("*.json")):
        spec = json.loads(p.read_text(encoding="utf-8"))
        if not over_limit(spec):
            continue
        n = len(over_limit(spec))
        try:
            fixed = repair(spec)
        except Exception as e:
            lines.append(f"FAILED {p.name} {e}")
            continue
        orig = p.with_suffix(".json.orig")
        if not orig.exists():
            orig.write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        p.write_text(json.dumps(fixed, indent=1, ensure_ascii=False), encoding="utf-8")
        lines.append(f"repaired {p.name} {n}")
    return lines


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "make", "repair"])
    ap.add_argument("-k", type=int, default=10)
    ap.add_argument("-o", default=str(OUT_DEFAULT))
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if a.cmd == "repair":
        for line in repair_dir(pathlib.Path(a.o)):
            print(line)
        raise SystemExit
    from flashtap import stories
    from flashtap.learners import db

    st = stories.store(db.open_engine())
    rows = [(s.id, s.status, s.spec) for s in st.find()]
    reqs = plan(rows, a.k, a.seed)
    if a.cmd == "plan":
        for r in reqs:
            print(r["id"], r["subject"], r["hook"], r["level"], r["structure"], "have", r["have"])
    else:
        out = pathlib.Path(a.o)
        out.mkdir(parents=True, exist_ok=True)
        for r in reqs:
            try:
                (out / f"{r['id']}.json").write_text(
                    json.dumps(make(r), indent=1, ensure_ascii=False), encoding="utf-8"
                )
                print("made", r["id"])
            except Exception as e:
                print("FAILED", e)

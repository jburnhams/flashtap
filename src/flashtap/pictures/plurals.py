"""Plural checks for the picture catalogue: each check is a stage, and a name's plural is accepted when models agree.

Why: the catalogue's plurals were made by a rule and no teacher has read them. Models are a second and third opinion,
never the last word. A row is accepted only when at least `min_agree` models give the same answer, so one model's
guess never lands in the catalogue on its own. Stages run in order; a row that an earlier stage accepts is not asked
again. Adding a check means adding a `Stage` here; the runner in tools/run_plural_checks.py needs no change.

Answers live per row under `answers`, keyed by stage then model. Rows written by the first check (before stages
existed) are read by `migrate_legacy` so nothing already asked is asked again.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any, cast

Row = dict[str, Any]  # a row of plural_checks.json, as JSON gives it


def stage_answers(row: Row, stage: Stage) -> dict[str, dict[str, Any]]:
    """The row's stored answers for one stage, keyed by model. Empty when the stage has not been asked."""
    by_stage = cast("dict[str, dict[str, dict[str, Any]]]", row.get("answers") or {})
    return by_stage.get(stage.name, {})


KINDS = ("noun", "not_a_noun", "unknown")

# Stages whose answer is about the name as written ("bowling", "ten o'clock"). The picture stage asks what is drawn
# instead: its plural is for the object in the picture, which may not be the name.
NAME_BASIS = "name"
OBJECT_BASIS = "object"


def norm(text: str) -> str:
    """Case, surrounding space and which apostrophe is typed do not count: a curly and a straight one agree."""
    return text.replace(chr(0x2019), "'").replace(chr(0x2018), "'").strip().lower()


@dataclass(frozen=True)
class Answer:
    kind: str  # one of KINDS
    plural: str = ""  # the plural when kind is "noun", else ""
    noun: str = ""  # what the model named, for a picture check; "" for a name check

    def key(self) -> tuple[str, str]:
        """What two answers must share to agree: the kind, and for a noun the plural."""
        return (self.kind, norm(self.plural) if self.kind == "noun" else "")

    def as_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "plural": self.plural, "noun": self.noun}

    @staticmethod
    def from_dict(d: Mapping[str, Any]) -> Answer | None:
        """None for an answer that is not one of KINDS, or a noun with no plural (a failed, refused or empty call is
        not an answer)."""
        kind = d.get("kind")
        if kind not in KINDS or (kind == "noun" and not str(d.get("plural") or "").strip()):
            return None
        return Answer(kind=str(kind), plural=str(d.get("plural") or ""), noun=str(d.get("noun") or ""))


def agree(answers: Mapping[str, Answer | None], min_agree: int = 2) -> Answer | None:
    """The answer that at least `min_agree` models give alike, or None.

    A tie between two answers that each have enough support is no agreement: a person reads it.
    """
    groups: dict[tuple[str, str], list[Answer]] = {}
    for answer in answers.values():
        if answer is not None:
            groups.setdefault(answer.key(), []).append(answer)
    if not groups:
        return None
    counts = sorted(((len(v), k) for k, v in groups.items()), reverse=True)
    best_count, best_key = counts[0]
    if best_count < min_agree:
        return None
    if len(counts) > 1 and counts[1][0] == best_count:
        return None
    return groups[best_key][0]


@dataclass(frozen=True)
class Stage:
    """One check. `models` are the strata-models ids asked, in order; `kind` says whether the call sends the name
    ("text") or the picture ("vision"); `basis` says what the accepted plural is for."""

    name: str
    kind: str  # "text" or "vision"
    models: tuple[str, ...]
    basis: str  # NAME_BASIS or OBJECT_BASIS
    min_agree: int = 2


NAME_STAGE = Stage(
    name="name",
    kind="text",
    models=("claude-haiku-5-5-api", "qwen3.5-9b-vl", "gemini-3.5-flash-lite-api"),  # betterleaks:allow (model ids)
    basis=NAME_BASIS,
)
PICTURE_STAGE = Stage(
    name="picture",
    kind="vision",
    models=("qwen3.5-9b-vl", "gemma-4-12b-vl", "gemini-3.5-flash-lite-api"),
    basis=OBJECT_BASIS,
)
STAGES: tuple[Stage, ...] = (NAME_STAGE, PICTURE_STAGE)

# The first check's model ids, as its fields name them. Used only by migrate_legacy.
LEGACY_HAIKU = "claude-haiku-5-5-api"
LEGACY_QWEN = "qwen3.5-9b-vl"
LEGACY_GEMINI = "gemini-4-argon-api"


def migrate_legacy(row: Row) -> Row:
    """Return the row with an `answers` dict, filled from the fields the first check wrote. Idempotent."""
    if "answers" in row:
        return row
    answers: dict[str, dict[str, dict[str, str]]] = {}
    names: dict[str, dict[str, str]] = answers.setdefault(NAME_STAGE.name, {})
    if "model_kind" in row:
        names[LEGACY_HAIKU] = {"kind": row["model_kind"], "plural": row.get("model_plural", ""), "noun": ""}
    if "second_kind" in row:
        names[LEGACY_QWEN] = {"kind": row["second_kind"], "plural": row.get("second_plural", ""), "noun": ""}
    gemini: Mapping[str, Any] | None = row.get("gemini_text")
    if gemini is not None:
        names[LEGACY_GEMINI] = {"kind": gemini.get("kind", ""), "plural": gemini.get("plural", ""), "noun": ""}
    pictures: dict[str, dict[str, str]] = answers.setdefault(PICTURE_STAGE.name, {})
    objects = cast("dict[str, dict[str, Any]]", row.get("object") or {})
    for model, a in objects.items():
        pictures[model] = {"kind": a.get("kind", ""), "plural": a.get("plural", ""), "noun": a.get("noun", "")}
    return {**row, "answers": answers}


def stored_answers(row: Row, stage: Stage) -> dict[str, Answer | None]:
    """The row's answers for a stage, for the stage's models that have one, parsed."""
    stored = stage_answers(row, stage)
    return {m: Answer.from_dict(stored[m]) for m in stage.models if m in stored}


def decide(row: Row, stages: Iterable[Stage] = STAGES) -> Row:
    """Accept the row if a stage's models agree. Returns the row with `accepted`, `accepted_plural`, `accepted_kind`,
    `accepted_by` and `accepted_basis` set. A row already accepted is returned unchanged."""
    if row.get("accepted"):
        return row
    for stage in stages:
        parsed = stored_answers(row, stage)
        winner = agree(parsed, stage.min_agree)
        if winner is None:
            if any(parsed.get(m) is None for m in stage.models):
                break  # a call failed or was not made: a later stage must not settle the row before this one has
            continue
        backers = sorted(m for m, a in parsed.items() if a is not None and a.key() == winner.key())
        return {
            **row,
            "accepted": True,
            "accepted_plural": winner.plural if winner.kind == "noun" else "",
            "accepted_kind": winner.kind,
            "accepted_by": f"{stage.name}: {' + '.join(backers)}",
            "accepted_basis": stage.basis,
        }
    return row


def prefer(row: Row, stage: Stage) -> Row:
    """Let a stage's agreement replace an earlier acceptance: the picture's object beats the name's plural.

    Why: a name's plural is often a worse noun than the picture's (the picture of a game die is dice, not game dice).
    The name's acceptance is kept as `name_accepted_plural` so nothing is lost. A row with no agreement in this stage,
    or whose agreed answer is not a noun, is returned unchanged.
    """
    winner = agree(stored_answers(row, stage), stage.min_agree)
    if winner is None or winner.kind != "noun":
        return row
    if row.get("accepted_basis") == stage.basis and row.get("accepted_plural") == winner.plural:
        return row  # already preferred: a rerun changes nothing
    displaced = row.get("accepted_plural") if row.get("accepted_basis") != OBJECT_BASIS else None  # a name's only
    kept = row.get("name_accepted_plural") or displaced
    backers = sorted(m for m, a in stored_answers(row, stage).items() if a is not None and a.key() == winner.key())
    return {
        **row,
        "accepted": True,
        "accepted_plural": winner.plural,
        "accepted_kind": "noun",
        "accepted_by": f"{stage.name}: {' + '.join(backers)}",
        "accepted_basis": stage.basis,
        "name_accepted_plural": kept,
    }


def pending(rows: list[Row], stage: Stage, in_scope: Callable[[Row], bool] = lambda r: True) -> list[Row]:
    """Rows still to ask this stage: in scope, not yet accepted, and missing an answer from some model in the stage."""
    out: list[Row] = []
    for row in rows:
        if row.get("accepted") or not in_scope(row):
            continue
        stored = stored_answers(row, stage)
        if any(stored.get(m) is None for m in stage.models):
            out.append(row)
    return out


def record(row: Row, stage: Stage, model: str, answer: Answer) -> Row:
    """Return the row with this model's answer for the stage written. The input row is not changed. A noun with no
    plural is not written, so the model is asked again."""
    if Answer.from_dict(answer.as_dict()) is None:
        return row
    answers = {k: dict(v) for k, v in cast("dict[str, dict[str, dict[str, Any]]]", row.get("answers") or {}).items()}
    answers.setdefault(stage.name, {})[model] = answer.as_dict()
    return {**row, "answers": answers}


def align(rows: list[Row], pictures: Iterable[Mapping[str, Any]]) -> list[Row]:
    """The saved rows matched to today's catalogue, one for each picture.

    A row is kept only while its picture has the name it was asked about: answers and the owner's choices about one
    name say nothing about another. A picture with no such row (new, or renamed) starts with an empty one, and the row
    of a removed picture is dropped. Saved rows keep their order; new ones follow.
    """
    by_id = {str(p["id"]): p for p in pictures}
    kept = [r for r in rows if r["id"] in by_id and r.get("name") == by_id[r["id"]]["name"]]
    have = {r["id"] for r in kept}
    fresh: list[Row] = [
        {"id": i, "name": p["name"], "plural": p["title_plural"], "agrees": False, "answers": {}}
        for i, p in by_id.items()
        if i not in have
    ]
    return kept + fresh

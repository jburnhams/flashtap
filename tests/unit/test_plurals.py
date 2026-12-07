"""The plural stages' rules: when models agree, what a row records, and what is still asked. Pure logic, no models."""

from __future__ import annotations

from flashtap.pictures.plurals import (
    NAME_BASIS,
    NAME_STAGE,
    OBJECT_BASIS,
    PICTURE_STAGE,
    Answer,
    Stage,
    agree,
    decide,
    migrate_legacy,
    norm,
    pending,
    prefer,
    record,
)

NOUN_S = Answer(kind="noun", plural="jars")
NOUN_ES = Answer(kind="noun", plural="glasses")
NOT_NOUN = Answer(kind="not_a_noun")

TWO = Stage(name="t", kind="text", models=("a", "b", "c"), basis=NAME_BASIS, min_agree=2)


def test_norm_ignores_case_space_and_curly_apostrophes() -> None:
    assert norm(" Women’s ") == norm("women's")


def test_answers_agree_on_kind_and_plural_only() -> None:
    assert Answer(kind="noun", plural="Jars").key() == NOUN_S.key()
    assert Answer(kind="noun", plural="jars", noun="jar").key() == NOUN_S.key()
    assert Answer(kind="noun", plural="jar").key() != NOUN_S.key()
    assert Answer(kind="not_a_noun", plural="jars").key() == NOT_NOUN.key()


def test_agree_needs_min_agree_models_to_give_the_same_answer() -> None:
    assert agree({"a": NOUN_S, "b": NOUN_S}) == NOUN_S
    assert agree({"a": NOUN_S, "b": NOUN_ES}) is None
    assert agree({"a": NOUN_S}) is None


def test_agree_refuses_a_tie_between_two_answers() -> None:
    assert agree({"a": NOUN_S, "b": NOUN_S, "c": NOUN_ES, "d": NOUN_ES}, min_agree=2) is None


def test_agree_ignores_a_model_that_gave_no_answer() -> None:
    assert agree({"a": NOUN_S, "b": None, "c": NOUN_S}) == NOUN_S


def test_decide_accepts_on_agreement_and_names_the_models() -> None:
    row = {"id": "x", "answers": {"t": {"a": NOUN_S.as_dict(), "b": NOUN_S.as_dict()}}}
    got = decide(row, (TWO,))
    assert got["accepted"] is True
    assert got["accepted_plural"] == "jars"
    assert got["accepted_basis"] == NAME_BASIS
    assert "a" in got["accepted_by"]
    assert "b" in got["accepted_by"]


def test_decide_leaves_a_row_open_without_agreement() -> None:
    row = {"id": "x", "answers": {"t": {"a": NOUN_S.as_dict(), "b": NOUN_ES.as_dict()}}}
    got = decide(row, (TWO,))
    assert got.get("accepted") is None


def test_decide_moves_to_the_next_stage_when_one_does_not_agree() -> None:
    name_stage = Stage(name="name", kind="text", models=("a", "b"), basis=NAME_BASIS)
    picture_stage = Stage(name="picture", kind="vision", models=("a", "b"), basis=OBJECT_BASIS)
    row = {
        "id": "x",
        "answers": {
            "name": {"a": NOUN_S.as_dict(), "b": NOUN_ES.as_dict()},
            "picture": {"a": NOUN_ES.as_dict(), "b": NOUN_ES.as_dict()},
        },
    }
    got = decide(row, (name_stage, picture_stage))
    assert got["accepted_basis"] == OBJECT_BASIS
    assert got["accepted_plural"] == "glasses"


def test_decide_keeps_an_accepted_row_unchanged() -> None:
    row = {"id": "x", "accepted": True, "accepted_plural": "kept"}
    assert decide(row) is row


def test_pending_asks_only_rows_missing_an_answer_from_a_model() -> None:
    rows = [
        {
            "id": "done",
            "agrees": False,
            "answers": {"t": {"a": NOUN_S.as_dict(), "b": NOUN_S.as_dict(), "c": NOUN_S.as_dict()}},
        },
        {"id": "some", "agrees": False, "answers": {"t": {"a": NOUN_S.as_dict()}}},
        {"id": "none", "agrees": False},
        {"id": "accepted", "agrees": False, "accepted": True},
    ]
    got = [r["id"] for r in pending(rows, TWO)]
    assert got == ["some", "none"]


def test_pending_respects_the_scope_filter() -> None:
    rows = [{"id": "agrees", "agrees": True}, {"id": "dis", "agrees": False}]
    got = [r["id"] for r in pending(rows, TWO, lambda r: not r["agrees"])]
    assert got == ["dis"]


def test_record_adds_one_model_answer_and_leaves_the_row_otherwise_alone() -> None:
    row = {"id": "x", "agrees": False}
    got = record(row, TWO, "a", NOUN_S)
    assert got["answers"]["t"]["a"] == {"kind": "noun", "plural": "jars", "noun": ""}
    assert row == {"id": "x", "agrees": False}  # the input is not mutated


def test_migrate_legacy_reads_the_first_checks_fields_and_is_idempotent() -> None:
    legacy = {
        "id": "x",
        "name": "jar",
        "plural": "jars",
        "agrees": False,
        "model_kind": "noun",
        "model_plural": "jars",
        "second_kind": "noun",
        "second_plural": "glasses",
        "object": {"qwen3.5-9b-vl": {"kind": "noun", "noun": "jar", "plural": "jars"}},
    }
    once = migrate_legacy(legacy)
    assert once["answers"]["name"]["claude-haiku-5-5-api"]["plural"] == "jars"
    assert once["answers"]["name"]["qwen3.5-9b-vl"]["plural"] == "glasses"
    assert once["answers"]["picture"]["qwen3.5-9b-vl"]["noun"] == "jar"
    assert migrate_legacy(once) is once


def test_the_shipped_stages_ask_a_text_model_for_names_and_a_vision_model_for_pictures() -> None:
    assert NAME_STAGE.kind == "text"
    assert NAME_STAGE.basis == NAME_BASIS
    assert PICTURE_STAGE.kind == "vision"
    assert PICTURE_STAGE.basis == OBJECT_BASIS


def test_prefer_replaces_a_name_acceptance_with_the_object_and_keeps_the_name() -> None:
    row = {
        "id": "x",
        "plural": "game dice",
        "agrees": False,
        "accepted": True,
        "accepted_plural": "game dice",
        "accepted_basis": NAME_BASIS,
        "answers": {
            "picture": {
                "a": {"kind": "noun", "plural": "dice", "noun": "die"},
                "b": {"kind": "noun", "plural": "dice", "noun": "die"},
            }
        },
    }
    picture = Stage(name="picture", kind="vision", models=("a", "b"), basis=OBJECT_BASIS)
    got = prefer(row, picture)
    assert got["accepted_plural"] == "dice"
    assert got["accepted_basis"] == OBJECT_BASIS
    assert got["name_accepted_plural"] == "game dice"
    assert prefer(got, picture) == got  # a rerun changes nothing


def test_prefer_leaves_a_row_alone_without_agreement_in_the_stage() -> None:
    row = {
        "id": "x",
        "accepted": True,
        "accepted_plural": "kept",
        "accepted_basis": NAME_BASIS,
        "answers": {"picture": {"a": {"kind": "noun", "plural": "x"}, "b": {"kind": "noun", "plural": "y"}}},
    }
    picture = Stage(name="picture", kind="vision", models=("a", "b"), basis=OBJECT_BASIS)
    assert prefer(row, picture) is row

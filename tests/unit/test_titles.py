import pytest

from flashtap import lexicon
from flashtap.pictures import catalogue
from flashtap.pictures.plurals import NAME_BASIS, OBJECT_BASIS, Answer, Stage, align, decide, pending, prefer, record
from flashtap.pictures.titles import agree_pair, noun_plural, singular_votes, with_title


def _name_answers(*answers: tuple[str, str]) -> dict:
    return {"name": {f"m{i}": {"kind": k, "plural": p, "noun": ""} for i, (k, p) in enumerate(answers)}}


def test_an_accepted_noun_keeps_its_accepted_plural() -> None:
    row = {"accepted": True, "accepted_kind": "noun", "accepted_plural": "dice"}
    assert noun_plural(row) == "dice"


def test_two_name_answers_make_a_noun_even_where_no_plural_was_recorded() -> None:
    row = {
        "accepted": True,
        "accepted_plural": None,
        "answers": _name_answers(("not_a_noun", ""), ("noun", "slices of cake"), ("noun", "Slices of cake")),
    }
    assert noun_plural(row) == "slices of cake"


def test_a_name_the_models_do_not_agree_is_a_noun_has_no_plural() -> None:
    split = _name_answers(("not_a_noun", ""), ("noun", "meat on bones"), ("not_a_noun", ""))
    assert noun_plural({"answers": split}) is None
    assert noun_plural({"answers": _name_answers(("noun", "bacon"), ("noun", "bacons"))}) is None
    assert noun_plural({}) is None


def test_a_title_pair_needs_two_models_on_both_words() -> None:
    assert agree_pair({"a": ("die", "dice"), "b": (" Die ", "Dice"), "c": ("dice", "dice")}) == ("die", "dice")
    assert agree_pair({"a": ("die", "dice"), "b": ("dice", "dice")}) is None
    assert agree_pair({"a": ("die", "dice")}) is None
    assert agree_pair({"a": ("", "dice"), "b": ("", "dice")}) is None
    assert agree_pair({"a": ("ham", "hams"), "b": ("ham", "hams"), "c": ("leg", "legs"), "d": ("leg", "legs")}) is None


def test_a_title_is_recorded_without_changing_the_row_given() -> None:
    row = {"id": "noto:game-die"}
    titled = with_title(row, ("die", "dice"), "singular: a + b")
    assert (titled["title_singular"], titled["title_plural"], titled["title_by"]) == ("die", "dice", "singular: a + b")
    assert row == {"id": "noto:game-die"}


def test_a_round_says_the_title_not_the_name() -> None:
    by_id = {p.id: p for p in catalogue()}
    for thing in lexicon.picture_pool():
        assert (thing.word, thing.many) == (by_id[thing.id].title_singular, by_id[thing.id].title_plural)


def test_a_singular_given_for_an_earlier_plural_does_not_count() -> None:
    row = {"answers": {"singular": {"a": {"singular": "game die", "plural": "game dice"}}}}
    assert singular_votes(row, "dice") == {}
    assert singular_votes(row, "Game dice") == {"a": ("game die", "game dice")}


def test_a_title_with_a_blank_word_is_refused() -> None:
    with pytest.raises(ValueError, match="both words"):
        with_title({}, ("die", "  "), "owner")


def test_a_noun_with_no_plural_is_not_a_vote_and_is_asked_again() -> None:
    stage = Stage(name="t", kind="text", models=("a", "b"), basis=NAME_BASIS)
    blank = {"kind": "noun", "plural": " "}
    row = {"id": "x", "answers": {"t": {"a": blank, "b": blank}}}
    assert Answer.from_dict(blank) is None
    assert decide(row, (stage,)) is row
    assert pending([row], stage) == [row]
    assert record({"id": "y"}, stage, "a", Answer(kind="noun")) == {"id": "y"}


def test_a_later_stage_waits_while_an_earlier_one_is_missing_a_model() -> None:
    name = Stage(name="name", kind="text", models=("a", "b"), basis=NAME_BASIS)
    picture = Stage(name="picture", kind="vision", models=("a", "b"), basis=OBJECT_BASIS)
    dice = {"kind": "noun", "plural": "dice"}
    row = {"id": "x", "answers": {"name": {"a": dice}, "picture": {"a": dice, "b": dice}}}
    assert decide(row, (name, picture)) is row


def test_preferring_a_name_over_an_object_does_not_record_the_object_as_the_name() -> None:
    name = Stage(name="name", kind="text", models=("a", "b"), basis=NAME_BASIS)
    answer = {"kind": "noun", "plural": "game dice"}
    row = {
        "id": "x",
        "accepted": True,
        "accepted_plural": "dice",
        "accepted_basis": OBJECT_BASIS,
        "answers": {"name": {"a": answer, "b": answer}},
    }
    assert prefer(row, name)["name_accepted_plural"] is None


def test_saved_rows_are_matched_to_the_catalogue_by_id_and_name() -> None:
    rows = [{"id": "same", "name": "cat", "title_by": "owner"}, {"id": "renamed", "name": "old"}, {"id": "gone"}]
    pictures = [
        {"id": "same", "name": "cat", "title_plural": "cats"},
        {"id": "renamed", "name": "new", "title_plural": "news"},
        {"id": "added", "name": "dog", "title_plural": "dogs"},
    ]
    got = align(rows, pictures)
    assert got[0] == rows[0]
    assert got[1:] == [
        {"id": "renamed", "name": "new", "plural": "news", "agrees": False, "answers": {}},
        {"id": "added", "name": "dog", "plural": "dogs", "agrees": False, "answers": {}},
    ]

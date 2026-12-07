from flashtap import lexicon
from flashtap.pictures import catalogue
from flashtap.pictures.titles import agree_pair, noun_plural, with_title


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

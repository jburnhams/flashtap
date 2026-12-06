import importlib.util
from pathlib import Path

# tools/ is not a package; load the module by path so its pure helper can be tested without the model service.
_spec = importlib.util.spec_from_file_location(
    "check_plurals", Path(__file__).resolve().parents[2] / "tools/check_plurals.py"
)
if _spec is None or _spec.loader is None:
    raise ImportError("tools/check_plurals.py cannot be loaded")
check_plurals = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_plurals)


def test_plurals_agree_ignoring_case_and_spacing() -> None:
    assert check_plurals.agrees("cherries", " Cherries ")
    assert check_plurals.agrees("mice", "mice")


def test_a_different_plural_disagrees() -> None:
    assert not check_plurals.agrees("mouses", "mice")
    assert not check_plurals.agrees("dice", "dices")


def test_a_word_the_model_cannot_place_never_agrees() -> None:
    assert not check_plurals.compare("cherries", "not_a_noun", "")
    assert not check_plurals.compare("cherries", "unknown", "")
    assert check_plurals.compare("cherries", "plural", "cherries")
    assert not check_plurals.compare("cherries", "plural", "berries")


def test_answers_are_paired_by_name_and_a_mismatch_is_refused() -> None:
    names = ["cherry", "dice"]
    ok = [
        {"name": "dice", "kind": "plural", "plural": "dice"},
        {"name": "cherry", "kind": "unknown", "plural": ""},
    ]
    assert check_plurals.pair_answers(names, ok) == {"cherry": ("unknown", ""), "dice": ("plural", "dice")}
    missing = [{"name": "cherry", "kind": "plural", "plural": "cherries"}]
    extra = [*ok, {"name": "grape", "kind": "plural", "plural": "grapes"}]
    repeat = [
        {"name": "cherry", "kind": "plural", "plural": "cherries"},
        {"name": "cherry", "kind": "plural", "plural": "cherries"},
    ]
    blank = [{"name": "cherry", "kind": "plural", "plural": ""}, {"name": "dice", "kind": "plural", "plural": "dice"}]
    for bad in (missing, extra, repeat, blank):
        try:
            check_plurals.pair_answers(names, bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")

"""The marks on a round: negative, ready to go on watch, and held (`engine/marks.py`)."""

from typing import Any

import pytest

from flashtap import settings
from flashtap.engine import marks
from flashtap.templates import wanted

CLEAN = {
    "ok": True,
    "verify_errors": 0,
    "verify_warnings": 0,
    "render_defects": 0,
    "review_findings": [],
    "sanity_ok": True,
    "model_families": ["one", "two"],
}


def test_a_template_says_which_steps_ask_a_negative_question() -> None:
    assert marks.negative_steps(None) is False
    assert marks.negative_steps({"negative": True}) is True
    assert marks.negative_steps({"negative": [0, 2]}) == frozenset({0, 2})
    for bad in ("yes", [True], [-1], 1):
        with pytest.raises(ValueError, match="list of steps counted from 0"):
            marks.negative_steps({"negative": bad})


def test_a_round_is_negative_by_its_kind_or_its_templates_mark() -> None:
    assert marks.negative("odd_start", 0)
    assert marks.negative("odd_rhyme:phonics.rhyme", None)
    assert not marks.negative("counting", 0)
    assert marks.negative("new", 3, {"negative": True})
    assert marks.negative("new", 2, {"negative": [2]})
    assert not marks.negative("new", 1, {"negative": [2]})
    assert marks.negative("new", 1, None, marks.found_negative({"negative_steps": [1]}))  # a review said so
    assert not marks.negative("new", 0, None, marks.found_negative({"negative_steps": [1]}))
    assert marks.found_negative(None) == marks.found_negative({"negative_steps": [True, "1", -1]}) == frozenset()
    assert marks.negative("new", 1, {"negative": "sometimes"})  # unreadable: the careful side


def test_a_draft_is_ready_when_never_live_and_its_review_is_clean() -> None:
    assert marks.ready("draft", None, CLEAN)
    assert marks.ready("reviewed", None, CLEAN)
    assert not marks.ready("draft", None, None)
    assert not marks.ready("draft", None, CLEAN | {"review_findings": [{"severity": "major"}]})
    assert not marks.ready("draft", 2, CLEAN)  # was live once: a refinement, not a new round
    assert not marks.ready("live", 1, CLEAN)
    assert marks.ready("trial", None, CLEAN)  # left by the retired trial until the night job takes it back to draft
    assert not marks.ready("retired", None, CLEAN)


def test_the_hold_list_names_groups_templates_and_kinds() -> None:
    hold = marks.parse_hold("stories, lessons find_* , bonds_10")
    assert hold == ("stories", "lessons", "find_*", "bonds_10")
    assert marks.held(hold, "story_fix")
    assert marks.held(hold, "seasons_quiz", "seasons_quiz", "flashtap.lesson_overlay@1")
    assert marks.held(hold, "lesson_plants:science.plants.parts")
    assert marks.held(hold, "find_number:maths.number.read", "find_number")
    assert marks.held(hold, "bonds_10")
    assert not marks.held(hold, "bonds_100")
    assert not marks.held(hold, "counting", None, "flashtap.choose")
    assert marks.parse_hold("none") == ()
    assert not marks.held((), "story_fix")
    with pytest.raises(ValueError, match="names templates, kinds or the groups lessons, stories"):
        marks.parse_hold("stories; drop")


def test_the_hold_setting_is_checked_when_saved() -> None:
    assert settings.made_hold() == marks.DEFAULT_HOLD
    assert settings.SETTINGS.save({"made_hold": "stories  find_*"})["made_hold"] == "stories,find_*"
    assert settings.SETTINGS.save({"made_hold": "none"})["made_hold"] == "none"
    with pytest.raises(ValueError, match="the hold list names"):
        settings.SETTINGS.save({"made_hold": "a/b"})


def test_the_mark_is_checked_and_kept_from_the_generator() -> None:
    spec: dict[str, Any] = {"extensions": {"negative": [0], "assets": {}, "other": 1}}
    assert wanted.for_verifier(spec) == {"extensions": {"other": 1}}
    assert wanted.underspecified(spec) == []
    issues = wanted.underspecified({"extensions": {"negative": "all"}})
    assert [(i.code, i.path) for i in issues] == [("NEGATIVE_MARK_INVALID", "/extensions/negative")]


def test_a_kind_waits_for_the_easier_kind_of_its_skill() -> None:
    assert marks.waits("classification", None, {})
    assert marks.waits("classification", None, {"odd_even": 2, "counting": 9})
    assert not marks.waits("classification", None, {"odd_even": 3})
    assert not marks.waits("counting", None, {})  # follows nothing
    # A template's own word wins over the list.
    assert marks.waits("classification", {"follows": "find_even"}, {"odd_even": 3})
    assert not marks.waits("new_one", {"follows": "pairs"}, {"pairs": 3})


@pytest.mark.parametrize("raw", ["", 3, ["pairs"], "new_one"])
def test_a_follows_that_names_nothing_is_refused_and_holds_it_back(raw: Any) -> None:
    spec: dict[str, Any] = {"id": "new_one", "extensions": {"follows": raw}}
    assert [i.code for i in wanted.underspecified(spec)] == ["FOLLOWS_INVALID"]
    assert marks.waits("new_one", spec["extensions"], {"pairs": 9})
    assert wanted.for_verifier(spec)["extensions"] == {}

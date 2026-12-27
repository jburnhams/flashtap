from flashtap.reviewkit import _blank  # pyright: ignore[reportPrivateUsage]
from flashtap.templates.helpers import restore_display_prefixes


def test_a_sign_and_number_pair_shows_both() -> None:
    assert _blank({"labels": [["+", 5], ["\u2212", 2]]}) == {"labels": [["<+ or \u2212>", "<number>"]]}


def test_a_drawing_shows_the_words_the_marker_reads() -> None:
    stroke = {"seq": 4, "t": 9, "type": "stroke", "pointer": "pen", "ink": "red", "points": [[1.0, 2.0, 0, 0.5]]}
    shape = _blank({"kind": "canvas", "version": 1, "events": [stroke, stroke], "submittedAt": 3})
    assert shape["kind"] == "canvas"
    assert shape["version"] == 1
    [event] = shape["events"]
    assert event["type"] == "stroke"
    assert event["pointer"] == "pen"
    assert event["ink"] == "<an ink on the board>"
    assert len(event["points"]) == 2


def test_a_board_display_word_is_left_alone() -> None:
    assert restore_display_prefixes("list") is None  # pyright: ignore[reportArgumentType]

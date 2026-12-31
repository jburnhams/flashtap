"""A round is only given out when strata-etch has its pictures (`flashtap.pictures.ready`)."""

from __future__ import annotations

import io
import json
import urllib.error
from typing import Any

import pytest
from pydantic import BaseModel

from flashtap.engine import sessions
from flashtap.pictures import library, ready
from flashtap.server.app import drawable


class Shown(BaseModel):
    """A round, as far as this check looks at one."""

    seed: int = 0
    show: str = "noto:cat"


@pytest.fixture
def etch(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """An Etch that answers `held[0]` for every item asked, and keeps what was asked."""
    monkeypatch.setenv(library.ENV, "/etch/")
    monkeypatch.setenv("FLASHTAP_ETCH_URL", "http://etch")
    held: list[Any] = [True]
    ready.ask_again()

    def urlopen(request: Any, timeout: float) -> Any:
        items = json.loads(request.data)["items"]
        held.append(items)
        if held[0] is None:
            raise urllib.error.URLError("down")
        return io.BytesIO(json.dumps({"available": [held[0]] * len(items)}).encode())

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    return held


def test_every_picture_named_anywhere_in_a_round_is_asked_about(etch: list[Any]) -> None:
    items = ready.wanted({"show": "noto:cat noto:cat", "options": [{"picture": "story:bear-cave"}, {"picture": "7"}]})
    assert [sorted(i) for i in items] == [["concept_id", "look", "tags"], ["name"]]
    assert items[1] == {"name": "story bear-cave"}


@pytest.mark.parametrize(("answer", "complete"), [(True, True), (False, False), (None, True)])
def test_only_a_picture_etch_says_is_missing_holds_a_round(etch: list[Any], answer: Any, complete: bool) -> None:
    etch[0] = answer
    assert ready.complete(Shown()) is complete
    assert etch[1:]


def test_nothing_is_asked_without_a_server_to_ask(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FLASHTAP_ETCH_URL", raising=False)
    assert ready.complete(Shown())


def test_a_short_round_is_made_again_then_shown(etch: list[Any]) -> None:
    etch[0] = False
    made: list[int] = []

    def make() -> Any:
        made.append(len(made))
        return Shown(seed=made[-1])

    assert drawable(make).seed == 3
    assert len(made) == 4


def test_a_session_sets_a_short_kind_aside(etch: list[Any]) -> None:
    class Out(BaseModel):
        round: Shown = Shown()
        offers: None = None

    class Picked:
        mode = "matching"

    class Sitting:
        broken: tuple[str, ...] = ()

    etch[0] = False
    assert sessions._short_of_pictures(Out(), Picked(), Sitting()) == ["matching"]  # type: ignore[arg-type]
    etch[0] = True
    assert sessions._short_of_pictures(Out(), Picked(), Sitting()) == []  # type: ignore[arg-type]


def test_an_etch_that_does_not_answer_is_left_alone_a_while(etch: list[Any]) -> None:
    etch[0] = None
    assert ready.complete(Shown())
    assert ready.complete(Shown())
    assert len(etch) == 2  # asked once


@pytest.mark.parametrize("reply", [b"null", b"[]", b'{"available": []}', b'{"available": 3}'])
def test_a_reply_that_does_not_answer_the_question_holds_nothing(
    etch: list[Any], reply: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("urllib.request.urlopen", lambda request, timeout: io.BytesIO(reply))
    assert ready.complete(Shown())


def test_a_silent_etch_is_told_apart_from_a_yes_and_is_not_asked_about_nothing(etch: list[Any]) -> None:
    class Plain(BaseModel):
        show: str = "7"

    etch[0] = None
    assert ready.answer(Shown()) is None  # asked, no answer
    assert ready.answer(Shown()) is None  # in the quiet spell: still not known
    assert ready.answer(Plain()) is True  # nothing of Etch's to draw, so nothing to wait for
    assert len(etch) == 2

"""Spoken rounds: what is transcribed and what may be logged."""

from __future__ import annotations

from flashtap.learners.store import _without_private  # pyright: ignore[reportPrivateUsage]


def test_a_private_turn_is_logged_without_its_words() -> None:
    sent = {"turns": [{"id": "t1", "input": "speech", "text": "my secret"}, {"id": "t2", "text": "four"}], "events": []}
    kept = _without_private(sent, {"t1"})
    assert kept == {"turns": [{"id": "t1", "private": True}, {"id": "t2", "text": "four"}], "events": []}
    # A retry of the same attempt has to match what was logged.
    assert _without_private(kept, {"t1"}) == kept

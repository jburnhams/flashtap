"""Spoken rounds: what is transcribed and what may be logged."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast

import pytest
from sqlalchemy import Engine
from strata_python.maths.spoken_answer import Heard

from flashtap.learners import db as learner_db
from flashtap.learners import store
from flashtap.templates import api
from flashtap.templates.runtime import build_template_round
from tests import _synthetic as syn


def _turn(turn_id: str, **rubric: Any) -> dict[str, Any]:
    return {"id": turn_id, "say": "Say it.", "rubric": {"prompt": "Say it.", **rubric}}


_COUNT = _turn("t2", mode="accept", input="speech", accept=[{"value": "4"}])
_SECRET = _turn("t1", mode="private", input="speech")


def _spoken(template_id: str, **params: Any) -> Any:
    return syn.synthetic_template(
        template_id,
        "strata.maths.spoken_answer",
        params=params,
        mechanic="encode_compose",
        scoring="verifier_check",
    )


@pytest.fixture
def engine() -> Iterator[Engine]:
    eng = learner_db.open_engine()
    syn.seed_synthetic_db(
        eng,
        templates=[
            _spoken("spoken", turns=[_SECRET, _COUNT]),
            _spoken("by_adult", turns=[_COUNT], capture="adult"),
            _spoken("only_secret", turns=[_SECRET]),
            syn.synthetic_template(
                "not_spoken", "strata.maths.mirror_fold", mechanic="encode_compose", scoring="verifier_check"
            ),
        ],
    )
    yield eng
    eng.dispose()


def _hear(engine: Engine, template_id: str, wav: bytes = b"wav") -> api.TemplateHeardOut:
    return api.hear_take(engine, template_id, wav, version=None, level=None, seed=1)


@pytest.mark.parametrize(
    ("template_id", "wav", "why"),
    [
        ("not_spoken", b"wav", "does not take a spoken answer"),
        ("by_adult", b"wav", "no turn"),
        ("only_secret", b"wav", "no turn"),
        ("spoken", b"", "short WAV"),
        ("spoken", b"x" * (api.MAX_TAKE_BYTES + 1), "short WAV"),
    ],
)
def test_a_take_is_refused(engine: Engine, template_id: str, wav: bytes, why: str) -> None:
    with pytest.raises(ValueError, match=why):
        _hear(engine, template_id, wav)


@pytest.mark.parametrize("heard", [Heard("four", 0.9), None])
def test_a_take_is_transcribed_by_strata_models(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, heard: Heard | None
) -> None:
    # strata-models is a GPU service: the one external this stands in for.
    monkeypatch.setattr(api, "strata_models_hear", lambda app: lambda wav: heard)
    out = _hear(engine, "spoken")
    assert (out.text, out.confidence) == ((heard.text, heard.confidence) if heard else (None, 0.0))


def test_a_private_turn_is_logged_without_its_words(engine: Engine) -> None:
    built = build_template_round(engine, "spoken", seed=1)
    sent = {"turns": [{"id": "t1", "input": "speech", "text": "my secret"}, {"id": "t2", "text": "four"}]}
    first = SimpleNamespace(response=sent, model_dump=lambda exclude_none: {"response": sent})
    attempt = cast("store.AttemptIn", SimpleNamespace(first_answer=first))
    logged = store._storable(attempt, built)  # pyright: ignore[reportPrivateUsage]
    assert logged["response"] == {"turns": [{"id": "t1", "private": True}, {"id": "t2", "text": "four"}]}
    assert "my secret" not in str(logged)
    # A retry of the same attempt has to match what was logged.
    old = cast("Any", SimpleNamespace(first_answer=logged))
    assert store._sent_answer(old, attempt) == logged  # pyright: ignore[reportPrivateUsage]

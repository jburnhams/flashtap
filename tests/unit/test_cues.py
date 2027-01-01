"""The sign and short cue of each kind (`cues.py`), and the cue a decision carries."""

from collections.abc import Mapping
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from strata_python.templates.store import TemplateStore

from flashtap import cues, rounds, voice
from flashtap.engine import sessions
from flashtap.learners import models, store
from flashtap.learners.models import Attempt, Decision, Tombstone
from flashtap.templates import native_body, runtime, wanted
from tests.unit.test_picker import (
    _answer,  # pyright: ignore[reportPrivateUsage]
    _db,  # pyright: ignore[reportPrivateUsage]
    _learner,  # pyright: ignore[reportPrivateUsage]
    _next,  # pyright: ignore[reportPrivateUsage]
    _session,  # pyright: ignore[reportPrivateUsage]
    client,  # noqa: F401  # pyright: ignore[reportUnusedImport]
)


def _for(mode: str, answers: list[bool], extensions: Mapping[str, Any] | None = None, **kw: Any) -> cues.Cue | None:
    shown: dict[str, Any] = {"prompt": "How many ducks are there?", "hear": "", "lead": []} | kw
    return cues.for_round(mode, extensions, first_answers=answers, **shown)


def test_every_practice_kind_has_a_sign_and_no_cue_is_long() -> None:
    held = {m.value for ms in rounds.TRANSFERS.values() for m in ms}
    practice = {
        m.value
        for m in rounds.PLAYABLE
        if m not in rounds.DISABLED and m.value not in held and not m.value.startswith(("story_", "lesson_"))
    }
    assert practice - cues.NATIVE.keys() == set()
    assert cues.NATIVE.keys() <= {m.value for m in rounds.Mode}
    assert set(cues.LABELS) == set(cues.SIGNS)
    for mode, (sign, say) in cues.NATIVE.items():
        assert cues.declared({"cue": {"sign": sign, "say": say}}) == (sign, say), mode


def test_how_much_is_said_follows_the_learners_record() -> None:
    def state(answers: list[bool]) -> tuple[bool, bool]:
        c = _for("counting", answers)
        assert c is not None
        assert (c.sign, c.say) == ("count", "How many?")
        return c.known, c.explain

    assert state([]) == (False, True)
    assert state([True, True]) == (False, True)  # its first three rounds
    assert state([True, True, True]) == (False, False)
    assert state([False, False, False, True, True]) == (True, False)
    assert state([True, True, True, True, False]) == (False, True)  # the round after a miss
    assert state([True, True, True, False, True]) == (False, False)


def test_a_round_whose_answer_is_in_the_words_has_no_short_cue() -> None:
    for kw in ({"hear": "/b/"}, {"lead": ["Here are some."]}, {"prompt": "Listen, then tap the number."}):
        c = _for("counting", [True] * 5, **kw)
        assert c is not None
        assert c.say == ""
    assert _for("story_answer", []) is None


def test_a_template_says_its_own_cue_and_a_bad_one_is_refused() -> None:
    c = _for("drawn_pairs", [], {"cue": {"sign": "most", "say": " Which  is more? "}})
    assert c is not None
    assert (c.sign, c.label, c.say) == ("most", "Find the most", "Which is more?")
    for bad in (
        "most",
        {"sign": "big"},
        {"sign": "most", "say": 3},
        {"sign": "most", "say": "one two three four five six"},
        {"sign": "most", "words": ""},
    ):
        with pytest.raises(ValueError, match=r"extensions\.cue"):
            cues.declared({"cue": bad})
        assert cues.of("drawn_pairs", {"cue": bad}) is None
        issues = wanted.underspecified({"extensions": {"cue": bad}})
        assert [(i.code, i.path) for i in issues] == [("CUE_INVALID", "/extensions/cue")]
    assert wanted.for_verifier({"extensions": {"cue": {"sign": "most"}, "other": 1}}) == {"extensions": {"other": 1}}


def test_a_decision_carries_its_cue_and_says_the_same_when_asked_again(client: TestClient) -> None:  # noqa: F811
    learner = _learner(client)
    session = _session(client, learner)
    first = _next(client, session, 0)
    assert first["cue"]["explain"]
    assert not first["cue"]["known"]
    _answer(client, learner, first, right=True)
    assert _next(client, session, 0)["cue"] == first["cue"]


def test_the_short_cue_is_voiced(voice_lines: Any) -> None:
    kinds = voice.kept().kinds
    assert "How many?" in kinds["counting"]
    assert "Which starts with this?" in kinds["letters"]


def test_struck_answers_trials_and_the_decision_s_own_answer_say_nothing_of_what_is_known(client: TestClient) -> None:  # noqa: F811
    learner = _learner(client)
    session = _session(client, learner)
    for seq in range(4):
        _answer(client, learner, _next(client, session, seq), right=True)
    with _db(client) as db:
        attempts = db.scalars(select(Attempt).order_by(Attempt.answered_at)).all()
        for a in attempts:
            a.mode = "counting"
        last = store.logged(db.get_one(Decision, attempts[-1].decision_id))
        last.at = attempts[-1].answered_at + timedelta(seconds=1)  # a device's clock behind the server's
        firsts = sessions._first_answers  # pyright: ignore[reportPrivateUsage]
        assert firsts(db, last, "counting") == [True] * 3  # its own answer is not one it was made from
        attempts[0].trial = True
        db.add(Tombstone(event_id=attempts[1].event_id, reason="test", at=last.at))
        db.flush()
        assert firsts(db, last, "counting") == [True]
        struck = db.get_one(Tombstone, attempts[1].event_id)
        struck.at = last.at + timedelta(seconds=1)  # struck after the decision: its cue was made with the answer
        db.flush()
        assert firsts(db, last, "counting") == [True, True]


def test_a_round_of_a_version_on_trial_has_that_version_s_cue_and_it_is_voiced(client: TestClient) -> None:  # noqa: F811
    learner = _learner(client)
    d = _next(client, _session(client, learner), 0)
    with _db(client) as db:
        eng = db.get_bind()
        kept = TemplateStore(eng, models.TEMPLATES)  # pyright: ignore[reportArgumentType]
        live = next(
            t for t in runtime.load_runtime_templates(eng).values() if t.status == "live" and t.id in rounds.Mode
        )  # pyright: ignore[reportArgumentType]
        new = live.spec.model_copy(update={"extensions": {"cue": {"sign": "most", "say": "Which has most?"}}})
        version = kept.save_version(new, author="human").version
        kept.start_trial(live.id, version, meta={"stage": "ramp"})
        templates = runtime.load_runtime_templates(eng)  # pyright: ignore[reportArgumentType]
        assert (templates[live.id].version, templates[live.id].trial_version) == (live.version, version)
        tr = runtime.built_round_to_api(runtime.build_template_round(eng, live.id, version=version, level=0, seed=1))  # pyright: ignore[reportArgumentType]
        found = sessions._cue(db, store.logged(db.get_one(Decision, d["id"])), None, tr, templates)  # pyright: ignore[reportPrivateUsage]
        assert found is not None
        assert found.sign == "most"
        kinds: dict[str, set[str]] = {live.id: set()}
        scoped = native_body._SPECS_VAR.set(None)  # pyright: ignore[reportPrivateUsage]  # the database, not conftest's
        try:
            with native_body.use_template_store(eng):  # pyright: ignore[reportArgumentType]
                voice._add_cues(kinds)  # pyright: ignore[reportPrivateUsage]
                on_trial = voice.fingerprint()
                kept.quarantine_trial(live.id, reason="over")
                assert voice.fingerprint() != on_trial  # the kept lines are worked out again when a trial changes
        finally:
            native_body._SPECS_VAR.reset(scoped)  # pyright: ignore[reportPrivateUsage]
        assert "Which has most?" in kinds[live.id]

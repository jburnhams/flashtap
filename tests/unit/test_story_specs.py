"""tools/story_specs/specgen.py: a key fact is stated unchanged in one sentence, so it must fit the spec's own sentence limit."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from typing import Any

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "story_specs"


@pytest.fixture(scope="module")
def specgen() -> Any:
    sys.path.insert(0, str(TOOLS))
    try:
        spec = importlib.util.spec_from_file_location("specgen_under_test", TOOLS / "specgen.py")
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(TOOLS))
    return mod


def _spec(cap: int, *texts: str) -> dict[str, Any]:
    return {
        "limits": {"max_words_per_sentence": cap},
        "key_facts": [{"id": f"k{i}", "text": t, "must_say": ["pond"]} for i, t in enumerate(texts, 1)],
    }


def test_over_limit_names_only_the_long_facts(specgen: Any) -> None:
    spec = _spec(7, "A duck swims on the pond.", "A very long duck swims across the whole pond today.")
    assert [f["id"] for f in specgen.over_limit(spec)] == ["k2"]


def test_build_refuses_a_fact_over_the_level_limit(specgen: Any) -> None:
    req = {
        "level": "R",
        "avoid_names": [],
        "subject": "maths",
        "hook": "h",
        "skill": "s",
        "structure": ["count"],
        "kinds": [],
        "band": "b",
    }
    got = {
        "brief": "Pip finds three pebbles by the pond. Then he counts them. They are all smooth.",
        "key_facts": [{"text": "Pip finds three pebbles by the pond and counts them all.", "must_say": ["three"]}] * 3,
        "question_mix": "5 questions",
    }
    with pytest.raises(ValueError, match="7-word sentence limit"):
        specgen.build(req, got)


def _fake_models(answers: list[dict[str, Any]], prompts: list[str]) -> types.ModuleType:
    mod = types.ModuleType("strata_python.clients.models")

    def ask(prompt: str, *_a: Any, **_k: Any) -> dict[str, Any]:
        prompts.append(prompt)
        return {"json": answers.pop(0)}

    mod.ask = ask  # type: ignore[attr-defined]
    return mod


def _install(monkeypatch: pytest.MonkeyPatch, mod: types.ModuleType) -> None:
    pkg = types.ModuleType("strata_python")
    clients = types.ModuleType("strata_python.clients")
    clients.models = mod  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "strata_python", pkg)
    monkeypatch.setitem(sys.modules, "strata_python.clients", clients)
    monkeypatch.setitem(sys.modules, "strata_python.clients.models", mod)


def test_repair_shortens_and_keeps_the_required_words(specgen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    prompts: list[str] = []
    answers = [
        {"facts": [{"id": "k1", "text": "Bits by pond"}]},  # a fragment: refused, asked again
        {"facts": [{"id": "k1", "text": "A duck swims on the pond."}]},
    ]
    _install(monkeypatch, _fake_models(answers, prompts))
    spec = _spec(7, "A very long duck swims across the whole pond today.")
    assert specgen.repair(spec)["key_facts"][0]["text"] == "A duck swims on the pond."
    assert len(prompts) == 2
    assert "Still refused" in prompts[1]


def test_repair_gives_up_when_the_fact_still_does_not_fit(specgen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    answers = [{"facts": [{"id": "k1", "text": "Still far too long for a pond fact here today."}]}] * 3
    _install(monkeypatch, _fake_models(answers, []))
    with pytest.raises(ValueError, match="still over 7 words"):
        specgen.repair(_spec(7, "A very long duck swims across the whole pond today."))


def test_make_feeds_the_refusal_back(specgen: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    prompts: list[str] = []
    good = {
        "brief": "Pip finds three pebbles by the pond. Then he counts them. They are all smooth.",
        "key_facts": [{"text": "Pip finds three pebbles.", "must_say": ["three"]}] * 3,
        "question_mix": "5 questions",
    }
    bad = {
        **good,
        "key_facts": [{"text": "Pip finds three pebbles by the pond and counts them all.", "must_say": ["three"]}] * 3,
    }
    _install(monkeypatch, _fake_models([bad, good], prompts))
    req = {
        "id": "x", "level": "R", "avoid_names": [], "subject": "maths", "hook": "counting", "skill": "s", "structure": ["count"],
        "kinds": [], "band": "b", "species": ["duck", "mole"], "place": "a park",
    }  # fmt: skip
    assert specgen.make(req)["key_facts"][0]["text"] == "Pip finds three pebbles."
    assert "7-word sentence limit" in prompts[1]

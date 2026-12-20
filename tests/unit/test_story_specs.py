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
    assert "refused: k1: 3 words" not in prompts[1]  # a fragment is told what is wrong with it
    assert "complete sentence" in prompts[1]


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


def test_plan_counts_what_it_has_planned_and_skips_names_that_are_only_sentence_starts(specgen: Any) -> None:
    rows = [
        (
            "a",
            "approved",
            {"_skills": ["language.listening.story"], "brief": "The brook is cold. Then Pip the mole sees Wren."},
        )
    ]
    counts, names = specgen.have(rows)
    assert counts["language.listening.story"] == 1
    assert names == {"Pip", "Wren"}  # not The or Then
    planned = specgen.plan(rows, 50)
    per_skill: dict[str, int] = {}
    for r in planned:
        per_skill[r["skill"]] = per_skill.get(r["skill"], 0) + 1
    assert all(n + counts[sk] <= specgen.TARGET for sk, n in per_skill.items())
    assert len({r["id"] for r in planned}) == len(planned)  # no two share a count
    assert all(r["avoid_names"] == ["Pip", "Wren"] for r in planned)


def test_a_required_word_matches_a_whole_word_or_its_stem(specgen: Any) -> None:
    assert specgen.has_word("The ducks were swimming.", "swims")
    assert specgen.has_word("Five plums sit in a bowl.", "plum")
    assert not specgen.has_word("A plant grows.", "ant")
    assert not specgen.has_word("A plumber waits.", "plum")  # a longer word that only starts with it is another word


def test_build_wants_every_facts_required_words_in_the_brief(specgen: Any) -> None:
    req = {
        "level": "1",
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
        "key_facts": [
            {"text": "Pip finds three pebbles.", "must_say": ["three"]},
            {"text": "The pebbles are smooth.", "must_say": ["smooth"]},
            {"text": "Pip sees a heron.", "must_say": ["heron"]},
        ],
        "question_mix": "5 questions",
    }
    with pytest.raises(ValueError, match="heron"):
        specgen.build(req, got)


def test_repair_dir_rewrites_only_what_is_over_the_limit_and_keeps_the_first_original(
    specgen: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import json

    answers = [
        {"facts": [{"id": "k1", "text": "A duck swims on the pond."}]},
        {"facts": [{"id": "k1", "text": "Still far too long for a pond fact here today."}]},
    ]
    _install(monkeypatch, _fake_models(answers, []))
    long_spec = _spec(7, "A very long duck swims across the whole pond today.")
    fine = _spec(7, "A duck swims on the pond.")
    broken = _spec(7, "A very long duck swims across the whole pond today.")
    (tmp_path / "long.json").write_text(json.dumps(long_spec), encoding="utf-8")
    (tmp_path / "fine.json").write_text(json.dumps(fine), encoding="utf-8")
    first = specgen.repair_dir(tmp_path)
    assert first == ["repaired long.json 1"]
    assert json.loads((tmp_path / "long.json").read_text())["key_facts"][0]["text"] == "A duck swims on the pond."
    assert json.loads((tmp_path / "long.json.orig").read_text()) == long_spec
    assert not (tmp_path / "fine.json.orig").exists()
    # a second run, with a spec that cannot be fixed beside it: reported, left alone, the first original untouched
    (tmp_path / "broken.json").write_text(json.dumps(broken), encoding="utf-8")
    (tmp_path / "long.json").write_text(json.dumps(long_spec), encoding="utf-8")
    _install(monkeypatch, _fake_models(answers[1:] * 6, []))
    lines = specgen.repair_dir(tmp_path)
    assert any(line.startswith("FAILED broken.json") for line in lines)
    assert json.loads((tmp_path / "long.json.orig").read_text()) == long_spec

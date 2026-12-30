"""The skills dossier an author of a new template reads (`flashtap kinds sources --skill`)."""

import json
from pathlib import Path

import pytest
from strata_python.templates import SkillLink, Step

from flashtap import cli, content, reviewkit, rounds
from flashtap.content import bundle
from flashtap.engine.template_policy import band_of_template
from flashtap.templates.runtime import RuntimeTemplate
from tests import _synthetic as syn


def test_skills_dossier_gives_description_band_and_trap_ids() -> None:
    (commas,) = reviewkit.skills_dossier(["english.grammar.commas_in_lists"])["skills"]
    assert commas["description"]
    assert commas["band"]["id"] == "L1.2"
    assert commas["band"]["title"]
    assert commas["domain"] == "english"
    (drawing,) = reviewkit.skills_dossier(["art.making.drawing_painting_sculpture"])["skills"]
    assert "misc.art.drawing_from_schema_not_observation" in {m["id"] for m in drawing["misconceptions"]}


def test_skills_dossier_refuses_an_unknown_skill() -> None:
    with pytest.raises(ValueError, match="not a skill"):
        reviewkit.skills_dossier(["nowhere.skill"])


def test_kinds_sources_by_skill(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = ["kinds", "sources", "--skill", "english.grammar.commas_in_lists", "--out", str(tmp_path)]
    assert cli.main(args) == 0
    (source,) = json.loads((tmp_path / "sources.json").read_text(encoding="utf-8"))
    assert source["name"] == "kind-dossier"
    assert "commas" in source["text"]
    assert cli.main(["kinds", "sources", "--skill", "nowhere.skill", "--out", str(tmp_path)]) == 2
    assert "not a skill" in capsys.readouterr().err


def test_kinds_sources_by_skill_is_for_a_new_template_only(tmp_path: Path) -> None:
    assert cli.main(["kinds", "sources", "counting", "--skill", "x", "--out", str(tmp_path)]) == 2


def test_template_dossier_tells_a_non_maths_skill_from_the_graph() -> None:
    skill = "english.grammar.commas_in_lists"
    spec = syn.synthetic_template(
        "science_plant_parts",
        "flashtap.science_classify",
        data=syn.synthetic_science_data(),
        steps=(Step(label="pick plant part", scaffolding="supported", choices=3),),
        skills=(SkillLink(skill="science.biology.plant_parts", role="primary"),),
        area="science",
    )
    curriculum = spec.curriculum.model_copy(
        update={
            "skills": (spec.curriculum.skills[0].model_copy(update={"skill": skill}),),
            "misconceptions": ("misc.not.in.graph",),
        }
    )
    summary = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    d = reviewkit.template_dossier(spec.model_copy(update={"curriculum": curriculum}), 1, summary)
    (entry,) = d["skills"]
    assert entry["description"]
    assert entry["stages"] == ["L1.2"]
    assert {"id": "misc.not.in.graph"} in entry["misconceptions"]
    assert d["band"]["id"] == "L1.2"
    late = spec.model_copy(
        update={"curriculum": curriculum, "scheduling": spec.scheduling.model_copy(update={"band_override": "L3.1"})}
    )
    band = reviewkit.template_dossier(late, 1, summary)["band"]
    ordered = sorted(bundle.load().bands, key=lambda b: b.order)
    # Where the scheduler clamps it to, not the override as written.
    tpl = RuntimeTemplate(id=late.id, version=1, status="draft", spec=late, content_hash="", snapshots={})
    assert band["index"] == band_of_template(tpl)
    assert band["id"] == ordered[band["index"]].id != "L3.1"

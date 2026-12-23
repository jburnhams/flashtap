"""Public refusal paths on the real pack, CLI and lesson-round boundaries.

A failed parse, dangling reference or wrong lesson must be named instead of silently dropped. These are the same
parsers and derivation functions the commands use, not an alternate test-only reader.
"""

import copy
import json
import random
from dataclasses import replace
from pathlib import Path

import pytest
from strata_python.readaloud import CannotBuild

from flashtap import cli, content
from flashtap.content import bundle
from flashtap.content.model import Pack, PackLesson, PackMap, PackRegion, PackStory, Word
from flashtap.content.registry import Registry, check_lessons, check_maps, check_stories, read
from flashtap.templates.families.overlays import (
    _derive_lesson_item,
    _lesson_built_from_item,
    lesson_pool,
    use_overlay_pool,
)
from flashtap.templates.overlays import overlay_to_lesson
from tests import _synthetic as syn


def test_the_content_cli_reports_a_missing_folder_and_an_unreadable_pack(tmp_path: Path, capsys) -> None:
    missing = tmp_path / "nothing"
    assert cli.main(["content", "check", "--packs", str(missing)]) == 1
    assert f"{missing}: no" in capsys.readouterr().out

    (tmp_path / "broken.toml").write_text("this is not toml [", encoding="utf-8")
    assert cli.main(["content", "check", "--packs", str(tmp_path)]) == 1
    assert "not TOML" in capsys.readouterr().out


def test_a_content_shape_error_is_reported_as_a_pack_note(tmp_path: Path) -> None:
    (tmp_path / "bad.toml").write_text("pack = 'x.test'\nstatus = 'unknown status'\n", encoding="utf-8")
    _, notes = read(tmp_path)
    assert any("status" in p.message for p in notes)


def test_a_custom_round_template_that_is_not_json_is_reported(tmp_path: Path, capsys) -> None:
    tpl = tmp_path / "not-json.txt"
    tpl.write_text("not json", encoding="utf-8")
    assert cli.main(["kinds", "kit", "--template-file", str(tpl), "--out", str(tmp_path)]) == 2
    assert "Expecting" in capsys.readouterr().err


def test_the_cli_rejects_more_than_eight_seeds_before_it_builds_a_kit() -> None:
    with pytest.raises(SystemExit, match="2"):
        cli.main(["kinds", "kit", "counting", "--out", "unused", "--seeds", "9"])


def test_a_duplicate_pack_id_is_not_silently_overwritten() -> None:
    r = content.load()
    record = next(iter(r.skills.values()))
    duplicate = Registry([*r.packs, Pack(pack="x.second", version=1, title="Second", status="draft", skills=(record,))])
    assert any(p.where == record.id and "id used twice" in p.message for p in duplicate.duplicates)


def test_map_regions_have_unique_ids_and_each_map_has_a_known_skill() -> None:
    original = PackMap(
        id="synth.map",
        title="Synthetic",
        aspect=1.0,
        skill="geography.location.uk_countries",
        regions=(
            PackRegion(id="north", label="North", points=((0.1, 0.1), (0.9, 0.1), (0.5, 0.3))),
            PackRegion(id="mid", label="Mid", points=((0.1, 0.4), (0.9, 0.4), (0.5, 0.6))),
            PackRegion(id="south", label="South", points=((0.1, 0.7), (0.9, 0.7), (0.5, 0.9))),
        ),
    )
    duplicate = original.model_copy(update={"regions": (original.regions[0],) * 3})
    r = Registry([Pack(pack="x.test", version=1, title="Maps", status="draft", maps=(duplicate,))])
    assert any("region id" in p.message for p in check_maps(r))

    unknown = original.model_copy(update={"skill": "fiction.not_a_skill"})
    r = Registry([Pack(pack="x.test", version=1, title="Maps", status="draft", maps=(unknown,))])
    assert any("does not exist" in p.message for p in check_maps(r))


def test_story_structure_and_lesson_ids_fail_the_pack_checks() -> None:
    story = PackStory(id="x", title="X", band="first-words", paragraphs=("A hen sat.",), structure="not json")
    registry = Registry([Pack(pack="x.test", version=1, title="Stories", status="draft", stories=(story,))])
    assert any("json" in p.message.lower() for p in check_stories(registry))

    ov = syn.synthetic_lesson_overlays()[0]
    lesson = overlay_to_lesson(ov)
    original = PackLesson(id=ov.id, title=ov.title, skill=lesson.skill, lesson=json.dumps({"id": ov.id}))
    repeated = Registry([Pack(pack="x.test", version=1, title="Lessons", status="draft", lessons=(original, original))])
    assert any("lesson id used twice" in p.message for p in check_lessons(repeated))
    bad_skill = original.model_copy(update={"skill": "fiction.no_skill", "lesson": "not json"})
    probs = [
        p.message
        for p in check_lessons(
            Registry([Pack(pack="x.test", version=1, title="L", status="draft", lessons=(bad_skill,))])
        )
    ]
    assert any("not a skill" in m for m in probs)
    assert any("cannot be read" in m for m in probs)
    from strata_python import readaloud

    mismatch = original.model_copy(update={"id": "other-id", "lesson": json.dumps(readaloud.encode(lesson))})
    assert any(
        "must be the pack entry's" in p.message
        for p in check_lessons(
            Registry([Pack(pack="x.test", version=1, title="L", status="draft", lessons=(mismatch,))])
        )
    )
    from flashtap.content.model import StoryQuestion

    q1 = StoryQuestion(id="q1", kind="sequence", skill="detail", prompt="P", choices=("a", "a"), key="a", evidence=(9,))
    q2 = StoryQuestion(id="q1", kind="detail", skill="detail", prompt="P", choices=("a", "b"), key="a")
    s_bad = PackStory(id="s1", title="S", band="L0.1", paragraphs=("One.",), questions=(q1, q2))
    s_probs = [
        p.message
        for p in check_stories(
            Registry([Pack(pack="x.test", version=1, title="S", status="draft", stories=(s_bad, s_bad))])
        )
    ]
    assert any("story id used twice" in m for m in s_probs)
    assert any("question id used twice" in m for m in s_probs)
    assert any("two or more different choices" in m for m in s_probs)
    assert any("every choice in order" in m for m in s_probs)
    assert any("not a sentence" in m for m in s_probs)


@pytest.mark.parametrize(
    ("filename", "body", "message"),
    [("missing.json", "{}", "not a curriculum bundle"), ("invalid.json", "not json", "not a curriculum bundle")],
)
def test_a_bundle_it_cannot_read_is_refused(tmp_path: Path, filename: str, body: str, message: str) -> None:
    source = tmp_path / filename
    source.write_text(body, encoding="utf-8")
    with pytest.raises(bundle.BundleError, match=message):
        bundle.load(source)


def test_drift_names_pack_skills_missing_from_a_neutral_research_graph(tmp_path: Path) -> None:
    data = json.loads(bundle.BUNDLE.read_text(encoding="utf-8"))
    for skill in data["skills"]:
        skill.pop("aliases", None)
    data["meta"]["implementation"] = "flashtap"
    data["objectives"][0]["framework"] = "unlisted"
    source = tmp_path / "research.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    result = bundle.drift(content.load(), bundle.Bundle.model_validate_json(source.read_text(encoding="utf-8")))
    assert any("the research graph has no skill" in p.message for p in result.problems)


def test_no_claim_can_build_a_lesson_item() -> None:
    lessons = syn.synthetic_lesson_overlays()
    skill = overlay_to_lesson(lessons[0]).skill
    with use_overlay_pool(lessons=lessons):
        ov, lesson = lesson_pool("detail", skill)[0]
    del ov
    unsupported = replace(lesson, claims=())
    with pytest.raises(CannotBuild, match="cannot build"):
        _derive_lesson_item("detail", unsupported, random.Random(0))


def test_a_lesson_card_cannot_be_right_and_wrong_at_once() -> None:
    lessons = syn.synthetic_lesson_overlays()
    skill = overlay_to_lesson(lessons[0]).skill
    with use_overlay_pool(lessons=lessons):
        ov, lesson = lesson_pool("detail", skill)[0]
    item = _derive_lesson_item("detail", lesson, random.Random(0))
    keys = {str(k) for k in item.key}
    only_right = replace(item, cards=tuple(c for c in item.cards if str(c.id) in keys))
    with pytest.raises(CannotBuild, match="answer and a wrong card"):
        _lesson_built_from_item("detail", ov, only_right, random.Random(0), 3)


@pytest.mark.parametrize("kind", ["strand", "dimension", "edge-end", "edge-source", "objective-framework"])
def test_a_dangling_content_reference_is_named(kind: str) -> None:
    r = copy.deepcopy(content.load())
    if kind == "strand":
        original = next(iter(r.strands.values()))
        replacement = original.model_copy(update={"domain": "fiction.no_domain"})
        r.strands[original.id] = replacement
    elif kind == "dimension":
        original = next(s for s in r.skills.values() if s.dimensions)
        key = next(iter(original.dimensions))
        r.skills[original.id] = original.model_copy(update={"dimensions": {key: original.dimensions[key]}})
        del r.dimensions[key]
    elif kind == "edge-end":
        edge = r.edges[0]
        r.imported.append(edge.model_copy(update={"source": "fiction.no_skill"}))
    elif kind == "edge-source":
        edge = r.edges[0]
        r.imported.append(edge.model_copy(update={"provenance": "fiction.no_source"}))
    else:
        original = next(iter(r.objectives.values()))
        r.objectives[original.id] = original.model_copy(update={"framework": "fiction.no_framework"})
    problems = [p.message for p in content.check(r)]
    assert any("does not exist" in p or "no title" in p for p in problems)


@pytest.mark.parametrize("kind", ["word-end", "unknown-segment", "segment-spelling", "wrong-onset"])
def test_a_word_reference_or_its_taught_sounds_are_checked(kind: str) -> None:
    r = copy.deepcopy(content.load())
    original = Word(id="synth_sheep", word="sheep", category="animals", segments=("sh", "ee", "p"))
    r.words[original.id] = original
    if kind == "word-end":
        r.words[original.id] = original.model_copy(update={"confusable": ("fiction.no_word",)})
    elif kind == "unknown-segment":
        r.words[original.id] = original.model_copy(update={"segments": ("zz",)})
    elif kind == "segment-spelling":
        r.words[original.id] = original.model_copy(update={"segments": ("sh", "p")})
    else:
        r.words[original.id] = original.model_copy(update={"segments": (), "onset": "z"})
    assert [p for p in content.check(r) if p.where == original.id]


@pytest.mark.parametrize("kind", ["unknown-skill", "unknown-source"])
def test_a_misconception_names_its_missing_references(kind: str) -> None:
    r = copy.deepcopy(content.load())
    original = next(iter(r.misconceptions.values()))
    changes = {"skills": ("fiction.no_skill",)} if kind == "unknown-skill" else {"source": "fiction.no_source"}
    replacement = original.model_copy(update=changes)
    r.misconceptions[original.id] = replacement
    expected = "skill" if kind == "unknown-skill" else "source"
    assert any(p.where == original.id and expected in p.message for p in content.check(r))

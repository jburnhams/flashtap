"""The lessons pack format (docs/lessons.md): rendering, checking, importing using synthetic lesson fixtures."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

from flashtap import cli, lessonmodes, lessons
from flashtap.content import bundle
from flashtap.engine import policy
from tests import _synthetic as syn


def _synth_lessons() -> list[dict]:
    return [dict(ov.content) for ov in syn.synthetic_lesson_overlays()]


def _written(tmp_path: Path, items: list[dict]) -> list[str]:
    paths = []
    for x in items:
        f = tmp_path / f"{x['id']}.json"
        f.write_text(json.dumps(x), encoding="utf-8")
        paths.append(str(f))
    return paths


def test_synthetic_pack_renders_and_checks() -> None:
    items = _synth_lessons()
    ids = dict(bundle.load_ids().skills)
    text = lessons.render_pack(items, {}, 1, ids)
    assert lessons.check_pack(text) == []
    assert lessons.check_pack("this is not toml [") != []


def test_render_is_ordered_by_id_so_a_later_export_differs_only_where_a_lesson_did() -> None:
    items = _synth_lessons()
    ids = dict(bundle.load_ids().skills)
    a = lessons.render_pack(items, {}, 1, ids)
    assert a == lessons.render_pack(list(reversed(items)), {}, 1, ids)
    assert a != lessons.render_pack(items, {}, 2, ids)


def test_importing_same_lessons_again_changes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    items = _synth_lessons()
    paths = _written(tmp_path, items)
    out = tmp_path / "pack.toml"
    assert cli.main(["lessons", "import", *paths, "--out", str(out)]) == 0
    capsys.readouterr()
    version = tomllib.loads(out.read_text(encoding="utf-8"))["version"]
    assert cli.main(["lessons", "import", *paths, "--out", str(out)]) == 0
    assert tomllib.loads(out.read_text(encoding="utf-8"))["version"] == version
    assert f"{len(items)} lessons written" in capsys.readouterr().out


def test_a_changed_lesson_raises_the_version_and_the_others_stay(tmp_path: Path) -> None:
    items = _synth_lessons()
    ids = dict(bundle.load_ids().skills)
    out = tmp_path / "pack.toml"
    out.write_text(lessons.render_pack(items, {}, 1, ids), encoding="utf-8")
    before = tomllib.loads(out.read_text(encoding="utf-8"))
    changed = dict(items[0], title="A different title")
    assert cli.main(["lessons", "import", *_written(tmp_path, [changed]), "--out", str(out)]) == 0
    after = tomllib.loads(out.read_text(encoding="utf-8"))
    assert after["version"] == before["version"] + 1
    assert len(after["lessons"]) == len(before["lessons"])
    assert {x["title"] for x in after["lessons"]} - {x["title"] for x in before["lessons"]} == {"A different title"}


def test_a_refused_import_leaves_the_pack_and_ids_as_they_were(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ids = tmp_path / "ids.toml"
    ids.write_text(bundle.IDS.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(bundle, "IDS", ids)
    bundle.load_ids.cache_clear()
    out = tmp_path / "pack.toml"
    bad = dict(_synth_lessons()[0], id="lesson-bad", skill="science.nowhere.unknown", claims=[])
    try:
        with pytest.raises(SystemExit, match="would not load"):
            cli.main(["lessons", "import", *_written(tmp_path, [bad]), "--out", str(out)])
        assert ids.read_text(encoding="utf-8") == bundle.IDS.read_text(encoding="utf-8")
        assert "science.nowhere.unknown" not in ids.read_text(encoding="utf-8")
        assert not out.exists()
    finally:
        bundle.load_ids.cache_clear()


def test_add_ids_puts_new_skills_in_the_skills_table() -> None:
    text = '[skills]\n"a.b" = "a.b"\n\n[frameworks]\nx = "y"\n'
    new = lessons.add_ids(text, ["c.d"])
    assert tomllib.loads(new)["skills"] == {"a.b": "a.b", "c.d": "c.d"}
    assert tomllib.loads(new)["frameworks"] == {"x": "y"}
    with pytest.raises(ValueError, match="frameworks"):
        lessons.add_ids('[skills]\n"a" = "a"\n', ["b"])


def test_a_lesson_kind_names_its_sort_and_skill() -> None:
    assert lessonmodes.value("gap", "science.biology.plant_parts") == "lesson_gap_science_biology_plant_parts"
    assert len(lessonmodes.members()) == len(lessonmodes.skills()) * len(lessonmodes.KINDS)


def test_the_policy_offers_the_lessons_the_pack_held_when_it_began() -> None:
    frozen = set(policy.LESSON_SKILLS_AT[58])
    assert set(lessonmodes.skills()) == frozen
    offered = {m for m in policy.OFFERS["utility@58"] if m in policy.LESSON_KINDS}
    assert {m.value for m in offered} == {
        lessonmodes.value(k, s)
        for s in frozen
        for k in lessonmodes.KINDS
        if lessonmodes.value(k, s) in {m.value for m in policy.LESSON_KINDS}
    }

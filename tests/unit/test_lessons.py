"""The lessons pack (docs/lessons.md): rendering, checking, importing, and the policy version that offers its kinds."""

import json
import tomllib
from pathlib import Path

import pytest

from flashtap import cli, lessonmodes, lessons
from flashtap.content import bundle
from flashtap.engine import policy

PACK = Path(lessons.__file__).parent / "packs" / lessons.PACK_FILE


def shipped() -> list[dict]:
    return [json.loads(x["lesson"]) for x in tomllib.loads(PACK.read_text(encoding="utf-8"))["lessons"]]


def written(tmp_path: Path, items: list[dict]) -> list[str]:
    paths = []
    for x in items:
        f = tmp_path / f"{x['id']}.json"
        f.write_text(json.dumps(x), encoding="utf-8")
        paths.append(str(f))
    return paths


def test_the_shipped_pack_reads_back_and_checks() -> None:
    text = PACK.read_text(encoding="utf-8")
    assert lessons.check_pack(text) == []
    assert lessons.check_pack("this is not toml [") != []


def test_render_is_ordered_by_id_so_a_later_export_differs_only_where_a_lesson_did() -> None:
    items = shipped()
    ids = dict(bundle.load_ids().skills)
    a = lessons.render_pack(items, {}, 1, ids)
    assert a == lessons.render_pack(list(reversed(items)), {}, 1, ids)
    assert a != lessons.render_pack(items, {}, 2, ids)


def test_importing_the_shipped_lessons_again_changes_nothing(tmp_path: Path, capsys) -> None:
    out = tmp_path / "pack.toml"
    out.write_text(PACK.read_text(encoding="utf-8"), encoding="utf-8")
    version = tomllib.loads(out.read_text(encoding="utf-8"))["version"]
    assert cli.main(["lessons", "import", *written(tmp_path, shipped()), "--out", str(out)]) == 0
    assert tomllib.loads(out.read_text(encoding="utf-8"))["version"] == version
    assert f"{len(shipped())} lessons written" in capsys.readouterr().out


def test_a_changed_lesson_raises_the_version_and_the_others_stay(tmp_path: Path) -> None:
    out = tmp_path / "pack.toml"
    out.write_text(PACK.read_text(encoding="utf-8"), encoding="utf-8")
    before = tomllib.loads(out.read_text(encoding="utf-8"))
    changed = dict(shipped()[0], title="A different title")
    assert cli.main(["lessons", "import", *written(tmp_path, [changed]), "--out", str(out)]) == 0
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
    bad = dict(shipped()[0], id="lesson-bad", skill="science.nowhere.unknown", claims=[])
    try:
        with pytest.raises(SystemExit, match="would not load"):
            cli.main(["lessons", "import", *written(tmp_path, [bad]), "--out", str(out)])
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
    """A lesson added to the pack adds kinds utility@58 does not offer: a grown pack needs the next policy version."""
    frozen = set(policy.LESSON_SKILLS_AT[58])
    if set(lessonmodes.skills()) != frozen:
        assert policy.Policy().version > 58, "the lessons pack grew: add LESSON_SKILLS_AT and OFFERS for a new version"
    offered = {m for m in policy.OFFERS["utility@58"] if m in policy.LESSON_KINDS}
    assert {m.value for m in offered} == {
        lessonmodes.value(k, s)
        for s in frozen
        for k in lessonmodes.KINDS
        if lessonmodes.value(k, s) in {m.value for m in policy.LESSON_KINDS}
    }

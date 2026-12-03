"""The curriculum bundle: the committed copy is one Flashtap can read, `sync` refuses what it cannot, and `drift` finds
where the packs and the bundle disagree.

Drift tests run the real checker over the real packs and bundle, changing one pack in `tmp_path`, so a check that
stopped firing would show here.
"""

import json
import shutil
from pathlib import Path

import pytest

from flashtap import cli, content
from flashtap.content import bundle
from flashtap.content.model import Relation


def exported() -> dict[str, object]:
    return json.loads(bundle.BUNDLE.read_text(encoding="utf-8"))


def test_the_committed_bundle_is_readable_and_names_flashtaps_skills():
    b = bundle.load()
    assert b.meta.implementation == "flashtap"
    assert b.meta.schema_version.startswith(f"{bundle.SCHEMA_MAJOR}.")
    assert len(b.bands) == 8
    ids = b.flashtap_ids()
    assert ids["maths.number.cardinality.give_n"] == "maths.cardinality.give_n"
    assert set(ids.values()) <= set(content.load().skills)


def test_the_packs_and_the_bundle_agree_apart_from_the_notes():
    d = bundle.drift(content.load(), bundle.load())
    assert d.problems == []
    assert d.notes  # edges the research states and the packs do not: for a person to look at


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"schema_version": "2.0.0"}, "this Flashtap reads 1.x"),
        ({"implementation": "other"}, "not flashtap"),
    ],
)
def test_sync_refuses_a_bundle_it_cannot_read(tmp_path: Path, change: dict[str, str], message: str):
    data = exported()
    data["meta"] = {**data["meta"], **change}  # type: ignore[dict-item]
    src = tmp_path / "b.json"
    src.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(bundle.BundleError, match=message):
        bundle.sync(src, tmp_path / "out.json")
    assert not (tmp_path / "out.json").exists()


def test_sync_refuses_what_is_not_a_bundle(tmp_path: Path):
    src = tmp_path / "b.json"
    src.write_text('{"skills": 3}', encoding="utf-8")
    with pytest.raises(bundle.BundleError, match="not a curriculum bundle"):
        bundle.sync(src, tmp_path / "out.json")


def test_sync_copies_the_bytes_so_the_hash_and_the_diff_stay_true(tmp_path: Path):
    out = tmp_path / "deep" / "bundle.json"
    b = bundle.sync(bundle.BUNDLE, out)
    assert out.read_bytes() == bundle.BUNDLE.read_bytes()
    assert b.meta.content_hash == bundle.load().meta.content_hash


def test_the_cli_syncs_and_refuses(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    assert cli.main(["content", "sync", str(bundle.BUNDLE), "--to", str(tmp_path / "b.json")]) == 0
    assert capsys.readouterr().out.startswith("synced curriculum bundle 1.")
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert cli.main(["content", "sync", str(bad), "--to", str(tmp_path / "c.json")]) == 1
    assert "not a curriculum bundle" in capsys.readouterr().err
    assert cli.main(["content", "sync", str(tmp_path / "missing.json")]) == 1


def packs_with(tmp_path: Path, name: str, old: str, new: str) -> content.Registry:
    folder = tmp_path / "packs"
    shutil.copytree(content.PACKS, folder)
    f = folder / name
    text = f.read_text(encoding="utf-8")
    assert old in text
    f.write_text(text.replace(old, new, 1), encoding="utf-8")
    r, problems = content.build(folder)
    assert problems == []
    return r


def test_a_relation_that_differs_is_drift(tmp_path: Path):
    r = packs_with(
        tmp_path,
        "fractions.toml",
        'relation = "facilitates", from = "maths.fractions.half_shape"',
        'relation = "prerequisite_strong", from = "maths.fractions.half_shape"',
    )
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert found == [
        "maths.fractions.half_shape -> maths.fractions.half_amount: the packs have `prerequisite_strong` and the bundle has `facilitates`"
    ]


def test_an_objective_the_bundle_maps_must_be_listed(tmp_path: Path):
    r = packs_with(
        tmp_path, "curriculum-uk-eyfs.toml", 'id = "uk_eyfs.elg.number.1"', 'id = "uk_eyfs.elg.number.renamed"'
    )
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert found == ["uk_eyfs.elg.number.renamed: a pack lists this objective and the bundle does not map it"]


def test_a_deliberate_difference_is_allowed_and_cannot_go_stale(monkeypatch: pytest.MonkeyPatch):
    pair = ("maths.fractions.half_shape", "maths.fractions.half_amount")
    monkeypatch.setattr(bundle, "DELIBERATE", {pair: "kept on purpose"})
    found = [str(p) for p in bundle.drift(content.load(), bundle.load()).problems]
    assert found == [f"{pair[0]} -> {pair[1]}: listed as a deliberate difference but the two now agree: remove it"]


def test_the_relation_words_cover_what_the_bundle_uses():
    used = {e.relation for e in bundle.load().edges}
    assert used <= set(bundle.RELATIONS)
    assert bundle.RELATIONS["spirals-into"] is Relation.RELATED_TO

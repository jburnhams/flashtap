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


def test_the_packs_and_the_bundle_agree():
    d = bundle.drift(content.load(), bundle.load())
    assert d.problems == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"schema_version": "1.2.0"}, "this Flashtap reads 2.x"),
        ({"schema_version": "3.0.0"}, "this Flashtap reads 2.x"),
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


def test_syncing_what_is_committed_changes_nothing(tmp_path: Path):
    """The filter is idempotent: a committed bundle is itself a valid export of what Flashtap plays, byte for byte."""
    out = tmp_path / "deep" / "bundle.json"
    b = bundle.sync(bundle.BUNDLE, out)
    # Compared as text: a Windows checkout may turn the committed file's newlines into CRLF.
    assert out.read_text(encoding="utf-8").splitlines() == bundle.BUNDLE.read_text(encoding="utf-8").splitlines()
    assert b.meta.content_hash == bundle.load().meta.content_hash


def neutral(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    """A research export: the committed bundle with no Flashtap ids, plus a skill Flashtap does not play on a chain.

    DROPPED sits between two skills Flashtap plays (A before it, B after), with a weaker link after it, so the filter
    has a prerequisite chain to join and a skill to drop."""
    data = exported()
    data["meta"] = {k: v for k, v in data["meta"].items() if k != "implementation"}  # type: ignore[union-attr]
    skills = [{k: v for k, v in s.items() if k != "aliases"} for s in data["skills"]]  # type: ignore[union-attr]
    a, b = "maths.number.cardinality.count_objects", "maths.number.cardinality.give_n"
    dropped = {**skills[0], "id": "x.dropped", "title": "A skill Flashtap does not play"}
    data["skills"] = [*skills, dropped]
    data["edges"] = [
        e
        for e in data["edges"]
        if (e["from"], e["to"]) != (a, b)  # type: ignore[union-attr]
    ] + [
        {"from": a, "to": "x.dropped", "relation": "prerequisite-strong", "confidence": "high"},
        {"from": "x.dropped", "to": b, "relation": "prerequisite-strong", "confidence": "low"},
        {"from": a, "to": "x.dropped", "relation": "facilitates"},
    ]
    src = tmp_path / "export.json"
    src.write_text(json.dumps(data), encoding="utf-8")
    return src, data


def test_sync_keeps_what_flashtap_plays_and_joins_chains_across_the_rest(tmp_path: Path):
    src, _ = neutral(tmp_path)
    out = tmp_path / "bundle.json"
    b = bundle.sync(src, out)
    assert "x.dropped" not in {s.id for s in b.skills}
    assert set(b.flashtap_ids()) == set(bundle.load_ids().skills)
    joined = [
        e
        for e in b.edges
        if (e.from_, e.to) == ("maths.number.cardinality.count_objects", "maths.number.cardinality.give_n")
    ]
    assert [(e.relation, e.confidence) for e in joined] == [("prerequisite-strong", "low")]  # the weakest link
    assert all("x.dropped" not in (e.from_, e.to) for e in b.edges)


def test_sync_keeps_a_soft_relation_beside_a_strong_one_and_refuses_an_unknown_word(tmp_path: Path):
    src, data = neutral(tmp_path)
    a, b = "maths.number.cardinality.count_objects", "maths.number.cardinality.give_n"
    data["edges"] = [*data["edges"], {"from": a, "to": b, "relation": "facilitates"}]  # type: ignore[list-item]
    src.write_text(json.dumps(data), encoding="utf-8")
    kept = bundle.sync(src, tmp_path / "bundle.json")
    assert {e.relation for e in kept.edges if (e.from_, e.to) == (a, b)} == {"prerequisite-strong", "facilitates"}
    data["edges"] = [*data["edges"], {"from": a, "to": b, "relation": "prerequisite-weak"}]  # type: ignore[list-item]
    src.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(bundle.BundleError, match="unknown relation 'prerequisite-weak'"):
        bundle.sync(src, tmp_path / "again.json")


def test_sync_turns_a_skill_missing_a_field_into_a_bundle_error(tmp_path: Path):
    src, data = neutral(tmp_path)
    for s in data["skills"]:  # type: ignore[union-attr]
        s.pop("band", None)
    src.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(bundle.BundleError, match="not a curriculum export: KeyError"):
        bundle.sync(src, tmp_path / "bundle.json")
    assert not (tmp_path / "bundle.json").exists()


def test_sync_fails_when_ids_name_a_skill_the_export_lacks(tmp_path: Path):
    src, data = neutral(tmp_path)
    data["skills"] = [s for s in data["skills"] if s["id"] != "maths.number.cardinality.give_n"]  # type: ignore[union-attr]
    src.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(bundle.BundleError, match=r"maths\.number\.cardinality\.give_n"):
        bundle.sync(src, tmp_path / "bundle.json")
    assert not (tmp_path / "bundle.json").exists()


def test_a_pack_skill_with_no_research_node_is_a_problem(tmp_path: Path):
    ids = bundle.load_ids()
    fewer = bundle.Ids({k: v for k, v in ids.skills.items() if v != "maths.cardinality.give_n"}, ids.objectives)
    src, _ = neutral(tmp_path)
    out = tmp_path / "bundle.json"
    b = bundle.sync(src, out, ids_path=write_ids(tmp_path, fewer))
    problems = bundle.drift(content.load(), b).problems
    assert any(
        p.where == "maths.cardinality.give_n" and "ids.toml maps no research skill" in p.message for p in problems
    )


def write_ids(tmp_path: Path, ids: bundle.Ids) -> Path:
    lines = ["[skills]"] + [f'"{k}" = "{v}"' for k, v in ids.skills.items()] + ["", "[objectives]"]
    lines += [f'"{k}" = {json.dumps(list(v))}' for k, v in ids.objectives.items()]
    path = tmp_path / "ids.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_the_cli_syncs_and_refuses(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    assert cli.main(["content", "sync", str(bundle.BUNDLE), "--to", str(tmp_path / "b.json")]) == 0
    assert capsys.readouterr().out.startswith("synced curriculum bundle 2.")
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert cli.main(["content", "sync", str(bad), "--to", str(tmp_path / "c.json")]) == 1
    assert "not a curriculum bundle" in capsys.readouterr().err
    assert cli.main(["content", "sync", str(tmp_path / "missing.json")]) == 1


def packs_folder(tmp_path: Path, name: str, old: str, new: str) -> Path:
    folder = tmp_path / "packs"
    shutil.copytree(content.PACKS, folder)
    f = folder / name
    text = f.read_text(encoding="utf-8")
    assert old in text
    f.write_text(text.replace(old, new, 1), encoding="utf-8")
    return folder


def packs_with(tmp_path: Path, name: str, old: str, new: str) -> content.Registry:
    r, problems = bundle.build(packs_folder(tmp_path, name, old, new))
    assert problems == []
    return r


HALF = ("maths.fractions.half_shape", "maths.fractions.half_amount")  # the bundle states `facilitates` here


def half_edge_args(relation: str) -> tuple[str, str, str, str]:
    old = 'dimensions = { number_range = [2, 12] }\n\n[[skills]]\nid = "maths.fractions.quarter_amount"'
    edge = f'edges = [{{ relation = "{relation}", from = "{HALF[0]}", confidence = "low", source = "src.flashtap_judgement" }}]'
    return "fractions.toml", old, old.replace("\n\n", f"\n{edge}\n\n", 1)


def with_half_edge(tmp_path: Path, relation: str) -> content.Registry:
    """The packaged packs with an edge of their own on the `HALF` pair."""
    return packs_with(tmp_path, *half_edge_args(relation))


def test_the_bundles_edges_are_the_registrys(tmp_path: Path):
    edges = {(e.source, e.target, e.relation) for e in content.load().edges}
    assert (*HALF, Relation.FACILITATES) in edges
    assert ("maths.composition.bonds_to_10", "maths.calculation.add", Relation.PREREQUISITE_STRONG) in edges
    assert all(e.provenance == bundle.SOURCE for e in content.load().imported)


def test_a_pack_edge_that_differs_from_the_bundles_is_drift(tmp_path: Path):
    r = with_half_edge(tmp_path, "prerequisite_strong")
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert found == [
        f"{HALF[0]} -> {HALF[1]}: the packs have `prerequisite_strong` and the bundle has `facilitates`: remove the pack's, or list the pair in DELIBERATE"
    ]


def test_a_pack_edge_the_bundle_also_states_is_a_duplicate(tmp_path: Path):
    name, old, new = half_edge_args("facilitates")[0:3]
    r, problems = bundle.build(packs_folder(tmp_path, name, old, new))
    assert any("facilitates from maths.fractions.half_shape written twice" in str(p) for p in problems)
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert found == [f"{HALF[0]} -> {HALF[1]}: the bundle states `facilitates` here: remove it from the pack"]


def test_an_objective_the_bundle_maps_must_be_listed(tmp_path: Path):
    r = packs_with(
        tmp_path, "curriculum-uk-eyfs.toml", 'id = "uk_eyfs.elg.number.1"', 'id = "uk_eyfs.elg.number.renamed"'
    )
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert found == [
        "uk_eyfs.elg.number.renamed: a pack lists this objective and the bundle does not map it",
        "uk_eyfs.elg.number.1: the bundle maps this objective code (uk_eyfs.maths.number.deep_10) and no pack lists it",
    ]


def test_a_deliberate_entry_with_no_pack_edge_drops_the_bundles_edge_and_is_a_problem(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(bundle, "DELIBERATE", {HALF: "kept on purpose"})
    r, problems = bundle.build()
    assert problems == []
    assert (*HALF, Relation.FACILITATES) not in {(e.source, e.target, e.relation) for e in r.edges}
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert found == [
        f"{HALF[0]} -> {HALF[1]}: listed as a deliberate difference but no pack states an edge here, so the bundle's is dropped for nothing: remove it"
    ]


def test_the_relation_words_cover_what_the_bundle_uses():
    used = {e.relation for e in bundle.load().edges}
    assert used <= set(bundle.RELATIONS)
    assert bundle.RELATIONS["spirals-into"] is Relation.RELATED_TO


def edited(tmp_path: Path, change) -> bundle.Bundle:  # type: ignore[no-untyped-def]
    data = exported()
    change(data)
    return bundle.parse(json.dumps(data))


def half_edge(data: dict[str, object]) -> dict[str, str]:
    return next(
        e
        for e in data["edges"]  # type: ignore[attr-defined]
        if e["from"] == "maths.number.fractions.half_shape" and e["to"] == "maths.number.fractions.half_amount"
    )


def test_an_unknown_relation_on_a_shared_pair_is_a_problem_not_a_dropped_edge(tmp_path: Path):
    b = edited(tmp_path, lambda d: half_edge(d).update(relation="prerequisite_strong"))  # spelt with an underscore
    found = [str(p) for p in bundle.drift(content.load(), b).problems]
    assert found == [
        "maths.fractions.half_shape -> maths.fractions.half_amount: the bundle's relation `prerequisite_strong` is not one this Flashtap knows"
    ]


@pytest.mark.parametrize("strong_first", [True, False])
def test_every_relation_the_bundle_states_on_a_pair_is_imported(tmp_path: Path, strong_first: bool):
    def add_second(d: dict[str, object]) -> None:
        extra = {**half_edge(d), "relation": "prerequisite-strong"}
        edges: list[object] = d["edges"]  # type: ignore[assignment]
        edges.insert(0, extra) if strong_first else edges.append(extra)

    b = edited(tmp_path, add_second)
    got = {e.relation for e in bundle.imported_edges(content.load(), b) if (e.source, e.target) == HALF}
    assert got == {Relation.FACILITATES, Relation.PREREQUISITE_STRONG}


def test_invalid_utf8_is_a_bundle_error_and_leaves_the_committed_bundle_alone(tmp_path: Path):
    src = tmp_path / "b.json"
    src.write_bytes(b'{"meta": "\xff\xfe"}')
    dest = tmp_path / "out.json"
    dest.write_bytes(bundle.BUNDLE.read_bytes())
    with pytest.raises(bundle.BundleError, match="not UTF-8"):
        bundle.sync(src, dest)
    assert dest.read_bytes() == bundle.BUNDLE.read_bytes()


def test_a_failed_write_keeps_the_committed_bundle_and_leaves_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    dest = tmp_path / "out" / "bundle.json"
    bundle.sync(bundle.BUNDLE, dest)
    before = dest.read_bytes()

    def fail(self: Path, target: object) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="disk full"):
        bundle.sync(bundle.BUNDLE, dest)
    assert dest.read_bytes() == before
    assert [p.name for p in dest.parent.iterdir()] == ["bundle.json"]


def test_an_objective_code_the_bundle_gives_that_no_pack_lists_is_a_problem(tmp_path: Path):
    r = packs_with(
        tmp_path, "curriculum-uk-eyfs.toml", 'id = "uk_eyfs.elg.number.1"', 'id = "uk_eyfs.elg.number.renamed"'
    )
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert (
        "uk_eyfs.elg.number.1: the bundle maps this objective code (uk_eyfs.maths.number.deep_10) and no pack lists it"
        in found
    )


def test_an_objective_whose_skills_differ_from_the_bundles_is_a_problem(tmp_path: Path):
    r = packs_with(
        tmp_path,
        "curriculum-uk-ks1.toml",
        'skills = ["maths.verbal_count.one_more"]',
        'skills = ["maths.verbal_count.one_more", "maths.verbal_count.decades"]',
    )
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert any(
        f.startswith(
            "uk_ks1.y1.number.one_more_less: the packs list skills the bundle does not (maths.verbal_count.decades)"
        )
        for f in found
    )


def test_a_deliberate_difference_hides_a_real_mismatch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(bundle, "DELIBERATE", {HALF: "kept on purpose"})
    r = with_half_edge(tmp_path, "prerequisite_strong")
    assert not [p for p in bundle.drift(r, bundle.load()).problems if HALF[0] in str(p)]
    assert (*HALF, Relation.PREREQUISITE_STRONG) in {(e.source, e.target, e.relation) for e in r.edges}


def test_a_deliberate_entry_whose_two_sides_agree_is_stale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(bundle, "DELIBERATE", {HALF: "kept on purpose"})
    r = with_half_edge(tmp_path, "facilitates")
    found = [str(p) for p in bundle.drift(r, bundle.load()).problems]
    assert found == [f"{HALF[0]} -> {HALF[1]}: listed as a deliberate difference but the two now agree: remove it"]


def test_sync_leaves_the_bundle_readable_by_others(tmp_path: Path):
    dest = tmp_path / "bundle.json"
    bundle.sync(bundle.BUNDLE, dest)
    assert dest.stat().st_mode & 0o044 == 0o044

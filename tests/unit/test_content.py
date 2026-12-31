"""The content packs: the shipped ones pass every rule, and each rule refuses the mistake it is there for.

Rule tests copy the real packs into `tmp_path` and add one small pack with the mistake, so they run the real reader and
checker over real files, and a rule that stopped firing would show here.
"""

import shutil
from pathlib import Path

import pytest

from flashtap import content, lexicon, rounds
from flashtap.content import bundle
from flashtap.content.model import Relation


@pytest.fixture
def packs(tmp_path: Path) -> Path:
    folder = tmp_path / "packs"
    shutil.copytree(content.PACKS, folder)
    return folder


def problems_with(folder: Path, toml: str) -> list[str]:
    (folder / "zz-test.toml").write_text(toml, encoding="utf-8")
    _, found = bundle.build(folder)
    return [str(p) for p in found]


HEAD = 'pack = "test"\nversion = 1\ntitle = "Test"\nstatus = "draft"\n'


def test_the_shipped_packs_pass_every_rule():
    r, found = content.build()
    assert found == []
    assert r is not None
    assert content.load().skills.keys() == r.skills.keys()


def test_the_curriculum_goals_come_from_the_bundle_and_all_map_to_skills():
    r = content.load()
    eyfs = [o for o in r.objectives.values() if o.framework == "england-eyfs-2026"]
    assert len(r.objectives) == 122
    assert len(eyfs) == 19
    assert all(o.skills and all(k in r.skills for k in o.skills) for o in r.objectives.values())
    assert {o.stage for o in eyfs} == {"EYFS"}
    assert set(r.frameworks) >= {o.framework for o in r.objectives.values()}


def test_the_first_slice_of_skills_is_there():
    ids = content.load().skills.keys()
    for skill in (
        "maths.counting.objects",
        "maths.cardinality.last_number",
        "maths.subitising.perceptual",
        "maths.numerals.recognise",
        "maths.comparison.more_fewer",
        "literacy.letters.identify",
        "literacy.phonemic.initial_sound",
        "literacy.gpc.grapheme_from_sound",
    ):
        assert skill in ids


def test_every_round_names_skills_that_exist():
    skills = content.load().skills
    assert set(rounds.MODE_SKILLS) == set(rounds.PLAYABLE)
    for ids in rounds.MODE_SKILLS.values():
        assert ids
        assert all(i in skills for i in ids)


def test_phase_2_starts_s_a_t_p_and_every_letter_has_a_sound_by_phase_3():
    ph = content.load().phonics["phonics.ls"]
    assert [g.grapheme for g in ph.sets[0].gpcs] == ["s", "a", "t", "p"]
    assert [g.grapheme for g in ph.sets[1].gpcs] == ["i", "n", "m", "d"]
    single = {g.grapheme for gs in ph.sets for g in gs.gpcs if len(g.grapheme) == 1}
    assert single == set("abcdefghijklmnoprstuvwxyz")  # q is taught as "qu"
    digraphs = {g.grapheme for gs in ph.sets for g in gs.gpcs if len(g.grapheme) == 2}
    assert len(digraphs) >= 10  # the Word Reading goal: "at least 10 digraphs"


def test_words_resolve_to_their_sounds():
    from flashtap import snapshots

    r = content.load()
    words = {snapshots.legacy_word_id(w): w for w in snapshots.load_picture_words()}
    lex_by_id = {t.id: t for t in lexicon.words().all}
    assert [g.key for g in lex_by_id["chicken"].sounds] == ["ch:tʃ", "i:ɪ", "ck:k", "e:e", "n:n"]
    assert [g.key for g in lex_by_id["moon"].sounds] == ["m:m", "oo:uː", "n:n"]
    assert lex_by_id["horse"].onset is not None
    assert lex_by_id["horse"].onset.key == "h:h"
    assert lex_by_id["aeroplane"].onset is None
    assert "chicken" in words
    assert r.resolve("oo") is None  # two sounds: a word must say which
    assert r.resolve("q") is None


def test_decodability_follows_the_sequence():
    from flashtap.content.model import Word

    r = content.load()
    lex_by_id = {t.id: t for t in lexicon.words().all}

    def _after(wid: str) -> str | None:
        t = lex_by_id[wid]
        w = Word(id=t.id, word=t.word, category=t.category, segments=tuple(g.key for g in t.sounds))
        return r.decodable_after(w, "phonics.ls")

    after = {k: _after(k) for k in ("cat", "map", "fox", "ship", "moon", "horse")}
    assert after == {
        "cat": "phonics.ls.p2_set3",
        "map": "phonics.ls.p2_set2",
        "fox": "phonics.ls.p3_set6",
        "ship": "phonics.ls.p3_consonant_digraphs",
        "moon": "phonics.ls.p3_vowel_digraphs",
        "horse": None,
    }


def test_edges_turn_to_one_direction():
    edges = content.load().edges
    e = next(e for e in edges if e.target == "maths.cardinality.give_n")
    assert (e.source, e.relation) == ("maths.cardinality.last_number", Relation.PREREQUISITE_STRONG)
    to = next(e for e in edges if e.source == "maths.counting.objects" and e.relation is Relation.CONFOUNDED_BY)
    assert to.target == "maths.numerals.recognise"


def test_stages_are_labels_from_the_curriculum():
    r = content.load()
    assert r.stages_of("maths.subitising.perceptual") == ["EYFS"]


def test_a_later_stage_skill_needs_no_schema_change(packs):
    # A Key Stage 1 skill and objective: new entries in a new pack, edges back to the early skills, nothing else.
    found = problems_with(
        packs,
        HEAD
        + """
[[skills]]
id = "maths.place_value.hundreds"
title = "Know hundreds in a three-digit number"
strand = "maths.composition"
dimensions = { number_range = [100, 999] }
edges = [{ relation = "prerequisite_strong", from = "maths.composition.bonds_to_10", confidence = "medium", source = "src.flashtap_judgement" }]

""",
    )
    assert found == []


@pytest.mark.parametrize(
    ("toml", "expected"),
    [
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\nedges = [{ relation = "facilitates", to = "x.nowhere", confidence = "low", source = "src.flashtap_judgement" }]\n',
            "x.a: edge end 'x.nowhere' does not exist",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\nedges = [{ relation = "facilitates", to = "maths.counting.objects", confidence = "low", source = "src.nowhere" }]\n',
            "x.a: source 'src.nowhere' does not exist",
        ),
        ('[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "x.nowhere"\n', "x.a: strand 'x.nowhere' does not exist"),
        (
            '[[skills]]\nid = "maths.counting.objects"\ntitle = "Again"\nstrand = "maths.counting"\n',
            "maths.counting.objects: id used twice",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\nedges = [{ relation = "facilitates", to = "x.a", confidence = "low", source = "src.flashtap_judgement" }]\n',
            "x.a: facilitates edge to itself",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\nedges = [\n'
            ' { relation = "related_to", to = "maths.counting.objects", confidence = "low", source = "src.flashtap_judgement" },\n'
            ' { relation = "related_to", to = "maths.counting.objects", confidence = "low", source = "src.flashtap_judgement" },\n]\n',
            "maths.counting.objects: related_to from x.a written twice",
        ),
        ('[[strands]]\nid = "x.s"\ndomain = "x.nowhere"\ntitle = "S"\n', "x.s: domain 'x.nowhere' does not exist"),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\ndimensions = { number_range = [5, 2000] }\n',
            "x.a: number_range [5, 2000] is outside 0 to 1000 or reversed",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\ndimensions = { number_range = ["a", "b"] }\n',
            "x.a: number_range is a range: give [low, high]",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\ndimensions = { number_range = [] }\n',
            "x.a: number_range is a range: give [low, high]",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\ndimensions = { arrangement = ["spiral"] }\n',
            "x.a: arrangement: spiral (allowed: line, scattered, dice, ten_frame, fingers)",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\ndimensions = { colourfulness = ["high"] }\n',
            "x.a: dimension 'colourfulness' does not exist",
        ),
        (
            '[[misconceptions]]\nid = "x.m"\ntitle = "M"\nskills = ["x.nowhere"]\nsigns = "s"\nprobe = "p"\nsource = "src.nowhere"\n',
            "x.m: source 'src.nowhere' does not exist",
        ),
        (
            'words = [{ id = "x_dot", word = "dot", category = "things", picture = "🟣", segments = ["d", "o", "q"] }]\n',
            "x_dot: segment 'q' is not one GPC in the inventory",
        ),
        (
            'words = [{ id = "x_dot", word = "dot", category = "things", segments = ["d", "o", "g"] }]\n',
            "x_dot: segments spell 'dog', not 'dot'",
        ),
        (
            'words = [{ id = "x_dot", word = "dot", category = "things", confusable = ["x_dog"] },'
            ' { id = "x_dog", word = "dog", category = "things", differs = "the barking one" }]\n',
            "x_dot: is confusable with x_dog but does not say how it `differs` (two words kept apart need a differentiator; "
            "words that are interchangeable are one word and an alias)",
        ),
        (
            'words = [{ id = "x_dot", word = "dot", category = "things", confusable = ["x_nowhere"], differs = "x" }]\n',
            "x_dot: confusable 'x_nowhere' is not a word",
        ),
        (
            'words = [{ id = "x_dot", word = "dot", category = "things", confusable = ["x_dot"], differs = "x" }]\n',
            "x_dot: a word is not confusable with itself",
        ),
        (
            'words = [{ id = "x_dot", word = "dot", category = "things", aliases = [{ word = "dog", onset = "d" }] },'
            ' { id = "x_dog", word = "dog", category = "things" }]\n',
            "x_dot: alias 'dog' is also the word 'x_dog': overlapping names are not told apart; make the two `confusable` instead",
        ),
        (
            'words = [{ id = "x_dot", word = "dot", category = "things", onset = "t" }]\n',
            "x_dot: onset 't' is not how 'dot' starts",
        ),
        (
            'words = [{ id = "dog", word = "dog", category = "animals", picture = "noto:dog" },'
            ' { id = "x_dog", word = "dog", category = "animals", picture = "noto:dog" }]\n',
            "x_dog: picture noto:dog is also dog",
        ),
        (
            '[[phonics]]\nid = "x.ph"\ntitle = "P"\nsource = "src.nowhere"\n[[phonics.sets]]\nid = "x.ph.one"\ntitle = "One"\n'
            'gpcs = [{ grapheme = "s", phoneme = "s" }, { grapheme = "s", phoneme = "s" }]\n',
            "x.ph: s:s taught twice",
        ),
    ],
)
def test_check_refuses(packs, toml, expected):
    found = problems_with(packs, HEAD + toml)
    assert any(f.startswith(expected) for f in found), found


def test_check_finds_a_prerequisite_cycle(packs):
    found = problems_with(
        packs,
        HEAD + '[[skills]]\nid = "maths.cycle"\ntitle = "C"\nstrand = "maths.counting"\nedges = [\n'
        ' { relation = "prerequisite_strong", from = "maths.cardinality.give_n", confidence = "low", source = "src.flashtap_judgement" },\n'
        ' { relation = "prerequisite_strong", to = "maths.counting.objects", confidence = "low", source = "src.flashtap_judgement" },\n]\n',
    )
    cycles = [f for f in found if "prerequisite_strong cycle" in f]
    assert len(cycles) == 1
    assert "maths.cycle" in cycles[0]
    assert "maths.counting.objects" in cycles[0]


def test_a_facilitates_loop_is_allowed(packs):
    # Only prerequisite_strong and part_of must be acyclic: two skills can help each other.
    found = problems_with(
        packs,
        HEAD + '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\nedges = [\n'
        ' { relation = "facilitates", to = "maths.counting.objects", confidence = "low", source = "src.flashtap_judgement" },\n'
        ' { relation = "facilitates", from = "maths.counting.objects", confidence = "low", source = "src.flashtap_judgement" },\n]\n',
    )
    assert found == []


@pytest.mark.parametrize(
    ("toml", "expected"),
    [
        ('[[skills]]\nid = "Bad Id"\ntitle = "A"\nstrand = "maths.counting"\n', "is not an id"),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\ncolour = "red"\n',
            "Extra inputs are not permitted",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\nedges = [{ relation = "facilitates", confidence = "low", source = "s.x" }]\n',
            "an edge names exactly one of to or from",
        ),
        (
            '[[skills]]\nid = "x.a"\ntitle = "A"\nstrand = "maths.counting"\nedges = [{ relation = "comes_before", to = "x.b", confidence = "low", source = "s.x" }]\n',
            "relation",
        ),
        ('[[dimensions]]\nid = "x.d"\ntitle = "D"\nkind = "range"\nlow = 5\nhigh = 1\n', "a range needs low <= high"),
        ('[[dimensions]]\nid = "x.d"\ntitle = "D"\nkind = "set"\n', "a set needs values"),
        ('[[dimensions]]\nid = "x.d"\ntitle = "D"\nkind = "ordered"\nvalues = ["a", "a"]\n', "repeated values"),
        (
            'words = [{ id = "x_w", word = "cat", category = "c", onset = "c", segments = ["c", "a", "t"] }]\n',
            "give segments or onset",
        ),
        (
            '[[objectives]]\nid = "x.o"\nstage = "EYFS"\narea = "A"\ntext = "T"\nskills = ["x.nowhere"]\n',
            "Extra inputs are not permitted",  # objectives are the bundle's, never a pack's
        ),
        ('[[sources]]\nid = "s.x"\ntitle = "S"\nurl = "http://example.com"\n', "url"),
    ],
)
def test_read_refuses_a_malformed_entry(packs, toml, expected):
    found = problems_with(packs, HEAD + toml)
    assert any(f.startswith("zz-test.toml:") and expected in f for f in found), found


def test_read_refuses_a_file_that_is_not_toml(packs):
    found = problems_with(packs, "this is = = not toml")
    assert any(f.startswith("zz-test.toml: not TOML") for f in found), found


def test_read_refuses_an_empty_folder(tmp_path):
    _, found = content.build(tmp_path)
    assert [str(p) for p in found] == [f"{tmp_path}: no *.toml packs"]


def test_load_refuses_bad_packs(packs):
    problems_with(packs, "not toml at all = =")
    with pytest.raises(content.ContentError, match=r"1 content problem\(s\); first: zz-test.toml: not TOML"):
        content.load(packs)


def test_the_summary_flattens_the_registry():
    s = content.summarise(content.load(), {m.value: ids for m, ids in rounds.MODE_SKILLS.items()})
    by_id = {k.id: k for k in s.skills}
    count = by_id["maths.counting.objects"]
    assert count.domain == "Mathematics"
    assert count.strand == "Counting objects"
    assert count.modes == [
        "counting",
        "rekenrek",
        "ten_frame",
        "which_group",
    ]  # every kind that plays it, by name (0.53.0 adds ten frame)
    assert "EYFS" in count.stages
    assert {n.skill for n in count.needs} == {"Say the number names in order", "Touch or tag each thing once"}
    assert any(
        e.relation == "confounded_by" and e.skill == "Find the numeral for a spoken number" for e in count.leads_to
    )
    assert by_id["maths.cardinality.last_number"].misconceptions == ["Counts again when asked how many"]
    deep = next(o for o in s.objectives if o.id == "uk_eyfs.maths.number.deep_10")
    assert deep.curriculum == "EYFS statutory framework (England)"
    assert deep.stage == "EYFS"
    assert "Give a number of things" in deep.skills
    first = s.phonics[0].sets[0]
    assert (first.title, [g.grapheme for g in first.gpcs]) == ("Phase 2, set 1", ["s", "a", "t", "p"])
    assert first.words == []  # s, a, t, p alone make no word in the pack
    assert "map" in s.phonics[0].sets[1].words
    assert {p.id for p in s.packs} >= {"core", "maths.number", "literacy.early"}


def test_the_lexicon_comes_from_the_wordlist_snapshot():
    from flashtap import snapshots

    entries = snapshots.load_picture_words()
    assert len(entries) == len(lexicon.words().all) == 192


def test_every_sound_is_heard_in_three_words_spelt_with_its_letters():
    from flashtap.content.model import GPC

    for g in lexicon.words().gpcs:
        assert len(g.words) == 3, g.key
    assert GPC(grapheme="oo", phoneme="uː", example="moon", examples=("zoo", "food")).words == ("moon", "zoo", "food")
    with pytest.raises(ValueError, match="'bat' is not spelt with 'sh'"):
        GPC(grapheme="sh", phoneme="ʃ", example="ship", examples=("bat",))
    with pytest.raises(ValueError, match="examples without an example"):
        GPC(grapheme="sh", phoneme="ʃ", examples=("ship",))


def test_registry_handles_maps_stories_lessons_and_word_helpers():
    from flashtap.content.model import Alias, Pack, PackLesson, PackMap, PackRegion, PackStory, Word
    from flashtap.content.registry import Registry

    base = content.load()
    ph_id = next(iter(base.phonics))
    w1 = Word(
        id="synth_cat",
        word="cat",
        category="animals",
        segments=("c", "a", "t"),
        aliases=(Alias(word="kitty", onset="k"),),
        confusable=("synth_hat",),
        differs="animal vs hat",
    )
    w2 = Word(id="synth_hat", word="hat", category="clothes", onset="h")
    w_empty = Word(id="synth_empty", word="zz", category="other")
    m = PackMap(
        id="synth.map",
        title="Map",
        aspect=1.0,
        skill="geography.location.uk_countries",
        regions=(
            PackRegion(id="a", label="A", points=((0.1, 0.1), (0.9, 0.1), (0.5, 0.3))),
            PackRegion(id="b", label="B", points=((0.1, 0.4), (0.9, 0.4), (0.5, 0.6))),
            PackRegion(id="c", label="C", points=((0.1, 0.7), (0.9, 0.7), (0.5, 0.9))),
        ),
    )
    st = PackStory(id="synth-st", title="S", paragraphs=("Pip ran.",))
    ls = PackLesson(id="synth-ls", title="L", skill="science.biology.common_plants_and_structure", lesson="{}")
    reg = Registry(
        [
            *base.packs,
            Pack(
                pack="x.helpers",
                version=1,
                title="Helpers",
                status="draft",
                words=(w1, w2, w_empty),
                maps=(m,),
                stories=(st,),
                lessons=(ls,),
            ),
        ]
    )
    assert set(reg.maps) == {"synth.map"}
    assert set(reg.stories) == {"synth-st"}
    assert set(reg.lessons) == {"synth-ls"}
    assert reg.resolve("c") is not None
    assert reg.resolve("th:ð") is not None
    assert reg.word_gpcs(w1)
    assert reg.onset(w2) is not None
    assert reg.onset(w_empty) is None
    assert reg.alias_onsets(w1)
    assert reg.confusable_ids(w2) == ("synth_cat",)
    assert reg.decodable_after(w1, ph_id) is not None
    assert reg.decodable_after(w2, ph_id) is None
    assert reg.decodable_after(Word(id="synth_qq", word="qq", category="other", segments=("qq",)), ph_id) is None
    from flashtap.content import summary

    assert summary.summarise(reg, {}).phonics


def test_content_summary_decodable_from_snapshots_edge_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    from flashtap import snapshots
    from flashtap.content import summary

    base = content.load()

    def _sw(wid: str, word: str, segments: tuple[str, ...]) -> snapshots.SnapshotWord:
        return snapshots.SnapshotWord(
            id=wid,
            word=word,
            aliases=(),
            category="other",
            related_confusables=(),
            differs="",
            plural="",
            article="",
            colour="",
            shape="",
            ipa="",
            syllables=1,
            tier=1,
            picture_ref=word,
            status="draft",
            segments=segments,
            onset="",
            decodable=bool(segments),
            sources=(),
            skills=(),
        )

    words = (
        _sw("w-empty", "blank", ()),
        _sw("w-bad", "bad", ("not_a_gpc",)),
        _sw("w-sat", "sat", ("s", "a", "t")),
        _sw("w-unmatched", "sit", ("i",)),
        _sw("w-part", "sap", ("s", "not_a_gpc")),
    )
    monkeypatch.setattr(snapshots, "load_picture_words", lambda: words)
    ph_id, ph = next(iter(base.phonics.items()))
    monkeypatch.setitem(base.phonics, ph_id, ph.model_copy(update={"sets": ph.sets[:1]}))
    out = summary.summarise(base, {})
    assert out.phonics
    # Ensure `w-sat` resolves to phase 2 set 1, while empty/bad/unmatched do not raise.
    assert "sat" in out.phonics[0].sets[0].words
    assert "sap" not in out.phonics[0].sets[0].words  # one sound of it is unknown


def test_bundle_parse_adapted_and_sync_error_paths(tmp_path: Path) -> None:
    import json

    raw = json.loads(bundle.BUNDLE.read_text(encoding="utf-8"))
    bad_schema = {**raw, "meta": {**raw["meta"], "schema_version": "99.0"}}
    with pytest.raises(bundle.BundleError, match=r"bundle schema 99\.0"):
        bundle.parse(json.dumps(bad_schema))
    bad_impl = {**raw, "meta": {**raw["meta"], "implementation": "other"}}
    with pytest.raises(bundle.BundleError, match="not flashtap"):
        bundle.parse(json.dumps(bad_impl))

    ids = bundle.Ids(skills={"a": "a", "c": "c"}, frameworks={})
    export_bad_rel = {
        "meta": {"schema_version": f"{bundle.SCHEMA_MAJOR}.0", "content_hash": "h"},
        "skills": [
            {"id": "a", "band": "b", "subject": "s", "strand": "t"},
            {"id": "c", "band": "b", "subject": "s", "strand": "t"},
        ],
        "edges": [{"from": "a", "to": "c", "relation": "mystery"}],
    }
    with pytest.raises(bundle.BundleError, match="unknown relation"):
        bundle.adapted(export_bad_rel, ids)

    # Collapsed chain weaker confidence helper (`_collapse`).
    collapsed = bundle._collapse(  # pyright: ignore[reportPrivateUsage]
        [
            {"from": "a", "to": "b", "relation": "prerequisite-strong", "confidence": "high"},
            {"from": "b", "to": "c", "relation": "prerequisite-strong", "confidence": "low"},
        ],
        {"a", "c"},
    )
    assert collapsed == [{"from": "a", "to": "c", "relation": "prerequisite-strong", "confidence": "low"}]

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{bad", encoding="utf-8")
    with pytest.raises(bundle.BundleError, match="not a curriculum bundle"):
        bundle.sync(bad_json, dest=tmp_path / "out.json")
    non_obj = tmp_path / "arr.json"
    non_obj.write_text("[]", encoding="utf-8")
    with pytest.raises(bundle.BundleError, match="not an object"):
        bundle.sync(non_obj, dest=tmp_path / "out.json")

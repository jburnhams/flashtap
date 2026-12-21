"""Aggregated Track A Wave 3 completeness and registration checks (262 native, 78 deferred story/lesson)."""

from __future__ import annotations

from flashtap import rounds
from flashtap.templates.families import ALL_BUILDERS, ALL_GENERATORS, wave3_choose_literacy, wave3_phonics, wave3_twins
from flashtap.templates.families.wave2 import WAVE2_BUILDERS, WAVE2_GENERATORS
from flashtap.templates.families.wave3 import WAVE3_BUILDERS, WAVE3_GENERATORS
from flashtap.templates.pool_pick import POOL_PICK_SPECS
from flashtap.templates.registry import default_registry
from flashtap.templates.seed import NATIVE_BUILDERS

_DEFERRED_MODULES = frozenset({"flashtap.kinds.story_rounds", "flashtap.kinds.lesson_rounds"})


def test_wave3_slices_are_disjoint_and_cover_all_141_remaining_modes() -> None:
    slice_keys = (
        set(wave3_twins.BUILDERS),
        set(wave3_choose_literacy.BUILDERS),
        set(wave3_phonics.BUILDERS),
    )
    assert len(slice_keys[0]) == 67
    assert len(slice_keys[1]) == 20
    assert len(slice_keys[2]) == 54
    assert not (slice_keys[0] & slice_keys[1])
    assert not (slice_keys[0] & slice_keys[2])
    assert not (slice_keys[1] & slice_keys[2])
    assert len(WAVE3_BUILDERS) == 141
    assert set(WAVE3_BUILDERS) == slice_keys[0] | slice_keys[1] | slice_keys[2]

    spec_modes = set(POOL_PICK_SPECS)
    wave12_modes = set(ALL_BUILDERS) - set(WAVE3_BUILDERS)
    assert len(spec_modes) == 11
    assert len(WAVE2_BUILDERS) == 82
    assert len(wave12_modes) == 110
    assert not (set(WAVE3_BUILDERS) & wave12_modes)
    assert not ({m.value for m in WAVE3_BUILDERS} & spec_modes)
    assert len(NATIVE_BUILDERS) == 262


def test_only_deferred_story_and_lesson_modes_remain_on_legacy() -> None:
    remaining = [m for m in rounds.PLAYABLE if m not in NATIVE_BUILDERS]
    assert len(remaining) == 78
    non_deferred = [
        m.value
        for m in remaining
        if rounds.TEMPLATES[m].build.__module__ not in _DEFERRED_MODULES
        and not m.value.startswith(("story_", "lesson_"))
    ]
    assert non_deferred == []


def test_wave3_generators_are_registered_without_duplicates() -> None:
    assert len(wave3_twins.GENERATORS) == 0
    assert len(wave3_choose_literacy.GENERATORS) == 6
    assert len(wave3_phonics.GENERATORS) == 7
    assert len(WAVE3_GENERATORS) == 13
    assert len(WAVE2_GENERATORS) == 26
    assert len(ALL_GENERATORS) == 48

    reg = default_registry()
    caps = reg.capabilities()
    refs = [(c["ref"], c["version"]) for c in caps]
    assert len(refs) == len(set(refs))
    assert len(refs) == 67
    wave3_refs = {(g.ref, g.version) for g in WAVE3_GENERATORS}
    assert wave3_refs <= set(refs)

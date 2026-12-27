"""Shared pytest configuration. Hermetic tests (own home and data folder, no network, no stray override variables), the `integration` marker on tests/integration and the
`http_server` / `live_app` / `fake_*` fixtures all come from the strata-python plugin, configured in pyproject.toml. Add a fixture here only when both suites need it."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from strata_python import oslib

from flashtap.mechanics import Mode


@pytest.fixture(autouse=True)
def _learner_records(db_env: str, monkeypatch: pytest.MonkeyPatch):
    """Every test's app records into its own fresh, migrated database (strata_python.db's `db_env`: SQLite copied from
    a template migrated once per run; `pytest --pg` for a throwaway Postgres), never the owner's."""
    from flashtap import wordsource
    from flashtap.templates import native_body

    monkeypatch.setenv("FLASHTAP_LIVE_WORDS", "0")
    wordsource.forget()
    native_body.clear_template_cache()
    yield db_env
    wordsource.forget()
    native_body.clear_template_cache()


# The seeds of the small sweep the tests use in place of the real one (`voice.swept`): every kind, every number of
# choices and every step, a few rounds each. The real sweep's reach (that its thousands of seeds say every line) is
# checked by the tests marked with `full_sweep`, run on one CI leg (RUN_FULL_SWEEP=1; tests/README.md).
SMALL_SWEEP = (30, 30)


def _shared(
    tmp_path_factory: pytest.TempPathFactory,
    worker_id: str,
    name: str,
    seeds: int,
    step_seeds: int,
    extra_modes: tuple[Mode, ...] = (),
) -> str:
    """A sweep's lines as `voice.LINES_FILE`, made once for the whole run and shared by every xdist worker through the
    run's base folder, under a lock, so the first worker sweeps and the rest read what it wrote (0.44.0: the tests had
    swept once a process, minutes of CPU each, and three voice builds at once went past the 300 s limit)."""
    from flashtap import voice
    from flashtap.templates import native_body
    from flashtap.templates.families.overlays import use_overlay_pool
    from tests import _synthetic as syn

    shared = tmp_path_factory.getbasetemp() if worker_id == "master" else tmp_path_factory.getbasetemp().parent
    out = shared / f"{name}.json"
    specs = syn.synthetic_legacy_mode_templates()
    if extra_modes:
        specs = {**specs, **syn.synthetic_templates_for_modes(extra_modes)}
    with (
        native_body.use_template_specs(specs),
        use_overlay_pool(stories=syn.synthetic_story_overlays(), lessons=syn.synthetic_lesson_overlays()),
        (shared / f"{name}.lock").open("a+") as lock,
        oslib.file_lock(lock),
    ):
        key = voice.fingerprint()
        if not out.exists() or voice.Swept.model_validate_json(out.read_text(encoding="utf-8")).key != key:
            out.write_text(voice.swept(seeds, step_seeds).model_dump_json(), encoding="utf-8")
    return out.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def swept(tmp_path_factory: pytest.TempPathFactory, worker_id: str) -> str:
    """The small sweep's lines (`SMALL_SWEEP`), for tests of how the lines are made, kept and voiced."""
    return _shared(
        tmp_path_factory,
        worker_id,
        "voice-lines-small",
        *SMALL_SWEEP,
        extra_modes=(Mode.CLOCK_MINUTES, Mode.BLEND_CONTINUOUS),
    )


@pytest.fixture(scope="session")
def full_sweep(tmp_path_factory: pytest.TempPathFactory, worker_id: str) -> set[str]:
    """The real sweep's lines, for the tests of its reach only (`full_sweep` marker)."""
    from flashtap import voice

    kept = _shared(tmp_path_factory, worker_id, "voice-lines-full", voice.SWEEP_SEEDS, voice.STEP_SEEDS)
    return set(voice.Swept.model_validate_json(kept).lines)


@pytest.fixture
def voice_lines(swept: str) -> Iterator[Path]:
    """The small sweep's lines put where this test's `voice.lines()` reads them (`voice.LINES_FILE` in its home)."""
    from flashtap import voice
    from flashtap.templates import native_body
    from tests import _synthetic as syn

    swept_data = voice.Swept.model_validate_json(swept)
    swept_ids = set(syn.synthetic_legacy_mode_templates()) | {Mode.CLOCK_MINUTES.value, Mode.BLEND_CONTINUOUS.value}
    active_ids = set(native_body.available_template_ids())
    assert active_ids <= swept_ids, f"voice_lines missing modes: {sorted(active_ids - swept_ids)}"
    path = voice.home() / voice.LINES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    # Reuse the cached subset sweep under the caller's active fingerprint so `voice.kept()` never triggers a 2M-round
    # sweep under pytest-randomly, after asserting above that every active template ID was covered by `swept`.
    aligned = swept_data.model_copy(update={"key": voice.fingerprint()})
    path.write_text(aligned.model_dump_json(), encoding="utf-8")
    voice.kept.cache_clear()
    try:
        yield path
    finally:
        voice.kept.cache_clear()

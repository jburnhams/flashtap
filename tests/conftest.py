"""Shared pytest configuration. Hermetic tests (own home and data folder, no network, no stray override variables), the `integration` marker on tests/integration and the
`http_server` / `live_app` / `fake_*` fixtures all come from the strata-python plugin, configured in pyproject.toml. Add a fixture here only when both suites need it."""

from pathlib import Path

import pytest
from strata_python import oslib


@pytest.fixture(autouse=True)
def _learner_records(db_env: str) -> str:
    """Every test's app records into its own fresh, migrated database (strata_python.db's `db_env`: SQLite copied from
    a template migrated once per run; `pytest --pg` for a throwaway Postgres), never the owner's."""
    return db_env


@pytest.fixture(scope="session")
def swept(tmp_path_factory: pytest.TempPathFactory, worker_id: str) -> str:
    """`voice.lines()` as its kept file, swept once for the whole run: the sweep is minutes of CPU, and three voice
    builds each sweeping at once on a four-core runner went past the 300 s limit, and four unit tests each swept in
    their own process (0.44.0). Shared by every xdist worker
    through the run's base folder, under a lock, so the first worker sweeps and the rest read what it wrote."""
    from flashtap import voice

    shared = tmp_path_factory.getbasetemp() if worker_id == "master" else tmp_path_factory.getbasetemp().parent
    out = shared / "voice-lines.json"
    with (shared / "voice-lines.lock").open("a+") as lock, oslib.file_lock(lock):
        key = voice.fingerprint()
        if not out.exists() or voice.Swept.model_validate_json(out.read_text(encoding="utf-8")).key != key:
            out.write_text(voice.Swept(key=key, lines=voice.swept_lines()).model_dump_json(), encoding="utf-8")
    return out.read_text(encoding="utf-8")


@pytest.fixture
def voice_lines(swept: str) -> Path:
    """The swept lines put where this test's voice build reads them (`voice.LINES_FILE` in its isolated home)."""
    from flashtap import voice

    path = voice.home() / voice.LINES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(swept, encoding="utf-8")
    return path

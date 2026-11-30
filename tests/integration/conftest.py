"""Integration-suite fixtures: the CLI (in-process and as a real process) and the HTTP API over real on-disk settings."""

import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from strata_python import oslib
from strata_python.db.web import database
from strata_python.testing import CliResult, run_cli, run_module

SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src"))


@pytest.fixture
def cli() -> Callable[..., CliResult]:
    """`cli('round', '--seed', 1)` -> CliResult(stdout, stderr, code), in this process."""
    from flashtap import cli as C

    return lambda *args, check=True: run_cli(C.main, *args, check=check)


@pytest.fixture
def cli_subprocess() -> Callable[..., CliResult]:
    """The same through a real `python -m flashtap` process: the entry-point smoke test."""
    return lambda *args, check=True: run_module("flashtap", *args, src=SRC, check=check)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """The HTTP API over the real settings file and a fresh learner database (tests/conftest.py)."""
    from flashtap.server.app import create_app

    app = create_app()
    yield TestClient(app)
    database(app).close()  # the learner database, if a learner route opened it


@pytest.fixture(scope="session")
def swept(tmp_path_factory: pytest.TempPathFactory, worker_id: str) -> str:
    """`voice.lines()` as its kept file, swept once for the whole run: the sweep is minutes of CPU, and three voice
    builds each sweeping at once on a four-core runner went past the 300 s limit (0.44.0). Shared by every xdist worker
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

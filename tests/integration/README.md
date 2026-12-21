# Integration tests

Shared commands, layout, hermetic setup and file-ownership rules are in [`tests/README.md`](../README.md); read that first. This file is owned by integration-test work.

These run the program's boundaries end to end: the command line (in-process and as a subprocess) and the HTTP API over real on-disk files.

## Fixtures (`conftest.py`)

| Fixture | What it gives you |
| --- | --- |
| `cli` | `cli('round', '--seed', '7', '--json')` -> `Result(stdout, stderr, code, out)`, **in process** (fast). Raises with the output on a non-zero exit unless `check=False`. |
| `cli_subprocess` | The same through a real `python -m flashtap` process: entry-point smoke test, and anything that must not share this process's state. |
| `client` | A FastAPI `TestClient` over the real on-disk state. |

## Coverage

Not gated. `pytest tests/integration -n auto --cov --cov-fail-under=0 --cov-report=term-missing`.

`test_etch_pilot_service.py` (`test_etch_pilot` already exists in `tests/unit/`; the suffix keeps standard module imports unambiguous) imports all 192 exact references with the real Etch importer, serves Etch on a loopback `live_app`
with a temporary SQLite database, and checks SVG and PNG responses through the shared client. The pinned development
service and public Noto input are documented in `docs/etch-pilot.md`. It never consults an ambient database or remote
service.

| Area | Tests |
| --- | --- |
| `cli.py` | `test_cli_end_to_end.py`: a seeded round in process and as a real subprocess, settings that persist |
| `server/app.py` | `test_server_api.py`: the app on a loopback port: modes, a seeded round, settings changing the next round |

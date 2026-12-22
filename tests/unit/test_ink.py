"""Pen recordings kept beside an attempt, and gone with the learner."""

from __future__ import annotations

from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from flashtap.learners import ink
from flashtap.server.app import create_app, database
from flashtap.templates import native_body
from tests import _synthetic as syn
from tests.unit.test_teacher import play

RECORDING: dict[str, Any] = {
    "format": "strata.ink",
    "version": 1,
    "sheet": {"width": 1000, "height": 700},
    "device": {"dpr": 2, "unitsPerPx": 0.5},
    "startedAt": 0,
    "events": [{"seq": 1, "t": 1, "type": "fill", "object": "a", "ink": "red"}],
}


@pytest.fixture
def client():
    with native_body.use_template_specs(syn.synthetic_legacy_mode_templates()):
        app = create_app()
        yield TestClient(app)
        database(app).close()


def test_a_recording_is_kept_with_its_attempt_and_goes_with_the_learner(client: TestClient) -> None:
    learner = client.post("/api/learners", json={"nickname": "Fox"}).json()["id"]
    play(client, learner, [True])
    event = f"{learner[:8]}{0:024d}"
    assert client.put(f"/api/attempts/{'0' * 32}/ink", json=RECORDING).status_code == 404
    assert client.put(f"/api/attempts/{event}/ink", json={"format": "other"}).status_code == 400
    assert client.put(f"/api/attempts/{event}/ink", json={**RECORDING, "version": 9}).status_code == 400
    huge = {**RECORDING, "padding": "x" * ink.MAX_BYTES}
    assert client.put(f"/api/attempts/{event}/ink", json=huge).status_code == 413
    res = client.put(f"/api/attempts/{event}/ink", json=RECORDING)
    assert res.status_code == 204, res.text
    assert client.put(f"/api/attempts/{event}/ink", json=RECORDING).status_code == 204  # a retry
    assert client.put(f"/api/attempts/{event}/ink", json={**RECORDING, "events": []}).status_code == 409

    kept = ink.store(database(cast("Any", client.app)).engine())
    path = kept.path_of(event)
    assert path is not None
    assert path.is_file()
    assert client.delete(f"/api/learners/{learner}").status_code == 204
    assert not path.exists()

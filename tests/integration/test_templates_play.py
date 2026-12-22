"""Playing a `game_engine` round through the API."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient
from strata_python.templates.store import TemplateStore

from flashtap.learners import db as learner_db
from flashtap.learners import models
from flashtap.server.app import create_app, database
from tests import _synthetic as syn

SPECS = {t.id: t for t in syn.synthetic_templates_for_all_generators()}


def test_a_game_is_stepped_from_its_log() -> None:
    app = create_app()
    client = TestClient(app)
    engine = database(app).engine()
    learner_db.PROJECT.upgrade(engine)
    TemplateStore(engine, models.TEMPLATES).save_version(SPECS["syn_game_engine"], author="human", note="test")

    round_ = client.get("/api/v1/templates/syn_game_engine/round", params={"seed": 5}).json()
    opening = round_["stimulus"]["view"]
    body: dict[str, Any] = {
        "seed": 5,
        "level": round_["level"],
        "events": opening["events"],
        "action": {"type": "draw"},
    }
    drawn = client.post("/api/v1/templates/syn_game_engine/play", json=body)
    assert drawn.status_code == 200, drawn.text
    assert len(drawn.json()["view"]["events"]) > len(opening["events"])

    forged = [dict(e) for e in drawn.json()["view"]["events"]]
    forged[0]["value"] = [99]
    assert client.post("/api/v1/templates/syn_game_engine/play", json={**body, "events": forged}).status_code == 400
    assert client.post("/api/v1/templates/nothing/play", json=body).status_code == 404

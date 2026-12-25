"""Approved artwork a template names is copied into the package, and then it counts as there and is drawn."""

import threading
import urllib.error
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from strata_python.templates import VerificationContext

from flashtap import artwork
from flashtap.cli import main
from flashtap.server.app import create_app
from flashtap.templates import api, runtime, seed, wanted
from flashtap.templates.helpers import restore_icon_prefix
from tests._synthetic import synthetic_templates_for_all_generators


class _Etch(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        ok = "name=farm+yard+scene" in self.path or "name=bendy+straw" in self.path
        self.send_response(200 if ok else 404)
        self.end_headers()
        self.wfile.write(b"<svg/>" if ok else b"{}")

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def held(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    tmp_path = tmp_path / "art"
    tmp_path.mkdir()
    monkeypatch.setattr(artwork, "DIR", tmp_path)
    (tmp_path / "scene-gone.svg").write_text("<svg/>")
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Etch)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    refs = ["scene:farm-yard", "picture:bendy-straw", "diagram:water-cycle"]
    assert artwork.fetch(url, refs, tmp_path) == ["picture:bendy-straw", "scene:farm-yard"]
    seed.catalogue_assets.cache_clear()
    yield tmp_path
    server.shutdown()
    server.server_close()
    artwork.held.cache_clear()
    seed.catalogue_assets.cache_clear()


def test_approved_artwork_is_there_and_drawn(held: Path) -> None:
    assert sorted(p.name for p in held.iterdir()) == ["picture-bendy-straw.svg", "scene-farm-yard.svg"]
    assert {"scene:farm-yard", "picture:bendy-straw", "bendy-straw"} <= set(seed.catalogue_assets())
    assert runtime.drawable("scene:farm-yard") == "art:scene-farm-yard"
    assert runtime.drawable("picture:bendy-straw") == "art:picture-bendy-straw"
    assert restore_icon_prefix("bendy-straw") == "art:picture-bendy-straw"
    assert runtime.drawable("diagram:water-cycle") is None
    assert runtime.drawable("picture:dog") == restore_icon_prefix("dog") == "noto:dog"


def test_the_etch_address_must_be_a_web_one() -> None:
    with pytest.raises(ValueError, match="http"):
        artwork.fetch("file:///etc", [])


def test_the_command_copies_what_live_templates_name_and_the_server_serves_it(
    db_engine: Engine, held: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (ruler,) = [t for t in synthetic_templates_for_all_generators() if t.generator.ref == "strata.maths.ruler"]
    spec = ruler.model_dump(mode="json")
    spec["icon"] = {"picture": "picture:bendy-straw"}
    spec["title"] = "scene:farm-yard"
    spec["extensions"] = {
        "assets": {"scene:farm-yard": {"description": "A farm yard.", "requirements": ["three hens"]}}
    }
    saved, report = api.save_version(db_engine, spec["id"], api.SaveVersionIn(spec=spec, author="human"))
    assert saved is not None, report.issues
    monkeypatch.setattr("flashtap.learners.db.open_engine", lambda: db_engine)
    monkeypatch.setattr(db_engine, "dispose", lambda: None)
    monkeypatch.delenv("FLASHTAP_ETCH_URL", raising=False)

    with pytest.raises(SystemExit, match="FLASHTAP_ETCH_URL"):
        main(["templates", "artwork"])
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Etch)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert main(["templates", "artwork", "--etch", f"http://127.0.0.1:{server.server_address[1]}"]) == 0
    finally:
        server.shutdown()
        server.server_close()
    assert "2 of 2 have approved artwork" in capsys.readouterr().out
    assert TestClient(create_app()).get("/pictures/art/scene-farm-yard.svg").content == b"<svg/>"


def test_an_answer_that_is_no_svg_is_refused_and_a_failing_etch_is_not_a_missing_picture(tmp_path: Path) -> None:
    class Bad(_Etch):
        def do_GET(self) -> None:
            self.send_response(500 if "boom" in self.path else 200)
            self.end_headers()
            self.wfile.write(b"<html>")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Bad)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with pytest.raises(ValueError, match="not an SVG"):
            artwork.fetch(url, ["picture:dog"], tmp_path)
        with pytest.raises(urllib.error.HTTPError):
            artwork.fetch(url, ["picture:boom"], tmp_path)
    finally:
        server.shutdown()
        server.server_close()


def test_artwork_counts_as_there_over_a_snapshot_pinned_before_it(held: Path) -> None:
    spec = {"title": "scene:farm-yard", "icon": {"picture": "picture:bendy-straw"}}
    older = VerificationContext(etch_assets={})
    assert wanted.missing(spec, {}) == []
    known = wanted.with_stand_ins(spec, older, stand_in=False).etch_assets or {}
    assert {"scene:farm-yard", "picture:bendy-straw", "bendy-straw"} <= set(known)

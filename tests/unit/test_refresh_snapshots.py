"""`tools/refresh_snapshots.py` over a real git checkout: what is behind is copied and pinned, and nothing else moves."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from tools import refresh_snapshots as tool

OLD, NEW = b"id,word\ncat,cat\n", "id,word\ncat,cat\ncaf\u00e9,caf\u00e9\n".encode()


def git(repo: Path, *args: str) -> str:
    who = ["-c", "user.name=A", "-c", "user.email=a@localhost", "-c", "commit.gpgsign=false"]
    done = subprocess.run(["git", "-C", str(repo), *who, *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A `lists` checkout whose main is one change ahead of the pinned copy, then has an unrelated commit."""
    repo = tmp_path / "lists"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "core.autocrlf", "false")
    (repo / "words.csv").write_bytes(NEW)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "words")
    (repo / "other.txt").write_text("x", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "other")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    snaps = tmp_path / "snapshots"
    snaps.mkdir()
    (snaps / "words.csv").write_bytes(OLD)
    pin = {"repo": "o/lists", "commit": "0" * 40, "path": "words.csv", "sha256": hashlib.sha256(OLD).hexdigest()}
    maps = {"repo": "o/not-there", "commit": "0" * 40, "path": "maps.json", "sha256": ""}
    manifest = {"schema_version": 1, "files": {"etch-maps.json": maps, "words.csv": pin}}
    (snaps / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path


def test_a_copy_that_is_behind_is_taken_and_pinned_to_the_commit_that_changed_it(folder: Path):
    snaps = folder / "snapshots"
    before = (snaps / "manifest.json").read_bytes()
    assert tool.refresh(folder, [], True, snaps) == ["words.csv"]
    assert ((snaps / "words.csv").read_bytes(), (snaps / "manifest.json").read_bytes()) == (OLD, before)

    assert tool.refresh(folder, [], False, snaps) == ["words.csv"]
    assert (snaps / "words.csv").read_bytes() == NEW
    pin = json.loads((snaps / "manifest.json").read_text(encoding="utf-8"))["files"]["words.csv"]
    assert pin["commit"] == git(folder / "lists", "rev-parse", "HEAD~1")
    assert pin["sha256"] == hashlib.sha256(NEW).hexdigest()
    assert tool.refresh(folder, ["words.csv"], False, snaps) == []


@pytest.mark.parametrize("name", ["nothing.csv", "etch-maps.json"])
def test_a_file_it_does_not_refresh_is_named(folder: Path, name: str):
    with pytest.raises(SystemExit, match=name):
        tool.refresh(folder, [name], False, folder / "snapshots")


def test_a_checkout_that_is_missing_is_named(tmp_path: Path):
    with pytest.raises(SystemExit, match="taxonomies"):
        tool.main([str(tmp_path), "picture-words.csv", "--check"])
